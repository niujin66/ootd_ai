/**
 * 衣序 · OOTD — Web 端破框第 0 帧真 3D 悬浮细看模块：
 * - 彻底移除假雕塑回退与 2D 纸片半空跳变：仅渲染真实 `.glb` 模型，第 0 帧直接真 3D 破框弹出；
 * - 支持视口 `IntersectionObserver` 预热与 `pointerdown` 按下抢跑；
 * - 若远端 `.glb` 点击瞬间尚未就绪，衣服留在原卡片内轻压 `0.97×` 并扫过边框柔光蓄力，就绪刹那直接真 3D 飞出；
 * - 弹出时底层页面同步微退（`scale 1.0 → 0.97`）并淡入 `44%` 半透明黑幕；
 * - 严格遵守「点击衣物外任意处或按 Esc 仅收回当前成衣，绝不连弹另一件」。
 */

import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";

export type FloatingStageState = "IDLE" | "PREPARING" | "BREAKING_OUT" | "FLOATING" | "RETURNING";

export interface FloatingGarmentItem {
  id: string;
  assetId: string;
  title: string;
  subtitle?: string;
  slot: string;
  image2d?: string;
  glbUrl?: string | null;
  glbBuffer?: ArrayBuffer | null;
  headers?: Record<string, string>;
  primaryColor?: string;
  accentColor?: string;
}

export interface FloatingStageStateEvent {
  state: FloatingStageState;
  item: FloatingGarmentItem | null;
  sourceLabel: string | null;
}

export interface FloatingGarmentStageOptions {
  /** 默认启用 44% 半透明黑色背景幕布（无弹窗边框，同步淡入淡出）。 */
  enableBlackScrim?: boolean;
  /** 默认启用「点击衣物外仅收回当前成衣，绝不连弹另一件衣服」。 */
  dismissOnlyOnOutsideTap?: boolean;
  /** 底层需要同步微退缩放（1.0 → 0.97）的容器元素，默认查找 `#app`。 */
  backdropElement?: HTMLElement | null;
  onStateChange?: (event: FloatingStageStateEvent) => void;
  onTryOnRequest?: (item: FloatingGarmentItem) => void;
  onLoadError?: (message: string) => void;
}

interface CachedTemplate {
  template: THREE.Group | null;
  sourceLabel: string;
  loadingPromise?: Promise<THREE.Group | null>;
  failed?: boolean;
  lastUsedAt: number;
}

interface PreparingTicket {
  token: number;
  item: FloatingGarmentItem;
  originEl: HTMLElement;
  cardEl: HTMLElement | null;
}

interface FloatingActor {
  item: FloatingGarmentItem;
  originEl: HTMLElement;
  group: THREE.Group;
  modelRoot: THREE.Group;
  materials: THREE.Material[];
  shadowMesh: THREE.Mesh<THREE.PlaneGeometry, THREE.MeshBasicMaterial>;
  aspect: number;
  sideSign: number;
  mode: "BREAKING_OUT" | "FLOATING" | "RETURNING";
  elapsed: number;
  duration: number;
  startPos: THREE.Vector3;
  startScale: number;
  startRot: THREE.Euler;
  endRot: THREE.Euler;
  targetPos: THREE.Vector3;
  targetScale: number;
  hoverBlend: number;
  hoverPhase: number;
  dragYaw: number;
  dragPitch: number;
  targetDragYaw: number;
  targetDragPitch: number;
  parallaxYaw: number;
  parallaxPitch: number;
}

const MAX_CACHED_TEMPLATES = 12;
const BACKDROP_MIN_SCALE = 0.97;
const START_SIDE_YAW_DEG = 62;
const BREATH_TIME_SCALE = 0.85;

function normalizeModelToUnitHeight(root: THREE.Object3D): THREE.Group {
  const wrapper = new THREE.Group();
  wrapper.add(root);
  root.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(root);
  const size = new THREE.Vector3();
  const center = new THREE.Vector3();
  box.getSize(size);
  box.getCenter(center);
  const maxY = Math.max(size.y, 0.001);
  const scale = 1.0 / maxY;
  root.scale.multiplyScalar(scale);
  root.position.sub(center.multiplyScalar(scale));
  wrapper.userData.aspectRatio = THREE.MathUtils.clamp(size.x / maxY, 0.48, 1.05);
  return wrapper;
}

function disposeObjectTree(root: THREE.Object3D): void {
  root.traverse((node) => {
    const mesh = node as THREE.Mesh;
    if (!mesh.isMesh) return;
    mesh.geometry?.dispose();
    const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
    for (const mat of mats) {
      if (!mat) continue;
      for (const value of Object.values(mat)) {
        if (value instanceof THREE.Texture) {
          value.dispose();
        }
      }
      mat.dispose();
    }
  });
}

export class FloatingGarmentStage {
  private readonly scrimEl: HTMLDivElement;
  private readonly canvas: HTMLCanvasElement;
  private readonly dockEl: HTMLDivElement;
  private readonly dockTitleEl: HTMLElement;
  private readonly dockHintEl: HTMLElement;
  private readonly dockTryOnBtn: HTMLButtonElement;
  private readonly dockCloseBtn: HTMLButtonElement;
  private readonly backdropEl: HTMLElement | null;

  private readonly enableBlackScrim: boolean;
  private readonly dismissOnlyOnOutsideTap: boolean;
  private readonly onStateChange?: (event: FloatingStageStateEvent) => void;
  private readonly onTryOnRequest?: (item: FloatingGarmentItem) => void;
  private readonly onLoadError?: (message: string) => void;

  private state: FloatingStageState = "IDLE";
  private activeActor: FloatingActor | null = null;
  private preparingTicket: PreparingTicket | null = null;
  private prepareSeq = 0;
  private returningActors: FloatingActor[] = [];
  private modelCache = new Map<string, CachedTemplate>();
  private loader = new GLTFLoader();
  private preloadObserver: IntersectionObserver | null = null;
  private observedItems = new WeakMap<Element, FloatingGarmentItem>();

  private reducedMotionQuery: MediaQueryList;
  private reducedMotion: boolean;
  private motionPaused = false;

  private pointerNdc = new THREE.Vector2(99, 99);
  private pointerNorm = { x: 0, y: 0 };
  private isMeshHovered = false;
  private isDragging = false;
  private dragPointerId: number | null = null;
  private dragStart = { x: 0, y: 0 };
  private dragMoved = false;
  private lastDragTimestamp = 0;
  private lastHitKey = "";

  private raycaster = new THREE.Raycaster();
  private rafId = 0;
  private lastFrameTime = performance.now();
  private clockTime = 0;

  private renderer!: THREE.WebGLRenderer;
  private scene!: THREE.Scene;
  private camera!: THREE.PerspectiveCamera;
  private pmrem!: THREE.PMREMGenerator;
  private envRT!: THREE.WebGLRenderTarget;
  private shadowTexture!: THREE.CanvasTexture;

  constructor(options: FloatingGarmentStageOptions = {}) {
    this.enableBlackScrim = options.enableBlackScrim ?? true;
    this.dismissOnlyOnOutsideTap = options.dismissOnlyOnOutsideTap ?? true;
    this.backdropEl = options.backdropElement ?? document.getElementById("app");
    this.onStateChange = options.onStateChange;
    this.onTryOnRequest = options.onTryOnRequest;
    this.onLoadError = options.onLoadError;

    this.reducedMotionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    this.reducedMotion = this.reducedMotionQuery.matches;

    // 0. 44% 半透明黑幕层（弹出时拦截底层宫格所有点击与滚动；点衣物外仅收回，绝不连弹）
    this.scrimEl = document.createElement("div");
    this.scrimEl.className = "floating-garment-scrim";
    this.scrimEl.setAttribute("aria-hidden", "true");
    this.scrimEl.style.opacity = "0";
    document.body.appendChild(this.scrimEl);

    this.scrimEl.addEventListener("click", (e) => {
      e.stopPropagation();
      e.preventDefault();
      if (this.wasRecentMeshDrag()) return;
      this.close();
    });
    this.scrimEl.addEventListener(
      "wheel",
      (e) => {
        if (this.activeActor) e.preventDefault();
      },
      { passive: false }
    );

    // 1. 全屏透明 WebGL 浮层（仅命中 3D 成衣网格时接管拖拽旋转）
    this.canvas = document.createElement("canvas");
    this.canvas.className = "floating-garment-canvas";
    this.canvas.setAttribute("aria-hidden", "true");
    document.body.appendChild(this.canvas);

    // 2. 底部极轻 60% 雾面玻璃操作条
    this.dockEl = document.createElement("div");
    this.dockEl.className = "floating-inspect-dock";
    this.dockEl.hidden = true;
    this.dockEl.innerHTML = `
      <div class="floating-dock-meta">
        <strong class="floating-dock-title"></strong>
        <span class="floating-dock-hint">拖动转着看 · 点空白放回</span>
      </div>
      <div class="floating-dock-actions">
        <button type="button" class="btn btn-outline floating-dock-close">放回</button>
        <button type="button" class="btn btn-ink-pill floating-dock-tryon">上台试穿</button>
      </div>
    `;
    this.dockTitleEl = this.dockEl.querySelector(".floating-dock-title")!;
    this.dockHintEl = this.dockEl.querySelector(".floating-dock-hint")!;
    this.dockTryOnBtn = this.dockEl.querySelector<HTMLButtonElement>(".floating-dock-tryon")!;
    this.dockCloseBtn = this.dockEl.querySelector<HTMLButtonElement>(".floating-dock-close")!;
    document.body.appendChild(this.dockEl);

    this.dockCloseBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      this.close();
    });
    this.dockTryOnBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      const item = this.activeActor?.item;
      if (item && this.onTryOnRequest) {
        this.onTryOnRequest(item);
      }
      this.close();
    });

    if ("IntersectionObserver" in window) {
      this.preloadObserver = new IntersectionObserver(
        (entries) => {
          for (const entry of entries) {
            if (!entry.isIntersecting) continue;
            const item = this.observedItems.get(entry.target);
            if (item) {
              this.preloadItem(item);
              this.preloadObserver?.unobserve(entry.target);
            }
          }
        },
        { rootMargin: "120px 0px" }
      );
    }

    this.initRendererAndScene();
    this.bindEvents();
    this.rafId = requestAnimationFrame(this.loop);
  }

  private initRendererAndScene(): void {
    const w = window.innerWidth;
    const h = Math.max(window.innerHeight, 1);

    this.renderer = new THREE.WebGLRenderer({
      canvas: this.canvas,
      alpha: true,
      antialias: true,
      powerPreference: "high-performance",
    });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setSize(w, h, false);
    this.renderer.setClearColor(0x000000, 0);
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.08;

    this.scene = new THREE.Scene();

    this.camera = new THREE.PerspectiveCamera(34, w / h, 0.1, 40);
    this.camera.position.set(0, 0, 5.2);
    this.camera.lookAt(0, 0, 0);

    this.pmrem = new THREE.PMREMGenerator(this.renderer);
    this.envRT = this.pmrem.fromScene(new RoomEnvironment(), 0.04);
    this.scene.environment = this.envRT.texture;
    this.scene.environmentIntensity = 0.72;

    const keyLight = new THREE.DirectionalLight(0xfff9f1, 1.85);
    keyLight.position.set(2.4, 3.2, 4.0);
    this.scene.add(keyLight);

    const coolFill = new THREE.DirectionalLight(0xd8e8ff, 0.92);
    coolFill.position.set(-3.2, 0.8, 2.6);
    this.scene.add(coolFill);

    const rimLight = new THREE.DirectionalLight(0xffffff, 1.25);
    rimLight.position.set(-1.6, 2.2, -3.4);
    this.scene.add(rimLight);

    const hemi = new THREE.HemisphereLight(0xffffff, 0xd8d4cc, 0.42);
    this.scene.add(hemi);

    this.shadowTexture = this.createSoftShadowTexture();
  }

  private createSoftShadowTexture(): THREE.CanvasTexture {
    const c = document.createElement("canvas");
    c.width = 256;
    c.height = 128;
    const ctx = c.getContext("2d")!;
    ctx.save();
    ctx.scale(1, 0.5);
    const grad = ctx.createRadialGradient(128, 128, 8, 128, 128, 120);
    grad.addColorStop(0, "rgba(18, 24, 36, 0.24)");
    grad.addColorStop(0.45, "rgba(18, 24, 36, 0.11)");
    grad.addColorStop(0.78, "rgba(18, 24, 36, 0.03)");
    grad.addColorStop(1, "rgba(18, 24, 36, 0)");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, 256, 256);
    ctx.restore();
    return new THREE.CanvasTexture(c);
  }

  private createShadowMesh(): THREE.Mesh<THREE.PlaneGeometry, THREE.MeshBasicMaterial> {
    const mat = new THREE.MeshBasicMaterial({
      map: this.shadowTexture,
      transparent: true,
      opacity: 0,
      depthWrite: false,
    });
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(0.95, 0.34), mat);
    mesh.rotation.x = -Math.PI * 0.42;
    return mesh;
  }

  private evictCacheIfNeeded(keepId: string): void {
    if (this.modelCache.size <= MAX_CACHED_TEMPLATES) return;
    const activeId = this.activeActor?.item.id;
    const preparingId = this.preparingTicket?.item.id;
    const entries = [...this.modelCache.entries()]
      .filter(([id]) => id !== keepId && id !== activeId && id !== preparingId)
      .sort((a, b) => a[1].lastUsedAt - b[1].lastUsedAt);
    while (this.modelCache.size > MAX_CACHED_TEMPLATES && entries.length > 0) {
      const oldest = entries.shift();
      if (!oldest) break;
      if (oldest[1].template) disposeObjectTree(oldest[1].template);
      this.modelCache.delete(oldest[0]);
    }
  }

  private async decodeGlbToTemplate(item: FloatingGarmentItem): Promise<THREE.Group | null> {
    if (item.glbBuffer) {
      const copy = item.glbBuffer.slice(0);
      return new Promise<THREE.Group | null>((resolve) => {
        this.loader.parse(
          copy,
          "",
          (gltf) => resolve(normalizeModelToUnitHeight(gltf.scene)),
          () => resolve(null)
        );
      });
    }
    const url = item.glbUrl?.trim();
    if (!url || url.startsWith("memory://")) {
      return null;
    }
    if (item.headers && Object.keys(item.headers).length > 0) {
      const resp = await fetch(url, { headers: item.headers });
      if (!resp.ok) return null;
      const buf = await resp.arrayBuffer();
      return new Promise<THREE.Group | null>((resolve) => {
        this.loader.parse(
          buf,
          "",
          (gltf) => resolve(normalizeModelToUnitHeight(gltf.scene)),
          () => resolve(null)
        );
      });
    }
    return new Promise<THREE.Group | null>((resolve) => {
      this.loader.load(
        url,
        (gltf) => resolve(normalizeModelToUnitHeight(gltf.scene)),
        undefined,
        () => resolve(null)
      );
    });
  }

  private ensureRealGlbLoading(item: FloatingGarmentItem): CachedTemplate {
    const existing = this.modelCache.get(item.id);
    if (existing && (existing.template || existing.loadingPromise)) {
      existing.lastUsedAt = performance.now();
      return existing;
    }

    const entry: CachedTemplate = {
      template: null,
      sourceLabel: "正在加载 3D 衣服…",
      lastUsedAt: performance.now(),
    };
    this.modelCache.set(item.id, entry);
    this.evictCacheIfNeeded(item.id);

    entry.loadingPromise = this.decodeGlbToTemplate(item)
      .then((normalized) => {
        entry.loadingPromise = undefined;
        if (normalized) {
          entry.template = normalized;
          entry.failed = false;
          entry.sourceLabel = "3D 实拍模型";
          return normalized;
        }
        entry.failed = true;
        entry.sourceLabel = "3D 模型加载失败";
        return null;
      })
      .catch(() => {
        entry.loadingPromise = undefined;
        entry.failed = true;
        entry.sourceLabel = "3D 模型加载失败";
        return null;
      });

    return entry;
  }

  private cloneModelOpaque(template: THREE.Group): {
    modelRoot: THREE.Group;
    materials: THREE.Material[];
  } {
    const clone = template.clone(true);
    const materials: THREE.Material[] = [];
    clone.traverse((node) => {
      const mesh = node as THREE.Mesh;
      if (mesh.isMesh && mesh.material) {
        if (Array.isArray(mesh.material)) {
          mesh.material = mesh.material.map((m) => {
            const cm = m.clone();
            cm.transparent = false;
            cm.opacity = 1;
            cm.depthWrite = true;
            materials.push(cm);
            return cm;
          });
        } else {
          const cm = mesh.material.clone();
          cm.transparent = false;
          cm.opacity = 1;
          cm.depthWrite = true;
          mesh.material = cm;
          materials.push(cm);
        }
      }
    });
    return { modelRoot: clone, materials };
  }

  private getVisiblePlaneMetrics(): { vw: number; vh: number; visW: number; visH: number } {
    const vw = Math.max(window.innerWidth, 1);
    const vh = Math.max(window.innerHeight, 1);
    const dist = this.camera.position.z;
    const visH = 2 * Math.tan(THREE.MathUtils.degToRad(this.camera.fov * 0.5)) * dist;
    const visW = visH * (vw / vh);
    return { vw, vh, visW, visH };
  }

  private rectToWorldTransform(el: HTMLElement): {
    rect: DOMRect;
    pos: THREE.Vector3;
    scale: number;
  } {
    const rect = el.getBoundingClientRect();
    const { vw, vh, visW, visH } = this.getVisiblePlaneMetrics();
    const cx = rect.left + rect.width * 0.5;
    const cy = rect.top + rect.height * 0.5;
    const ndcX = (cx / vw) * 2 - 1;
    const ndcY = -((cy / vh) * 2 - 1);
    return {
      rect,
      pos: new THREE.Vector3(ndcX * visW * 0.5, ndcY * visH * 0.5, 0),
      scale: Math.max((rect.height / vh) * visH, 0.08),
    };
  }

  private computeTargetCenter(aspectRatio = 0.72): {
    pos: THREE.Vector3;
    scale: number;
    planeH: number;
  } {
    const { vw, vh } = this.getVisiblePlaneMetrics();
    const targetZ = 0.36;
    const zDist = this.camera.position.z - targetZ;
    const planeH = 2 * Math.tan(THREE.MathUtils.degToRad(this.camera.fov * 0.5)) * zDist;
    const planeW = planeH * (vw / vh);

    let scale = planeH * 0.62;
    const maxWidthScale = (planeW * 0.66) / Math.max(aspectRatio, 0.45);
    scale = Math.min(scale, maxWidthScale);

    const centerShiftX = vw >= 980 ? -planeW * 0.14 : 0;
    return {
      pos: new THREE.Vector3(centerShiftX, planeH * 0.04, targetZ),
      scale,
      planeH,
    };
  }

  private setScrimAndBackdrop(factor: number): void {
    const clamped = THREE.MathUtils.clamp(factor, 0, 1);
    const active = clamped > 0.005 || Boolean(this.activeActor);
    this.scrimEl.classList.toggle("is-active", active);
    this.scrimEl.style.opacity = this.enableBlackScrim ? clamped.toFixed(3) : "0";

    if (this.backdropEl) {
      if (clamped > 0.005 && !this.reducedMotion) {
        const bgScale = THREE.MathUtils.lerp(1.0, BACKDROP_MIN_SCALE, clamped);
        this.backdropEl.classList.add("is-floating-backdrop-receded");
        this.backdropEl.style.transform = `scale(${bgScale.toFixed(4)})`;
      } else {
        this.backdropEl.classList.remove("is-floating-backdrop-receded");
        this.backdropEl.style.transform = "";
      }
    }
  }

  private clearPreparingState(): void {
    if (!this.preparingTicket) return;
    this.preparingTicket.cardEl?.classList.remove("is-preparing-3d");
    this.preparingTicket = null;
  }

  private emitState(nextState: FloatingStageState, item: FloatingGarmentItem | null): void {
    this.state = nextState;
    if (item && (nextState === "BREAKING_OUT" || nextState === "FLOATING")) {
      this.dockTitleEl.textContent = item.title;
      this.dockHintEl.textContent = "拖动转着看 · 点空白放回";
      this.dockEl.hidden = false;
      this.scrimEl.classList.add("is-active");
    } else if (nextState === "IDLE" || nextState === "RETURNING" || nextState === "PREPARING") {
      this.dockEl.hidden = true;
      if (nextState === "IDLE") {
        this.setScrimAndBackdrop(0);
      }
    }
    if (this.onStateChange) {
      const cached = item ? this.modelCache.get(item.id) : null;
      this.onStateChange({
        state: nextState,
        item,
        sourceLabel: cached ? cached.sourceLabel : null,
      });
    }
  }

  private setMeshHit(hit: boolean): void {
    const effectiveHit = Boolean(hit || this.isDragging);
    const key = `${effectiveHit}:${this.isDragging}`;
    if (this.lastHitKey === key) return;
    this.lastHitKey = key;
    this.isMeshHovered = hit;
    if (effectiveHit) {
      this.canvas.style.pointerEvents = "auto";
      this.canvas.style.cursor = this.isDragging ? "grabbing" : "grab";
    } else {
      this.canvas.style.pointerEvents = "none";
      this.canvas.style.cursor = "";
    }
  }

  /* ---------------- Public API ---------------- */
  public preloadItem(item: FloatingGarmentItem): void {
    if (!item || (!item.glbUrl && !item.glbBuffer)) return;
    this.ensureRealGlbLoading(item);
  }

  public observeCardForPreload(el: HTMLElement, item: FloatingGarmentItem): void {
    if (!el || !item) return;
    if (!this.preloadObserver) {
      this.preloadItem(item);
      return;
    }
    this.observedItems.set(el, item);
    this.preloadObserver.observe(el);
  }

  public openFromElement(el: HTMLElement, item: FloatingGarmentItem): void {
    if (!el || !item) return;

    // 已有悬浮成衣或正在蓄力时：点外部仅收回/取消，绝不连弹另一件
    if (this.activeActor) {
      if (this.dismissOnlyOnOutsideTap || this.activeActor.item.id === item.id) {
        this.close();
        return;
      }
      this.close();
      return;
    }
    if (this.preparingTicket) {
      const sameItem = this.preparingTicket.item.id === item.id;
      this.clearPreparingState();
      this.emitState("IDLE", null);
      if (sameItem || this.dismissOnlyOnOutsideTap) {
        return;
      }
    }

    const cached = this.ensureRealGlbLoading(item);
    // 已缓存真 .glb -> 第 0 帧直接真 3D 破框弹出
    if (cached.template) {
      this.launchReal3dActor(el, item, cached.template);
      return;
    }

    // 首次未缓存的远端 .glb -> 留在原卡片内轻压 0.97× 扫光蓄力，等真 3D 就绪后再一步飞出
    const cardEl = el.closest<HTMLElement>(".garment-card, .merchant-product-card");
    const token = ++this.prepareSeq;
    this.preparingTicket = { token, item, originEl: el, cardEl };
    cardEl?.classList.add("is-preparing-3d");
    this.emitState("PREPARING", item);

    void cached.loadingPromise?.then((template) => {
      if (!this.preparingTicket || this.preparingTicket.token !== token) return;
      const ticket = this.preparingTicket;
      this.clearPreparingState();
      if (!template) {
        this.emitState("IDLE", null);
        this.onLoadError?.(`「${item.title}」的 3D 模型暂未加载成功，请稍后再试`);
        return;
      }
      if (!document.body.contains(ticket.originEl)) {
        this.emitState("IDLE", null);
        return;
      }
      this.launchReal3dActor(ticket.originEl, ticket.item, template);
    });
  }

  public close(): void {
    if (this.preparingTicket) {
      this.clearPreparingState();
      this.emitState("IDLE", null);
    }
    if (!this.activeActor) return;
    const outgoing = this.activeActor;
    this.activeActor = null;
    this.isDragging = false;
    this.setMeshHit(false);
    this.sendActorReturning(outgoing);
    this.emitState("RETURNING", outgoing.item);
  }

  public setMotionPaused(paused: boolean): void {
    this.motionPaused = Boolean(paused);
  }

  public getActiveItemId(): string | null {
    return this.activeActor ? this.activeActor.item.id : null;
  }

  public getState(): FloatingStageState {
    return this.state;
  }

  public wasRecentMeshDrag(): boolean {
    return performance.now() - this.lastDragTimestamp < 260;
  }

  /* ---------------- Internal Actor Lifecycle ---------------- */
  private launchReal3dActor(el: HTMLElement, item: FloatingGarmentItem, template: THREE.Group): void {
    const retIdx = this.returningActors.findIndex((a) => a.item.id === item.id);
    const startMetrics = this.rectToWorldTransform(el);
    const aspect = (template.userData.aspectRatio as number) || 0.72;
    const target = this.computeTargetCenter(aspect);

    const sideSign = startMetrics.pos.x < -0.08 ? 1 : startMetrics.pos.x > 0.08 ? -1 : 1;
    const startYaw = this.reducedMotion ? 0 : sideSign * THREE.MathUtils.degToRad(START_SIDE_YAW_DEG);
    const startTiltZ = this.reducedMotion ? 0 : -sideSign * THREE.MathUtils.degToRad(6.2);
    const startTiltX = this.reducedMotion ? 0 : THREE.MathUtils.degToRad(4.0);

    let actor: FloatingActor;
    if (retIdx !== -1) {
      actor = this.returningActors.splice(retIdx, 1)[0];
      actor.originEl = el;
      actor.mode = "BREAKING_OUT";
      actor.elapsed = 0;
      actor.duration = this.reducedMotion ? 0.24 : 1.12;
      actor.startPos = actor.group.position.clone();
      actor.startScale = actor.group.scale.x;
      actor.startRot = new THREE.Euler(actor.group.rotation.x, actor.group.rotation.y, actor.group.rotation.z);
    } else {
      const { modelRoot, materials } = this.cloneModelOpaque(template);
      const group = new THREE.Group();
      group.add(modelRoot);

      const shadowMesh = this.createShadowMesh();
      this.scene.add(group);
      this.scene.add(shadowMesh);

      actor = {
        item,
        originEl: el,
        group,
        modelRoot,
        materials,
        shadowMesh,
        aspect,
        sideSign,
        mode: "BREAKING_OUT",
        elapsed: 0,
        duration: this.reducedMotion ? 0.24 : 1.12,
        startPos: startMetrics.pos.clone(),
        startScale: startMetrics.scale,
        startRot: new THREE.Euler(startTiltX, startYaw, startTiltZ),
        endRot: new THREE.Euler(),
        targetPos: target.pos.clone(),
        targetScale: target.scale,
        hoverBlend: 0,
        hoverPhase: Math.random() * Math.PI * 2,
        dragYaw: 0,
        dragPitch: 0,
        targetDragYaw: 0,
        targetDragPitch: 0,
        parallaxYaw: 0,
        parallaxPitch: 0,
      };

      // 第 0 帧即 100% 实体真 3D，零 2D 纸片与半空淡入跳变
      group.position.copy(actor.startPos);
      group.scale.setScalar(actor.startScale);
      group.rotation.copy(actor.startRot);
    }

    actor.originEl.closest(".garment-card, .merchant-product-card")?.classList.add("is-popped-out");
    this.activeActor = actor;
    this.emitState("BREAKING_OUT", item);
  }

  private sendActorReturning(actor: FloatingActor): void {
    actor.mode = "RETURNING";
    actor.elapsed = 0;
    actor.duration = this.reducedMotion ? 0.22 : 0.80;
    actor.startPos = actor.group.position.clone();
    actor.startScale = actor.group.scale.x;
    actor.startRot = new THREE.Euler(actor.group.rotation.x, actor.group.rotation.y, actor.group.rotation.z);
    actor.endRot = new THREE.Euler(
      this.reducedMotion ? 0 : THREE.MathUtils.degToRad(3.5),
      this.reducedMotion ? 0 : actor.sideSign * THREE.MathUtils.degToRad(START_SIDE_YAW_DEG),
      this.reducedMotion ? 0 : -actor.sideSign * THREE.MathUtils.degToRad(5.5)
    );
    this.returningActors.push(actor);
  }

  private finalizeReturnedActor(actor: FloatingActor): void {
    this.scene.remove(actor.group);
    this.scene.remove(actor.shadowMesh);
    for (const m of actor.materials) m.dispose();
    actor.shadowMesh.geometry.dispose();
    actor.shadowMesh.material.dispose();
    actor.originEl.closest(".garment-card, .merchant-product-card")?.classList.remove("is-popped-out");
  }

  /** 与 floating-garment-demo.html 完全一致的单次缓出曲线：`1 - (1 - u)^3.6`。 */
  private easeOutWeighted(t: number): number {
    return 1 - Math.pow(1 - THREE.MathUtils.clamp(t, 0, 1), 3.6);
  }

  /** 侧身转正单次缓出曲线：`1 - (1 - u)^3.0`，让 62° 侧身转正立体感清晰可见。 */
  private easeOutRotation(t: number): number {
    return 1 - Math.pow(1 - THREE.MathUtils.clamp(t, 0, 1), 3.0);
  }

  /** 与 floating-garment-demo.html 一致的对称收回缓动曲线。 */
  private easeInOutCubic(t: number): number {
    const x = THREE.MathUtils.clamp(t, 0, 1);
    return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
  }

  private smoothstep(edge0: number, edge1: number, x: number): number {
    const t = THREE.MathUtils.clamp((x - edge0) / (edge1 - edge0), 0, 1);
    return t * t * (3 - 2 * t);
  }

  private computeHoverOffsets(actor: FloatingActor, planeH: number) {
    if (this.reducedMotion || this.motionPaused) {
      return { bobY: 0, pitch: 0, roll: 0, yaw: 0, normBob: 0 };
    }
    const t = this.clockTime * BREATH_TIME_SCALE;
    const ph = actor.hoverPhase;
    const vh = Math.max(window.innerHeight, 1);
    const normBob = Math.sin(t * 1.13 + ph) * 0.62 + Math.sin(t * 0.71 + ph * 1.7) * 0.38;
    const bobY = normBob * (10 / vh) * planeH;
    const pitch = (Math.sin(t * 0.83 + ph * 0.9) * 0.60 + Math.cos(t * 0.47) * 0.40) * THREE.MathUtils.degToRad(1.8);
    const roll = (Math.sin(t * 0.67 + ph * 2.1) * 0.65 + Math.sin(t * 0.41) * 0.35) * THREE.MathUtils.degToRad(2.0);
    const yaw = (Math.sin(t * 0.59 + ph * 1.3) * 0.65 + Math.cos(t * 0.37) * 0.35) * THREE.MathUtils.degToRad(2.8);
    return { bobY, pitch, roll, yaw, normBob };
  }

  private updateActiveActor(dt: number): void {
    const actor = this.activeActor;
    if (!actor) return;

    const target = this.computeTargetCenter(actor.aspect);
    actor.targetPos.copy(target.pos);
    actor.targetScale = target.scale;

    const parallaxScale = this.reducedMotion ? 0 : 1;
    const desiredParYaw = this.pointerNorm.x * THREE.MathUtils.degToRad(4.2) * parallaxScale;
    const desiredParPitch = this.pointerNorm.y * THREE.MathUtils.degToRad(3.0) * parallaxScale;
    const lerpRate = 1 - Math.exp(-dt * 6.5);
    actor.parallaxYaw = THREE.MathUtils.lerp(actor.parallaxYaw, desiredParYaw, lerpRate);
    actor.parallaxPitch = THREE.MathUtils.lerp(actor.parallaxPitch, desiredParPitch, lerpRate);

    if (!this.isDragging) {
      const releaseRate = 1 - Math.exp(-dt * 4.8);
      actor.targetDragPitch = THREE.MathUtils.lerp(actor.targetDragPitch, 0, releaseRate);
    }
    const dragRate = 1 - Math.exp(-dt * 12.0);
    actor.dragYaw = THREE.MathUtils.lerp(actor.dragYaw, actor.targetDragYaw, dragRate);
    actor.dragPitch = THREE.MathUtils.lerp(actor.dragPitch, actor.targetDragPitch, dragRate);

    const hover = this.computeHoverOffsets(actor, target.planeH);

    if (actor.mode === "BREAKING_OUT") {
      actor.elapsed += dt;
      const u = THREE.MathUtils.clamp(actor.elapsed / actor.duration, 0, 1);
      const e = this.easeOutWeighted(u);
      const eRot = this.easeOutRotation(u);

      const arcLift = this.reducedMotion ? 0 : Math.sin(u * Math.PI) * target.planeH * 0.12;
      const arcZ = this.reducedMotion ? 0 : Math.sin(u * Math.PI) * 0.24;

      const px = THREE.MathUtils.lerp(actor.startPos.x, actor.targetPos.x, e);
      const py = THREE.MathUtils.lerp(actor.startPos.y, actor.targetPos.y, e) + arcLift;
      const pz = THREE.MathUtils.lerp(actor.startPos.z, actor.targetPos.z, e) + arcZ;
      const sc = THREE.MathUtils.lerp(actor.startScale, actor.targetScale, e);

      actor.hoverBlend = this.smoothstep(0.68, 1.0, u);
      actor.group.position.set(px, py + hover.bobY * actor.hoverBlend, pz);
      actor.group.scale.setScalar(sc);

      const baseRx = THREE.MathUtils.lerp(actor.startRot.x, 0, eRot);
      const baseRy = THREE.MathUtils.lerp(actor.startRot.y, 0, eRot);
      const baseRz = THREE.MathUtils.lerp(actor.startRot.z, 0, eRot);

      actor.group.rotation.set(
        baseRx + (hover.pitch + actor.parallaxPitch + actor.dragPitch) * actor.hoverBlend,
        baseRy + (hover.yaw + actor.parallaxYaw + actor.dragYaw) * actor.hoverBlend,
        baseRz + hover.roll * actor.hoverBlend
      );

      const shadowAlpha = this.smoothstep(0.28, 1.0, u);
      this.positionShadow(actor, shadowAlpha, hover.normBob * actor.hoverBlend);
      this.setScrimAndBackdrop(e);

      if (u >= 1) {
        actor.mode = "FLOATING";
        actor.hoverBlend = 1;
        this.setScrimAndBackdrop(1);
        this.emitState("FLOATING", actor.item);
      }
    } else if (actor.mode === "FLOATING") {
      actor.hoverBlend = Math.min(1, actor.hoverBlend + dt * 3.0);
      this.setScrimAndBackdrop(1);
      actor.group.position.set(actor.targetPos.x, actor.targetPos.y + hover.bobY, actor.targetPos.z);
      actor.group.scale.setScalar(actor.targetScale);
      actor.group.rotation.set(
        hover.pitch + actor.parallaxPitch + actor.dragPitch,
        hover.yaw + actor.parallaxYaw + actor.dragYaw,
        hover.roll
      );
      this.positionShadow(actor, 1.0, hover.normBob);
    }
  }

  private positionShadow(actor: FloatingActor, visibility: number, normBob: number): void {
    const invBreath = 1 - normBob * 0.08;
    const shScale = actor.targetScale * invBreath;
    actor.shadowMesh.position.set(
      actor.group.position.x,
      actor.targetPos.y - actor.targetScale * 0.56,
      actor.targetPos.z - 0.08
    );
    actor.shadowMesh.scale.set(shScale, shScale, 1);
    actor.shadowMesh.material.opacity = visibility * (0.86 - normBob * 0.14);
  }

  private updateReturningActors(dt: number): void {
    for (let i = this.returningActors.length - 1; i >= 0; i--) {
      const actor = this.returningActors[i];
      actor.elapsed += dt;
      const u = THREE.MathUtils.clamp(actor.elapsed / actor.duration, 0, 1);
      const e = this.easeInOutCubic(u);

      const dest = this.rectToWorldTransform(actor.originEl);
      const { visH } = this.getVisiblePlaneMetrics();
      const arcLift = this.reducedMotion ? 0 : Math.sin(u * Math.PI) * visH * 0.08;
      const arcZ = this.reducedMotion ? 0 : Math.sin(u * Math.PI) * 0.16;

      const px = THREE.MathUtils.lerp(actor.startPos.x, dest.pos.x, e);
      const py = THREE.MathUtils.lerp(actor.startPos.y, dest.pos.y, e) + arcLift;
      const pz = THREE.MathUtils.lerp(actor.startPos.z, dest.pos.z, e) + arcZ;
      const sc = THREE.MathUtils.lerp(actor.startScale, dest.scale, e);

      actor.group.position.set(px, py, pz);
      actor.group.scale.setScalar(sc);
      actor.group.rotation.set(
        THREE.MathUtils.lerp(actor.startRot.x, actor.endRot.x, e),
        THREE.MathUtils.lerp(actor.startRot.y, actor.endRot.y, e),
        THREE.MathUtils.lerp(actor.startRot.z, actor.endRot.z, e)
      );

      actor.shadowMesh.material.opacity = Math.max(0, 1 - u * 3.0) * 0.82;
      if (!this.activeActor) {
        this.setScrimAndBackdrop(1 - e);
      }

      if (u >= 1) {
        this.finalizeReturnedActor(actor);
        this.returningActors.splice(i, 1);
        if (!this.activeActor && this.returningActors.length === 0) {
          this.emitState("IDLE", null);
        }
      }
    }
  }

  private performHitTest(): void {
    if (this.isDragging) return;
    if (!this.activeActor || this.activeActor.mode === "RETURNING") {
      this.setMeshHit(false);
      return;
    }
    this.raycaster.setFromCamera(this.pointerNdc, this.camera);
    const hits = this.raycaster.intersectObject(this.activeActor.modelRoot, true);
    this.setMeshHit(hits.length > 0);
  }

  private readonly loop = (now: number): void => {
    this.rafId = requestAnimationFrame(this.loop);
    const dt = Math.min((now - this.lastFrameTime) / 1000, 0.05);
    this.lastFrameTime = now;
    if (!this.motionPaused) {
      this.clockTime += dt;
    }

    const hasWork = Boolean(this.activeActor || this.returningActors.length > 0);
    if (hasWork) {
      this.updateActiveActor(dt);
      this.updateReturningActors(dt);
      this.renderer.render(this.scene, this.camera);
    } else {
      this.renderer.clear();
    }
  };

  private readonly onResize = (): void => {
    const w = window.innerWidth;
    const h = Math.max(window.innerHeight, 1);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setSize(w, h, false);
  };

  private readonly onReducedMotionChange = (e: MediaQueryListEvent): void => {
    this.reducedMotion = e.matches;
  };

  private readonly onWindowPointerMove = (e: PointerEvent): void => {
    const w = Math.max(window.innerWidth, 1);
    const h = Math.max(window.innerHeight, 1);
    this.pointerNdc.set((e.clientX / w) * 2 - 1, -((e.clientY / h) * 2 - 1));
    this.pointerNorm.x = this.pointerNdc.x;
    this.pointerNorm.y = -this.pointerNdc.y;

    if (this.isDragging && this.activeActor) {
      const dx = e.clientX - this.dragStart.x;
      const dy = e.clientY - this.dragStart.y;
      if (Math.hypot(dx, dy) > 4) this.dragMoved = true;
      this.dragStart.x = e.clientX;
      this.dragStart.y = e.clientY;
      this.activeActor.targetDragYaw += dx * 0.011;
      this.activeActor.targetDragPitch = THREE.MathUtils.clamp(
        this.activeActor.targetDragPitch + dy * 0.0065,
        -THREE.MathUtils.degToRad(34),
        THREE.MathUtils.degToRad(34)
      );
      return;
    }

    this.performHitTest();
  };

  private readonly onCanvasPointerDown = (e: PointerEvent): void => {
    if (!this.activeActor || !this.isMeshHovered) return;
    this.isDragging = true;
    this.dragMoved = false;
    this.dragPointerId = e.pointerId;
    this.dragStart = { x: e.clientX, y: e.clientY };
    this.canvas.setPointerCapture?.(e.pointerId);
    this.setMeshHit(true);
  };

  private readonly onPointerRelease = (e: PointerEvent): void => {
    if (!this.isDragging) return;
    if (this.dragPointerId !== null) {
      try {
        this.canvas.releasePointerCapture?.(this.dragPointerId);
      } catch {
        // ignore released pointer
      }
    }
    if (this.dragMoved) {
      this.lastDragTimestamp = performance.now();
    }
    this.isDragging = false;
    this.dragPointerId = null;
    this.performHitTest();
  };

  private readonly onKeyDown = (e: KeyboardEvent): void => {
    if (e.key === "Escape" && (this.activeActor || this.preparingTicket)) {
      this.close();
    }
  };

  private bindEvents(): void {
    window.addEventListener("resize", this.onResize, { passive: true });
    window.addEventListener("pointermove", this.onWindowPointerMove, { passive: true });
    this.canvas.addEventListener("pointerdown", this.onCanvasPointerDown);
    window.addEventListener("pointerup", this.onPointerRelease);
    window.addEventListener("pointercancel", this.onPointerRelease);
    window.addEventListener("keydown", this.onKeyDown);
    this.reducedMotionQuery.addEventListener?.("change", this.onReducedMotionChange);
  }

  public dispose(): void {
    cancelAnimationFrame(this.rafId);
    this.preloadObserver?.disconnect();
    window.removeEventListener("resize", this.onResize);
    window.removeEventListener("pointermove", this.onWindowPointerMove);
    this.canvas.removeEventListener("pointerdown", this.onCanvasPointerDown);
    window.removeEventListener("pointerup", this.onPointerRelease);
    window.removeEventListener("pointercancel", this.onPointerRelease);
    window.removeEventListener("keydown", this.onKeyDown);
    this.reducedMotionQuery.removeEventListener?.("change", this.onReducedMotionChange);

    this.clearPreparingState();
    this.setScrimAndBackdrop(0);

    if (this.activeActor) {
      this.finalizeReturnedActor(this.activeActor);
      this.activeActor = null;
    }
    for (const a of this.returningActors) {
      this.finalizeReturnedActor(a);
    }
    this.returningActors = [];

    for (const entry of this.modelCache.values()) {
      if (entry.template) disposeObjectTree(entry.template);
    }
    this.modelCache.clear();

    this.shadowTexture?.dispose();
    this.envRT?.dispose();
    this.pmrem?.dispose();
    this.renderer?.dispose();
    this.scrimEl.remove();
    this.canvas.remove();
    this.dockEl.remove();
  }
}
