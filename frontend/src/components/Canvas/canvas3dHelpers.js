import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

// Alturas regulamentares padrão (em metros)
export const ALTURAS = {
  lampada: 2.7, lampada_simples: 2.7, lampada_spot: 2.7,
  lampada_tubular: 2.7, lampada_led: 2.7, lampada_led_fita: 2.7, lampada_pendente: 2.5,
  lampada_arandela: 1.8, lampada_jardim: 0.2,
  tomada: 0.3, tomada_baixa: 0.3, tomada_media: 1.1, tomada_alta: 2.0,
  tomada_trifasica: 1.1, tomada_sensor: 1.1, tomada_dupla: 0.3, tomada_tripla: 0.3,
  telefonia: 0.3, dados: 0.3, tv: 1.1, campainha: 2.2, camera: 2.5,
  passagem_sobe: 1.5, passagem_desce: 1.5,
  caixa_passagem: 2.8,
  interruptor: 1.1, interruptor_simples: 1.1, interruptor_duplo: 1.1,
  interruptor_triplo: 1.1, interruptor_intermediario: 1.1, interruptor_paralelo: 1.1,
  interruptor_dimmer: 1.1, interruptor_pulsador: 1.1,
  quadro: 1.5, contador: 1.5, outro: 1.0,
};

export const CORES_COMP = {
  lampada: 0xf59e0b, lampada_simples: 0xf59e0b, lampada_arandela: 0xf59e0b,
  lampada_spot: 0xf59e0b, lampada_tubular: 0xf59e0b, lampada_led: 0xf59e0b,
  lampada_led_fita: 0xf59e0b,
  lampada_pendente: 0xf59e0b, lampada_jardim: 0xfbbf24,
  tomada: 0x3b82f6, tomada_baixa: 0x3b82f6, tomada_media: 0x3b82f6,
  tomada_alta: 0x3b82f6, tomada_trifasica: 0x3b82f6, tomada_sensor: 0x3b82f6,
  tomada_dupla: 0x3b82f6, tomada_tripla: 0x3b82f6,
  telefonia: 0xec4899, dados: 0xec4899, tv: 0xec4899, campainha: 0xec4899, camera: 0xec4899,
  passagem_sobe: 0x8b5cf6, passagem_desce: 0x8b5cf6,
  interruptor: 0x22c55e, interruptor_simples: 0x22c55e, interruptor_duplo: 0x22c55e,
  interruptor_triplo: 0x22c55e, interruptor_intermediario: 0x22c55e, interruptor_paralelo: 0x22c55e,
  interruptor_dimmer: 0x22c55e, interruptor_pulsador: 0x22c55e,
  quadro: 0xef4444, contador: 0x64748b, outro: 0x8b5cf6,
};

// Layer para bloom seletivo (apenas a fita LED bloom, resto da cena não)
export const BLOOM_LAYER = 1;

let glowTextureCache = null;
export function getGlowTexture() {
  if (glowTextureCache) return glowTextureCache;
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 256;
  const ctx = canvas.getContext("2d");
  const grad = ctx.createRadialGradient(128, 128, 0, 128, 128, 128);
  grad.addColorStop(0.0, "rgba(255, 253, 230, 1.0)");
  grad.addColorStop(0.1, "rgba(255, 253, 230, 0.8)");
  grad.addColorStop(0.3, "rgba(255, 240, 150, 0.4)");
  grad.addColorStop(0.6, "rgba(255, 240, 150, 0.05)");
  grad.addColorStop(1.0, "rgba(255, 240, 150, 0.0)");

  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 256, 256);
  glowTextureCache = new THREE.CanvasTexture(canvas);
  glowTextureCache.flipY = false;
  return glowTextureCache;
}

let ledStripTextureCache = null;
export function getLedStripTexture() {
  if (ledStripTextureCache) return ledStripTextureCache;
  const canvas = document.createElement("canvas");
  canvas.width = 16;
  canvas.height = 64;
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, 16, 64);
  const grad = ctx.createRadialGradient(8, 32, 0, 8, 32, 6);
  grad.addColorStop(0.0, "rgba(255, 253, 220, 1.0)");
  grad.addColorStop(0.3, "rgba(255, 240, 150, 0.8)");
  grad.addColorStop(0.6, "rgba(255, 220, 80, 0.3)");
  grad.addColorStop(1.0, "rgba(255, 220, 80, 0.0)");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 16, 64);
  ledStripTextureCache = new THREE.CanvasTexture(canvas);
  ledStripTextureCache.wrapS = THREE.RepeatWrapping;
  ledStripTextureCache.wrapT = THREE.RepeatWrapping;
  ledStripTextureCache.flipY = false;
  return ledStripTextureCache;
}

export function getComponentGeometry(c, overrideY) {
  const baseAlt = ALTURAS[c.tipo] || ALTURAS.outro;
  const yAlt = (c.tipo === "lampada_pendente") ? baseAlt : (overrideY != null ? overrideY : baseAlt);
  const cor = CORES_COMP[c.tipo] || CORES_COMP.outro;
  let geom = null;
  let extraMesh = null;
  let yFinal = yAlt;

  if (c.tipo.startsWith("lampada")) {
    if (c.tipo === "lampada_tubular") {
      geom = new THREE.BoxGeometry(0.6, 0.04, 0.08);
    } else if (c.tipo === "lampada_led") {
      geom = new THREE.BoxGeometry(0.5, 0.01, 0.02);
    } else if (c.tipo === "lampada_pendente") {
      geom = new THREE.CylinderGeometry(0.08, 0.08, 0.06, 16);
      const tectoAltura = overrideY != null ? overrideY : 2.7;
      const alturaCabo = tectoAltura - yAlt;
      if (alturaCabo > 0) {
        const caboGeom = new THREE.CylinderGeometry(0.003, 0.003, alturaCabo, 8);
        const caboMat = new THREE.MeshBasicMaterial({ color: 0x111111 });
        extraMesh = new THREE.Mesh(caboGeom, caboMat);
        // Do topo do pendente até ao teto: centro do cabo acima do centro da lâmpada
        extraMesh.userData.deslocamento = new THREE.Vector3(0, alturaCabo / 2, 0);
      }
    } else if (c.tipo === "lampada_arandela") {
      geom = new THREE.SphereGeometry(0.05, 16, 16);
      const hasteGeom = new THREE.CylinderGeometry(0.008, 0.008, 0.08, 8);
      hasteGeom.rotateZ(Math.PI / 2);
      const hasteMat = new THREE.MeshStandardMaterial({ color: 0x222222 });
      extraMesh = new THREE.Mesh(hasteGeom, hasteMat);
      // Braço entre a esfera e a parede (no referencial do componente, antes da rotação)
      extraMesh.userData.deslocamento = new THREE.Vector3(-0.04, 0, 0);
    } else if (c.tipo === "lampada_spot") {
      geom = new THREE.CylinderGeometry(0.05, 0.05, 0.01, 16);
    } else if (c.tipo === "lampada_jardim") {
      const spikeGeom = new THREE.CylinderGeometry(0.008, 0.014, 0.3, 6);
      spikeGeom.translate(0, -0.05, 0);
      const headGeom = new THREE.ConeGeometry(0.045, 0.12, 8);
      headGeom.translate(0, 0.16, 0);
      const mergedGeom = mergeGeometries([spikeGeom, headGeom]);
      if (mergedGeom) {
        geom = mergedGeom;
        spikeGeom.dispose();
        headGeom.dispose();
      } else {
        geom = spikeGeom;
        headGeom.dispose();
      }
    } else if (c.tipo === "lampada_led_fita") {
      geom = null;
    } else {
      geom = new THREE.SphereGeometry(0.08, 16, 16);
    }
  } else if (c.tipo.startsWith("tomada")) {
    if (c.tipo === "tomada_dupla") {
      geom = new THREE.BoxGeometry(0.12, 0.08, 0.02);
    } else if (c.tipo === "tomada_tripla") {
      geom = new THREE.BoxGeometry(0.18, 0.08, 0.02);
    } else if (c.tipo === "tomada_trifasica") {
      geom = new THREE.BoxGeometry(0.12, 0.12, 0.08);
    } else {
      geom = new THREE.BoxGeometry(0.06, 0.1, 0.02);
    }
  } else if (c.tipo.startsWith("interruptor")) {
    let width = 0.08;
    if (c.tipo === "interruptor_duplo") width = 0.14;
    else if (c.tipo === "interruptor_triplo") width = 0.20;
    geom = new THREE.BoxGeometry(width, 0.08, 0.02);
    const numSwitches = c.tipo === "interruptor_duplo" ? 2 : c.tipo === "interruptor_triplo" ? 3 : 1;
    return { geom, cor, yFinal, extraMesh, yAlt, numSwitches };
  } else if (c.tipo === "quadro") {
    geom = new THREE.BoxGeometry(0.3, 0.4, 0.06);
  } else if (c.tipo === "contador") {
    geom = new THREE.BoxGeometry(0.25, 0.35, 0.12);
  } else if (c.tipo.startsWith("caixa_passagem")) {
    let alturaM = ALTURAS.caixa_passagem;
    try {
      const parsed = JSON.parse(c.rotulo || "{}");
      if (parsed?.altura) {
        const altMm = parseFloat(String(parsed.altura).replace(",", "."));
        if (!isNaN(altMm) && altMm > 0) {
          alturaM = altMm / 1000;
        }
      }
    } catch {}
    geom = new THREE.BoxGeometry(0.1, 0.1, 0.1);
    yFinal = alturaM;
  } else if (c.tipo.startsWith("passagem")) {
    geom = new THREE.CylinderGeometry(0.02, 0.02, 2.8, 8);
    yFinal = 1.4;
  } else if (c.tipo === "camera") {
    geom = new THREE.BoxGeometry(0.06, 0.06, 0.12);
  } else {
    geom = new THREE.BoxGeometry(0.08, 0.08, 0.08);
  }

  return { geom, cor, yFinal, extraMesh, yAlt };
}

export function getComponentPosition3D(c, yFinal) {
  const isWallComp = c.tipo.startsWith("tomada") || c.tipo.startsWith("interruptor") || c.tipo === "quadro" || c.tipo === "contador";
  let posX = c.x;
  let posZ = -c.y;

  if (isWallComp) {
    const rotRad = ((c.rotacao || 0) * Math.PI) / 180;
    const surfaceOffset = 0.065;
    posX += Math.sin(rotRad) * surfaceOffset;
    posZ -= Math.cos(rotRad) * surfaceOffset;
  }

  return { posX, posY: yFinal || ALTURAS[c.tipo] || ALTURAS.outro, posZ };
}

const EIXO_Y = new THREE.Vector3(0, 1, 0);

/** Põe a peça extra (cabo do pendente, braço da arandela) junto ao componente, com o seu deslocamento. */
export function posicionarExtra(extraMesh, posX, posY, posZ, rotRad) {
  extraMesh.position.set(posX, posY, posZ);
  extraMesh.rotation.y = -rotRad;
  const deslocamento = extraMesh.userData?.deslocamento;
  if (deslocamento) extraMesh.position.add(deslocamento.clone().applyAxisAngle(EIXO_Y, -rotRad));
}

export function getGeometryGroupKey(geom, cor) {
  if (!geom) return null;
  const type = geom.type;
  const params = geom.parameters;
  let paramStr = "";
  if (type === "BoxGeometry") {
    paramStr = `${params.width.toFixed(4)}_${params.height.toFixed(4)}_${params.depth.toFixed(4)}`;
  } else if (type === "SphereGeometry") {
    paramStr = `${params.radius.toFixed(4)}_${params.widthSegments}_${params.heightSegments}`;
  } else if (type === "CylinderGeometry") {
    paramStr = `${params.radiusTop.toFixed(4)}_${params.radiusBottom.toFixed(4)}_${params.height.toFixed(4)}_${params.radialSegments}`;
  } else {
    return null;
  }
  return `${type}|${paramStr}|${cor.toString(16)}`;
}

export function disposeObject(obj) {
  if (!obj || typeof obj !== "object") return;
  if (obj.geometry && typeof obj.geometry.dispose === "function" && !obj.geometry._disposed) {
    obj.geometry.dispose();
    obj.geometry._disposed = true;
  }
  if (obj.material) {
    if (Array.isArray(obj.material)) {
      obj.material.forEach((m) => { if (m && typeof m.dispose === "function" && !m._disposed) { m.dispose(); m._disposed = true; } });
    } else if (typeof obj.material.dispose === "function" && !obj.material._disposed) {
      obj.material.dispose();
      obj.material._disposed = true;
    }
  }
  if (obj.children && obj.children.length > 0) {
    [...obj.children].forEach((child) => disposeObject(child));
  }
  if (obj.material) {
    const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
    mats.forEach((mat) => {
      if (mat && mat.map && typeof mat.map.dispose === "function" && !mat.map._disposed) {
        mat.map.dispose();
        mat.map._disposed = true;
      }
    });
  }
}

export function disposeTextureCaches() {
  if (glowTextureCache) {
    glowTextureCache.dispose();
    glowTextureCache = null;
  }
  if (ledStripTextureCache) {
    ledStripTextureCache.dispose();
    ledStripTextureCache = null;
  }
}

export function disposeScene(scene) {
  if (!scene) return;
  scene.traverse((obj) => disposeObject(obj));
}

export const pointToSegmentDistSq = (px, pz, x1, z1, x2, z2) => {
  const dx = x2 - x1;
  const dz = z2 - z1;
  const l2 = dx * dx + dz * dz;
  if (l2 === 0) return (px - x1) * (px - x1) + (pz - z1) * (pz - z1);
  let t = ((px - x1) * dx + (pz - z1) * dz) / l2;
  t = Math.max(0, Math.min(1, t));
  const projX = x1 + t * dx;
  const projZ = z1 + t * dz;
  const distX = px - projX;
  const distZ = pz - projZ;
  return distX * distX + distZ * distZ;
};
