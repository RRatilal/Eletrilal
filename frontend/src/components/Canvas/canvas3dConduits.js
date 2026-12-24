import * as THREE from "three";
import { ALTURAS, getComponentPosition3D } from "./canvas3dHelpers";

/**
 * Constrói os condutos 3D (tubo PVC/terracota + fio interior colorido por circuito).
 *
 * ``alturaDe(comp)`` é a altura a que o componente está desenhado (ex.: lâmpadas
 * de teto ao pé-direito da sua divisão) e ``alturaTetoDe(comp)`` o pé-direito da
 * divisão do componente — os troços no teto passam rente a ele.
 */
const SEGMENTOS_POR_TROCO = 10;   // amostras por troço reto (mantém os cotovelos a 90°)
const SEGMENTOS_CURVA = 24;       // condutos com ponto de controlo (Bezier)
const MAX_SEGMENTOS = 80;

const alturaPadrao = (comp) => ALTURAS[comp.tipo] || ALTURAS.outro;

export function construirConexoes3D({
  conexoes,
  componentes,
  circuitos,
  scene,
  geometriesRef,
  sceneObjectsRef,
  conduitMeshesRef,
  trackedMaterials,
  alturaDe = alturaPadrao,
  alturaTetoDe = () => 2.8,
}) {
  const circuitColors = {};
  const palette = [0x6366f1, 0x22c55e, 0xf59e0b, 0xef4444, 0xec4899, 0x14b8a6, 0x8b5cf6, 0x3b82f6];
  circuitos.forEach((circ, i) => {
    circuitColors[circ.id] = palette[i % palette.length];
  });

  const conduitRadius = 0.018; // raio do tubo conduto (~36mm diâmetro real)
  const conduitRadialSegments = 3;   // triângulo ≈ cilindro a esta escala
  conduitMeshesRef.current = [];

  // Map para lookup O(1) de componentes
  const compMap = new Map((componentes || []).map((c) => [c.id, c]));

  // Material compartilhado para tubos exteriores PVC
  const sharedTubeMat = new THREE.MeshStandardMaterial({
    color: 0x9ca3af,       // cinza PVC
    roughness: 0.65,
    metalness: 0.05,
    transparent: true,
    opacity: 0.92,
    depthTest: true,
  });
  trackedMaterials.push(sharedTubeMat);

  // Material para condutos subterrâneos (terracota/tijolo enterrado)
  const subTubeMat = new THREE.MeshStandardMaterial({
    color: 0xb45309,       // terracota/barro
    roughness: 0.85,
    metalness: 0.0,
    transparent: true,
    opacity: 0.92,
    depthTest: true,
  });
  trackedMaterials.push(subTubeMat);

  // Cache de materiais de fio interior por cor/circuito
  const wireMatCache = new Map();

  conexoes.forEach((conn) => {
    const orig = compMap.get(conn.origem_id);
    const dest = compMap.get(conn.destino_id);
    if (!orig || !dest) return;

    const corCircuito = orig.circuit_id ? (circuitColors[orig.circuit_id] || 0x8b5cf6) : 0x8b5cf6;

    const y1 = alturaDe(orig);
    const y2 = alturaDe(dest);
    // Pé-direito do troço: o maior das duas divisões (o tubo passa rente ao teto)
    const teto = Math.max(alturaTetoDe(orig), alturaTetoDe(dest));
    const p1 = new THREE.Vector3(orig.x, y1, -orig.y);
    const p2 = new THREE.Vector3(dest.x, y2, -dest.y);

    // Determinar nível de roteamento: subterrâneo (por baixo) ou teto/parede (por cima)
    const isSub = conn.localizacao === "subterraneo";

    let pathCurve;
    let segmentos = SEGMENTOS_CURVA;
    const hasCurve = conn.c1_x != null && conn.c1_y != null;

    if (hasCurve) {
      // Conduto curvado — usar ponto de controlo da BD para Bezier
      // Subterrâneo: converter para CatmullRom com ângulos rectos em vez de Bezier suave
      if (isSub) {
        const routeY = Math.min(y1, y2, -0.15) - 0.05;
        const pathPoints = [
          p1.clone(),
          new THREE.Vector3(p1.x, routeY, p1.z),
          new THREE.Vector3(p2.x, routeY, p2.z),
          p2.clone(),
        ];
        pathCurve = new THREE.CatmullRomCurve3(pathPoints, false, "catmullrom", 1.0);
      } else {
        const routeY = Math.max(y1, y2, teto - 0.05);
        const c1 = new THREE.Vector3(p1.x, routeY, p1.z);
        const c2 = new THREE.Vector3(p2.x, routeY, p2.z);
        pathCurve = new THREE.CubicBezierCurve3(p1, c1, c2, p2);
      }
    } else {
      // Conduto recto — criar curvas de 90º para entrada em tomadas e interruptores
      const routeY = isSub ? Math.min(y1, y2, -0.15) - 0.05 : Math.max(y1, y2, teto - 0.05);

      // Helper para obter pontos de entrada com cotovelo de 90 graus
      const getWallEntryPoints = (comp, yComp, tY) => {
        const isWallComp = comp.tipo.startsWith("tomada") || comp.tipo.startsWith("interruptor")
          || comp.tipo.startsWith("quadro") || comp.tipo === "contador";
        const { posX, posY, posZ } = getComponentPosition3D(comp, yComp);
        const ptBase = new THREE.Vector3(posX, posY, posZ);

        if (!isWallComp) {
          return {
            points: [ptBase, new THREE.Vector3(comp.x, tY, -comp.y)],
          };
        }

        // Para tomadas e interruptores, a tubagem desce dentro da parede (atrás do espelho)
        const rotRad = ((comp.rotacao || 0) * Math.PI) / 180;
        const depthOffset = 0.05;
        const backX = -Math.sin(rotRad) * depthOffset;
        const backZ = Math.cos(rotRad) * depthOffset;

        const pBox = new THREE.Vector3(posX, posY, posZ);
        const pEntry = new THREE.Vector3(posX + backX, posY, posZ + backZ);
        const pElbow = new THREE.Vector3(posX + backX, tY, posZ + backZ);

        return {
          points: [pBox, pEntry, pElbow],
        };
      };

      const origRoute = getWallEntryPoints(orig, y1, routeY);
      const destRoute = getWallEntryPoints(dest, y2, routeY);

      // Combinar pontos da origem até ao topo, atravessar até ao topo do destino e descer em 90º
      const pathPoints = [
        ...origRoute.points,
        ...destRoute.points.slice().reverse(),
      ];

      pathCurve = new THREE.CatmullRomCurve3(pathPoints, false, "catmullrom", isSub ? 1.0 : 0.0);
      // Com tensão 0 o caminho é a própria linha quebrada: amostras suficientes por
      // troço para os cotovelos não serem cortados na diagonal.
      segmentos = Math.min(MAX_SEGMENTOS, (pathPoints.length - 1) * SEGMENTOS_POR_TROCO);
    }

    // Selecionar material: subterrâneo usa terracota, teto/parede usa PVC cinza
    const tubeMat = isSub ? subTubeMat : sharedTubeMat;

    // Tubo cilíndrico realista (estilo eletroduto PVC corrugado)
    const tubeGeom = new THREE.TubeGeometry(pathCurve, segmentos, conduitRadius, conduitRadialSegments, false);
    geometriesRef.current.push(tubeGeom);

    const tubeMesh = new THREE.Mesh(tubeGeom, tubeMat);
    tubeMesh.renderOrder = 10; // renderizar depois das paredes
    scene.add(tubeMesh);
    sceneObjectsRef.current.push(tubeMesh);
    conduitMeshesRef.current.push(tubeMesh);

    // Fio interior colorido pelo circuito (mais fino, dentro do tubo)
    const wireGeom = new THREE.TubeGeometry(pathCurve, segmentos, conduitRadius * 0.35, 4, false);
    geometriesRef.current.push(wireGeom);

    if (!wireMatCache.has(corCircuito)) {
      const wireMat = new THREE.MeshStandardMaterial({
        color: corCircuito,
        roughness: 0.4,
        metalness: 0.1,
        emissive: corCircuito,
        emissiveIntensity: 0.3,
        transparent: true,
        opacity: 0.92,
        depthTest: true,
      });
      wireMatCache.set(corCircuito, wireMat);
      trackedMaterials.push(wireMat);
    }

    const wireMesh = new THREE.Mesh(wireGeom, wireMatCache.get(corCircuito));
    wireMesh.renderOrder = 11;
    scene.add(wireMesh);
    sceneObjectsRef.current.push(wireMesh);
    conduitMeshesRef.current.push(wireMesh);
  });
}
