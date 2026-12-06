import * as THREE from "three";
import { GLTFExporter } from "three/examples/jsm/exporters/GLTFExporter.js";

export type PhotoBakeMode = "full" | "chest";

export interface PhotoBakeOptions {
  mode: PhotoBakeMode;
  zoom: number;
  offsetY: number;
}

export interface BakedPhotoResult {
  textureCanvas: HTMLCanvasElement;
  previewDataUrl: string;
  primaryHex: string;
}

function rgbToHex(r: number, g: number, b: number): string {
  const toHex = (n: number) => Math.max(0, Math.min(255, Math.round(n))).toString(16).padStart(2, "0");
  return `#${toHex(r)}${toHex(g)}${toHex(b)}`;
}

function loadFileToImage(file: File): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      resolve(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("无法读取该图片文件"));
    };
    img.src = url;
  });
}

function sampleCornerBackground(data: Uint8ClampedArray, w: number, h: number): [number, number, number] {
  const coords = [
    [2, 2],
    [w - 3, 2],
    [2, h - 3],
    [w - 3, h - 3],
  ];
  let r = 0;
  let g = 0;
  let b = 0;
  let count = 0;
  for (const [cx, cy] of coords) {
    const x = Math.max(0, Math.min(w - 1, cx));
    const y = Math.max(0, Math.min(h - 1, cy));
    const idx = (y * w + x) * 4;
    if (data[idx + 3] > 20) {
      r += data[idx];
      g += data[idx + 1];
      b += data[idx + 2];
      count++;
    }
  }
  if (count === 0) return [245, 245, 245];
  return [r / count, g / count, b / count];
}

function buildCutoutAndDominantColor(img: HTMLImageElement): {
  cutoutCanvas: HTMLCanvasElement;
  subjectBox: { x: number; y: number; w: number; h: number };
  primaryHex: string;
  darkHex: string;
} {
  const maxDim = 512;
  const scale = Math.min(1, maxDim / Math.max(img.naturalWidth || 1, img.naturalHeight || 1));
  const w = Math.max(32, Math.round((img.naturalWidth || 256) * scale));
  const h = Math.max(32, Math.round((img.naturalHeight || 256) * scale));

  const work = document.createElement("canvas");
  work.width = w;
  work.height = h;
  const ctx = work.getContext("2d", { willReadFrequently: true })!;
  ctx.drawImage(img, 0, 0, w, h);

  const imgData = ctx.getImageData(0, 0, w, h);
  const data = imgData.data;

  // 若图本身已有透明边缘，直接保留原 alpha；否则基于四角背景色自动柔边抠图
  let hasAlphaEdges = false;
  for (let x = 0; x < w; x += 8) {
    if (data[x * 4 + 3] < 200 || data[((h - 1) * w + x) * 4 + 3] < 200) {
      hasAlphaEdges = true;
      break;
    }
  }

  const [bgR, bgG, bgB] = sampleCornerBackground(data, w, h);
  const bgBrightness = (bgR + bgG + bgB) / 3;
  const tolHard = 24;
  const tolSoft = 48;

  let minX = w;
  let minY = h;
  let maxX = 0;
  let maxY = 0;

  let sumR = 0;
  let sumG = 0;
  let sumB = 0;
  let fgCount = 0;

  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const idx = (y * w + x) * 4;
      let a = data[idx + 3];
      if (!hasAlphaEdges && bgBrightness > 205) {
        const dr = data[idx] - bgR;
        const dg = data[idx + 1] - bgG;
        const db = data[idx + 2] - bgB;
        const dist = Math.sqrt(dr * dr + dg * dg + db * db);
        if (dist < tolHard) {
          a = 0;
        } else if (dist < tolSoft) {
          a = Math.round(((dist - tolHard) / (tolSoft - tolHard)) * a);
        }
        data[idx + 3] = a;
      }

      if (a > 64) {
        if (x < minX) minX = x;
        if (x > maxX) maxX = x;
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;

        // 从中部区域采样更准确的面料主色
        if (x > w * 0.22 && x < w * 0.78 && y > h * 0.2 && y < h * 0.8) {
          sumR += data[idx];
          sumG += data[idx + 1];
          sumB += data[idx + 2];
          fgCount++;
        }
      }
    }
  }

  ctx.putImageData(imgData, 0, 0);

  if (fgCount === 0) {
    // 兜底采样中心块
    for (let y = Math.floor(h * 0.3); y < Math.floor(h * 0.7); y += 2) {
      for (let x = Math.floor(w * 0.3); x < Math.floor(w * 0.7); x += 2) {
        const idx = (y * w + x) * 4;
        sumR += data[idx];
        sumG += data[idx + 1];
        sumB += data[idx + 2];
        fgCount++;
      }
    }
  }

  const avgR = fgCount > 0 ? sumR / fgCount : 120;
  const avgG = fgCount > 0 ? sumG / fgCount : 120;
  const avgB = fgCount > 0 ? sumB / fgCount : 128;

  if (maxX <= minX || maxY <= minY) {
    minX = 0;
    minY = 0;
    maxX = w - 1;
    maxY = h - 1;
  }

  return {
    cutoutCanvas: work,
    subjectBox: {
      x: minX,
      y: minY,
      w: Math.max(1, maxX - minX + 1),
      h: Math.max(1, maxY - minY + 1),
    },
    primaryHex: rgbToHex(avgR, avgG, avgB),
    darkHex: rgbToHex(avgR * 0.84, avgG * 0.84, avgB * 0.84),
  };
}

function paintFabricGrain(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number): void {
  ctx.save();
  ctx.strokeStyle = "rgba(255, 255, 255, 0.035)";
  ctx.lineWidth = 1;
  for (let py = y; py < y + h; py += 6) {
    ctx.beginPath();
    ctx.moveTo(x, py);
    ctx.lineTo(x + w, py);
    ctx.stroke();
  }
  ctx.strokeStyle = "rgba(0, 0, 0, 0.035)";
  for (let px = x; px < x + w; px += 8) {
    ctx.beginPath();
    ctx.moveTo(px, y);
    ctx.lineTo(px, y + h);
    ctx.stroke();
  }
  ctx.restore();
}

export async function analyzeAndBakeClothingTexture(
  file: File,
  options: PhotoBakeOptions
): Promise<BakedPhotoResult> {
  const img = await loadFileToImage(file);
  const { cutoutCanvas, subjectBox, primaryHex, darkHex } = buildCutoutAndDominantColor(img);

  const W = 1024;
  const H = 512;
  const halfW = W * 0.5;
  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d")!;

  // 整体面料主色打底 + 细微编织肌理
  const baseGrad = ctx.createLinearGradient(0, 0, 0, H);
  baseGrad.addColorStop(0, primaryHex);
  baseGrad.addColorStop(1, darkHex);
  ctx.fillStyle = baseGrad;
  ctx.fillRect(0, 0, W, H);
  paintFabricGrain(ctx, 0, 0, W, H);

  const zoom = Math.max(0.55, Math.min(1.8, options.zoom));
  const offsetY = options.offsetY * H * 0.28;

  if (options.mode === "chest") {
    // 胸口印花模式：把主体中上部（或整图居中）印在左半区胸口位置，背面保留纯色面料
    const targetW = halfW * 0.44 * zoom;
    const targetH = targetW * (subjectBox.h / subjectBox.w);
    const drawX = halfW * 0.5 - targetW * 0.5;
    const drawY = H * 0.22 + offsetY;
    ctx.drawImage(
      cutoutCanvas,
      subjectBox.x,
      subjectBox.y,
      subjectBox.w,
      subjectBox.h,
      drawX,
      drawY,
      targetW,
      targetH
    );
  } else {
    // 整衣铺满模式：正面覆盖左半区（0..512），背面延展中心纯色纹理或轻柔镜像底纹避免留白
    const drawW = halfW * 0.94 * zoom;
    const drawH = H * 0.94 * zoom;
    const drawX = halfW * 0.5 - drawW * 0.5;
    const drawY = H * 0.5 - drawH * 0.5 + offsetY;

    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, halfW, H);
    ctx.clip();
    ctx.drawImage(
      cutoutCanvas,
      subjectBox.x,
      subjectBox.y,
      subjectBox.w,
      subjectBox.h,
      drawX,
      drawY,
      drawW,
      drawH
    );
    ctx.restore();

    // 右半区（背面）：提取主体中央一块面料平铺（不含左右白边/文字反像）
    const midX = subjectBox.x + subjectBox.w * 0.25;
    const midY = subjectBox.y + subjectBox.h * 0.25;
    const midW = Math.max(8, subjectBox.w * 0.5);
    const midH = Math.max(8, subjectBox.h * 0.5);
    ctx.save();
    ctx.globalAlpha = 0.65;
    ctx.beginPath();
    ctx.rect(halfW, 0, halfW, H);
    ctx.clip();
    ctx.drawImage(cutoutCanvas, midX, midY, midW, midH, halfW, 0, halfW, H);
    ctx.restore();
    paintFabricGrain(ctx, halfW, 0, halfW, H);
  }

  return {
    textureCanvas: canvas,
    previewDataUrl: canvas.toDataURL("image/png"),
    primaryHex,
  };
}

/**
 * 将摄影棚烘焙的 1024x512 双区贴图投射到标准模板成衣网格上，
 * 并以纯核心 glTF PBR 格式导出（zero KHR_materials_*，Web 与 Android Filament 均 100% 兼容）。
 */
export async function buildCustomGarmentGlb(
  templateGroup: THREE.Group,
  textureCanvas: HTMLCanvasElement
): Promise<ArrayBuffer> {
  const clone = templateGroup.clone(true);
  clone.updateMatrixWorld(true);

  const bbox = new THREE.Box3().setFromObject(clone);
  const min = bbox.min;
  const size = bbox.getSize(new THREE.Vector3());
  const spanX = Math.max(size.x, 1e-4);
  const spanY = Math.max(size.y, 1e-4);

  const tex = new THREE.CanvasTexture(textureCanvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.flipY = false;
  tex.needsUpdate = true;

  const mat = new THREE.MeshStandardMaterial({
    map: tex,
    roughness: 0.86,
    metalness: 0.02,
    side: THREE.DoubleSide,
  });

  const nrmVec = new THREE.Vector3();
  const posVec = new THREE.Vector3();
  const disposables: THREE.BufferGeometry[] = [];

  clone.traverse((child) => {
    if (!(child instanceof THREE.Mesh)) return;
    const nonIdx = child.geometry.index ? child.geometry.toNonIndexed() : child.geometry.clone();
    nonIdx.computeVertexNormals();

    const posAttr = nonIdx.getAttribute("position");
    const nrmAttr = nonIdx.getAttribute("normal");
    const count = posAttr.count;
    const uvs = new Float32Array(count * 2);

    const worldMat = child.matrixWorld;
    const nrmMat = new THREE.Matrix3().getNormalMatrix(worldMat);

    for (let i = 0; i < count; i++) {
      posVec.fromBufferAttribute(posAttr, i).applyMatrix4(worldMat);
      nrmVec.fromBufferAttribute(nrmAttr, i).applyMatrix3(nrmMat).normalize();

      const nx = Math.max(0, Math.min(1, (posVec.x - min.x) / spanX));
      const ny = Math.max(0, Math.min(1, (posVec.y - min.y) / spanY));
      // glTF 2.0 flipY=false：贴图顶部对应 v=0，底部对应 v=1
      const v = 0.03 + (1 - ny) * 0.94;
      const isFront = nrmVec.z >= -0.05;
      const u = isFront ? 0.02 + nx * 0.46 : 0.54 + (1 - nx) * 0.42;

      uvs[i * 2] = u;
      uvs[i * 2 + 1] = v;
    }

    nonIdx.setAttribute("uv", new THREE.BufferAttribute(uvs, 2));
    child.geometry = nonIdx;
    child.material = mat;
    disposables.push(nonIdx);
  });

  const exporter = new GLTFExporter();
  const glbBuffer = await new Promise<ArrayBuffer>((resolve, reject) => {
    exporter.parse(
      clone,
      (res) => {
        if (res instanceof ArrayBuffer) {
          resolve(res);
        } else {
          reject(new Error("GLB 导出格式异常"));
        }
      },
      (err) => reject(err instanceof Error ? err : new Error(String(err))),
      { binary: true }
    );
  });

  tex.dispose();
  mat.dispose();
  for (const g of disposables) g.dispose();

  return glbBuffer;
}
