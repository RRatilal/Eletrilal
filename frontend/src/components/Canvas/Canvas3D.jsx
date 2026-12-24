import React, { useEffect, useRef, useState, useCallback } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { PointerLockControls } from "three/examples/jsm/controls/PointerLockControls.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";
import { ShaderPass } from "three/examples/jsm/postprocessing/ShaderPass.js";
import {
  BLOOM_LAYER,
  getGlowTexture,
  getLedStripTexture,
  ALTURAS,
  getComponentGeometry,
  getComponentPosition3D,
  getGeometryGroupKey,
  posicionarExtra,
  disposeScene,
  disposeTextureCaches,
  pointToSegmentDistSq,
} from "./canvas3dHelpers";
import { construirConexoes3D } from "./canvas3dConduits";
import { arestasDaRoom, lajeDaRoom, prepararRooms, roomEm } from "./canvas3dRooms";
import { classificarCamada } from "../../utils/camadasDxf";
import PeDireitoDivisoes from "./PeDireitoDivisoes";
import CamadasDxf3D from "./CamadasDxf3D";
import "./Canvas3D.css";

/** O valor só muda depois de `ms` sem alterações (escrever "3,2" num campo refaz a cena uma vez). */
function useValorAdiado(valor, ms) {
  const [adiado, setAdiado] = useState(valor);
  useEffect(() => {
    const t = setTimeout(() => setAdiado(valor), ms);
    return () => clearTimeout(t);
  }, [valor, ms]);
  return adiado;
}

// Escolhas da vista 3D (tipo/altura das camadas, pé-direito) guardadas por projeto, neste browser.
const chave3d = (projectId) => `electrilal_3d_${projectId}`;
function ler3d(projectId) {
  if (!projectId) return {};
  try {
    return JSON.parse(localStorage.getItem(chave3d(projectId)) || "{}") || {};
  } catch {
    return {};
  }
}
function gravar3d(projectId, dados) {
  if (!projectId) return;
  try {
    localStorage.setItem(chave3d(projectId), JSON.stringify(dados));
  } catch {
    // localStorage indisponível: as escolhas valem só nesta sessão
  }
}

export default function Canvas3D({
  geometria, componentes, conexoes, circuitos = [], rooms = [], onClose, projectId = null,
}) {
  const containerRef = useRef(null);
  const canvasRef = useRef(null);
  const [wallOpacity, setWallOpacity] = useState(0.3);
  const [layerConfigs, setLayerConfigs] = useState({});
  const [modoDiaNoite, setModoDiaNoite] = useState(
    document.documentElement.getAttribute("data-theme") === "light" ? "dia" : "noite"
  );

  // ─── Estado de Navegação (Orbital vs 1ª Pessoa) ──────────────────────────
  const [modoNavegacao, setModoNavegacao] = useState("orbit"); // "orbit" | "firstPerson"
  const [isLocked, setIsLocked] = useState(false);
  const modoNavegacaoRef = useRef("orbit");
  modoNavegacaoRef.current = modoNavegacao;

  const fpsControlsRef = useRef(null);
  const keysPressedRef = useRef({});
  const wallsRef = useRef([]); // Lista de paredes para colisão em 1ª pessoa
  const floorMinXRef = useRef(Infinity);
  const floorMaxXRef = useRef(-Infinity);
  const floorMinZRef = useRef(Infinity);
  const floorMaxZRef = useRef(-Infinity);
  const lastFrameTimeRef = useRef(performance.now());

  // ─── Estado do Teto 3D ──────────────────────────────────────────────────
  const [tetoVisivel, setTetoVisivel] = useState(true);
  const [tetoOpacidade, setTetoOpacidade] = useState(0.3);
  const tetoOpacidadeRef = useRef(0.3);
  const tetoMeshesRef = useRef([]);
  const tetoMatRef = useRef(null);   // material partilhado para todas as placas de teto
  const [alturasPorRoom, setAlturasPorRoom] = useState(() => ler3d(projectId).alturasDivisao || {});
  const [alturasPorCamada, setAlturasPorCamada] = useState(() => ler3d(projectId).alturasCamada || {});
  // A cena usa as alturas com um pequeno atraso; os campos mostram o valor imediato
  const alturasRoomCena = useValorAdiado(alturasPorRoom, 350);
  const alturasCamadaCena = useValorAdiado(alturasPorCamada, 350);

  // Refs para objetos Three.js que precisam de disposal
  const sceneObjectsRef = useRef([]);
  const geometriesRef = useRef([]);
  const materialsRef = useRef([]);
  const conduitMeshesRef = useRef([]);  // Meshes de condutos para controlo de visibilidade
  const wallOpacityRef = useRef(0.3);  // Espelho do wallOpacity para evitar stale closure
  const wallMaterialsRef = useRef([]); // Só os materiais de parede, peitoril e verga (slider de opacidade)

  // Refs para o loop de render
  const rendererRef = useRef(null);
  const sceneRef = useRef(null);
  const cameraRef = useRef(null);
  const controlsRef = useRef(null);
  const savedCameraPosRef = useRef(null);
  const savedCameraTargetRef = useRef(null);
  const needsRenderRef = useRef(false);
  const animFrameIdRef = useRef(null);
  const isDisposedRef = useRef(false);
  const bloomComposerRef = useRef(null);
  const finalComposerRef = useRef(null);
  const bloomBlendPassRef = useRef(null);
  const origMatsRef = useRef({});
  const darkMatRef = useRef(new THREE.MeshBasicMaterial({ color: 0x000000 }));

  // ─── Vetores pré-alocados para evitar GC pressure no updateFirstPersonMovement ──
  const fpsDirVecRef = useRef(new THREE.Vector3());
  const fpsRightVecRef = useRef(new THREE.Vector3());
  const fpsMoveVecRef = useRef(new THREE.Vector3());
  const fpsUpVecRef = useRef(new THREE.Vector3(0, 1, 0));
  // Cor preta reutilizável para o fundo do bloom (evita new Color por frame)
  const bloomBlackBgRef = useRef(new THREE.Color(0x000000));
  // ─── Bloom seletivo otimizado: pré-classificação de meshes ────────────────
  const nonBloomMeshesRef = useRef([]);   // Meshes sem bloom layer (para swap rápido)
  const hasBloomObjectsRef = useRef(false); // Flag: há objetos com bloom?
  // ─── PointLights dinâmicas por distância à câmara (max 12) ──────────────
  const lampStateMapRef = useRef(new Map()); // Mapa lampId → { grupo, indice, luz, isOn, hasPower, ... }
  const updatePointLightsByDistanceRef = useRef(null); // Callback p/ renderLoop

  // ─── Lógica de Movimento em 1ª Pessoa com Colisão ─────────────────────────
  const updateFirstPersonMovement = useCallback((delta) => {
    const camera = cameraRef.current;
    if (!camera) return;

    const keys = keysPressedRef.current;
    const moveFwd = keys["KeyW"] || keys["w"] || keys["W"] || keys["ArrowUp"];
    const moveBwd = keys["KeyS"] || keys["s"] || keys["S"] || keys["ArrowDown"];
    const moveLeft = keys["KeyA"] || keys["a"] || keys["A"] || keys["ArrowLeft"];
    const moveRight = keys["KeyD"] || keys["d"] || keys["D"] || keys["ArrowRight"];

    if (!moveFwd && !moveBwd && !moveLeft && !moveRight) return;

    const speed = 4.0; // metros por segundo
    // Reutilizar vetores pré-alocados (evita ~240 alocações/s em FPS a 60fps)
    const dir = fpsDirVecRef.current;
    camera.getWorldDirection(dir);
    dir.y = 0; // movimento no plano XZ
    if (dir.lengthSq() > 0) dir.normalize();

    const right = fpsRightVecRef.current;
    right.crossVectors(dir, fpsUpVecRef.current).normalize();

    const moveVec = fpsMoveVecRef.current.set(0, 0, 0);
    if (moveFwd) moveVec.add(dir);
    if (moveBwd) moveVec.sub(dir);
    if (moveLeft) moveVec.sub(right);
    if (moveRight) moveVec.add(right);

    if (moveVec.lengthSq() === 0) return;
    moveVec.normalize().multiplyScalar(speed * delta);

    const radius = 0.35; // raio de colisão do corpo (35 cm)
    const radiusSq = radius * radius;
    const walls = wallsRef.current;

    // Testar movimento no eixo X com colisão
    const tryX = camera.position.x + moveVec.x;
    let collideX = false;
    for (let i = 0; i < walls.length; i++) {
      const w = walls[i];
      if (pointToSegmentDistSq(tryX, camera.position.z, w.x1, w.z1, w.x2, w.z2) < radiusSq) {
        collideX = true;
        break;
      }
    }
    if (!collideX) {
      camera.position.x = tryX;
    }

    // Testar movimento no eixo Z com colisão
    const tryZ = camera.position.z + moveVec.z;
    let collideZ = false;
    for (let i = 0; i < walls.length; i++) {
      const w = walls[i];
      if (pointToSegmentDistSq(camera.position.x, tryZ, w.x1, w.z1, w.x2, w.z2) < radiusSq) {
        collideZ = true;
        break;
      }
    }
    if (!collideZ) {
      camera.position.z = tryZ;
    }

    // Fixar altura dos olhos a 1.65m do chão
    camera.position.y = 1.65;
  }, []);

  // ─── Render on Demand & Frame Loop ───────────────────────────────────────
  const requestRender = useCallback(() => {
    needsRenderRef.current = true;
    if (!animFrameIdRef.current && !isDisposedRef.current) {
      animFrameIdRef.current = requestAnimationFrame(function renderLoop() {
        animFrameIdRef.current = null;
        if (isDisposedRef.current) return;

        const now = performance.now();
        const delta = Math.min(0.1, (now - (lastFrameTimeRef.current || now)) / 1000);
        lastFrameTimeRef.current = now;

        if (modoNavegacaoRef.current === "firstPerson") {
          updateFirstPersonMovement(delta);
          needsRenderRef.current = true;
        } else {
          controlsRef.current?.update();
        }

        // Gerir PointLights por distância (a cada 0.5s, só as 12 mais próximas)
        updatePointLightsByDistanceRef.current?.();

        if (needsRenderRef.current) {
          const bScene = sceneRef.current;
          const bloomC = bloomComposerRef.current;
          const finalC = finalComposerRef.current;
          const blendPass = bloomBlendPassRef.current;
          const hasBloom = hasBloomObjectsRef.current;

          // Em 1ª pessoa: saltar bloom e usar renderização direta (performance > efeito visual)
          const isFPS = modoNavegacaoRef.current === "firstPerson";
          if (!isFPS && hasBloom && bloomC && finalC && blendPass) {
            // 1. Guardar background original e escurecer meshes não-bloom (pré-classificados)
            const origBg = bScene.background;
            bScene.background = bloomBlackBgRef.current;
            const mats = origMatsRef.current;
            const darkMat = darkMatRef.current;
            const nonBloom = nonBloomMeshesRef.current;
            for (let i = 0; i < nonBloom.length; i++) {
              const obj = nonBloom[i];
              mats[obj.uuid] = obj.material;
              obj.material = darkMat;
            }

            // 2. Renderizar bloom (a 50% resolução)
            bloomC.render();

            // 3. Restaurar materiais e background
            bScene.background = origBg;
            for (let i = 0; i < nonBloom.length; i++) {
              const obj = nonBloom[i];
              obj.material = mats[obj.uuid];
            }
            // Limpar o map de materiais
            origMatsRef.current = {};

            // 4. Compor final (cena normal + bloom sobreposto)
            blendPass.uniforms.bloomTexture.value = bloomC.renderTarget2.texture;
            finalC.render();
          } else {
            // Renderização direta (sem bloom): 1 único render
            rendererRef.current?.render(bScene, cameraRef.current);
          }

          needsRenderRef.current = false;
        }

        if (modoNavegacaoRef.current === "firstPerson" && !isDisposedRef.current) {
          animFrameIdRef.current = requestAnimationFrame(renderLoop);
        }
      });
    }
  }, [updateFirstPersonMovement]);

  // Tipo de cada camada: o que o utilizador escolheu antes neste projeto ou, sem isso, a deteção pelo nome
  useEffect(() => {
    if (geometria && geometria.camadas) {
      const guardadas = ler3d(projectId).camadas || {};
      const iniciais = {};
      geometria.camadas.forEach((camada) => {
        iniciais[camada] = guardadas[camada] || classificarCamada(camada);
      });
      setLayerConfigs(iniciais);
    }
  }, [geometria, projectId]);

  useEffect(() => {
    if (!projectId || Object.keys(layerConfigs).length === 0) return;
    gravar3d(projectId, { camadas: layerConfigs, alturasCamada: alturasPorCamada, alturasDivisao: alturasPorRoom });
  }, [projectId, layerConfigs, alturasPorCamada, alturasPorRoom]);

  const mudarTipoCamadas = useCallback((camadas, tipo) => {
    setLayerConfigs((prev) => {
      const novo = { ...prev };
      camadas.forEach((c) => { novo[c] = tipo; });
      return novo;
    });
  }, []);

  const mudarAlturaCamadas = useCallback((camadas, valor) => {
    setAlturasPorCamada((prev) => {
      const novo = { ...prev };
      camadas.forEach((c) => { novo[c] = valor; });
      return novo;
    });
  }, []);

  const reporCamadas = useCallback(() => {
    if (!geometria?.camadas) return;
    setLayerConfigs(Object.fromEntries(geometria.camadas.map((c) => [c, classificarCamada(c)])));
    setAlturasPorCamada({});
  }, [geometria]);

  // ─── Efeito principal de render 3D ────────────────────────────────────────
  useEffect(() => {
    if (!containerRef.current || !canvasRef.current) return;
    if (geometria && Object.keys(layerConfigs).length === 0) return;

    isDisposedRef.current = false;
    // Resetar refs de tracking para rebuild de cena
    lampStateMapRef.current = new Map();
    nonBloomMeshesRef.current = [];
    hasBloomObjectsRef.current = false;
    const width = containerRef.current.clientWidth;
    const height = containerRef.current.clientHeight;
    const isDia = modoDiaNoite === "dia";

    // 1. Cenário e Renderer
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(isDia ? 0xf1f5f9 : 0x0f172a);
    sceneRef.current = scene;

    const camera = new THREE.PerspectiveCamera(60, width / height, 0.1, 1000);
    cameraRef.current = camera;

    const renderer = new THREE.WebGLRenderer({ canvas: canvasRef.current, antialias: false });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.shadowMap.enabled = false;
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    rendererRef.current = renderer;

    // ─── Selective Bloom: dois compositors (bloom + final) ──────────────────
    // Bloom a 50% da resolução nativa (efeito difuso não precisa de detalhe total)
    const bloomW = Math.floor(width * 0.5);
    const bloomH = Math.floor(height * 0.5);
    const bloomC = new EffectComposer(renderer);
    bloomC.addPass(new RenderPass(scene, camera));
    bloomC.addPass(new UnrealBloomPass(
      new THREE.Vector2(bloomW, bloomH), 1.2, 0.3, 0.9
    ));
    bloomC.setSize(bloomW, bloomH);
    bloomComposerRef.current = bloomC;

    const finalC = new EffectComposer(renderer);
    finalC.addPass(new RenderPass(scene, camera));
    // Shader para compor: cena normal + bloom em cima
    const blendMat = new THREE.ShaderMaterial({
      uniforms: {
        tDiffuse: { value: null },
        bloomTexture: { value: null },
      },
      vertexShader: `
        varying vec2 vUv;
        void main() {
          vUv = uv;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        uniform sampler2D tDiffuse;
        uniform sampler2D bloomTexture;
        varying vec2 vUv;
        void main() {
          vec4 base = texture2D(tDiffuse, vUv);
          vec4 bloom = texture2D(bloomTexture, vUv);
          gl_FragColor = base + bloom;
        }
      `,
    });
    const blendPass = new ShaderPass(blendMat);
    finalC.addPass(blendPass);
    // OutputPass removido: tone mapping desnecessário para visualização 3D (poupa GPU)
    finalComposerRef.current = finalC;
    bloomBlendPassRef.current = blendPass;

    // 2. Controlos da Câmara (Orbital + 1ª Pessoa)
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.05;
    controls.maxPolarAngle = Math.PI / 2 - 0.01;
    controls.addEventListener("change", () => requestRender());
    controlsRef.current = controls;

    const fpsControls = new PointerLockControls(camera, renderer.domElement);
    fpsControlsRef.current = fpsControls;

    fpsControls.addEventListener("lock", () => {
      setIsLocked(true);
      requestRender();
    });
    fpsControls.addEventListener("unlock", () => {
      setIsLocked(false);
      keysPressedRef.current = {};
      requestRender();
    });
    fpsControls.addEventListener("change", () => {
      requestRender();
    });

    const handleKeyDown = (e) => {
      if (modoNavegacaoRef.current !== "firstPerson") return;
      if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA" || e.target.tagName === "SELECT") return;
      keysPressedRef.current[e.code] = true;
      keysPressedRef.current[e.key] = true;
      if (e.key) keysPressedRef.current[e.key.toLowerCase()] = true;
      requestRender();
    };

    const handleKeyUp = (e) => {
      if (modoNavegacaoRef.current !== "firstPerson") return;
      keysPressedRef.current[e.code] = false;
      keysPressedRef.current[e.key] = false;
      if (e.key) keysPressedRef.current[e.key.toLowerCase()] = false;
    };

    const handleCanvasClick = (e) => {
      if (modoNavegacaoRef.current === "firstPerson" && fpsControlsRef.current && !fpsControlsRef.current.isLocked) {
        if (e.target.closest && e.target.closest(".canvas3d-card")) return;
        fpsControlsRef.current.lock();
      }
    };

    // Sem isto, uma tecla largada fora da janela (alt-tab) fica "presa" e a câmara anda sozinha
    const handleBlur = () => { keysPressedRef.current = {}; };
    const handleVisibility = () => { if (document.hidden) keysPressedRef.current = {}; };

    const domElem = renderer.domElement;
    window.addEventListener("keydown", handleKeyDown);
    window.addEventListener("keyup", handleKeyUp);
    window.addEventListener("blur", handleBlur);
    document.addEventListener("visibilitychange", handleVisibility);
    domElem.addEventListener("click", handleCanvasClick);

    // 3. Luzes (Dia vs Noite)
    const ambColor = isDia ? 0xffffff : 0x38bdf8;
    const ambIntensity = isDia ? 0.8 : 0.35;
    const ambientLight = new THREE.AmbientLight(ambColor, ambIntensity);
    scene.add(ambientLight);
    sceneObjectsRef.current.push(ambientLight);

    const dirColor = isDia ? 0xfffaed : 0x94a3b8;
    const dirIntensity = isDia ? 1.2 : 0.4;
    const dirLight = new THREE.DirectionalLight(dirColor, dirIntensity);
    dirLight.position.set(20, 50, 20);
    scene.add(dirLight);
    sceneObjectsRef.current.push(dirLight);

    const skyColor = isDia ? 0xe0f2fe : 0x1e293b;
    const groundColor = isDia ? 0x94a3b8 : 0x0f172a;
    const hemiIntensity = isDia ? 0.7 : 0.3;
    const hemiLight = new THREE.HemisphereLight(skyColor, groundColor, hemiIntensity);
    hemiLight.position.set(0, 20, 0);
    scene.add(hemiLight);
    sceneObjectsRef.current.push(hemiLight);

    // 4. Determinar centro e limites (com Z = -Y)
    let minX = Infinity, maxX = -Infinity, minZ = Infinity, maxZ = -Infinity;

    // Divisões como polígonos (as importadas do DXF não são retângulos), calculadas uma vez
    const roomsPreparadas = prepararRooms(rooms);
    roomsPreparadas.forEach(({ caixa }) => {
      minX = Math.min(minX, caixa.minX);
      maxX = Math.max(maxX, caixa.maxX);
      minZ = Math.min(minZ, -caixa.maxY);
      maxZ = Math.max(maxZ, -caixa.minY);
    });

    if (geometria) {
      (geometria.linhas || []).forEach((l) => {
        minX = Math.min(minX, l.x1, l.x2);
        maxX = Math.max(maxX, l.x1, l.x2);
        minZ = Math.min(minZ, -l.y1, -l.y2);
        maxZ = Math.max(maxZ, -l.y1, -l.y2);
      });
      (geometria.polilinhas || []).forEach((poli) => {
        (poli.pontos || []).forEach((pt) => {
          minX = Math.min(minX, pt.x);
          maxX = Math.max(maxX, pt.x);
          minZ = Math.min(minZ, -pt.y);
          maxZ = Math.max(maxZ, -pt.y);
        });
      });
    }

    (componentes || []).forEach((c) => {
      minX = Math.min(minX, c.x);
      maxX = Math.max(maxX, c.x);
      minZ = Math.min(minZ, -c.y);
      maxZ = Math.max(maxZ, -c.y);
    });

    if (minX === Infinity) {
      minX = -10; maxX = 10; minZ = -10; maxZ = 10;
    }

    const centerX = (minX + maxX) / 2;
    const centerZ = (minZ + maxZ) / 2;
    const maxDim = Math.max(maxX - minX, maxZ - minZ, 10);

    if (savedCameraPosRef.current && savedCameraTargetRef.current) {
      camera.position.copy(savedCameraPosRef.current);
      controls.target.copy(savedCameraTargetRef.current);
    } else {
      camera.position.set(centerX, maxDim * 1.0, centerZ + maxDim * 1.0);
      controls.target.set(centerX, 0, centerZ);
    }
    controls.update();

    // 5. Grelha
    const gridCenterColor = isDia ? 0x94a3b8 : 0x4b5563;
    const gridLineColor = isDia ? 0xcbd5e1 : 0x1f2937;
    const gridDivisions = Math.min(40, Math.max(10, Math.ceil(maxDim)));
    const gridHelper = new THREE.GridHelper(Math.max(maxDim * 1.5, 20), gridDivisions, gridCenterColor, gridLineColor);
    gridHelper.position.set(centerX, -0.05, centerZ);
    scene.add(gridHelper);
    sceneObjectsRef.current.push(gridHelper);

    // ─── Recolher materiais para controlo de opacidade ──────────────────────
    const trackedMaterials = [];
    materialsRef.current = trackedMaterials;
    wallMaterialsRef.current = [];

    // Variáveis de teto DXF e paredes (preenchidas dentro do bloco geometria, usadas na secção 7b)
    const tetoLinePoints = [];
    const wallsToCreate = [];
    let floorMinX = Infinity, floorMaxX = -Infinity, floorMinZ = Infinity, floorMaxZ = -Infinity;
    let tetoMinX = Infinity, tetoMaxX = -Infinity, tetoMinZ = Infinity, tetoMaxZ = -Infinity;
    let hasTetoLines = false;
    let tetoOffsetX = 0, tetoOffsetZ = 0;
    let maxWallHeight = 2.8;
    // Helpers para pé-direito e divisão por coordenada
    const altParede_teto = 2.8; // altura padrão do pé-direito
    const getAltTeto = (roomId) => (alturasRoomCena && alturasRoomCena[roomId]) || altParede_teto;

    const getRoomParaComponente = (cx, cy) => roomEm(roomsPreparadas, cx, cy);

    // ─── 6. Geometria DXF ───────────────────────────────────────────────────
    if (geometria) {
      const linePoints = [];
      const espessura = 0.15;
      const altParede = 2.8;

      const dxfWallMat = new THREE.MeshStandardMaterial({
        color: 0x7f8c8d, roughness: 0.9, metalness: 0.0,
        transparent: true, opacity: wallOpacityRef.current, side: THREE.DoubleSide,
      });
      trackedMaterials.push(dxfWallMat);
      wallMaterialsRef.current.push(dxfWallMat);

      const glassMat = new THREE.MeshStandardMaterial({
        color: 0x38bdf8, roughness: 0.1, metalness: 0.9,
        transparent: true, opacity: 0.45, side: THREE.DoubleSide,
      });
      trackedMaterials.push(glassMat);

      const linesForAnalysis = [];

      // Camadas "ignorar" (cotas, zonas, linhas ocultas…) não entram no 3D
      const ignorada = (layer) => layerConfigs[layer] === "ignorar";

      (geometria.linhas || []).forEach((l) => {
        if (ignorada(l.layer)) return;
        linesForAnalysis.push({ x1: l.x1, y1: l.y1, x2: l.x2, y2: l.y2, layer: l.layer });
      });

      (geometria.polilinhas || []).forEach((poli) => {
        if (!poli.pontos || poli.pontos.length < 2) return;
        if (ignorada(poli.layer)) return;
        for (let j = 0; j < poli.pontos.length - 1; j++) {
          linesForAnalysis.push({
            x1: poli.pontos[j].x, y1: poli.pontos[j].y,
            x2: poli.pontos[j + 1].x, y2: poli.pontos[j + 1].y, layer: poli.layer,
          });
        }
        if (poli.fechada) {
          linesForAnalysis.push({
            x1: poli.pontos[poli.pontos.length - 1].x, y1: poli.pontos[poli.pontos.length - 1].y,
            x2: poli.pontos[0].x, y2: poli.pontos[0].y, layer: poli.layer,
          });
        }
      });

      // Heurística de vãos: nas camadas classificadas como porta ou janela, duas linhas
      // paralelas a menos de 35 cm (as faces da caixilharia) formam um vão. Só a
      // primeira do par gera peitoril/verga/vidro; a parceira é marcada para não duplicar.
      // Compara apenas as linhas candidatas (não todas as linhas da planta).
      const ehCamadaVao = (layer) => {
        const tipo = layerConfigs[layer];
        return tipo === "porta" || tipo === "janela";
      };
      const isWindowLine = new Array(linesForAnalysis.length).fill(false);
      const isWindowPartner = new Array(linesForAnalysis.length).fill(false);
      const candidatosVao = [];
      for (let i = 0; i < linesForAnalysis.length; i++) {
        const l = linesForAnalysis[i];
        if (!ehCamadaVao(l.layer)) continue;
        const dx = l.x2 - l.x1, dy = l.y2 - l.y1;
        const len = Math.sqrt(dx * dx + dy * dy);
        if (len < 0.3 || len > 2.4) continue;
        candidatosVao.push({ i, l, len, ux: dx / len, uy: dy / len });
      }
      for (let a = 0; a < candidatosVao.length; a++) {
        const c1 = candidatosVao[a];
        if (isWindowPartner[c1.i]) continue;
        const mx = (c1.l.x1 + c1.l.x2) / 2, my = (c1.l.y1 + c1.l.y2) / 2;
        for (let b = a + 1; b < candidatosVao.length; b++) {
          const c2 = candidatosVao[b];
          if (Math.abs(c1.ux * c2.ux + c1.uy * c2.uy) < 0.98) continue;
          const l2 = c2.l;
          const dist = Math.abs((l2.x2 - l2.x1) * (l2.y1 - my) - (l2.x1 - mx) * (l2.y2 - l2.y1)) / c2.len;
          if (dist > 0.02 && dist < 0.35) {
            isWindowLine[c1.i] = true;
            if (!isWindowLine[c2.i]) isWindowPartner[c2.i] = true;
          }
        }
      }

      const sillsToCreate = [], headersToCreate = [], glassesToCreate = [];

      // ─── Detecção automática de planta de teto (cluster espacial) ──────────
      // Detectar se a geometria DXF contém dois clusters separados por um gap
      // (ex: planta principal + planta de teto lado a lado no DXF)
      const isCeilingLine = new Array(linesForAnalysis.length).fill(false);

      if (linesForAnalysis.length > 50) {
        // Calcular midpoints em X de todas as linhas
        const midXvals = linesForAnalysis.map((l) => (l.x1 + l.x2) / 2);
        const midZvals = linesForAnalysis.map((l) => (-l.y1 + -l.y2) / 2);
        const sortedIndicesX = midXvals.map((v, i) => i).sort((a, b) => midXvals[a] - midXvals[b]);

        // Encontrar o maior gap em X
        let maxGapX = 0, gapSplitX = 0;
        for (let i = 1; i < sortedIndicesX.length; i++) {
          const gap = midXvals[sortedIndicesX[i]] - midXvals[sortedIndicesX[i - 1]];
          if (gap > maxGapX) {
            maxGapX = gap;
            gapSplitX = (midXvals[sortedIndicesX[i]] + midXvals[sortedIndicesX[i - 1]]) / 2;
          }
        }

        // Encontrar o maior gap em Z (Y invertido)
        const sortedIndicesZ = midZvals.map((v, i) => i).sort((a, b) => midZvals[a] - midZvals[b]);
        let maxGapZ = 0, gapSplitZ = 0;
        for (let i = 1; i < sortedIndicesZ.length; i++) {
          const gap = midZvals[sortedIndicesZ[i]] - midZvals[sortedIndicesZ[i - 1]];
          if (gap > maxGapZ) {
            maxGapZ = gap;
            gapSplitZ = (midZvals[sortedIndicesZ[i]] + midZvals[sortedIndicesZ[i - 1]]) / 2;
          }
        }

        // Usar o maior gap entre X e Z, se for significativo (> 20% da dimensão total)
        // Sem Math.max(...array): com dezenas de milhares de linhas passa o limite de argumentos
        let minMidX = Infinity, maxMidX = -Infinity, minMidZ = Infinity, maxMidZ = -Infinity;
        for (let i = 0; i < midXvals.length; i++) {
          if (midXvals[i] < minMidX) minMidX = midXvals[i];
          if (midXvals[i] > maxMidX) maxMidX = midXvals[i];
          if (midZvals[i] < minMidZ) minMidZ = midZvals[i];
          if (midZvals[i] > maxMidZ) maxMidZ = midZvals[i];
        }
        const rangeX = maxMidX - minMidX;
        const rangeZ = maxMidZ - minMidZ;
        const useX = maxGapX >= maxGapZ;
        const maxGap = useX ? maxGapX : maxGapZ;
        const gapSplit = useX ? gapSplitX : gapSplitZ;
        const range = useX ? rangeX : rangeZ;

        if (maxGap > range * 0.08 && maxGap > 1.0) {
          // Há dois clusters separados — determinar qual tem os componentes/rooms (planta principal)
          const midVals = useX ? midXvals : midZvals;

          // Contar entidades de cada lado
          let leftCount = 0, rightCount = 0;
          for (let i = 0; i < linesForAnalysis.length; i++) {
            if (midVals[i] < gapSplit) leftCount++;
            else rightCount++;
          }

          // O cluster MENOR é provavelmente a planta de teto
          // Mas verificar com os componentes/rooms se disponíveis
          let ceilingIsLeft = leftCount < rightCount;

          if (componentes && componentes.length > 0) {
            const compMidVal = useX
              ? componentes.reduce((s, c) => s + c.x, 0) / componentes.length
              : componentes.reduce((s, c) => s + (-c.y), 0) / componentes.length;
            // Componentes estão do lado da planta principal (oposto ao teto)
            ceilingIsLeft = compMidVal >= gapSplit;
          }

          if (roomsPreparadas.length > 0) {
            let roomMidSum = 0;
            roomsPreparadas.forEach(({ caixa }) => {
              if (useX) roomMidSum += (caixa.minX + caixa.maxX) / 2;
              else roomMidSum += -(caixa.minY + caixa.maxY) / 2;
            });
            const roomMidVal = roomMidSum / roomsPreparadas.length;
            ceilingIsLeft = roomMidVal >= gapSplit;
          }

          // Um bloco com divisões ou componentes é planta (ex.: moradia + anexo separados),
          // não uma planta de teto desenhada ao lado: nesse caso não se marca nada.
          const ladoDoTeto = (v) => (ceilingIsLeft ? v < gapSplit : v >= gapSplit);
          const tetoTemConteudo =
            (componentes || []).some((c) => ladoDoTeto(useX ? c.x : -c.y)) ||
            roomsPreparadas.some(({ caixa }) =>
              ladoDoTeto(useX ? (caixa.minX + caixa.maxX) / 2 : -(caixa.minY + caixa.maxY) / 2)
            );

          // Marcar linhas do cluster teto
          for (let i = 0; !tetoTemConteudo && i < linesForAnalysis.length; i++) {
            const isCeilingCluster = ceilingIsLeft
              ? midVals[i] < gapSplit
              : midVals[i] >= gapSplit;
            if (isCeilingCluster) {
              isCeilingLine[i] = true;
            }
          }

          if (!tetoTemConteudo) {
            console.log(`[Canvas3D] Planta de teto detectada: ${isCeilingLine.filter(Boolean).length} linhas (gap=${maxGap.toFixed(0)} em ${useX ? 'X' : 'Z'})`);
          }
        }
      }

      linesForAnalysis.forEach((l, index) => {
        const z1 = -l.y1;
        const z2 = -l.y2;

        const layer = l.layer;
        const config = layer ? (layerConfigs[layer] || "mobiliario") : "mobiliario";

        // Linhas da planta de teto (por classificação de camada OU detecção espacial)
        if (config === "teto" || isCeilingLine[index]) {
          tetoLinePoints.push({ x1: l.x1, z1, x2: l.x2, z2 });
          tetoMinX = Math.min(tetoMinX, l.x1, l.x2);
          tetoMaxX = Math.max(tetoMaxX, l.x1, l.x2);
          tetoMinZ = Math.min(tetoMinZ, z1, z2);
          tetoMaxZ = Math.max(tetoMaxZ, z1, z2);
          hasTetoLines = true;
          return;
        }

        // Linhas normais (não-teto) — renderizar no chão e processar para paredes/janelas
        linePoints.push(new THREE.Vector3(l.x1, 0.01, z1));
        linePoints.push(new THREE.Vector3(l.x2, 0.01, z2));

        // Actualizar bounding box da planta principal (para calcular offset)
        if (config === "parede" || config === "janela" || config === "porta") {
          floorMinX = Math.min(floorMinX, l.x1, l.x2);
          floorMaxX = Math.max(floorMaxX, l.x1, l.x2);
          floorMinZ = Math.min(floorMinZ, z1, z2);
          floorMaxZ = Math.max(floorMaxZ, z1, z2);
        }

        if (!layer) return;
        if (config === "mobiliario") return;
        const dx = l.x2 - l.x1, dz = z2 - z1;
        const len = Math.sqrt(dx * dx + dz * dz);
        if (len < 0.15) return;
        const angle = Math.atan2(dz, dx);
        const lineItem = { x1: l.x1, z1, x2: l.x2, z2, len, dx, dz, angle, layer: l.layer };

        if (config === "parede") {
          wallsToCreate.push(lineItem);
        } else if (isWindowPartner[index]) {
          // segunda face de um vão já criado pela linha parceira
        } else if (config === "janela" || (config === "porta" && isWindowLine[index])) {
          sillsToCreate.push(lineItem); headersToCreate.push(lineItem); glassesToCreate.push(lineItem);
        }
      });

      // Calcular offset para alinhar a planta de teto com a planta principal
      if (hasTetoLines && floorMinX !== Infinity) {
        const floorCX = (floorMinX + floorMaxX) / 2;
        const floorCZ = (floorMinZ + floorMaxZ) / 2;
        const tetoCX = (tetoMinX + tetoMaxX) / 2;
        const tetoCZ = (tetoMinZ + tetoMaxZ) / 2;
        tetoOffsetX = floorCX - tetoCX;
        tetoOffsetZ = floorCZ - tetoCZ;
      }

      // D. Paredes em InstancedMesh (com altura dinâmica por camada DXF ou por divisão)
      if (wallsToCreate.length > 0) {
        const baseGeom = new THREE.BoxGeometry(1, 1, 1);
        geometriesRef.current.push(baseGeom);
        const instancedMesh = new THREE.InstancedMesh(baseGeom, dxfWallMat, wallsToCreate.length);
        const tempMatrix = new THREE.Matrix4(), tempPos = new THREE.Vector3();
        const tempRot = new THREE.Quaternion(), tempScale = new THREE.Vector3();
        const yAxis = new THREE.Vector3(0, 1, 0);

        wallsToCreate.forEach((w, idx) => {
          const midX = (w.x1 + w.x2) / 2;
          const midZ = (w.z1 + w.z2) / 2;
          const room = getRoomParaComponente(midX, -midZ);
          const customLayerH = w.layer ? alturasCamadaCena[w.layer] : null;
          const hWall = customLayerH != null ? customLayerH : (room ? getAltTeto(room.id) : altParede);
          if (hWall > maxWallHeight) maxWallHeight = hWall;

          tempPos.set(midX, hWall / 2, midZ);
          tempRot.setFromAxisAngle(yAxis, -w.angle);
          tempScale.set(w.len, hWall, espessura);
          tempMatrix.compose(tempPos, tempRot, tempScale);
          instancedMesh.setMatrixAt(idx, tempMatrix);
        });
        scene.add(instancedMesh);
        sceneObjectsRef.current.push(instancedMesh);
        console.log(`[Canvas3D] Paredes: ${wallsToCreate.length}, altMax=${maxWallHeight.toFixed(2)}m`);
      }

      // E. Peitoris (adaptados à altura da parede da divisão)
      if (sillsToCreate.length > 0) {
        const baseGeom = new THREE.BoxGeometry(1, 1, 1);
        geometriesRef.current.push(baseGeom);
        const instancedSills = new THREE.InstancedMesh(baseGeom, dxfWallMat, sillsToCreate.length);
        const tempMatrix = new THREE.Matrix4(), tempPos = new THREE.Vector3();
        const tempRot = new THREE.Quaternion(), tempScale = new THREE.Vector3();
        const yAxis = new THREE.Vector3(0, 1, 0);

        sillsToCreate.forEach((w, idx) => {
          const midX = (w.x1 + w.x2) / 2;
          const midZ = (w.z1 + w.z2) / 2;
          const room = getRoomParaComponente(midX, -midZ);
          const hWall = room ? getAltTeto(room.id) : 2.8;
          const sillH = Math.min(0.9, hWall * 0.32);

          tempPos.set(midX, sillH / 2, midZ);
          tempRot.setFromAxisAngle(yAxis, -w.angle);
          tempScale.set(w.len, sillH, espessura);
          tempMatrix.compose(tempPos, tempRot, tempScale);
          instancedSills.setMatrixAt(idx, tempMatrix);
        });
        scene.add(instancedSills);
        sceneObjectsRef.current.push(instancedSills);
      }

      // F. Vergas (adaptadas à altura da parede da divisão)
      if (headersToCreate.length > 0) {
        const baseGeom = new THREE.BoxGeometry(1, 1, 1);
        geometriesRef.current.push(baseGeom);
        const instancedHeaders = new THREE.InstancedMesh(baseGeom, dxfWallMat, headersToCreate.length);
        const tempMatrix = new THREE.Matrix4(), tempPos = new THREE.Vector3();
        const tempRot = new THREE.Quaternion(), tempScale = new THREE.Vector3();
        const yAxis = new THREE.Vector3(0, 1, 0);

        headersToCreate.forEach((w, idx) => {
          const midX = (w.x1 + w.x2) / 2;
          const midZ = (w.z1 + w.z2) / 2;
          const room = getRoomParaComponente(midX, -midZ);
          const hWall = room ? getAltTeto(room.id) : 2.8;
          const glassTop = Math.min(2.1, hWall - 0.2);
          const headerH = Math.max(0.2, hWall - glassTop);

          tempPos.set(midX, glassTop + headerH / 2, midZ);
          tempRot.setFromAxisAngle(yAxis, -w.angle);
          tempScale.set(w.len, headerH, espessura);
          tempMatrix.compose(tempPos, tempRot, tempScale);
          instancedHeaders.setMatrixAt(idx, tempMatrix);
        });
        scene.add(instancedHeaders);
        sceneObjectsRef.current.push(instancedHeaders);
      }

      // G. Vidros (adaptados à altura da divisão)
      if (glassesToCreate.length > 0) {
        const baseGeom = new THREE.BoxGeometry(1, 1, 1);
        geometriesRef.current.push(baseGeom);
        const instancedGlasses = new THREE.InstancedMesh(baseGeom, glassMat, glassesToCreate.length);
        const tempMatrix = new THREE.Matrix4(), tempPos = new THREE.Vector3();
        const tempRot = new THREE.Quaternion(), tempScale = new THREE.Vector3();
        const yAxis = new THREE.Vector3(0, 1, 0);

        glassesToCreate.forEach((w, idx) => {
          const midX = (w.x1 + w.x2) / 2;
          const midZ = (w.z1 + w.z2) / 2;
          const room = getRoomParaComponente(midX, -midZ);
          const hWall = room ? getAltTeto(room.id) : 2.8;
          const sillH = Math.min(0.9, hWall * 0.32);
          const glassTop = Math.min(2.1, hWall - 0.2);
          const glassH = Math.max(0.5, glassTop - sillH);

          tempPos.set(midX, sillH + glassH / 2, midZ);
          tempRot.setFromAxisAngle(yAxis, -w.angle);
          tempScale.set(w.len, glassH, 0.03);
          tempMatrix.compose(tempPos, tempRot, tempScale);
          instancedGlasses.setMatrixAt(idx, tempMatrix);
        });
        scene.add(instancedGlasses);
        sceneObjectsRef.current.push(instancedGlasses);
      }

      // Linhas 2D
      if (linePoints.length > 0) {
        const lineGeom = new THREE.BufferGeometry().setFromPoints(linePoints);
        geometriesRef.current.push(lineGeom);
        const lineMat = new THREE.LineBasicMaterial({ color: 0x4b5563, transparent: true, opacity: 0.5 });
        const dxfSegments = new THREE.LineSegments(lineGeom, lineMat);
        scene.add(dxfSegments);
        sceneObjectsRef.current.push(dxfSegments);
      }
    }

    // ─── 7. Divisões (Rooms) — Merge Geometries ──────────────────────────────
    const roomWallGeometries = [];
    const roomWallMat = new THREE.MeshStandardMaterial({
      color: 0x94a3b8, roughness: 0.9, metalness: 0.0,
      transparent: true, opacity: wallOpacityRef.current, side: THREE.DoubleSide,
    });
    trackedMaterials.push(roomWallMat);
    wallMaterialsRef.current.push(roomWallMat);

    // Paredes desenhadas a partir das divisões só quando o DXF não traz paredes:
    // com paredes do DXF, os contornos das divisões (que atravessam os vãos das
    // portas) duplicavam-nas e fechavam as passagens.
    const paredesDasDivisoes = wallsToCreate.length === 0;
    const yEixo = new THREE.Vector3(0, 1, 0);
    roomsPreparadas.forEach(({ room, anel }) => {
      try {
        const nome_lower = (room.nome || "").toLowerCase();
        let colorHex = 0x4b5563;
        if (nome_lower.includes("quarto") || nome_lower.includes("suite")) colorHex = 0x4f46e5;
        else if (nome_lower.includes("sala")) colorHex = 0x16a34a;
        else if (nome_lower.includes("cozinha")) colorHex = 0xea580c;
        else if (nome_lower.includes("w.c") || nome_lower.includes("wc") || nome_lower.includes("lavab") || nome_lower.includes("i.s")) colorHex = 0x0284c7;
        else if (nome_lower.includes("varanda") || nome_lower.includes("terraço")) colorHex = 0x84cc16;
        else if (nome_lower.includes("corredor") || nome_lower.includes("hall")) colorHex = 0x64748b;

        // Piso com a forma da divisão (0,05 m de espessura, por baixo do nível 0)
        const floorGeom = lajeDaRoom(anel, 0.05);
        const floorMat = new THREE.MeshStandardMaterial({ color: colorHex, roughness: 0.8, metalness: 0.1 });
        trackedMaterials.push(floorMat);
        const floorMesh = new THREE.Mesh(floorGeom, floorMat);
        floorMesh.position.y = -0.05;
        scene.add(floorMesh);
        sceneObjectsRef.current.push(floorMesh);
        geometriesRef.current.push(floorGeom);

        if (!paredesDasDivisoes) return;
        const esp = 0.12, altP = getAltTeto(room.id);
        const matriz = new THREE.Matrix4();
        const rot = new THREE.Quaternion();
        arestasDaRoom(anel).forEach((a) => {
          const parede = new THREE.BoxGeometry(a.len, altP, esp);
          rot.setFromAxisAngle(yEixo, -a.angle);
          matriz.compose(
            new THREE.Vector3((a.x1 + a.x2) / 2, altP / 2, (a.z1 + a.z2) / 2), rot, new THREE.Vector3(1, 1, 1)
          );
          parede.applyMatrix4(matriz);
          roomWallGeometries.push(parede);
          geometriesRef.current.push(parede);
        });
      } catch (e) {
        console.error("Erro ao desenhar divisão 3D:", e);
      }
    });

    // Merge de todas as geometrias de parede das divisões numa única
    if (roomWallGeometries.length > 0) {
      try {
        const mergedWalls = mergeGeometries(roomWallGeometries, false);
        geometriesRef.current.push(mergedWalls);
        const mergedWallMesh = new THREE.Mesh(mergedWalls, roomWallMat);
        // castShadow/receiveShadow removidos: shadowMap desligado
        scene.add(mergedWallMesh);
        sceneObjectsRef.current.push(mergedWallMesh);
      } catch (e) {
        console.warn("Merge de geometrias de paredes falhou, a usar individuais:", e);
      }
    }

    // Actualizar referências globais de limites e lista de paredes para colisão
    floorMinXRef.current = floorMinX;
    floorMaxXRef.current = floorMaxX;
    floorMinZRef.current = floorMinZ;
    floorMaxZRef.current = floorMaxZ;

    // Colisão em 1.ª pessoa: as mesmas paredes que se veem (DXF ou contornos das divisões)
    const allWalls = [...wallsToCreate];
    if (paredesDasDivisoes) {
      roomsPreparadas.forEach(({ anel }) => allWalls.push(...arestasDaRoom(anel)));
    }
    wallsRef.current = allWalls;

    // ─── 7b. Tetos 3D (Rooms + Linhas DXF elevadas com espessura + Polígonos DXF fechados) ──
    tetoMeshesRef.current = [];
    const tetoMat = new THREE.MeshStandardMaterial({
      color: 0xdee2e6, roughness: 0.95, metalness: 0.0,
      transparent: true, opacity: tetoOpacidadeRef.current,
      side: THREE.DoubleSide,
    });
    trackedMaterials.push(tetoMat);
    tetoMatRef.current = tetoMat;

    // Material para as linhas do teto (mais subtil que as linhas do chão)
    const tetoLineMat = new THREE.LineBasicMaterial({
      color: 0x94a3b8, transparent: true, opacity: 0.6,
    });
    trackedMaterials.push(tetoLineMat);

    // 7b-A: Tetos das divisões (laje de 0,12 m com a forma da divisão, à altura do pé-direito)
    roomsPreparadas.forEach(({ room, anel }) => {
      try {
        const espLaje = 0.12;
        const tetoGeom = lajeDaRoom(anel, espLaje);
        geometriesRef.current.push(tetoGeom);
        const tetoMesh = new THREE.Mesh(tetoGeom, tetoMat);
        tetoMesh.position.y = getAltTeto(room.id);
        tetoMesh.visible = tetoVisivel;
        scene.add(tetoMesh);
        sceneObjectsRef.current.push(tetoMesh);
        tetoMeshesRef.current.push(tetoMesh);
      } catch (e) {
        console.error("Erro ao criar teto de divisão 3D:", e);
      }
    });

    // 7b-B: Linhas DXF de camadas "teto" — renderizadas elevadas com espessura 3D (vigas/lajes)
    if (tetoLinePoints.length > 0) {
      const elevatedPoints = [];
      const beamSegments = [];

      tetoLinePoints.forEach((tl) => {
        const x1 = tl.x1 + tetoOffsetX;
        const z1 = tl.z1 + tetoOffsetZ;
        const x2 = tl.x2 + tetoOffsetX;
        const z2 = tl.z2 + tetoOffsetZ;

        const midX = (x1 + x2) / 2;
        const midZ = (z1 + z2) / 2;
        const room = getRoomParaComponente(midX, -midZ);
        const altTeto = room ? getAltTeto(room.id) : altParede_teto;

        elevatedPoints.push(new THREE.Vector3(x1, altTeto + 0.01, z1));
        elevatedPoints.push(new THREE.Vector3(x2, altTeto + 0.01, z2));

        const dx = x2 - x1, dz = z2 - z1;
        const len = Math.sqrt(dx * dx + dz * dz);
        if (len >= 0.1) {
          const angle = Math.atan2(dz, dx);
          beamSegments.push({ midX, midZ, len, angle, altTeto });
        }
      });

      // Renderizar contornos em linha
      const tetoLineGeom = new THREE.BufferGeometry().setFromPoints(elevatedPoints);
      geometriesRef.current.push(tetoLineGeom);
      const tetoLineSegments = new THREE.LineSegments(tetoLineGeom, tetoLineMat);
      tetoLineSegments.visible = tetoVisivel;
      scene.add(tetoLineSegments);
      sceneObjectsRef.current.push(tetoLineSegments);
      tetoMeshesRef.current.push(tetoLineSegments);

      // Renderizar vigas/lajes 3D com volume/espessura sólidas (0.08m x 0.08m)
      if (beamSegments.length > 0) {
        const beamBaseGeom = new THREE.BoxGeometry(1, 1, 1);
        geometriesRef.current.push(beamBaseGeom);
        const beamInstanced = new THREE.InstancedMesh(beamBaseGeom, tetoMat, beamSegments.length);
        const tempMatrix = new THREE.Matrix4(), tempPos = new THREE.Vector3();
        const tempRot = new THREE.Quaternion(), tempScale = new THREE.Vector3();
        const yAxis = new THREE.Vector3(0, 1, 0);
        const espViga = 0.08;

        beamSegments.forEach((b, idx) => {
          tempPos.set(b.midX, b.altTeto - espViga / 2, b.midZ);
          tempRot.setFromAxisAngle(yAxis, -b.angle);
          tempScale.set(b.len, espViga, espViga);
          tempMatrix.compose(tempPos, tempRot, tempScale);
          beamInstanced.setMatrixAt(idx, tempMatrix);
        });

        beamInstanced.visible = tetoVisivel;
        scene.add(beamInstanced);
        sceneObjectsRef.current.push(beamInstanced);
        tetoMeshesRef.current.push(beamInstanced);
      }
    }

    // 7b-C: Tetos de polígonos DXF fechados (camada classificada como "teto") — com offset
    if (geometria) {
      (geometria.polilinhas || []).forEach((poli) => {
        if (!poli.fechada) return;
        const config = layerConfigs[poli.layer] || "mobiliario";
        if (config !== "teto") return;
        if (!poli.pontos || poli.pontos.length < 3) return;

        try {
          const shape = new THREE.Shape();
          // Aplicar offset ao criar o shape
          shape.moveTo(poli.pontos[0].x + tetoOffsetX, -(poli.pontos[0].y) + tetoOffsetZ);
          for (let i = 1; i < poli.pontos.length; i++) {
            shape.lineTo(poli.pontos[i].x + tetoOffsetX, -(poli.pontos[i].y) + tetoOffsetZ);
          }
          shape.closePath();

          const extrudeSettings = { depth: 0.05, bevelEnabled: false };
          const tetoGeom = new THREE.ExtrudeGeometry(shape, extrudeSettings);
          geometriesRef.current.push(tetoGeom);

          const tetoMesh = new THREE.Mesh(tetoGeom, tetoMat);
          // ExtrudeGeometry cria no plano XY; rodar para horizontal e posicionar a altParede
          tetoMesh.rotation.x = -Math.PI / 2;
          tetoMesh.position.y = altParede_teto;
          tetoMesh.receiveShadow = true;
          tetoMesh.visible = tetoVisivel;
          scene.add(tetoMesh);
          sceneObjectsRef.current.push(tetoMesh);
          tetoMeshesRef.current.push(tetoMesh);
        } catch (e) {
          console.warn("Erro ao criar teto DXF 3D:", e);
        }
      });
    }



    // ─── 8. Componentes Elétricos — InstancedMesh por grupo + iluminação interativa ─────
    // (AGENTS.md: todos os componentes em InstancedMesh por grupo de tipo.)
    // Lâmpadas: por geometria, um par de InstancedMesh — apagadas e acesas —, com a
    // matriz real num e escala 0 no outro. Interruptores: um InstancedMesh por geometria;
    // os duplos/triplos têm os botões (clicáveis) num InstancedMesh à parte.
    const compGroups = new Map();      // tomadas, quadros, caixas…
    const lampGroups = new Map();      // chave → { geom, ids: [], matrizes: [], apagadas, acesas }
    const switchGroups = new Map();    // chave → { geom, cor, itens: [{ c, matriz }], clicavel }
    const switchButtons = [];          // [{ c, commandIndex, matriz }]
    const clickables = [];             // InstancedMesh clicáveis (raycast)
    const clickInfo = new Map();       // mesh.uuid → [{ component, commandIndex, cor }] por instanceId
    const MATRIZ_NULA = new THREE.Matrix4().makeScale(0, 0, 0);
    const yFinalPorId = new Map(); // altura a que cada componente fica desenhado (para os condutos)

    const matrizDoComponente = (c, yFinal) => {
      const { posX, posY, posZ } = getComponentPosition3D(c, yFinal);
      const rotRad = ((c.rotacao || 0) * Math.PI) / 180;
      const rot = new THREE.Quaternion().setFromEuler(
        new THREE.Euler(c.tipo === "camera" ? Math.PI / 6 : 0, -rotRad, 0, "YXZ")
      );
      return new THREE.Matrix4().compose(new THREE.Vector3(posX, posY, posZ), rot, new THREE.Vector3(1, 1, 1));
    };
    // lampStateMapRef já é useRef global — resetado no início do efeito

    // Helper: extrair array de comandos do rótulo JSON, array ou string (ex: "a, b" ou ["a", "b"])
    // Interruptor sem letra: a mesma regra do PDF (pdf_exporter) — "a"; duplo "a, b"; triplo "a, b, c"
    const comandosPorOmissao = (tipo) => {
      if (!String(tipo || "").startsWith("interruptor")) return [];
      if (tipo === "interruptor_duplo") return ["a", "b"];
      if (tipo === "interruptor_triplo") return ["a", "b", "c"];
      return ["a"];
    };

    const getComponentComandosArray = (comp) => {
      if (!comp) return [];
      if (!comp.rotulo || comp.rotulo === comp.tipo) return comandosPorOmissao(comp.tipo);

      let rawValue = null;

      try {
        const parsed = JSON.parse(comp.rotulo);
        if (parsed && typeof parsed === "object") {
          if (parsed.comando) {
            if (typeof parsed.comando === "object" && parsed.comando.value != null) {
              rawValue = parsed.comando.value;
            } else {
              rawValue = parsed.comando;
            }
          } else if (parsed.comandos) {
            rawValue = parsed.comandos;
          }
        }
      } catch {
        rawValue = comp.rotulo;
      }

      if (!rawValue) rawValue = comp.rotulo;

      if (Array.isArray(rawValue)) {
        return rawValue.map((v) => String(v).trim().toLowerCase()).filter(Boolean);
      }

      if (typeof rawValue === "string") {
        return rawValue
          .split(",")
          .map((v) => v.trim().toLowerCase())
          .filter(Boolean);
      }

      return [String(rawValue).trim().toLowerCase()].filter(Boolean);
    };

    // Helper: determinar quais lâmpadas estão ligadas a um comando específico de um interruptor
    // As letras de comando ("a", "b"…) são locais a cada divisão: um interruptor só
    // comanda as lâmpadas com a mesma letra na sua divisão. Sem divisões (ou com o
    // interruptor fora de todas), vale a letra em todo o projeto, como antes.
    const roomIdDe = (c) => getRoomParaComponente(c.x, c.y)?.id ?? null;
    const getLinkedLamps = (switchComp, commandIndex = 0) => {
      const switchComandos = getComponentComandosArray(switchComp);
      const comando = switchComandos[commandIndex];
      if (!comando) return [];

      const salaDoInterruptor = roomIdDe(switchComp);
      const linkedIds = new Set();

      componentes.forEach((c) => {
        if (!c.tipo.startsWith("lampada")) return;
        if (!getComponentComandosArray(c).includes(comando)) return;
        if (salaDoInterruptor !== null && roomIdDe(c) !== salaDoInterruptor) return;
        linkedIds.add(c.id);
      });

      return Array.from(linkedIds);
    };

    // Helper: extrair potência real da lâmpada (W) das propriedades do componente
    const getComponentWatts = (comp) => {
      if (comp.potencia_w != null) {
        const val = Number(comp.potencia_w);
        if (!isNaN(val) && val > 0) return val;
      }
      if (comp.rotulo) {
        try {
          const parsed = JSON.parse(comp.rotulo);
          if (parsed && typeof parsed === "object") {
            if (parsed.potencia_w != null) {
              const val = Number(parsed.potencia_w);
              if (!isNaN(val) && val > 0) return val;
            }
            if (parsed.potencia_va != null) {
              const val = typeof parsed.potencia_va === "object" ? parsed.potencia_va.value : parsed.potencia_va;
              const num = Number(val);
              if (!isNaN(num) && num > 0) return num;
            }
          }
        } catch { }
      }
      return 0;
    };

    // ─── Visual de uma lâmpada (acesa/apagada) ──────────────────────────────
    const updateLamp3DState = (lamp) => {
      const lit = lamp.hasPower && lamp.isOn;
      if (lamp.isLedStrip) {
        const { lampMesh, glowSprites } = lamp;
        if (lampMesh?.material) {
          lampMesh.material.color.setHex(lit ? 0xfbbf24 : 0x64748b);
          lampMesh.material.emissive.setHex(lit ? 0xfbbf24 : 0x000000);
          lampMesh.material.emissiveIntensity = lit ? (isDia ? 5.0 : 12.0) : 0.0;
        }
        glowSprites?.forEach((sprite) => {
          sprite.visible = lit;
          sprite.material.opacity = lit ? 0.55 : 0.0;
        });
        return;
      }
      const { grupo, indice } = lamp;
      if (grupo?.acesas && grupo?.apagadas) {
        grupo.acesas.setMatrixAt(indice, lit ? grupo.matrizes[indice] : MATRIZ_NULA);
        grupo.apagadas.setMatrixAt(indice, lit ? MATRIZ_NULA : grupo.matrizes[indice]);
        grupo.acesas.instanceMatrix.needsUpdate = true;
        grupo.apagadas.instanceMatrix.needsUpdate = true;
      }
      // Halo e brilho no chão só são desenhados com a lâmpada acesa (sem draw calls apagada)
      if (lamp.haloSprite) {
        lamp.haloSprite.visible = lit;
        lamp.haloSprite.material.opacity = lit ? 0.8 : 0.0;
      }
      if (lamp.spotFloorMesh) {
        lamp.spotFloorMesh.visible = lit;
        lamp.spotFloorMesh.material.opacity = lit ? 0.35 : 0.0;
      }
    };

    // ─── PointLights: conjunto fixo (até 12) que segue as lâmpadas acesas mais próximas ──
    // O nº de luzes na cena nunca muda — mudá-lo obriga o three.js a recompilar os
    // shaders de todos os materiais iluminados; só mudam a posição e a intensidade.
    const MAX_POINTLIGHTS = 12;
    const nLampadasComLuz = componentes.filter((c) => c.tipo.startsWith("lampada") && c.tipo !== "lampada_led_fita").length;
    const poolLuzes = [];
    for (let i = 0; i < Math.min(MAX_POINTLIGHTS, nLampadasComLuz); i++) {
      const luz = new THREE.PointLight(0xffedd5, 0.0, 5, 1.5);
      luz.castShadow = false;
      scene.add(luz);
      sceneObjectsRef.current.push(luz);
      poolLuzes.push(luz);
    }
    let lastPointLightUpdate = 0;
    const updatePointLightsByDistance = (forcar = false) => {
      const camera = cameraRef.current;
      if (!camera || poolLuzes.length === 0) return;
      const now = performance.now();
      if (!forcar && now - lastPointLightUpdate < 200) return; // throttle 0.2s
      lastPointLightUpdate = now;

      const acesas = [];
      lampStateMapRef.current.forEach((lamp) => {
        if (lamp.luz && lamp.isOn && lamp.hasPower) {
          acesas.push({ dist: camera.position.distanceToSquared(lamp.luz.posicao), luz: lamp.luz });
        }
      });
      acesas.sort((a, b) => a.dist - b.dist);
      poolLuzes.forEach((pl, idx) => {
        const alvo = acesas[idx]?.luz;
        if (alvo) {
          pl.position.copy(alvo.posicao);
          pl.distance = alvo.distancia;
          pl.intensity = alvo.intensidade;
        } else {
          pl.intensity = 0.0;
        }
      });
    };
    updatePointLightsByDistanceRef.current = updatePointLightsByDistance;

    componentes.forEach((c) => {
      // Ancorar lâmpadas de teto à face inferior da placa de teto da respectiva divisão
      let overrideY = undefined;
      // LED de jardim fica no chão — nunca ancorar ao teto
      const isTetoLamp = c.tipo.startsWith("lampada") && c.tipo !== "lampada_arandela" && c.tipo !== "lampada_jardim";
      if (isTetoLamp) {
        const roomDoComp = getRoomParaComponente(c.x, c.y);
        if (roomDoComp) {
          const altTeto = getAltTeto(roomDoComp.id);
          // Pendente: a altura do teto serve para o comprimento do cabo
          overrideY = c.tipo === "lampada_pendente" ? altTeto : altTeto - 0.025;
        }
      }
      const { geom, cor, yFinal, extraMesh, numSwitches } = getComponentGeometry(c, overrideY);
      yFinalPorId.set(c.id, yFinal);
      if (!geom) return; // fita LED: desenhada à parte

      const watts = getComponentWatts(c);
      const hasPower = watts > 0;
      const rotRad = ((c.rotacao || 0) * Math.PI) / 180;
      const { posX, posY, posZ } = getComponentPosition3D(c, yFinal);
      const matriz = matrizDoComponente(c, yFinal);

      if (extraMesh) {
        posicionarExtra(extraMesh, posX, posY, posZ, rotRad);
        scene.add(extraMesh);
        sceneObjectsRef.current.push(extraMesh);
      }

      if (c.tipo.startsWith("lampada")) {
        const isJardim = c.tipo === "lampada_jardim";
        // Luz (servida pelo conjunto fixo de PointLights): acima da cabeça no jardim, abaixo da lâmpada no teto
        const luz = {
          posicao: new THREE.Vector3(c.x, isJardim ? yFinal + 0.45 : yFinal - 0.1, -c.y),
          distancia: Math.max(5.0, 4.0 + Math.sqrt(watts > 0 ? watts : 60) * 0.5),
          intensidade: Math.min(3.5, Math.max(1.2, 1.0 + watts / 30)),
        };

        // Halo de brilho (só visível acesa)
        const haloMat = new THREE.SpriteMaterial({
          map: getGlowTexture(),
          color: 0xfffde6,
          transparent: true,
          opacity: 0.0,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        });
        const haloSprite = new THREE.Sprite(haloMat);
        const haloScale = Math.min(1.2, Math.max(0.4, 0.4 + (watts / 100) * 0.5));
        haloSprite.scale.set(haloScale, haloScale, 1.0);
        haloSprite.position.set(c.x, isJardim ? yFinal + 0.2 : yFinal - 0.05, -c.y);
        haloSprite.visible = false;
        scene.add(haloSprite);
        sceneObjectsRef.current.push(haloSprite);

        // Brilho falso no chão (só visível acesa)
        const floorGlowRadius = Math.min(2.5, Math.max(0.8, 0.8 + (watts / 100) * 0.9));
        const spotPlaneGeom = new THREE.PlaneGeometry(floorGlowRadius * 2.5, floorGlowRadius * 2.5);
        geometriesRef.current.push(spotPlaneGeom);
        const spotFloorMat = new THREE.MeshBasicMaterial({
          color: 0xfef08a,
          map: getGlowTexture(),
          transparent: true,
          opacity: 0.0,
          depthWrite: false,
          side: THREE.DoubleSide,
          blending: THREE.AdditiveBlending,
        });
        trackedMaterials.push(spotFloorMat);
        const spotFloorMesh = new THREE.Mesh(spotPlaneGeom, spotFloorMat);
        spotFloorMesh.position.set(c.x, 0.01, -c.y);
        spotFloorMesh.rotation.x = -Math.PI / 2;
        spotFloorMesh.visible = false;
        scene.add(spotFloorMesh);
        sceneObjectsRef.current.push(spotFloorMesh);

        const chave = getGeometryGroupKey(geom, cor) || `lampada-${c.id}`;
        let grupo = lampGroups.get(chave);
        if (!grupo) {
          grupo = { geom, ids: [], matrizes: [] };
          lampGroups.set(chave, grupo);
        } else {
          geom.dispose(); // o grupo usa a geometria da primeira lâmpada
        }
        grupo.ids.push(c.id);
        grupo.matrizes.push(matriz);
        lampStateMapRef.current.set(c.id, {
          grupo,
          indice: grupo.ids.length - 1,
          haloSprite,
          spotFloorMesh,
          luz,
          baseWatts: watts,
          hasPower,
          isOn: false,
        });
        return;
      }

      if (c.tipo.startsWith("interruptor")) {
        const nSwitches = numSwitches || 1;
        const chave = `${getGeometryGroupKey(geom, cor) || `interruptor-${c.id}`}|${nSwitches}`;
        let grupo = switchGroups.get(chave);
        if (!grupo) {
          // Simples: a placa é clicável; duplos/triplos: só os botões
          grupo = { geom, cor, itens: [], clicavel: nSwitches === 1 };
          switchGroups.set(chave, grupo);
        } else {
          geom.dispose();
        }
        grupo.itens.push({ c, matriz });
        if (nSwitches > 1) {
          const spacing = 0.055;
          const totalWidth = (nSwitches - 1) * spacing;
          for (let k = 0; k < nSwitches; k++) {
            const local = new THREE.Matrix4().makeTranslation(-totalWidth / 2 + k * spacing, 0, -0.013);
            switchButtons.push({ c, commandIndex: k, matriz: matriz.clone().multiply(local) });
          }
        }
        return;
      }

      // Restantes (tomadas, quadros, caixas…): InstancedMesh por geometria e cor
      const key = getGeometryGroupKey(geom, cor);
      if (key) {
        if (!compGroups.has(key)) {
          compGroups.set(key, { comps: [], geom: geom.clone(), cor });
        }
        compGroups.get(key).comps.push({ ...c, yFinal, geomKey: key });
        geom.dispose(); // o grupo usa um clone
        return;
      }
      // Geometria sem chave de agrupamento: mesh individual
      const mat = new THREE.MeshStandardMaterial({
        color: cor, roughness: 0.3, metalness: 0.2, emissive: cor, emissiveIntensity: 0.0,
      });
      trackedMaterials.push(mat);
      const mesh = new THREE.Mesh(geom, mat);
      mesh.position.set(posX, posY, posZ);
      mesh.rotation.y = -rotRad;
      if (c.tipo === "camera") mesh.rotation.x = Math.PI / 6;
      scene.add(mesh);
      sceneObjectsRef.current.push(mesh);
    });

    // Lâmpadas: par de InstancedMesh por geometria (todas começam apagadas)
    lampGroups.forEach((grupo) => {
      const n = grupo.ids.length;
      const matApagada = new THREE.MeshStandardMaterial({ color: 0x64748b, roughness: 0.3, metalness: 0.2 });
      const matAcesa = new THREE.MeshStandardMaterial({
        color: 0xfbbf24, roughness: 0.3, metalness: 0.2,
        emissive: 0xfbbf24, emissiveIntensity: isDia ? 0.4 : 2.0,
      });
      trackedMaterials.push(matApagada, matAcesa);
      grupo.apagadas = new THREE.InstancedMesh(grupo.geom, matApagada, n);
      grupo.acesas = new THREE.InstancedMesh(grupo.geom, matAcesa, n);
      for (let k = 0; k < n; k++) {
        grupo.apagadas.setMatrixAt(k, grupo.matrizes[k]);
        grupo.acesas.setMatrixAt(k, MATRIZ_NULA);
      }
      // As matrizes mudam ao acender/apagar: sem frustum culling (a esfera envolvente ficaria desatualizada)
      grupo.apagadas.frustumCulled = false;
      grupo.acesas.frustumCulled = false;
      geometriesRef.current.push(grupo.geom);
      scene.add(grupo.apagadas, grupo.acesas);
      sceneObjectsRef.current.push(grupo.apagadas, grupo.acesas);
    });

    // Interruptores: placas por geometria (cor por instância, para o efeito ao clicar) e botões
    switchGroups.forEach((grupo) => {
      const mat = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.3, metalness: 0.2 });
      trackedMaterials.push(mat);
      const placas = new THREE.InstancedMesh(grupo.geom, mat, grupo.itens.length);
      const corBase = new THREE.Color(grupo.cor);
      grupo.itens.forEach((item, k) => {
        placas.setMatrixAt(k, item.matriz);
        placas.setColorAt(k, corBase);
      });
      geometriesRef.current.push(grupo.geom);
      scene.add(placas);
      sceneObjectsRef.current.push(placas);
      if (grupo.clicavel) {
        clickables.push(placas);
        clickInfo.set(placas.uuid, grupo.itens.map((item) => ({ component: item.c, commandIndex: 0, cor: grupo.cor })));
      }
    });
    if (switchButtons.length > 0) {
      const COR_BOTAO = 0x1a1a1a;
      const btnGeom = new THREE.BoxGeometry(0.035, 0.045, 0.005);
      const btnMat = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.7, metalness: 0.1 });
      trackedMaterials.push(btnMat);
      geometriesRef.current.push(btnGeom);
      const botoes = new THREE.InstancedMesh(btnGeom, btnMat, switchButtons.length);
      const corBotao = new THREE.Color(COR_BOTAO);
      switchButtons.forEach((b, k) => {
        botoes.setMatrixAt(k, b.matriz);
        botoes.setColorAt(k, corBotao);
      });
      scene.add(botoes);
      sceneObjectsRef.current.push(botoes);
      clickables.push(botoes);
      clickInfo.set(botoes.uuid, switchButtons.map((b) => ({ component: b.c, commandIndex: b.commandIndex, cor: COR_BOTAO })));
    }

    // ─── Fita de LED 3D (segmentos retos iguais ao 2D) ───────────────────────
    componentes.forEach((c) => {
      if (c.tipo !== "lampada_led_fita") return;

      // Parse pontos e localizacao do rotulo JSON
      let pontos = [];
      let localizacao = "teto";
      try {
        const parsed = JSON.parse(c.rotulo || "{}");
        if (parsed.pontos && parsed.pontos.length >= 2) {
          pontos = parsed.pontos;
        }
        if (parsed.localizacao) localizacao = parsed.localizacao;
      } catch { }

      if (pontos.length < 2) return;

      const yLevel = localizacao === "parede" ? 1.8 : 2.7;
      const watts = getComponentWatts(c);
      const hasPower = watts > 0;

      // Converter pontos mundo 2D → 3D (x, yLevel, -y = Z)
      const pts3D = pontos.map((p) => new THREE.Vector3(p.x, yLevel, -p.y));

      // ─── Mesh da fita: caixas individuais em cada segmento (merge) ─────
      const segmentGeoms = [];
      const stripRadius = 0.006; // raio do tubo
      const tempMatrix = new THREE.Matrix4();
      const tempPos = new THREE.Vector3();
      const tempQuat = new THREE.Quaternion();
      const forward = new THREE.Vector3();

      for (let i = 0; i < pts3D.length - 1; i++) {
        const p1 = pts3D[i];
        const p2 = pts3D[i + 1];
        const dx = p2.x - p1.x;
        const dz = p2.z - p1.z;
        const dy = p2.y - p1.y;
        const segLen = Math.sqrt(dx * dx + dy * dy + dz * dz);
        if (segLen < 0.001) continue;

        const segGeom = new THREE.CylinderGeometry(stripRadius, stripRadius, segLen, 6, 1);
        segGeom.rotateX(Math.PI / 2); // Eixo Z -> Y

        // Escalar UV-V para repetir LEDs ao longo do comprimento (cada tile = 1 LED)
        const LED_SPACING_M = 0.0167; // ~60 LEDs/metro
        const repeats = Math.max(1, Math.round(segLen / LED_SPACING_M));
        const uvAttr = segGeom.getAttribute("uv");
        if (uvAttr) {
          const uvArray = uvAttr.array;
          // Apenas os primeiros (radialSegments+1)*(heightSegments+1) vértices são da lateral
          const sideCount = (6 + 1) * (1 + 1); // = 14
          for (let j = 0; j < Math.min(sideCount, uvAttr.count); j++) {
            uvArray[j * 2 + 1] *= repeats; // V = y
          }
          uvAttr.needsUpdate = true;
        }

        // Posicionar no meio do segmento
        tempPos.set((p1.x + p2.x) / 2, (p1.y + p2.y) / 2, (p1.z + p2.z) / 2);

        // Orientar ao longo da direção do segmento
        forward.set(dx, dy, dz).normalize();
        tempQuat.setFromUnitVectors(new THREE.Vector3(0, 0, 1), forward);
        tempMatrix.compose(tempPos, tempQuat, new THREE.Vector3(1, 1, 1));
        segGeom.applyMatrix4(tempMatrix);

        segmentGeoms.push(segGeom);
        geometriesRef.current.push(segGeom);
      }

      let stripMesh = null;
      if (segmentGeoms.length > 0) {
        let merged;
        try {
          merged = mergeGeometries(segmentGeoms, false);
        } catch {
          merged = segmentGeoms[0];
        }
        geometriesRef.current.push(merged);

        const ledTex = getLedStripTexture();
        const stripMat = new THREE.MeshStandardMaterial({
          color: 0x64748b,
          roughness: 0.3,
          metalness: 0.1,
          emissive: 0x000000,
          emissiveIntensity: 0.0,
          emissiveMap: ledTex,
        });
        trackedMaterials.push(stripMat);

        stripMesh = new THREE.Mesh(merged, stripMat);
        // Atribuir à bloom layer (selective bloom: só a fita LED recebe bloom)
        stripMesh.layers.set(0);
        stripMesh.layers.enable(BLOOM_LAYER);
        scene.add(stripMesh);
        sceneObjectsRef.current.push(stripMesh);
      }

      // ─── Calcular comprimento total e distribuir luzes uniformemente ────
      // Caminhar ao longo dos segmentos com passo regular (arc-length real)
      const segmentLengths = [];
      let totalLength = 0;
      for (let i = 0; i < pts3D.length - 1; i++) {
        const p1 = pts3D[i];
        const p2 = pts3D[i + 1];
        const segLen = p1.distanceTo(p2);
        segmentLengths.push(segLen);
        totalLength += segLen;
      }

      if (totalLength < 0.01) return;

      // ─── Glow sprites ao longo da fita (brilho consistente, independente do zoom) ───
      const glowSprites = [];
      const numGlowSprites = Math.max(2, Math.min(12, Math.round(totalLength / 0.8)));
      const glowTex = getGlowTexture();
      for (let g = 0; g < numGlowSprites; g++) {
        // Posição ao longo da polyline: caminhar por arc-length real
        const targetDist = (g + 0.5) * (totalLength / numGlowSprites);
        let accum = 0;
        let pos = null;
        for (let s = 0; s < pts3D.length - 1; s++) {
          const segLen = pts3D[s].distanceTo(pts3D[s + 1]);
          if (accum + segLen >= targetDist || s === pts3D.length - 2) {
            const tLocal = segLen > 0 ? (targetDist - accum) / segLen : 0;
            pos = new THREE.Vector3().lerpVectors(pts3D[s], pts3D[s + 1], Math.min(1, Math.max(0, tLocal)));
            break;
          }
          accum += segLen;
        }
        if (!pos) continue;

        const glowMat = new THREE.SpriteMaterial({
          map: glowTex,
          color: 0xffeedd,
          transparent: true,
          opacity: 0.0, // Inicia desligado
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        });
        const glowSprite = new THREE.Sprite(glowMat);
        const spriteScale = 0.25 + (watts / 100) * 0.15; // 0.25–0.4m de raio
        glowSprite.scale.set(spriteScale, spriteScale, 1.0);
        glowSprite.position.copy(pos);
        scene.add(glowSprite);
        sceneObjectsRef.current.push(glowSprite);
        glowSprites.push(glowSprite);
      }

      // ─── Registar no lampStateMapRef para controlo ON/OFF por comando ───
      if (stripMesh) {
        lampStateMapRef.current.set(c.id, {
          lampMesh: stripMesh,
          glowSprites,
          baseWatts: watts,
          hasPower,
          isOn: false,
          isLedStrip: true,
        });
      }
    });

    // Estado inicial: todas apagadas (esconde halos, brilhos no chão e brilhos das fitas)
    lampStateMapRef.current.forEach((lampObjs) => updateLamp3DState(lampObjs));

    // Renderizar cada grupo como InstancedMesh
    compGroups.forEach((group) => {
      const { comps, geom: groupGeom, cor } = group;
      if (comps.length === 0) return;

      const hasPoweredLamps = comps.some((c) => (c.potencia_w || 0) > 0);
      const emissiveInt = hasPoweredLamps ? (isDia ? 0.3 : 2.0) : 0.0;
      const mat = new THREE.MeshStandardMaterial({
        color: cor, roughness: 0.3, metalness: 0.2,
        emissive: cor, emissiveIntensity: cor === 0xf59e0b ? emissiveInt : 0.0,
      });
      trackedMaterials.push(mat);

      const instanced = new THREE.InstancedMesh(groupGeom, mat, comps.length);
      geometriesRef.current.push(groupGeom);

      const tempMatrix = new THREE.Matrix4();
      const tempPos = new THREE.Vector3();
      const tempRot = new THREE.Quaternion();
      const tempScale = new THREE.Vector3(1, 1, 1);

      comps.forEach((c, idx) => {
        const { posX, posY, posZ } = getComponentPosition3D(c, c.yFinal);
        tempPos.set(posX, posY, posZ);
        const rotRad = ((c.rotacao || 0) * Math.PI) / 180;
        const euler = new THREE.Euler(c.tipo === "camera" ? Math.PI / 6 : 0, -rotRad, 0, 'YXZ');
        tempRot.setFromEuler(euler);
        tempMatrix.compose(tempPos, tempRot, tempScale);
        instanced.setMatrixAt(idx, tempMatrix);

        if (c.extraMesh) {
          posicionarExtra(c.extraMesh, posX, posY, posZ, rotRad);
          scene.add(c.extraMesh);
          sceneObjectsRef.current.push(c.extraMesh);
        }
      });

      scene.add(instanced);
      sceneObjectsRef.current.push(instanced);
    });

    // ─── Raycaster para cliques interativos nos interruptores (InstancedMesh → instanceId) ──
    const raycaster = new THREE.Raycaster();
    const mouse = new THREE.Vector2();
    const corTemp = new THREE.Color();
    let mouseDownPos = { x: 0, y: 0 };

    const handlePointerDown = (e) => {
      // Em 1ª pessoa com pointer lock, clientX/Y não são fiáveis — usamos centro
      const locked = fpsControlsRef.current?.isLocked;
      mouseDownPos = locked ? { x: 0, y: 0 } : { x: e.clientX, y: e.clientY };
    };

    const handlePointerUp = (e) => {
      const locked = fpsControlsRef.current?.isLocked;

      // Em 1ª pessoa: o rato move a câmara via movementX/Y, não clientX/Y.
      // Saltamos o drag check e usamos o centro do ecrã (crosshair).
      if (!locked) {
        const dist = Math.hypot(e.clientX - mouseDownPos.x, e.clientY - mouseDownPos.y);
        if (dist > 5) return; // Se arrastou a câmara, ignora o clique
      }

      if (locked) {
        mouse.x = 0;
        mouse.y = 0;
      } else {
        const rect = domElem.getBoundingClientRect();
        mouse.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
        mouse.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      }

      raycaster.setFromCamera(mouse, camera);
      const hit = raycaster.intersectObjects(clickables, false)[0];
      if (!hit || hit.instanceId == null) return;
      const info = clickInfo.get(hit.object.uuid)?.[hit.instanceId];
      if (!info) return;

      const linkedLampIds = getLinkedLamps(info.component, info.commandIndex);
      if (linkedLampIds.length === 0) return;
      const firstState = lampStateMapRef.current.get(linkedLampIds[0]);
      const newIsOn = !(firstState?.isOn ?? true);
      linkedLampIds.forEach((lampId) => {
        const lampObjs = lampStateMapRef.current.get(lampId);
        if (lampObjs) {
          lampObjs.isOn = newIsOn;
          updateLamp3DState(lampObjs);
        }
      });
      updatePointLightsByDistance(true);

      // Efeito no interruptor clicado (cor da instância durante 250 ms)
      const mesh = hit.object;
      const id = hit.instanceId;
      mesh.setColorAt(id, corTemp.setHex(newIsOn ? 0x4ade80 : 0x166534));
      mesh.instanceColor.needsUpdate = true;
      setTimeout(() => {
        if (isDisposedRef.current || !mesh.instanceColor) return;
        mesh.setColorAt(id, corTemp.setHex(info.cor));
        mesh.instanceColor.needsUpdate = true;
        requestRender();
      }, 250);
      requestRender();
    };

    let lastMoveTime = 0;
    const handlePointerMove = (e) => {
      if (clickables.length === 0) return;
      // Em 1ª pessoa com pointer lock: cursor está oculto, não faz sentido hover
      if (fpsControlsRef.current?.isLocked) return;
      if (e.buttons > 0) return; // Ignorar raycast enquanto se arrasta a câmara
      const now = performance.now();
      if (now - lastMoveTime < 60) return; // Throttle para ~16 FPS no hover
      lastMoveTime = now;

      const rect = domElem.getBoundingClientRect();
      mouse.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      mouse.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;

      raycaster.setFromCamera(mouse, camera);
      const intersects = raycaster.intersectObjects(clickables, false);
      domElem.style.cursor = intersects.length > 0 ? "pointer" : "default";
    };

    domElem.addEventListener("pointerdown", handlePointerDown);
    domElem.addEventListener("pointerup", handlePointerUp);
    domElem.addEventListener("pointermove", handlePointerMove);

    // ─── 9. Conexões com cor por circuito e rotas realistas ─────────────────
    construirConexoes3D({
      conexoes,
      componentes,
      circuitos,
      scene,
      geometriesRef,
      sceneObjectsRef,
      conduitMeshesRef,
      trackedMaterials,
      alturaDe: (c) => yFinalPorId.get(c.id) ?? (ALTURAS[c.tipo] || ALTURAS.outro),
      alturaTetoDe: (c) => {
        const room = getRoomParaComponente(c.x, c.y);
        return room ? getAltTeto(room.id) : altParede_teto;
      },
    });

    // ─── Pré-classificação de meshes para bloom seletivo ────────────────────
    // Evita scene.traverse() por frame: classificar uma vez na construção
    const nonBloomMeshes = [];
    let hasBloom = false;
    scene.traverse((obj) => {
      if (obj.isMesh) {
        if (obj.layers.test(BLOOM_LAYER)) {
          hasBloom = true;
        } else {
          nonBloomMeshes.push(obj);
        }
      }
    });
    nonBloomMeshesRef.current = nonBloomMeshes;
    hasBloomObjectsRef.current = hasBloom;

    // ─── Primeiro render ────────────────────────────────────────────────────
    requestRender();

    // ─── Resize handler (debounced 200ms + bloom a 50%) ─────────────────────
    let resizeTimeout;
    const handleResize = () => {
      clearTimeout(resizeTimeout);
      resizeTimeout = setTimeout(() => {
        if (!containerRef.current) return;
        const w = containerRef.current.clientWidth;
        const h = containerRef.current.clientHeight;
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
        renderer.setSize(w, h);
        // Bloom a 50% da nova resolução
        const bw = Math.floor(w * 0.5);
        const bh = Math.floor(h * 0.5);
        bloomComposerRef.current?.setSize(bw, bh);
        finalComposerRef.current?.setSize(w, h);
        requestRender();
      }, 200);
    };
    window.addEventListener("resize", handleResize);

    // ─── Cleanup: disposal rigoroso (evita memory leak GPU) ──────────────────
    return () => {
      isDisposedRef.current = true;
      clearTimeout(resizeTimeout);
      if (cameraRef.current) {
        savedCameraPosRef.current = cameraRef.current.position.clone();
      }
      if (controlsRef.current) {
        savedCameraTargetRef.current = controlsRef.current.target.clone();
      }
      if (animFrameIdRef.current) {
        cancelAnimationFrame(animFrameIdRef.current);
        animFrameIdRef.current = null;
      }
      window.removeEventListener("resize", handleResize);
      window.removeEventListener("keydown", handleKeyDown);
      window.removeEventListener("keyup", handleKeyUp);
      window.removeEventListener("blur", handleBlur);
      document.removeEventListener("visibilitychange", handleVisibility);
      domElem.removeEventListener("click", handleCanvasClick);
      domElem.removeEventListener("pointerdown", handlePointerDown);
      domElem.removeEventListener("pointerup", handlePointerUp);
      domElem.removeEventListener("pointermove", handlePointerMove);
      fpsControls.dispose();

      // Dispose recursivo de TODOS os objetos na cena (inclui geometries, materials, textures, children)
      disposeScene(scene);

      // Dispose de geometrias rastreadas extra (geometrias que não estão na cena)
      geometriesRef.current.forEach(g => {
        if (g && typeof g.dispose === 'function' && !g._disposed) g.dispose();
      });
      geometriesRef.current = [];

      // Dispose de materiais rastreados extra
      trackedMaterials.forEach(m => {
        if (m && typeof m.dispose === 'function' && !m._disposed) m.dispose();
      });
      materialsRef.current = [];
      wallMaterialsRef.current = [];

      // Limpar arrays de referências
      conduitMeshesRef.current = [];
      tetoMeshesRef.current = [];
      tetoMatRef.current = null;
      sceneObjectsRef.current = [];

      bloomComposerRef.current?.dispose();
      finalComposerRef.current?.dispose();
      controls.dispose();
      renderer.dispose();
      bloomComposerRef.current = null;
      finalComposerRef.current = null;
      bloomBlendPassRef.current = null;
      scene.clear();

      // Limpar caches de textura no unmount final
      disposeTextureCaches();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [geometria, componentes, conexoes, rooms, layerConfigs, modoDiaNoite, alturasRoomCena, alturasCamadaCena]);

  // Atualizar opacidade
  const handleOpacityChange = useCallback((e) => {
    const val = parseFloat(e.target.value);
    setWallOpacity(val);
    wallOpacityRef.current = val;
    // Só paredes, peitoris e vergas: vidro, teto, brilhos das lâmpadas e condutos têm a sua opacidade
    wallMaterialsRef.current.forEach((mat) => {
      if (mat) mat.opacity = val;
    });
    // Quando opacidade das paredes < 60%, tornar condutos visíveis através das paredes
    const showThroughWalls = val < 0.6;
    conduitMeshesRef.current.forEach((mesh) => {
      if (mesh && mesh.material) {
        mesh.material.depthTest = !showThroughWalls;
        mesh.material.needsUpdate = true;
      }
    });
    requestRender();
  }, [requestRender]);

  // ─── Handlers do Teto ──────────────────────────────────────────────────
  const handleTetoOpacityChange = useCallback((e) => {
    const val = parseFloat(e.target.value);
    setTetoOpacidade(val);
    tetoOpacidadeRef.current = val;
    if (tetoMatRef.current) {
      tetoMatRef.current.opacity = val;
      tetoMatRef.current.needsUpdate = true;
    }
    requestRender();
  }, [requestRender]);

  const handleTetoToggle = useCallback((e) => {
    const vis = e.target.checked;
    setTetoVisivel(vis);
    tetoMeshesRef.current.forEach((mesh) => {
      if (mesh) mesh.visible = vis;
    });
    requestRender();
  }, [requestRender]);

  // ─── Alternar Modo de Navegação (Orbital vs 1ª Pessoa) ──────────────────
  const handleToggleNavMode = useCallback((newMode) => {
    if (newMode === modoNavegacaoRef.current) return;
    setModoNavegacao(newMode);
    modoNavegacaoRef.current = newMode;

    const camera = cameraRef.current;
    const controls = controlsRef.current;

    if (newMode === "firstPerson") {
      if (camera && controls) {
        savedCameraPosRef.current = camera.position.clone();
        savedCameraTargetRef.current = controls.target.clone();
        controls.enabled = false;
      }

      if (camera) {
        let startX = 0, startZ = 10;
        let lookTargetX = 0, lookTargetZ = 0;

        if (floorMinXRef.current !== Infinity && floorMaxXRef.current !== -Infinity) {
          lookTargetX = (floorMinXRef.current + floorMaxXRef.current) / 2;
          lookTargetZ = (floorMinZRef.current + floorMaxZRef.current) / 2;
          startX = lookTargetX;
          // Posicionar 3.5 metros fora da parede frontal da casa
          startZ = floorMaxZRef.current + 3.5;
        } else if (savedCameraTargetRef.current) {
          lookTargetX = savedCameraTargetRef.current.x;
          lookTargetZ = savedCameraTargetRef.current.z;
          startX = lookTargetX;
          startZ = lookTargetZ + 6;
        }

        camera.position.set(startX, 1.65, startZ);
        camera.lookAt(lookTargetX, 1.65, lookTargetZ);
      }

      setTimeout(() => {
        fpsControlsRef.current?.lock();
      }, 50);
    } else {
      if (fpsControlsRef.current?.isLocked) {
        fpsControlsRef.current.unlock();
      }
      setIsLocked(false);
      // Limpar teclas residuais ao sair do modo FPS
      keysPressedRef.current = {};

      if (camera && controls && savedCameraPosRef.current && savedCameraTargetRef.current) {
        camera.position.copy(savedCameraPosRef.current);
        controls.target.copy(savedCameraTargetRef.current);
        controls.enabled = true;
        controls.update();
      }
    }
    requestRender();
  }, [requestRender]);

  return (
    <div className="canvas3d-container" ref={containerRef}>
      <canvas ref={canvasRef} />

      {modoNavegacao === "firstPerson" && (
        <>
          <div className="canvas3d-crosshair">+</div>
          <div className="canvas3d-fps-instructions">
            {isLocked ? (
              <span>⌨️ <strong>WASD / Setas</strong> para andar | 🐭 Rato para olhar | Pressione <kbd>ESC</kbd> para libertar</span>
            ) : (
              <span>👉 <strong>Clique no ecrã 3D</strong> para ativar o controlo do rato</span>
            )}
          </div>
        </>
      )}

      <div className="canvas3d-overlay">
        <div className="canvas3d-card">
          <div className="canvas3d-card-title">🔍 Visualização 3D</div>

          <div className="nav-mode-switcher">
            <button
              type="button"
              className={`nav-mode-btn ${modoNavegacao === "orbit" ? "active-orbit" : ""}`}
              onClick={() => handleToggleNavMode("orbit")}
              title="Vista Orbital 3D (Câmara livre em redor)"
            >
              🛸 Vista Orbital
            </button>
            <button
              type="button"
              className={`nav-mode-btn ${modoNavegacao === "firstPerson" ? "active-fps" : ""}`}
              onClick={() => handleToggleNavMode("firstPerson")}
              title="Passeio em 1ª Pessoa (Caminhar no interior)"
            >
              🚶 1ª Pessoa
            </button>
          </div>

          <button
            type="button"
            className="theme-toggle-3d"
            onClick={() => setModoDiaNoite((prev) => (prev === "dia" ? "noite" : "dia"))}
          >
            {modoDiaNoite === "dia" ? "☀️ Modo Dia (Solar)" : "🌙 Modo Noite (Iluminação)"}
          </button>

          <div className="control-group">
            <label>Opacidade das Paredes: {Math.round(wallOpacity * 100)}%</label>
            <input
              type="range" min="0" max="1" step="0.05"
              value={wallOpacity} onChange={handleOpacityChange}
              className="opacity-slider"
            />
          </div>

          <div className="control-group">
            <label style={{ display: "flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
              <input type="checkbox" checked={tetoVisivel} onChange={handleTetoToggle} />
              Mostrar Teto
            </label>
          </div>

          {tetoVisivel && (
            <div className="control-group">
              <label>Opacidade do Teto: {Math.round(tetoOpacidade * 100)}%</label>
              <input
                type="range" min="0" max="1" step="0.05"
                value={tetoOpacidade} onChange={handleTetoOpacityChange}
                className="opacity-slider"
              />
            </div>
          )}

          {rooms.length > 0 && (
            <PeDireitoDivisoes
              rooms={rooms}
              alturas={alturasPorRoom}
              onMudar={(roomId, valor) => setAlturasPorRoom((prev) => ({ ...prev, [roomId]: valor }))}
              onMudarTodas={(valor) => setAlturasPorRoom(Object.fromEntries(rooms.map((r) => [r.id, valor])))}
            />
          )}

          {geometria && geometria.camadas && Object.keys(layerConfigs).length > 0 && (
            <CamadasDxf3D
              geometria={geometria}
              configs={layerConfigs}
              alturas={alturasPorCamada}
              onTipo={mudarTipoCamadas}
              onAltura={mudarAlturaCamadas}
              onRepor={reporCamadas}
            />
          )}

          <div className="control-legend">
            <div className="legend-title">Instalação & Alturas (Z):</div>
            {[
              { cor: "#f59e0b", label: "Lâmpada: 2.70m" },
              { cor: "#ef4444", label: "Quadro Geral: 1.50m" },
              { cor: "#22c55e", label: "Interruptor: 1.10m" },
              { cor: "#3b82f6", label: "Tomada: 0.30m" },
            ].map((item) => (
              <div key={item.label} className="legend-item">
                <span className="dot" style={{ backgroundColor: item.cor }} />
                <span>{item.label}</span>
              </div>
            ))}
            <div className="legend-item">
              <span className="line" />
              <span>Cablagem (3D Bezier)</span>
            </div>
          </div>

          <div className="canvas3d-tips">
            <strong>Como navegar:</strong>
            {modoNavegacao === "firstPerson" ? (
              <ul>
                <li>⌨️ WASD / Setas: Caminhar</li>
                <li>🖱 Rato: Olhar em redor (360°)</li>
                <li><kbd>ESC</kbd>: Libertar ponteiro do rato</li>
              </ul>
            ) : (
              <ul>
                <li>🖱 Botão esquerdo: Rodar câmara</li>
                <li>🖱 Botão direito / Shift: Arrastar</li>
                <li>☸ Scroll: Fazer Zoom</li>
              </ul>
            )}
          </div>

          <button className="canvas3d-close-btn" onClick={onClose}>
            Voltar para 2D (Edição)
          </button>
        </div>
      </div>
    </div>
  );
}
