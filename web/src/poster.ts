export type PosterTheme = "editorial" | "monograph";

export interface PosterPiece {
  shortName: string;
  fabricNote: string;
  colorHex: string;
  thumbUrl?: string;
}

export interface PosterPayload {
  stageCanvas: HTMLCanvasElement;
  theme: PosterTheme;
  sceneLabel: string;
  reasonText: string;
  items: PosterPiece[];
}

interface AlphaCropRect {
  sx: number;
  sy: number;
  sw: number;
  sh: number;
}

function loadImageSafe(src?: string): Promise<HTMLImageElement | null> {
  if (!src) return Promise.resolve(null);
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = src;
  });
}

function drawRoundedRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number
): void {
  const radius = Math.min(r, w * 0.5, h * 0.5);
  ctx.beginPath();
  ctx.moveTo(x + radius, y);
  ctx.lineTo(x + w - radius, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + radius);
  ctx.lineTo(x + w, y + h - radius);
  ctx.quadraticCurveTo(x + w, y + h, x + w - radius, y + h);
  ctx.lineTo(x + radius, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - radius);
  ctx.lineTo(x, y + radius);
  ctx.quadraticCurveTo(x, y, x + radius, y);
  ctx.closePath();
}

/**
 * 采样透明底 WebGL 画布的真实人物与地面柔影包围盒，保证人物在海报主视觉中构图饱满
 */
function measureOpaqueBounds(srcCanvas: HTMLCanvasElement): AlphaCropRect {
  const w = srcCanvas.width;
  const h = srcCanvas.height;
  if (w < 8 || h < 8) {
    return { sx: 0, sy: 0, sw: w, sh: h };
  }

  const probe = document.createElement("canvas");
  probe.width = w;
  probe.height = h;
  const pCtx = probe.getContext("2d", { willReadFrequently: true });
  if (!pCtx) return { sx: 0, sy: 0, sw: w, sh: h };
  pCtx.drawImage(srcCanvas, 0, 0);

  const imgData = pCtx.getImageData(0, 0, w, h).data;
  const step = 4;
  let minX = w;
  let minY = h;
  let maxX = 0;
  let maxY = 0;

  for (let y = 0; y < h; y += step) {
    const rowOff = y * w * 4;
    for (let x = 0; x < w; x += step) {
      const alpha = imgData[rowOff + x * 4 + 3];
      if (alpha > 14) {
        if (x < minX) minX = x;
        if (x > maxX) maxX = x;
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
      }
    }
  }

  if (maxX <= minX || maxY <= minY) {
    return { sx: 0, sy: 0, sw: w, sh: h };
  }

  const padX = Math.round((maxX - minX) * 0.14);
  const padTop = Math.round((maxY - minY) * 0.06);
  const padBottom = Math.round((maxY - minY) * 0.05);
  const sx = Math.max(0, minX - padX);
  const sy = Math.max(0, minY - padTop);
  const ex = Math.min(w, maxX + padX);
  const ey = Math.min(h, maxY + padBottom);
  return { sx, sy, sw: Math.max(1, ex - sx), sh: Math.max(1, ey - sy) };
}

function formatTodayDot(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}.${m}.${d}`;
}

export async function renderEditorialPoster(payload: PosterPayload): Promise<string> {
  const W = 1200;
  const H = 1600;
  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d")!;

  const isDark = payload.theme === "monograph";
  const palette = isDark
    ? {
        paper: "#111215",
        stageCenter: "#24262c",
        stageEdge: "#15161a",
        cardBg: "#1b1d22",
        cardWell: "#24272e",
        ink: "#f4f2ee",
        subInk: "#b2aea6",
        mutedInk: "#7e7b74",
        line: "rgba(244, 242, 238, 0.14)",
        tagBg: "rgba(17, 18, 21, 0.78)",
      }
    : {
        paper: "#f8f7f4",
        stageCenter: "#faf9f6",
        stageEdge: "#eae5dc",
        cardBg: "#ffffff",
        cardWell: "#f2f0eb",
        ink: "#141414",
        subInk: "#5e5c57",
        mutedInk: "#938f86",
        line: "#e2ded6",
        tagBg: "rgba(255, 255, 255, 0.86)",
      };

  // 1. 杂志纸面底色
  ctx.fillStyle = palette.paper;
  ctx.fillRect(0, 0, W, H);

  const marginX = 68;
  const contentW = W - marginX * 2;

  // 2. 顶部杂志报头
  const headerY = 64;
  ctx.fillStyle = palette.ink;
  ctx.font = '600 42px "Noto Serif SC", "Songti SC", Georgia, serif';
  ctx.textBaseline = "alphabetic";
  ctx.fillText("衣 序", marginX, headerY + 34);

  ctx.fillStyle = palette.subInk;
  ctx.font = '500 16px "Inter", "PingFang SC", sans-serif';
  ctx.fillText("OOTD ATELIER", marginX + 116, headerY + 30);

  const dateText = `LOOKBOOK · ${formatTodayDot()}`;
  ctx.textAlign = "right";
  ctx.fillStyle = palette.subInk;
  ctx.font = '500 17px "Inter", "PingFang SC", sans-serif';
  ctx.fillText(dateText, W - marginX, headerY + 30);
  ctx.textAlign = "left";

  ctx.strokeStyle = palette.line;
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(marginX, 118);
  ctx.lineTo(W - marginX, 118);
  ctx.stroke();

  // 3. 中部主视觉影棚定妆区（高 930px，占主体约 60%）
  const stageX = marginX;
  const stageY = 144;
  const stageW = contentW;
  const stageH = 928;

  ctx.save();
  drawRoundedRect(ctx, stageX, stageY, stageW, stageH, 16);
  ctx.clip();

  const radGrad = ctx.createRadialGradient(
    stageX + stageW * 0.5,
    stageY + stageH * 0.44,
    80,
    stageX + stageW * 0.5,
    stageY + stageH * 0.48,
    stageH * 0.72
  );
  radGrad.addColorStop(0, palette.stageCenter);
  radGrad.addColorStop(1, palette.stageEdge);
  ctx.fillStyle = radGrad;
  ctx.fillRect(stageX, stageY, stageW, stageH);

  // 智能裁切绘制透明 3D 人物
  const crop = measureOpaqueBounds(payload.stageCanvas);
  const availW = stageW - 72;
  const availH = stageH - 76;
  const scale = Math.min(availW / crop.sw, availH / crop.sh);
  const drawW = crop.sw * scale;
  const drawH = crop.sh * scale;
  const drawX = stageX + (stageW - drawW) * 0.5;
  const drawY = stageY + (stageH - drawH) * 0.52;
  ctx.drawImage(payload.stageCanvas, crop.sx, crop.sy, crop.sw, crop.sh, drawX, drawY, drawW, drawH);

  // 左上角极轻场景微标
  const badgeText = `TODAY'S LOOK · ${payload.sceneLabel || "日常穿搭"}`;
  ctx.font = '600 18px "Inter", "PingFang SC", sans-serif';
  const badgePadX = 18;
  const badgeW = ctx.measureText(badgeText).width + badgePadX * 2;
  const badgeH = 40;
  const badgeX = stageX + 26;
  const badgeY = stageY + 26;

  drawRoundedRect(ctx, badgeX, badgeY, badgeW, badgeH, 20);
  ctx.fillStyle = palette.tagBg;
  ctx.fill();
  ctx.strokeStyle = palette.line;
  ctx.lineWidth = 1;
  ctx.stroke();

  ctx.fillStyle = palette.ink;
  ctx.textBaseline = "middle";
  ctx.fillText(badgeText, badgeX + badgePadX, badgeY + badgeH * 0.5 + 1);
  ctx.textBaseline = "alphabetic";
  ctx.restore();

  // 主视觉外细描边
  drawRoundedRect(ctx, stageX, stageY, stageW, stageH, 16);
  ctx.strokeStyle = palette.line;
  ctx.lineWidth = 1.5;
  ctx.stroke();

  // 4. 下方单品拆解栏（STYLING PIECES）
  const sectionY = 1112;
  ctx.fillStyle = palette.mutedInk;
  ctx.font = '600 15px "Inter", "PingFang SC", sans-serif';
  ctx.fillText("STYLING PIECES · 造型单品拆解", marginX, sectionY);

  const pieces = payload.items.slice(0, 3);
  const thumbImages = await Promise.all(pieces.map((p) => loadImageSafe(p.thumbUrl)));

  const cardsTop = sectionY + 22;
  const cardsH = 296;
  const gap = 20;
  const count = Math.max(pieces.length, 1);
  const cardW = (contentW - gap * (count - 1)) / count;

  pieces.forEach((piece, idx) => {
    const cx = marginX + idx * (cardW + gap);
    const cy = cardsTop;

    drawRoundedRect(ctx, cx, cy, cardW, cardsH, 12);
    ctx.fillStyle = palette.cardBg;
    ctx.fill();
    ctx.strokeStyle = palette.line;
    ctx.lineWidth = 1.5;
    ctx.stroke();

    // 缩略图托盘
    const wellPad = 14;
    const wellW = cardW - wellPad * 2;
    const wellH = 186;
    drawRoundedRect(ctx, cx + wellPad, cy + wellPad, wellW, wellH, 8);
    ctx.fillStyle = palette.cardWell;
    ctx.fill();

    const thumbImg = thumbImages[idx];
    if (thumbImg && thumbImg.naturalWidth > 0) {
      const tPad = 12;
      const maxTW = wellW - tPad * 2;
      const maxTH = wellH - tPad * 2;
      const tScale = Math.min(maxTW / thumbImg.naturalWidth, maxTH / thumbImg.naturalHeight);
      const tw = thumbImg.naturalWidth * tScale;
      const th = thumbImg.naturalHeight * tScale;
      const tx = cx + wellPad + (wellW - tw) * 0.5;
      const ty = cy + wellPad + (wellH - th) * 0.5;

      ctx.save();
      ctx.shadowColor = isDark ? "rgba(0,0,0,0.45)" : "rgba(20,18,15,0.16)";
      ctx.shadowBlur = 16;
      ctx.shadowOffsetY = 8;
      ctx.drawImage(thumbImg, tx, ty, tw, th);
      ctx.restore();
    }

    // 颜色点 + 单品名
    const textX = cx + 18;
    const titleY = cy + wellPad + wellH + 34;

    ctx.beginPath();
    ctx.arc(textX + 6, titleY - 7, 6, 0, Math.PI * 2);
    ctx.fillStyle = piece.colorHex;
    ctx.fill();
    ctx.strokeStyle = palette.line;
    ctx.lineWidth = 1;
    ctx.stroke();

    ctx.fillStyle = palette.ink;
    ctx.font = '600 21px "Inter", "PingFang SC", sans-serif';
    ctx.fillText(piece.shortName, textX + 20, titleY, cardW - 46);

    ctx.fillStyle = palette.subInk;
    ctx.font = '400 15px "Inter", "PingFang SC", sans-serif';
    ctx.fillText(piece.fabricNote, textX, titleY + 28, cardW - 36);
  });

  // 5. 底部编辑评语与版权页脚
  const noteText =
    payload.reasonText.trim() ||
    `以「${pieces.map((p) => p.shortName).join(" + ")}」构建利落层次，适应都市日常与通勤切换。`;

  ctx.strokeStyle = palette.line;
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(marginX, 1468);
  ctx.lineTo(W - marginX, 1468);
  ctx.stroke();

  ctx.fillStyle = palette.subInk;
  ctx.font = '400 19px "Inter", "PingFang SC", sans-serif';
  ctx.fillText(noteText, marginX, 1508, contentW);

  ctx.fillStyle = palette.mutedInk;
  ctx.font = '500 14px "Inter", "PingFang SC", sans-serif';
  ctx.fillText("OOTD ATELIER · 3D VIRTUAL STYLING", marginX, 1546);
  ctx.textAlign = "right";
  ctx.fillText("DIGITAL WARDROBE EDITION", W - marginX, 1546);
  ctx.textAlign = "left";

  return canvas.toDataURL("image/png");
}
