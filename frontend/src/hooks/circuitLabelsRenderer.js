/**
 * Rótulos de circuito na planta: um número numa pastilha colorida junto a cada
 * componente com circuito. Desenhado no after:render (como a fiação), por isso
 * acompanha os componentes ao arrastar e mantém o tamanho com o zoom.
 */
const ZOOM_MINIMO_ROTULOS = 0.25;

export function drawRotulosCircuito(canvas, rotulosRef) {
  const rotulos = rotulosRef.current;
  if (!rotulos) return;
  const ctx = canvas.getContext();
  if (!ctx || canvas.getZoom() < ZOOM_MINIMO_ROTULOS) return;

  const vpt = canvas.viewportTransform;
  const retina = typeof canvas.getRetinaScaling === "function" ? canvas.getRetinaScaling() : 1;

  ctx.save();
  ctx.setTransform(retina, 0, 0, retina, 0, 0);
  ctx.font = "bold 10px 'Spline Sans Mono', monospace";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";

  canvas.getObjects().forEach((obj) => {
    const id = obj.data?.componentId;
    if (id == null || !obj.visible) return;
    const rotulo = rotulos[id];
    if (!rotulo) return;
    const c = obj.getCenterPoint();
    const x = vpt[0] * c.x + vpt[2] * c.y + vpt[4] + 13;
    const y = vpt[1] * c.x + vpt[3] * c.y + vpt[5] - 13;
    const largura = Math.max(14, ctx.measureText(rotulo.texto).width + 7);

    ctx.fillStyle = rotulo.cor;
    ctx.beginPath();
    if (typeof ctx.roundRect === "function") ctx.roundRect(x - largura / 2, y - 7, largura, 14, 7);
    else ctx.rect(x - largura / 2, y - 7, largura, 14);
    ctx.fill();
    ctx.fillStyle = "#0b0f14";
    ctx.fillText(rotulo.texto, x, y + 0.5);
  });
  ctx.restore();
}
