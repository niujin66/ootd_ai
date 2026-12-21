import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";

export type StudioBackdrop = "gallery" | "mist" | "obsidian";
export type CameraPreset = "full" | "upper" | "side" | "back";

export interface FitOffset {
  y: number;
  z: number;
  scale: number;
}

export interface LayerMeshSpec {
  key: string;
  url: string;
  headers?: Record<string, string>;
  fitOffset?: FitOffset;
  normalizePerson?: boolean;
}

interface BackdropConfig {
  gradCenter: string;
  gradEdge: string;
  shadowOpacity: number;
  contactAlpha: number;
  exposure: number;
  keyIntensity: number;
  fillIntensity: number;
  rimIntensity: number;
  ambientIntensity: number;
}

const BACKDROP_CONFIGS: Record<StudioBackdrop, BackdropConfig> = {
  gallery: {
    gradCenter: "#faf9f6",
    gradEdge: "#eae5dc",
    shadowOpacity: 0.11,
    contactAlpha: 0.2,
    exposure: 1.05,
    keyIntensity: 2.15,
    fillIntensity: 1.35,
    rimIntensity: 1.25,
    ambientIntensity: 0.72,
  },
  mist: {
    gradCenter: "#f1f3f6",
    gradEdge: "#dfe3e9",
    shadowOpacity: 0.13,
    contactAlpha: 0.22,
    exposure: 1.04,
    keyIntensity: 2.1,
    fillIntensity: 1.3,
    rimIntensity: 1.35,
    ambientIntensity: 0.68,
  },
  obsidian: {
    gradCenter: "#23252a",
    gradEdge: "#101114",
    shadowOpacity: 0.32,
    contactAlpha: 0.3,
    exposure: 1.12,
    keyIntensity: 2.35,
    fillIntensity: 1.05,
    rimIntensity: 2.1,
    ambientIntensity: 0.55,
  },
};

function createContactShadowTexture(): THREE.CanvasTexture {
  const size = 256;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d")!;
  const half = size / 2;
  const grad = ctx.createRadialGradient(half, half, 4, half, half, half);
  grad.addColorStop(0, "rgba(20, 18, 15, 0.92)");
  grad.addColorStop(0.42, "rgba(20, 18, 15, 0.42)");
  grad.addColorStop(0.76, "rgba(20, 18, 15, 0.1)");
  grad.addColorStop(1, "rgba(20, 18, 15, 0)");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, size, size);
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

interface ThumbRig {
  renderer: THREE.WebGLRenderer;
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  pmrem: THREE.PMREMGenerator;
  envRT: THREE.WebGLRenderTarget;
  root: THREE.Group;
}

export class OotdStageViewer {
  private readonly container: HTMLElement;
  private readonly renderer: THREE.WebGLRenderer;
  private readonly scene: THREE.Scene;
  private readonly camera: THREE.PerspectiveCamera;
  private readonly controls: OrbitControls;
  private readonly gltfLoader = new GLTFLoader();
  private readonly pmrem: THREE.PMREMGenerator;
  private readonly envRT: THREE.WebGLRenderTarget;

  private readonly outfitRoot = new THREE.Group();
  private readonly shadowFloor: THREE.Mesh;
  private readonly shadowFloorMat: THREE.ShadowMaterial;
  private readonly contactDisc: THREE.Mesh;
  private readonly contactDiscMat: THREE.MeshBasicMaterial;
  private readonly contactTexture: THREE.CanvasTexture;

  private readonly ambientLight: THREE.HemisphereLight;
  private readonly keyLight: THREE.DirectionalLight;
  private readonly fillLight: THREE.DirectionalLight;
  private readonly rimLight: THREE.DirectionalLight;

  private static readonly MAX_CACHED_MODELS = 16;

  private readonly cache = new Map<string, Promise<THREE.Group>>();
  private readonly bufferCache = new Map<string, ArrayBuffer>();
  private readonly thumbCache = new Map<string, string>();
  private activeKeepUrls = new Set<string>();
  private thumbQueue: Promise<unknown> = Promise.resolve();
  private thumbRig: ThumbRig | null = null;

  private mountedByKey = new Map<string, THREE.Object3D>();
  private activePersonKey = "";
  private currentBackdrop: StudioBackdrop = "gallery";
  private currentPreset: CameraPreset = "full";
  private loadSeq = 0;
  private swapPulse = 1;
  private firstInteractFired = false;
  private firstInteractCb: (() => void) | null = null;

  private personHeight = 1.72;
  private personCentered = false;
  private cameraTween: {
    targetPos: THREE.Vector3;
    targetLook: THREE.Vector3;
    active: boolean;
  } | null = null;
  private rafId = 0;
  private resizeObserver: ResizeObserver;
  private disposed = false;
  private needsRender = true;

  private markDirty(): void {
    this.needsRender = true;
  }

  constructor(container: HTMLElement) {
    this.container = container;

    this.renderer = new THREE.WebGLRenderer({
      antialias: true,
      alpha: true,
      preserveDrawingBuffer: true,
      powerPreference: "high-performance",
    });
    this.renderer.setClearColor(0x000000, 0);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.domElement.style.display = "block";
    this.renderer.domElement.style.width = "100%";
    this.renderer.domElement.style.height = "100%";
    this.container.appendChild(this.renderer.domElement);

    this.scene = new THREE.Scene();
    this.scene.background = null;
    this.pmrem = new THREE.PMREMGenerator(this.renderer);
    this.envRT = this.pmrem.fromScene(new RoomEnvironment(), 0.04);
    this.scene.environment = this.envRT.texture;

    const w = Math.max(container.clientWidth, 320);
    const h = Math.max(container.clientHeight, 320);
    this.camera = new THREE.PerspectiveCamera(34, w / h, 0.08, 40);
    this.camera.position.set(0.24, 1.02, 3.4);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.06;
    this.controls.enablePan = false;
    this.controls.minDistance = 1.15;
    this.controls.maxDistance = 5.0;
    this.controls.minPolarAngle = 0.25;
    this.controls.maxPolarAngle = Math.PI * 0.56;
    this.controls.autoRotate = false;
    this.controls.autoRotateSpeed = 0.65;
    this.controls.target.set(0, 0.88, 0);
    this.controls.addEventListener("start", () => {
      this.markDirty();
      if (this.cameraTween) this.cameraTween.active = false;
      if (!this.firstInteractFired) {
        this.firstInteractFired = true;
        this.firstInteractCb?.();
      }
    });
    this.controls.addEventListener("change", () => this.markDirty());

    // 三点影棚布光：柔和主暖光 + 明亮漫射补光 + 轮廓逆光
    this.ambientLight = new THREE.HemisphereLight(0xfcfbf9, 0xd8d3ca, 0.72);
    this.scene.add(this.ambientLight);

    this.keyLight = new THREE.DirectionalLight(0xfffaf2, 2.15);
    this.keyLight.position.set(1.85, 3.3, 2.5);
    this.keyLight.castShadow = true;
    this.keyLight.shadow.mapSize.set(2048, 2048);
    this.keyLight.shadow.radius = 6;
    this.keyLight.shadow.bias = -0.0004;
    this.keyLight.shadow.camera.near = 0.5;
    this.keyLight.shadow.camera.far = 9.5;
    const d = 1.45;
    this.keyLight.shadow.camera.left = -d;
    this.keyLight.shadow.camera.right = d;
    this.keyLight.shadow.camera.top = 2.1;
    this.keyLight.shadow.camera.bottom = -0.35;
    this.scene.add(this.keyLight);

    this.fillLight = new THREE.DirectionalLight(0xeef2fa, 1.35);
    this.fillLight.position.set(-2.3, 1.7, 1.8);
    this.scene.add(this.fillLight);

    this.rimLight = new THREE.DirectionalLight(0xf7f9ff, 1.25);
    this.rimLight.position.set(-1.3, 2.35, -2.3);
    this.scene.add(this.rimLight);

    // 透明影棚地面：接收柔影平面 + 脚底径向渐变接触阴影
    const shadowGeo = new THREE.PlaneGeometry(14, 14);
    shadowGeo.rotateX(-Math.PI / 2);
    this.shadowFloorMat = new THREE.ShadowMaterial({ opacity: 0.11 });
    this.shadowFloor = new THREE.Mesh(shadowGeo, this.shadowFloorMat);
    this.shadowFloor.position.y = 0;
    this.shadowFloor.receiveShadow = true;
    this.scene.add(this.shadowFloor);

    this.contactTexture = createContactShadowTexture();
    const contactGeo = new THREE.CircleGeometry(0.68, 48);
    contactGeo.rotateX(-Math.PI / 2);
    this.contactDiscMat = new THREE.MeshBasicMaterial({
      map: this.contactTexture,
      transparent: true,
      opacity: 0.2,
      depthWrite: false,
    });
    this.contactDisc = new THREE.Mesh(contactGeo, this.contactDiscMat);
    this.contactDisc.position.y = 0.001;
    this.scene.add(this.contactDisc);

    this.scene.add(this.outfitRoot);
    this.setBackdrop("gallery");
    this.resize();

    this.resizeObserver = new ResizeObserver(() => this.resize());
    this.resizeObserver.observe(this.container);
    this.animate();
  }

  public onFirstInteract(cb: () => void): void {
    this.firstInteractCb = cb;
    if (this.firstInteractFired) cb();
  }

  public setBackdrop(mode: StudioBackdrop): void {
    this.currentBackdrop = mode;
    const cfg = BACKDROP_CONFIGS[mode];
    this.renderer.toneMappingExposure = cfg.exposure;
    this.keyLight.intensity = cfg.keyIntensity;
    this.fillLight.intensity = cfg.fillIntensity;
    this.rimLight.intensity = cfg.rimIntensity;
    this.ambientLight.intensity = cfg.ambientIntensity;
    this.shadowFloorMat.opacity = cfg.shadowOpacity;
    this.contactDiscMat.opacity = cfg.contactAlpha;
    if (mode === "obsidian") {
      this.ambientLight.groundColor.setHex(0x20242c);
    } else {
      this.ambientLight.groundColor.setHex(0xd8d3ca);
    }
    this.markDirty();
  }

  public setAutoRotate(enabled: boolean): void {
    this.controls.autoRotate = enabled;
    this.markDirty();
  }

  public focusCamera(preset: CameraPreset, instant = false): void {
    this.currentPreset = preset;
    const h = this.personHeight || 1.72;
    const midY = h * 0.5;
    const upperY = h * 0.74;
    const compactHeight = this.container.clientHeight > 0 && this.container.clientHeight < 480;
    const fullDist = compactHeight ? 4.35 : this.camera.aspect < 0.88 ? 3.85 : 3.45;
    let targetPos: THREE.Vector3;
    let targetLook: THREE.Vector3;

    switch (preset) {
      case "upper":
        targetLook = new THREE.Vector3(0, upperY, 0);
        targetPos = new THREE.Vector3(0.28, upperY + 0.06, 1.55);
        break;
      case "side":
        targetLook = new THREE.Vector3(0, midY, 0);
        targetPos = new THREE.Vector3(fullDist * 0.92, midY + 0.14, 0.55);
        break;
      case "back":
        targetLook = new THREE.Vector3(0, midY, 0);
        targetPos = new THREE.Vector3(-0.22, midY + 0.14, -fullDist);
        break;
      case "full":
      default:
        targetLook = new THREE.Vector3(0, midY, 0);
        targetPos = new THREE.Vector3(0.26, midY + 0.14, fullDist);
        break;
    }

    const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
    if (instant || reducedMotion) {
      this.camera.position.copy(targetPos);
      this.controls.target.copy(targetLook);
      this.controls.update();
      this.cameraTween = null;
      this.markDirty();
      return;
    }
    this.cameraTween = { targetPos, targetLook, active: true };
    this.markDirty();
  }

  public prefetchModels(specs: LayerMeshSpec[]): void {
    for (const s of specs) {
      void this.loadCachedModel(s.url, s.headers).catch(() => undefined);
    }
  }

  public registerMemoryGlb(cacheUrlKey: string, buffer: ArrayBuffer): void {
    this.bufferCache.set(cacheUrlKey, buffer);
    this.cache.delete(`${cacheUrlKey}::`);
  }

  public async getLoadedTemplate(url: string, headers?: Record<string, string>): Promise<THREE.Group> {
    return this.loadCachedModel(url, headers);
  }

  private applyLayerFitOffset(obj: THREE.Object3D, fitOffset?: FitOffset): void {
    obj.position.set(0, 0, 0);
    obj.scale.setScalar(1);
    obj.updateMatrixWorld(true);
    if (!fitOffset) return;
    if (Math.abs(fitOffset.y) < 1e-4 && Math.abs(fitOffset.z) < 1e-4 && Math.abs(fitOffset.scale - 1) < 1e-4) {
      return;
    }
    const box = new THREE.Box3().setFromObject(obj);
    if (box.isEmpty()) return;
    const center = box.getCenter(new THREE.Vector3());
    const s = Math.max(0.55, Math.min(1.6, fitOffset.scale));
    obj.scale.setScalar(s);
    obj.position.set(
      center.x * (1 - s),
      center.y * (1 - s) + fitOffset.y,
      center.z * (1 - s) + fitOffset.z
    );
    obj.updateMatrixWorld(true);
  }

  public updateLayerFitOffset(key: string, fitOffset: FitOffset): void {
    const obj = this.mountedByKey.get(key);
    if (!obj) return;
    this.applyLayerFitOffset(obj, fitOffset);
    this.renderer.render(this.scene, this.camera);
  }

  public async setOutfitLayers(specs: LayerMeshSpec[], personKey = "person-001"): Promise<void> {
    const seq = ++this.loadSeq;
    const loadedEntries = await Promise.all(
      specs.map(async (spec) => {
        const template = await this.loadCachedModel(spec.url, spec.headers);
        const clone = template.clone(true);
        return { key: spec.key, obj: clone, spec };
      })
    );

    if (this.disposed || seq !== this.loadSeq) {
      return;
    }

    const personEntry = loadedEntries.find((item) => item.key === personKey);
    const personObj = personEntry?.obj;
    const personChanged = this.activePersonKey !== personKey;
    if (personObj && (personChanged || !this.personCentered)) {
      this.activePersonKey = personKey;
      personObj.updateMatrixWorld(true);
      const box = new THREE.Box3().setFromObject(personObj);
      if (!box.isEmpty()) {
        let scaleFactor = 1;
        if (personEntry.spec.normalizePerson) {
          const rawHeight = Math.max(box.max.y - box.min.y, 0.01);
          scaleFactor = 1.7 / rawHeight;
          personObj.scale.setScalar(scaleFactor);
          personObj.updateMatrixWorld(true);
        }
        const normedBox = new THREE.Box3().setFromObject(personObj);
        const cx = (normedBox.min.x + normedBox.max.x) * 0.5;
        const cz = (normedBox.min.z + normedBox.max.z) * 0.5;
        this.outfitRoot.position.set(-cx, -normedBox.min.y, -cz);
        this.personHeight = Math.max(normedBox.max.y - normedBox.min.y, 1.2);
        this.personCentered = true;
        this.focusCamera("full");
      }
    }

    // 原子替换已挂载图层，同步应用自定义成衣贴合微调与人台缩放
    for (const prev of this.mountedByKey.values()) {
      this.outfitRoot.remove(prev);
    }
    const nextMap = new Map<string, THREE.Object3D>();
    for (const entry of loadedEntries) {
      if (entry.key !== personKey) {
        this.applyLayerFitOffset(entry.obj, entry.spec.fitOffset);
      }
      this.outfitRoot.add(entry.obj);
      nextMap.set(entry.key, entry.obj);
    }
    const firstMount = !personChanged;
    this.mountedByKey = nextMap;

    const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
    if (!firstMount && !reducedMotion) {
      this.swapPulse = 0.988;
      this.outfitRoot.scale.setScalar(this.swapPulse);
    } else {
      this.swapPulse = 1;
      this.outfitRoot.scale.setScalar(1);
    }

    this.renderer.render(this.scene, this.camera);
    this.needsRender = this.swapPulse < 0.9995;
  }

  public captureTransparentStageCanvas(): HTMLCanvasElement {
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
    return this.renderer.domElement;
  }

  public captureSnapshotDataUrl(): string {
    const srcCanvas = this.captureTransparentStageCanvas();
    const out = document.createElement("canvas");
    out.width = srcCanvas.width;
    out.height = srcCanvas.height;
    const ctx = out.getContext("2d");
    if (!ctx) return srcCanvas.toDataURL("image/png");

    const cfg = BACKDROP_CONFIGS[this.currentBackdrop];
    const cx = out.width * 0.5;
    const cy = out.height * 0.44;
    const rad = Math.max(out.width, out.height) * 0.72;
    const grad = ctx.createRadialGradient(cx, cy, rad * 0.08, cx, cy, rad);
    grad.addColorStop(0, cfg.gradCenter);
    grad.addColorStop(1, cfg.gradEdge);
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, out.width, out.height);
    ctx.drawImage(srcCanvas, 0, 0);
    return out.toDataURL("image/png");
  }

  /**
   * 离屏棚拍单件成衣抠图（复用单实例 WebGLRenderer + 内存缓存）
   */
  public renderGarmentThumbnail(url: string, headers?: Record<string, string>): Promise<string> {
    const cacheKey = `${url}::${headers?.Authorization ?? ""}`;
    const existing = this.thumbCache.get(cacheKey);
    if (existing) {
      return Promise.resolve(existing);
    }

    const task = this.thumbQueue.then(async () => {
      if (this.disposed) return "";
      const hit = this.thumbCache.get(cacheKey);
      if (hit) return hit;

      const template = await this.loadCachedModel(url, headers);
      if (this.disposed) return "";

      const rig = this.ensureThumbRig();
      const clone = template.clone(true);
      const clonedMaterials: THREE.Material[] = [];

      clone.traverse((child) => {
        if (child instanceof THREE.Mesh) {
          child.castShadow = false;
          child.receiveShadow = false;
          if (Array.isArray(child.material)) {
            child.material = child.material.map((m) => {
              const copy = m.clone();
              copy.side = THREE.DoubleSide;
              clonedMaterials.push(copy);
              return copy;
            });
          } else if (child.material) {
            const copy = child.material.clone();
            copy.side = THREE.DoubleSide;
            clonedMaterials.push(copy);
            child.material = copy;
          }
        }
      });

      clone.updateMatrixWorld(true);
      const box = new THREE.Box3().setFromObject(clone);
      if (box.isEmpty()) return "";

      const center = box.getCenter(new THREE.Vector3());
      const size = box.getSize(new THREE.Vector3());
      clone.position.sub(center);
      clone.updateMatrixWorld(true);

      rig.root.clear();
      rig.root.add(clone);

      const fovRad = THREE.MathUtils.degToRad(rig.camera.fov);
      const aspect = rig.camera.aspect;
      const fitHeightDist = (size.y * 0.5) / Math.tan(fovRad * 0.5);
      const fitWidthDist = (size.x * 0.5) / (Math.tan(fovRad * 0.5) * aspect);
      const padding = 1.24;
      const dist = Math.max(fitHeightDist, fitWidthDist) * padding + size.z * 0.5;

      rig.camera.position.set(dist * 0.14, size.y * 0.03, dist);
      rig.camera.lookAt(0, 0, 0);
      rig.camera.updateProjectionMatrix();

      rig.renderer.clear();
      rig.renderer.render(rig.scene, rig.camera);
      const dataUrl = rig.renderer.domElement.toDataURL("image/png");

      rig.root.clear();
      for (const m of clonedMaterials) {
        m.dispose();
      }
      this.thumbCache.set(cacheKey, dataUrl);
      return dataUrl;
    });

    this.thumbQueue = task.catch(() => undefined);
    return task;
  }

  public async generateAllThumbnails(
    specs: LayerMeshSpec[],
    onThumb: (key: string, dataUrl: string) => void
  ): Promise<void> {
    for (const s of specs) {
      if (this.disposed) return;
      try {
        const dataUrl = await this.renderGarmentThumbnail(s.url, s.headers);
        if (!this.disposed && dataUrl) {
          onThumb(s.key, dataUrl);
        }
      } catch {
        // 单件缩略图失败不影响主 3D 试衣舞台
      }
    }
  }

  private ensureThumbRig(): ThumbRig {
    if (this.thumbRig) return this.thumbRig;
    const width = 320;
    const height = 360;
    const renderer = new THREE.WebGLRenderer({
      antialias: true,
      alpha: true,
      preserveDrawingBuffer: true,
      powerPreference: "high-performance",
    });
    renderer.setPixelRatio(1);
    renderer.setSize(width, height, false);
    renderer.setClearColor(0x000000, 0);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.08;

    const scene = new THREE.Scene();
    const pmrem = new THREE.PMREMGenerator(renderer);
    const envRT = pmrem.fromScene(new RoomEnvironment(), 0.04);
    scene.environment = envRT.texture;

    const hemi = new THREE.HemisphereLight(0xffffff, 0xd4cfc5, 0.85);
    scene.add(hemi);

    const key = new THREE.DirectionalLight(0xfffaf2, 2.1);
    key.position.set(1.6, 2.4, 2.6);
    scene.add(key);

    const fill = new THREE.DirectionalLight(0xeef3fb, 1.35);
    fill.position.set(-2.0, 1.4, 1.8);
    scene.add(fill);

    const rim = new THREE.DirectionalLight(0xf6f9ff, 1.15);
    rim.position.set(-1.1, 1.9, -2.2);
    scene.add(rim);

    const camera = new THREE.PerspectiveCamera(28, width / height, 0.05, 20);
    const root = new THREE.Group();
    scene.add(root);

    this.thumbRig = { renderer, scene, camera, pmrem, envRT, root };
    return this.thumbRig;
  }

  public evictUnusedModels(keepUrls: Set<string>): void {
    this.activeKeepUrls = new Set(keepUrls);
    for (const [cacheKey, promise] of this.cache.entries()) {
      const url = cacheKey.split("::")[0];
      if (!keepUrls.has(url)) {
        this.cache.delete(cacheKey);
        this.bufferCache.delete(url);
        void promise.then((root) => this.disposeObject3D(root)).catch(() => undefined);
      }
    }
    for (const [key] of this.thumbCache.entries()) {
      if (!keepUrls.has(key)) {
        this.thumbCache.delete(key);
      }
    }
  }

  private disposeObject3D(root: THREE.Object3D): void {
    root.traverse((child) => {
      if (!(child instanceof THREE.Mesh)) return;
      child.geometry?.dispose();
      const mats = Array.isArray(child.material) ? child.material : [child.material];
      for (const mat of mats) {
        if (!mat) continue;
        if (mat instanceof THREE.MeshStandardMaterial) {
          mat.map?.dispose();
          mat.normalMap?.dispose();
          mat.roughnessMap?.dispose();
          mat.metalnessMap?.dispose();
          mat.aoMap?.dispose();
        }
        mat.dispose();
      }
    });
  }

  private tuneLoadedMaterial(mat: THREE.Material): void {
    const maxAniso = Math.min(16, Math.max(1, this.renderer.capabilities.getMaxAnisotropy()));
    mat.side = THREE.DoubleSide;
    if (mat instanceof THREE.MeshStandardMaterial) {
      for (const tex of [mat.map, mat.normalMap, mat.roughnessMap]) {
        if (!tex) continue;
        tex.anisotropy = maxAniso;
        tex.generateMipmaps = true;
        tex.minFilter = THREE.LinearMipmapLinearFilter;
        tex.magFilter = THREE.LinearFilter;
        tex.needsUpdate = true;
      }
      if (mat.normalMap) {
        mat.normalScale.set(1.05, 1.05);
      }
      // 防止皮肤与棉质织物在影棚环境光下出现塑料反光或曝光冲白
      mat.roughness = Math.max(mat.roughness ?? 0.8, 0.68);
      mat.metalness = Math.min(mat.metalness ?? 0, 0.08);
      mat.envMapIntensity = 0.62;
    }
  }

  private loadCachedModel(url: string, headers?: Record<string, string>): Promise<THREE.Group> {
    const cacheKey = `${url}::${headers?.Authorization ?? ""}`;
    const cached = this.cache.get(cacheKey);
    if (cached) {
      // 刷新 LRU 顺序
      this.cache.delete(cacheKey);
      this.cache.set(cacheKey, cached);
      return cached;
    }

    const promise = (async () => {
      let buffer = this.bufferCache.get(url);
      if (!buffer) {
        const resp = await fetch(url, { headers });
        if (!resp.ok) {
          throw new Error(`模型下载失败（HTTP ${resp.status}）`);
        }
        buffer = await resp.arrayBuffer();
      }
      const gltf = await this.gltfLoader.parseAsync(buffer, "");
      const root = gltf.scene;
      root.traverse((child) => {
        if (child instanceof THREE.Mesh) {
          child.castShadow = true;
          child.receiveShadow = true;
          if (Array.isArray(child.material)) {
            child.material.forEach((m) => this.tuneLoadedMaterial(m));
          } else if (child.material) {
            this.tuneLoadedMaterial(child.material);
          }
        }
      });
      return root;
    })().catch((err) => {
      this.cache.delete(cacheKey);
      throw err;
    });

    this.cache.set(cacheKey, promise);
    if (this.cache.size > OotdStageViewer.MAX_CACHED_MODELS) {
      for (const [oldKey, oldPromise] of this.cache.entries()) {
        if (this.cache.size <= OotdStageViewer.MAX_CACHED_MODELS) break;
        const oldUrl = oldKey.split("::")[0];
        if (oldKey === cacheKey || this.activeKeepUrls.has(oldUrl)) continue;
        this.cache.delete(oldKey);
        this.bufferCache.delete(oldUrl);
        void oldPromise.then((root) => this.disposeObject3D(root)).catch(() => undefined);
      }
    }
    return promise;
  }

  public resize(): void {
    const w = Math.max(this.container.clientWidth, 1);
    const h = Math.max(this.container.clientHeight, 1);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(w, h, false);
    if (this.personCentered && this.currentPreset === "full") {
      this.focusCamera("full", true);
    }
    this.markDirty();
  }

  private animate = (): void => {
    if (this.disposed) return;
    this.rafId = requestAnimationFrame(this.animate);
    let active = this.needsRender || this.controls.autoRotate;
    if (this.cameraTween?.active) {
      active = true;
      this.camera.position.lerp(this.cameraTween.targetPos, 0.14);
      this.controls.target.lerp(this.cameraTween.targetLook, 0.14);
      if (
        this.camera.position.distanceTo(this.cameraTween.targetPos) < 0.008 &&
        this.controls.target.distanceTo(this.cameraTween.targetLook) < 0.008
      ) {
        this.camera.position.copy(this.cameraTween.targetPos);
        this.controls.target.copy(this.cameraTween.targetLook);
        this.cameraTween.active = false;
      }
    }
    if (this.swapPulse < 0.9995) {
      active = true;
      this.swapPulse += (1 - this.swapPulse) * 0.24;
      if (1 - this.swapPulse < 0.0005) this.swapPulse = 1;
      this.outfitRoot.scale.setScalar(this.swapPulse);
    }
    if (!active) return;
    const moved = this.controls.update();
    this.renderer.render(this.scene, this.camera);
    this.needsRender = Boolean(moved);
  };

  public dispose(): void {
    this.disposed = true;
    cancelAnimationFrame(this.rafId);
    this.resizeObserver.disconnect();
    this.controls.dispose();
    this.contactTexture.dispose();
    this.envRT.dispose();
    this.pmrem.dispose();
    this.renderer.dispose();
    this.renderer.domElement.remove();
    if (this.thumbRig) {
      this.thumbRig.envRT.dispose();
      this.thumbRig.pmrem.dispose();
      this.thumbRig.renderer.dispose();
      this.thumbRig = null;
    }
  }
}
