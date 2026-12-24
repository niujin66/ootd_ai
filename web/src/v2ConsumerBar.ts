/**
 * 衣序 2.1 Web 消费者真实自适应试衣控制器：
 * - 真正调用 POST /v1/garments/adapt 并返回 adapted_asset_url 驱动 Three.js 几何替换；
 * - 按服装槽位（inner_top / bottom / outerwear）独立管理尺码与适配状态；
 * - 切换标准人台（preset-s / preset-m / preset-l / person-001）或自定义人台时，
 *   分离人台来源与商品目录，真实替换 3D 人台 GLB 并级联重适配已穿衣物；
 * - 严格遵守依赖顺序：人体就绪 -> (上衣 || 下装) -> 外套(携带 inner_adaptation_key) -> 渲染确认；
 * - 试穿事件仅在首帧渲染确认后以稳定 event_id 上报（CREATED -> LOADING -> RENDERED -> REPORTED）；
 * - 轻量同机位对比面板（固定相机捕获真实 WebGL 截图 A/B + positionDigest / BBox 差值）；
 * - 真正还原公开只读三维分享场景（?share={share_id} 或 /share/{share_id}）。
 */

import { resolveRemoteAssetUrl, type ActiveCatalog, type SlotName } from "./catalog";
import {
  adaptGarmentForBody,
  createOutfitShare,
  deleteOutfitShare,
  evaluateProductFit,
  fetchBodyPresets,
  fetchPublicOutfitShare,
  fetchStoreProducts,
  generateCustomBody,
  recordProductTryOn,
  type BodyPreset,
  type FitEvaluateResult,
  type GarmentAdaptResponse,
  type MerchantProduct,
  type OutfitShareRecord,
} from "./merchantApi";
import type { StageDiagnostics } from "./viewer";

const SLOT_LABELS: Record<SlotName, string> = {
  inner_top: "上衣",
  bottom: "下装",
  outerwear: "外套",
};

export interface SlotAdaptState {
  status: "idle" | "adapting" | "ready" | "error";
  size: string;
  productId?: string;
  cacheKey?: string;
  adaptedUrl?: string;
  glbSha256?: string;
  report?: GarmentAdaptResponse["report"];
  confidenceLevel?: "high" | "medium" | "low";
  fitWarnings: string[];
  error?: string;
}

export interface TryOnSnapshotMeta {
  generation: number;
  bodyId: string;
  bodyLabel: string;
  bodyUrl: string;
  sizeBySlot: Record<SlotName, string>;
  adaptedUrlBySlot: Partial<Record<SlotName, string>>;
  adaptStateBySlot: Record<SlotName, SlotAdaptState>;
}

type TryOnEventState = "CREATED" | "LOADING" | "RENDERED" | "REPORTED" | "FAILED" | "CANCELLED" | "STALE";

interface TryOnEventRecord {
  eventId: string;
  productId: string;
  slot: SlotName;
  generation: number;
  state: TryOnEventState;
}

interface CompareSnapshot {
  label: string;
  imgDataUrl: string;
  camera: { pos: [number, number, number]; target: [number, number, number] };
  diag: StageDiagnostics;
}

export interface V2ConsumerBarDeps {
  getCatalog: () => ActiveCatalog | null;
  getSelection: () => Record<SlotName, string | null>;
  applyAdaptedStage: (opts: {
    personId: string;
    personUrl: string;
    personIsCustom: boolean;
    adaptedUrlBySlot: Partial<Record<SlotName, string>>;
    generation: number;
  }) => Promise<boolean>;
  applyShareScene: (share: OutfitShareRecord, baseUrl: string) => Promise<void>;
  getCameraState: () => { pos: [number, number, number]; target: [number, number, number] };
  setCameraState: (state: { pos: [number, number, number]; target: [number, number, number] }) => void;
  captureSnapshot: () => string;
  getDiagnostics: () => StageDiagnostics;
  onToast: (msg: string) => void;
}

export function createV2ConsumerBar(deps: V2ConsumerBarDeps) {
  const bar = document.getElementById("v2ConsumerBar") as HTMLElement | null;
  const chipsEl = document.getElementById("v2PresetChips") as HTMLElement | null;
  const activeSlotLabelEl = document.getElementById("v2ActiveSlotLabel") as HTMLElement | null;
  const sizeChipsEl = document.getElementById("v2SizeChips") as HTMLElement | null;
  const adaptDetailEl = document.getElementById("v2AdaptDetail") as HTMLElement | null;
  const fitStatusEl = document.getElementById("v2FitStatus") as HTMLElement | null;
  const openBodyBtn = document.getElementById("v2OpenBodyGenBtn") as HTMLButtonElement | null;
  const shareBtn = document.getElementById("v2ShareOutfitBtn") as HTMLButtonElement | null;
  const cancelShareBtn = document.getElementById("v2CancelShareBtn") as HTMLButtonElement | null;
  const shareHintEl = document.getElementById("v2ShareHint") as HTMLElement | null;
  const shareBannerEl = document.getElementById("shareReadonlyBanner") as HTMLElement | null;

  const compareBtnA = document.getElementById("v2CompareBtnA") as HTMLButtonElement | null;
  const compareBtnB = document.getElementById("v2CompareBtnB") as HTMLButtonElement | null;
  const compareClearBtn = document.getElementById("v2CompareClearBtn") as HTMLButtonElement | null;
  const compareBox = document.getElementById("v2CompareBox") as HTMLElement | null;
  const compareImgA = document.getElementById("v2CompareImgA") as HTMLImageElement | null;
  const compareImgB = document.getElementById("v2CompareImgB") as HTMLImageElement | null;
  const compareMetaA = document.getElementById("v2CompareMetaA") as HTMLElement | null;
  const compareMetaB = document.getElementById("v2CompareMetaB") as HTMLElement | null;
  const compareDelta = document.getElementById("v2CompareDelta") as HTMLElement | null;

  const dialog = document.getElementById("v2BodyGenDialog") as HTMLDialogElement | null;
  const closeX = document.getElementById("v2CloseBodyGenX") as HTMLButtonElement | null;
  const form = document.getElementById("v2BodyGenForm") as HTMLFormElement | null;
  const errEl = document.getElementById("v2BodyGenErr") as HTMLElement | null;
  const submitBtn = document.getElementById("v2BodyGenSubmit") as HTMLButtonElement | null;

  let presets: BodyPreset[] = [];
  let products: MerchantProduct[] = [];
  let activePresetId = "person-001";
  let activeBodyUrlOverride: string | null = null;
  let activeSlot: SlotName = "inner_top";

  const sizeBySlot: Record<SlotName, string> = {
    inner_top: "M",
    bottom: "M",
    outerwear: "M",
  };
  const fitBySlot: Partial<Record<SlotName, FitEvaluateResult>> = {};
  const adaptStateBySlot: Record<SlotName, SlotAdaptState> = {
    inner_top: { status: "idle", size: "M", fitWarnings: [] },
    bottom: { status: "idle", size: "M", fitWarnings: [] },
    outerwear: { status: "idle", size: "M", fitWarnings: [] },
  };
  const adaptedUrlBySlot: Partial<Record<SlotName, string>> = {};

  let generationSeq = 0;
  let activeAbort: AbortController | null = null;
  let lastShareId: string | null = null;
  let compareA: CompareSnapshot | null = null;
  let compareB: CompareSnapshot | null = null;
  const eventLedger = new Map<string, TryOnEventRecord>();

  function findProductForAsset(assetId: string | null): MerchantProduct | undefined {
    if (!assetId) return undefined;
    return products.find((p) => p.asset_id === assetId);
  }

  function resolveBodyTarget(cat: ActiveCatalog): { bodyId: string; bodyUrl: string; isPreset: boolean } {
    const preset = presets.find((p) => p.preset_id.toLowerCase() === activePresetId.toLowerCase());
    if (activeBodyUrlOverride) {
      return {
        bodyId: activePresetId,
        bodyUrl: activeBodyUrlOverride,
        isPreset: Boolean(preset && preset.preset_kind === "standard"),
      };
    }
    if (cat.source === "remote" && preset?.body_asset_url && preset.asset_available !== false) {
      return {
        bodyId: preset.preset_id,
        bodyUrl: resolveRemoteAssetUrl(cat.baseUrl, preset.body_asset_url),
        isPreset: preset.preset_kind === "standard",
      };
    }
    return {
      bodyId: cat.personId,
      bodyUrl: cat.person.url,
      isPreset: false,
    };
  }

  function renderPresets(): void {
    if (!chipsEl) return;
    chipsEl.innerHTML = "";
    const list: Array<{ id: string; label: string; available: boolean }> = presets.length
      ? presets.map((p) => ({
          id: p.preset_id,
          label: p.display_name,
          available: p.asset_available !== false,
        }))
      : [
          { id: "preset-s", label: "偏瘦 S", available: true },
          { id: "preset-m", label: "标准 M", available: true },
          { id: "preset-l", label: "微胖 L", available: true },
          { id: "person-001", label: "我的形象", available: true },
        ];
    for (const item of list) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `chip-btn${activePresetId.toLowerCase() === item.id.toLowerCase() ? " is-active" : ""}`;
      btn.textContent = item.label;
      btn.dataset.presetId = item.id;
      btn.disabled = !item.available;
      btn.addEventListener("click", () => {
        if (activePresetId.toLowerCase() === item.id.toLowerCase()) return;
        activePresetId = item.id;
        activeBodyUrlOverride = null;
        renderPresets();
        const cat = deps.getCatalog();
        if (cat && cat.source === "remote") {
          void scheduleAdaptation("body-switch");
        } else {
          deps.onToast("当前处于离线静态预览模式，连接远端服务后可真实切换体型人台");
        }
      });
      chipsEl.appendChild(btn);
    }
  }

  function renderSlotControls(): void {
    document.querySelectorAll<HTMLButtonElement>("[data-v2-slot]").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.v2Slot === activeSlot);
    });

    const cat = deps.getCatalog();
    const sel = deps.getSelection();
    const assetId = sel[activeSlot];
    const prod = findProductForAsset(assetId);
    const st = adaptStateBySlot[activeSlot];
    const fit = fitBySlot[activeSlot];

    if (activeSlotLabelEl) {
      if (!assetId) {
        activeSlotLabelEl.innerHTML = `<strong>${SLOT_LABELS[activeSlot]}</strong> · 未穿着`;
      } else if (prod) {
        const recText = fit?.recommended_size ? ` · 推荐 ${fit.recommended_size}` : "";
        activeSlotLabelEl.innerHTML = `<strong>${SLOT_LABELS[activeSlot]}</strong> · ${prod.display_name || prod.product_id}${recText}`;
      } else {
        activeSlotLabelEl.innerHTML = `<strong>${SLOT_LABELS[activeSlot]}</strong> · ${assetId}（个人原衣）`;
      }
    }

    if (sizeChipsEl) {
      sizeChipsEl.innerHTML = "";
      const isRemote = cat?.source === "remote";
      const sizes = prod?.size_chart ? Object.keys(prod.size_chart) : ["S", "M", "L", "XL"];
      for (const sz of sizes) {
        const upper = sz.toUpperCase();
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `chip-btn${sizeBySlot[activeSlot].toUpperCase() === upper ? " is-active" : ""}`;
        btn.dataset.v2Size = upper;
        btn.dataset.v2SlotTarget = activeSlot;
        const isRec = fit?.recommended_size?.toUpperCase() === upper;
        btn.textContent = isRec ? `${upper}·荐` : upper;
        btn.disabled = !assetId || !prod || !isRemote;
        btn.addEventListener("click", () => {
          if (sizeBySlot[activeSlot] === upper && st.status === "ready") return;
          sizeBySlot[activeSlot] = upper;
          renderSlotControls();
          void scheduleAdaptation("size-switch", activeSlot);
        });
        sizeChipsEl.appendChild(btn);
      }
      if (!isRemote) {
        const note = document.createElement("span");
        note.className = "muted-note";
        note.textContent = "离线静态预览：连接远端服务后可实时生成尺码网格";
        sizeChipsEl.appendChild(note);
      } else if (st.status === "adapting") {
        const note = document.createElement("span");
        note.className = "muted-note";
        note.textContent = `正在适配 ${sizeBySlot[activeSlot]} 码…`;
        sizeChipsEl.appendChild(note);
      }
    }

    if (adaptDetailEl) {
      if (!cat || cat.source !== "remote" || !prod) {
        adaptDetailEl.hidden = true;
      } else if (st.status === "error") {
        adaptDetailEl.hidden = false;
        adaptDetailEl.className = "v2-adapt-detail is-error";
        adaptDetailEl.innerHTML = `适配失败：${st.error || "网络异常"} <button type="button" class="text-action" id="v2RetryAdaptBtn">重试</button>`;
        adaptDetailEl.querySelector("#v2RetryAdaptBtn")?.addEventListener("click", () => {
          void scheduleAdaptation("retry", activeSlot);
        });
      } else if (st.status === "ready" && st.report) {
        const easeEntries = Object.entries(st.report.ease_cm || {})
          .map(([k, v]) => {
            const label =
              k === "chest_cm" ? "胸围" : k === "shoulder_cm" ? "肩宽" : k === "waist_cm" ? "腰围" : k === "hip_cm" ? "臀围" : k;
            return `${label} ${v >= 0 ? "+" : ""}${v}cm`;
          })
          .join(" · ");
        const col = st.report.collision_final || st.report.collision_after;
        const clipVal =
          typeof col?.outer_surface_visible_clip_rate === "number"
            ? `${(col.outer_surface_visible_clip_rate * 100).toFixed(2)}%`
            : "—";
        const warnText = st.fitWarnings.length ? ` | 提示：${st.fitWarnings.join("；")}` : "";
        const confLabel =
          st.confidenceLevel === "high" ? "高" : st.confidenceLevel === "medium" ? "中" : "低";
        adaptDetailEl.hidden = false;
        adaptDetailEl.className = "v2-adapt-detail";
        adaptDetailEl.textContent =
          `当前 ${st.size} 码（缓存 ${st.cacheKey?.slice(0, 8) || "—"}）｜` +
          `松量：${easeEntries || "已按尺码表计算"}｜` +
          `外表面近似穿模 ${clipVal}（计算质量：${confLabel}）${warnText}`;
      } else {
        adaptDetailEl.hidden = true;
      }
    }

    if (fitStatusEl) {
      if (!cat || cat.source !== "remote" || !prod || !fit) {
        fitStatusEl.hidden = true;
      } else {
        fitStatusEl.hidden = false;
        fitStatusEl.textContent =
          `尺码参考（${prod.display_name || prod.product_id}）：推荐 ${fit.recommended_size} 码 · ${fit.explanation || fit.fit_summary}`;
      }
    }
  }

  function createOrUpdateTryOnEvent(productId: string, slot: SlotName, gen: number): TryOnEventRecord {
    const key = `${productId}|${activePresetId}|${slot}`;
    const existing = eventLedger.get(key);
    if (existing && (existing.state === "REPORTED" || existing.state === "LOADING")) {
      return existing;
    }
    const rec: TryOnEventRecord = {
      eventId: `web-${productId}-${activePresetId}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`,
      productId,
      slot,
      generation: gen,
      state: "CREATED",
    };
    eventLedger.set(key, rec);
    return rec;
  }

  async function reportRenderedEvents(cat: ActiveCatalog, gen: number, touchedEvents: TryOnEventRecord[]): Promise<void> {
    if (gen !== generationSeq) {
      for (const ev of touchedEvents) {
        if (ev.state !== "REPORTED") ev.state = "STALE";
      }
      return;
    }
    for (const ev of touchedEvents) {
      if (ev.state === "REPORTED") continue;
      ev.state = "RENDERED";
      try {
        await recordProductTryOn(cat, ev.productId, ev.eventId);
        ev.state = "REPORTED";
      } catch {
        // 保持同一 eventId 允许后续重试幂等上报
        ev.state = "FAILED";
      }
    }
  }

  async function scheduleAdaptation(
    reason: "body-switch" | "size-switch" | "selection-change" | "retry" | "initial",
    focusSlot?: SlotName,
  ): Promise<void> {
    const cat = deps.getCatalog();
    if (!cat || cat.source !== "remote") {
      renderSlotControls();
      return;
    }
    if (focusSlot) activeSlot = focusSlot;
    const gen = ++generationSeq;
    activeAbort?.abort();
    const controller = new AbortController();
    activeAbort = controller;

    const sel = deps.getSelection();
    const snapshotSizes: Record<SlotName, string> = { ...sizeBySlot };
    const { bodyId, bodyUrl } = resolveBodyTarget(cat);
    const isPresetBody = bodyId.toLowerCase().startsWith("preset-");
    const touchedEvents: TryOnEventRecord[] = [];

    const slotsToProcess: SlotName[] = ["inner_top", "bottom", "outerwear"];
    for (const s of slotsToProcess) {
      const prod = findProductForAsset(sel[s]);
      if (!prod) {
        delete adaptedUrlBySlot[s];
        adaptStateBySlot[s] = { status: "idle", size: snapshotSizes[s], fitWarnings: [] };
        delete fitBySlot[s];
      } else {
        adaptStateBySlot[s] = {
          ...adaptStateBySlot[s],
          status: "adapting",
          size: snapshotSizes[s],
          productId: prod.product_id,
          error: undefined,
        };
      }
    }
    renderSlotControls();

    // 1. 并行评估推荐尺码 + 适配独立基础层 (inner_top || bottom)
    const runSlotAdapt = async (slot: SlotName, innerAdaptKey?: string): Promise<string | undefined> => {
      const prod = findProductForAsset(sel[slot]);
      if (!prod) return undefined;

      const ev = createOrUpdateTryOnEvent(prod.product_id, slot, gen);
      ev.state = "LOADING";
      touchedEvents.push(ev);

      try {
        const fitReq = evaluateProductFit(
          cat,
          { product_id: prod.product_id, preset_id: bodyId },
        ).catch(() => null);

        const targetSize = snapshotSizes[slot];
        const availableSizes = Object.keys(prod.size_chart || {}).map((k) => k.toUpperCase());
        const resolvedSize = availableSizes.includes(targetSize.toUpperCase())
          ? targetSize.toUpperCase()
          : (availableSizes[0] || "M");
        sizeBySlot[slot] = resolvedSize;

        const adaptResp = await adaptGarmentForBody(
          cat,
          {
            product_id: prod.product_id,
            size: resolvedSize,
            ...(isPresetBody ? { preset_id: bodyId } : { person_id: bodyId }),
            ...(slot === "outerwear" && innerAdaptKey ? { inner_adaptation_key: innerAdaptKey } : {}),
          },
          controller.signal,
        );
        const fit = await fitReq;
        if (controller.signal.aborted || gen !== generationSeq) {
          ev.state = "STALE";
          return undefined;
        }
        if (fit) fitBySlot[slot] = fit;
        const fullUrl = resolveRemoteAssetUrl(cat.baseUrl, adaptResp.adapted_asset_url);
        adaptedUrlBySlot[slot] = fullUrl;
        adaptStateBySlot[slot] = {
          status: "ready",
          size: resolvedSize,
          productId: prod.product_id,
          cacheKey: adaptResp.cache_key,
          adaptedUrl: fullUrl,
          glbSha256: adaptResp.glb_sha256,
          report: adaptResp.report,
          confidenceLevel: adaptResp.confidence_level,
          fitWarnings: adaptResp.fit_warnings || [],
        };
        return adaptResp.cache_key;
      } catch (err) {
        if (controller.signal.aborted || gen !== generationSeq) {
          ev.state = "CANCELLED";
          return undefined;
        }
        ev.state = "FAILED";
        adaptStateBySlot[slot] = {
          ...adaptStateBySlot[slot],
          status: "error",
          error: err instanceof Error ? err.message : "适配请求失败",
        };
        return undefined;
      }
    };

    const [innerKey] = await Promise.all([
      runSlotAdapt("inner_top"),
      runSlotAdapt("bottom"),
    ]);

    if (controller.signal.aborted || gen !== generationSeq) return;

    // 2. 外套严格等待内层适配完成，并携带 inner_adaptation_key
    await runSlotAdapt("outerwear", innerKey);
    if (controller.signal.aborted || gen !== generationSeq) return;

    renderSlotControls();

    // 3. 原子提交 Three.js 场景并等待首帧渲染确认
    const renderedOk = await deps.applyAdaptedStage({
      personId: bodyId,
      personUrl: bodyUrl,
      personIsCustom: bodyId !== cat.personId && !isPresetBody,
      adaptedUrlBySlot: { ...adaptedUrlBySlot },
      generation: gen,
    });

    if (gen !== generationSeq) return;
    if (renderedOk) {
      await reportRenderedEvents(cat, gen, touchedEvents);
      if (reason === "size-switch" && focusSlot) {
        deps.onToast(`已更新${SLOT_LABELS[focusSlot]}为 ${sizeBySlot[focusSlot]} 码真实三维网格`);
      } else if (reason === "body-switch") {
        deps.onToast(`已切换人台至 ${bodyId} 并完成已穿衣物重适配`);
      }
    }
  }

  function renderCompare(): void {
    if (!compareBox) return;
    if (!compareA && !compareB) {
      compareBox.hidden = true;
      if (compareClearBtn) compareClearBtn.hidden = true;
      return;
    }
    compareBox.hidden = false;
    if (compareClearBtn) compareClearBtn.hidden = false;
    if (compareA && compareImgA && compareMetaA) {
      compareImgA.src = compareA.imgDataUrl;
      compareMetaA.textContent = compareA.label;
    }
    if (compareB && compareImgB && compareMetaB) {
      compareImgB.src = compareB.imgDataUrl;
      compareMetaB.textContent = compareB.label;
    }
    if (compareA && compareB && compareDelta) {
      const sel = deps.getSelection();
      const targetId = sel[activeSlot];
      const la = compareA.diag.layers.find((l) => l.key === targetId);
      const lb = compareB.diag.layers.find((l) => l.key === targetId);
      if (la && lb) {
        const dw = ((lb.bboxSize[0] - la.bboxSize[0]) * 100).toFixed(2);
        const dh = ((lb.bboxSize[1] - la.bboxSize[1]) * 100).toFixed(2);
        const dd = ((lb.bboxSize[2] - la.bboxSize[2]) * 100).toFixed(2);
        const changed = la.positionDigest !== lb.positionDigest ? "顶点已真实变化" : "顶点摘要相同";
        compareDelta.textContent = `${SLOT_LABELS[activeSlot]} BBox 差值：宽 ${dw}cm · 高 ${dh}cm · 深 ${dd}cm（${changed}：${la.positionDigest.slice(0, 6)}→${lb.positionDigest.slice(0, 6)}）`;
      } else {
        compareDelta.textContent = `人台高度：${(compareA.diag.personHeightM * 100).toFixed(1)}cm → ${(compareB.diag.personHeightM * 100).toFixed(1)}cm`;
      }
    } else if (compareDelta) {
      compareDelta.textContent = "已锁定对比视图 A，请切换尺码或体型后点击「对比当前 B」";
    }
  }

  function getActiveAdaptedUrls(): Partial<Record<SlotName, string>> {
    return { ...adaptedUrlBySlot };
  }

  function getActiveBodyOverride(): { personId: string; personUrl: string; isCustom: boolean } | null {
    const cat = deps.getCatalog();
    if (!cat || cat.source !== "remote") return null;
    const t = resolveBodyTarget(cat);
    if (t.bodyId === cat.personId && !activeBodyUrlOverride) return null;
    return {
      personId: t.bodyId,
      personUrl: t.bodyUrl,
      isCustom: !t.isPreset && t.bodyId !== cat.personId,
    };
  }

  async function refreshFitForSelection(): Promise<void> {
    const cat = deps.getCatalog();
    if (!cat || cat.source !== "remote") {
      renderSlotControls();
      return;
    }
    await scheduleAdaptation("selection-change");
  }

  async function syncCatalog(cat: ActiveCatalog): Promise<void> {
    if (!bar) return;
    activePresetId = cat.personId || "person-001";
    activeBodyUrlOverride = null;
    renderPresets();
    if (cat.source !== "remote") {
      products = [];
      for (const s of ["inner_top", "bottom", "outerwear"] as SlotName[]) {
        delete adaptedUrlBySlot[s];
        delete fitBySlot[s];
        adaptStateBySlot[s] = { status: "idle", size: sizeBySlot[s], fitWarnings: [] };
      }
      renderSlotControls();
      return;
    }
    try {
      const [ps, prods] = await Promise.all([
        fetchBodyPresets(cat.baseUrl, cat.token).catch(() => [] as BodyPreset[]),
        fetchStoreProducts(cat.baseUrl, cat.token).catch(() => [] as MerchantProduct[]),
      ]);
      presets = ps;
      products = prods;
      renderPresets();
      await scheduleAdaptation("initial");
    } catch {
      renderSlotControls();
    }
  }

  async function inspectShareFromUrl(): Promise<boolean> {
    const params = new URLSearchParams(window.location.search);
    let shareId = params.get("share");
    if (!shareId) {
      const m = /^\/share\/([A-Za-z0-9_-]+)/.exec(window.location.pathname);
      if (m) shareId = m[1];
    }
    if (!shareId) return false;
    const cat = deps.getCatalog();
    const baseUrl = cat?.baseUrl || "/api";
    if (shareBannerEl) {
      shareBannerEl.hidden = false;
      shareBannerEl.textContent = `正在加载公开只读搭配分享（${shareId}）…`;
    }
    try {
      const rec = await fetchPublicOutfitShare(baseUrl, shareId);
      const count = rec.garments?.length ?? rec.garment_ids?.length ?? 0;
      await deps.applyShareScene(rec, baseUrl);
      if (shareBannerEl) {
        shareBannerEl.textContent = `只读公开分享「${rec.title || shareId}」（${count} 件成衣 · 已隐藏私人人台与身体测量数据）`;
      }
      if (shareHintEl) {
        shareHintEl.textContent = `只读分享「${rec.title || shareId}」（${count} 件成衣）`;
      }
      deps.onToast(`已还原公开 3D 分享搭配：${rec.title || shareId}`);
      return true;
    } catch (err) {
      const msg = err instanceof Error ? err.message : "分享链接已失效或已取消";
      if (shareBannerEl) {
        shareBannerEl.hidden = false;
        shareBannerEl.textContent = `无法打开分享：${msg}`;
      }
      if (shareHintEl) shareHintEl.textContent = msg;
      deps.onToast(msg);
      return true;
    }
  }

  // 槽位切换事件
  document.querySelectorAll<HTMLButtonElement>("[data-v2-slot]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const s = btn.dataset.v2Slot as SlotName | undefined;
      if (s && s in SLOT_LABELS) {
        activeSlot = s;
        renderSlotControls();
      }
    });
  });

  // 同机位对比 A / B
  compareBtnA?.addEventListener("click", () => {
    const diag = deps.getDiagnostics();
    compareA = {
      label: `A · ${activePresetId} · ${SLOT_LABELS[activeSlot]} ${sizeBySlot[activeSlot]}`,
      imgDataUrl: deps.captureSnapshot(),
      camera: deps.getCameraState(),
      diag,
    };
    renderCompare();
    deps.onToast("已锁定当前机位为对比 A");
  });

  compareBtnB?.addEventListener("click", () => {
    if (!compareA) {
      deps.onToast("请先点击「锁定对比 A」");
      return;
    }
    deps.setCameraState(compareA.camera);
    const diag = deps.getDiagnostics();
    compareB = {
      label: `B · ${activePresetId} · ${SLOT_LABELS[activeSlot]} ${sizeBySlot[activeSlot]}`,
      imgDataUrl: deps.captureSnapshot(),
      camera: compareA.camera,
      diag,
    };
    renderCompare();
    deps.onToast("已完成同机位 A/B 对比");
  });

  compareClearBtn?.addEventListener("click", () => {
    compareA = null;
    compareB = null;
    renderCompare();
  });

  openBodyBtn?.addEventListener("click", () => {
    if (errEl) errEl.hidden = true;
    dialog?.showModal();
  });
  closeX?.addEventListener("click", () => dialog?.close());

  form?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const cat = deps.getCatalog();
    if (!cat || cat.source !== "remote") {
      if (errEl) {
        errEl.textContent = "请先连接远端 2.0 服务端再生成自定义全身人台";
        errEl.hidden = false;
      }
      return;
    }
    if (submitBtn) submitBtn.disabled = true;
    if (errEl) errEl.hidden = true;
    try {
      const num = (id: string) => Number((document.getElementById(id) as HTMLInputElement).value);
      const res = await generateCustomBody(cat, {
        height_cm: num("v2BodyHeight"),
        weight_kg: num("v2BodyWeight"),
        chest_cm: num("v2BodyChest"),
        waist_cm: num("v2BodyWaist"),
        hip_cm: num("v2BodyHip"),
        engine: "auto",
        register_preset: true,
      });
      dialog?.close();
      activePresetId = res.person_id;
      activeBodyUrlOverride = resolveRemoteAssetUrl(cat.baseUrl, res.asset_url);
      // 刷新预设列表但保持当前商品目录不丢失
      presets = await fetchBodyPresets(cat.baseUrl, cat.token).catch(() => presets);
      renderPresets();
      await scheduleAdaptation("body-switch");
      deps.onToast(`已生成并切换专属人台 ${res.person_id}（${res.generation_engine}）`);
    } catch (err) {
      if (errEl) {
        errEl.textContent = err instanceof Error ? err.message : "生成失败";
        errEl.hidden = false;
      }
    } finally {
      if (submitBtn) submitBtn.disabled = false;
    }
  });

  shareBtn?.addEventListener("click", async () => {
    const cat = deps.getCatalog();
    const sel = deps.getSelection();
    const gids = (["inner_top", "bottom", "outerwear"] as SlotName[])
      .map((s) => sel[s])
      .filter((id): id is string => Boolean(id));
    if (!cat || cat.source !== "remote") {
      deps.onToast("请先连接远端服务端后再生成分享链接");
      return;
    }
    if (!gids.length) {
      deps.onToast("请先至少选择一件试穿成衣");
      return;
    }
    try {
      const created = await createOutfitShare(cat, {
        person_id: cat.personId,
        catalog_version: cat.catalogVersion,
        garment_ids: gids,
        title: `衣序搭配（${gids.length} 件）`,
      });
      lastShareId = created.share_id;
      if (cancelShareBtn) cancelShareBtn.hidden = false;
      if (shareHintEl) shareHintEl.textContent = `分享码：${created.share_id}`;
      const shareLink = `${window.location.origin}${window.location.pathname}?share=${encodeURIComponent(created.share_id)}`;
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(shareLink).catch(() => {});
      }
      deps.onToast(`已生成只读分享链接（${created.share_id}）`);
    } catch (err) {
      deps.onToast(err instanceof Error ? err.message : "生成分享链接失败");
    }
  });

  cancelShareBtn?.addEventListener("click", async () => {
    const cat = deps.getCatalog();
    if (!cat || !lastShareId) return;
    try {
      await deleteOutfitShare(cat, lastShareId);
      deps.onToast(`已取消分享 ${lastShareId}`);
      lastShareId = null;
      cancelShareBtn.hidden = true;
      if (shareHintEl) shareHintEl.textContent = "已取消分享";
    } catch (err) {
      deps.onToast(err instanceof Error ? err.message : "取消分享失败");
    }
  });

  renderPresets();
  renderSlotControls();
  return {
    syncCatalog,
    refreshFitForSelection,
    scheduleAdaptation,
    inspectShareFromUrl,
    getActiveAdaptedUrls,
    getActiveBodyOverride,
    getState: () => ({
      activePresetId,
      activeSlot,
      sizeBySlot: { ...sizeBySlot },
      adaptStateBySlot: { ...adaptStateBySlot },
      adaptedUrlBySlot: { ...adaptedUrlBySlot },
    }),
  };
}
