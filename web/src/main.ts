import "./styles.css";
import {
  ActiveCatalog,
  CatalogAsset,
  MAX_GLB_UPLOAD_BYTES,
  OCCASION_CARDS,
  QUICK_PREFERENCES,
  QUICK_SCENES,
  RemotePersonSummary,
  SlotName,
  deleteCustomLook,
  deleteRemoteGarment,
  fetchLocalCatalog,
  fetchRemoteCatalog,
  fetchRemotePersons,
  loadSavedLooks,
  loadServerConfig,
  requestRecommendation,
  resolveGarmentMeta,
  resolveRemoteAssetUrl,
  saveCustomLook,
  saveServerConfig,
  uploadAssetToServer,
} from "./catalog";
import { createAuthPanelController } from "./authPanel";
import { FloatingGarmentStage, type FloatingGarmentItem } from "./floatingGarmentStage";
import { createMerchantUploadController } from "./merchantUpload";
import { createMerchantWorkbenchController } from "./merchantWorkbench";
import {
  DEFAULT_FIT_OFFSET,
  FitOffset,
  StoredCustomAsset,
  deleteCustomAsset,
  listCustomAssets,
  putCustomAsset,
  setActiveCustomPerson,
  updateCustomFitOffset,
} from "./customStore";
import {
  BakedPhotoResult,
  PhotoBakeMode,
  analyzeAndBakeClothingTexture,
  buildCustomGarmentGlb,
} from "./garmentMaker";
import { PosterTheme, renderEditorialPoster } from "./poster";
import { escapeHtml, safeImageUrl, setFileSummary } from "./dom";
import { createV2ConsumerBar } from "./v2ConsumerBar";
import { CameraPreset, LayerMeshSpec, OotdStageViewer, StudioBackdrop } from "./viewer";

const SLOT_SHORT_LABELS: Record<SlotName, string> = {
  inner_top: "内搭",
  outerwear: "外套",
  bottom: "下装",
};

type FilterValue = "all" | SlotName;

// --------- 状态管理与 DOM 引用 ---------
const stagePane = document.getElementById("stagePane")!;
const stageMount = document.getElementById("stageMount")!;
const stageLoader = document.getElementById("stageLoader")!;
const stageLoaderText = document.getElementById("stageLoaderText")!;
const gestureHint = document.getElementById("gestureHint")!;
const sourceDot = document.getElementById("sourceDot")!;
const sourceLabel = document.getElementById("sourceLabel")!;
const wornSummaryText = document.getElementById("wornSummaryText")!;
const techSpecsBody = document.getElementById("techSpecsBody")!;
const outfitCountNote = document.getElementById("outfitCountNote")!;
const activeOutfitStrip = document.getElementById("activeOutfitStrip")!;
const garmentCountMeta = document.getElementById("garmentCountMeta")!;
const garmentGrid = document.getElementById("garmentGrid")!;
const occasionGrid = document.getElementById("occasionGrid")!;
const quickChips = document.getElementById("quickChips")!;
const lookbookList = document.getElementById("lookbookList")!;
const sceneInput = document.getElementById("sceneInput") as HTMLInputElement;
const prefInput = document.getElementById("prefInput") as HTMLInputElement;
const aiResultCard = document.getElementById("aiResultCard")!;
const aiModeBadge = document.getElementById("aiModeBadge")!;
const aiReasonText = document.getElementById("aiReasonText")!;
const toastBanner = document.getElementById("toastBanner")!;

// 外部 GLB 成衣贴合微调控件
const fitAdjustBar = document.getElementById("fitAdjustBar")!;
const fitAdjustTitle = document.getElementById("fitAdjustTitle")!;
const fitYRange = document.getElementById("fitYRange") as HTMLInputElement;
const fitZRange = document.getElementById("fitZRange") as HTMLInputElement;
const fitScaleRange = document.getElementById("fitScaleRange") as HTMLInputElement;
const fitYVal = document.getElementById("fitYVal")!;
const fitZVal = document.getElementById("fitZVal")!;
const fitScaleVal = document.getElementById("fitScaleVal")!;

// 弹窗控件
const serverDialog = document.getElementById("serverDialog") as HTMLDialogElement;
const serverUrlInput = document.getElementById("serverUrlInput") as HTMLInputElement;
const serverTokenInput = document.getElementById("serverTokenInput") as HTMLInputElement;
const serverDialogError = document.getElementById("serverDialogError")!;

const posterDialog = document.getElementById("posterDialog") as HTMLDialogElement;
const posterPreviewImg = document.getElementById("posterPreviewImg") as HTMLImageElement;

const uploadDialog = document.getElementById("uploadDialog") as HTMLDialogElement;
const photoFileInput = document.getElementById("photoFileInput") as HTMLInputElement;
const photoTexturePreview = document.getElementById("photoTexturePreview") as HTMLImageElement;
const photoDropPlaceholder = document.getElementById("photoDropPlaceholder")!;
const photoZoomInput = document.getElementById("photoZoomInput") as HTMLInputElement;
const photoOffsetYInput = document.getElementById("photoOffsetYInput") as HTMLInputElement;
const photoNameInput = document.getElementById("photoNameInput") as HTMLInputElement;
const photoSyncRemoteRow = document.getElementById("photoSyncRemoteRow")!;
const photoSyncRemoteChk = document.getElementById("photoSyncRemoteChk") as HTMLInputElement;
const photoUploadErr = document.getElementById("photoUploadErr")!;
const buildPhotoGarmentBtn = document.getElementById("buildPhotoGarmentBtn") as HTMLButtonElement;

const glbFileInput = document.getElementById("glbFileInput") as HTMLInputElement;
const glbFileSummary = document.getElementById("glbFileSummary")!;
const glbNameInput = document.getElementById("glbNameInput") as HTMLInputElement;
const glbSyncRemoteRow = document.getElementById("glbSyncRemoteRow")!;
const glbSyncRemoteChk = document.getElementById("glbSyncRemoteChk") as HTMLInputElement;
const glbUploadErr = document.getElementById("glbUploadErr")!;
const importGlbBtn = document.getElementById("importGlbBtn") as HTMLButtonElement;
const customPersonList = document.getElementById("customPersonList")!;

const scanRemoteNotice = document.getElementById("scanRemoteNotice")!;
const scanSlotRow = document.getElementById("scanSlotRow")!;
const scanVideoInput = document.getElementById("scanVideoInput") as HTMLInputElement;
const scanFileSummary = document.getElementById("scanFileSummary")!;
const scanNameInput = document.getElementById("scanNameInput") as HTMLInputElement;
const scanFastChk = document.getElementById("scanFastChk") as HTMLInputElement;
const scanProgressCard = document.getElementById("scanProgressCard")!;
const scanStageText = document.getElementById("scanStageText")!;
const scanProgressPct = document.getElementById("scanProgressPct")!;
const scanProgressFill = document.getElementById("scanProgressFill")!;
const scanMessageText = document.getElementById("scanMessageText")!;
const scanUploadErr = document.getElementById("scanUploadErr")!;
const submitScanJobBtn = document.getElementById("submitScanJobBtn") as HTMLButtonElement;
const cancelScanJobBtn = document.getElementById("cancelScanJobBtn") as HTMLButtonElement;
const remotePersonBar = document.getElementById("remotePersonBar")!;
const remotePersonSelect = document.getElementById("remotePersonSelect") as HTMLSelectElement;
const remotePersonSpecs = document.getElementById("remotePersonSpecs")!;

const viewer = new OotdStageViewer(stageMount);

let baseCatalog: ActiveCatalog | null = null;
let activeCatalog: ActiveCatalog | null = null;
let remotePersonsList: RemotePersonSummary[] = [];
let customStoredAssets: StoredCustomAsset[] = [];
let activeFilter: FilterValue = "all";
const selection: Record<SlotName, string | null> = {
  inner_top: null,
  outerwear: null,
  bottom: null,
};
const thumbUrls = new Map<string, string>();
let lastReason = "";
let toastTimer: number | null = null;
let activePosterTheme: PosterTheme = "editorial";
let latestPosterDataUrl = "";
let activeFitTargetId: string | null = null;

// 上传弹窗临时状态
let selectedPhotoFile: File | null = null;
let selectedPhotoMode: PhotoBakeMode = "full";
let selectedTemplateId = "top-001";
let selectedTemplateSlot: SlotName = "inner_top";
let latestBakedPhoto: BakedPhotoResult | null = null;
let selectedGlbFile: File | null = null;
let selectedGlbRole: "person" | SlotName = "person";

// --------- Top-layer 对话框平滑退场与 light-dismiss 统一兜底 ---------
let supportsDisplayTransitionCache: boolean | undefined;
function canTransitionDisplay(): boolean {
  if (supportsDisplayTransitionCache !== undefined) return supportsDisplayTransitionCache;
  if (!window.CSS?.supports?.("transition-behavior", "allow-discrete") || !document.body) {
    return false;
  }
  const probe = document.createElement("div");
  probe.style.cssText = "transition: display 1s allow-discrete !important; display: block;";
  document.body.appendChild(probe);
  getComputedStyle(probe).display;
  probe.style.display = "none";
  supportsDisplayTransitionCache = getComputedStyle(probe).display === "block";
  probe.remove();
  return supportsDisplayTransitionCache;
}

function supportsTopLayerExit(): boolean {
  return Boolean(window.CSS?.supports?.("overlay", "auto") && canTransitionDisplay());
}

async function closeTopLayer(element: HTMLDialogElement): Promise<void> {
  if (!element.open) return;
  if (!supportsTopLayerExit()) {
    element.setAttribute("data-closing", "");
    const animations = element.getAnimations({ subtree: true });
    if (animations.length > 0) {
      await Promise.race([
        Promise.allSettled(animations.map((a) => a.finished)),
        new Promise((r) => setTimeout(r, 1200)),
      ]);
    }
    if (!element.hasAttribute("data-closing")) return;
    element.removeAttribute("data-closing");
  }
  element.close();
}

function bindDialogLightDismiss(dialog: HTMLDialogElement): void {
  dialog.addEventListener("cancel", (event) => {
    event.preventDefault();
    void closeTopLayer(dialog);
  });

  if (!("closedBy" in HTMLDialogElement.prototype)) {
    dialog.addEventListener("click", (event) => {
      if (event.target !== dialog) return;
      const rect = dialog.getBoundingClientRect();
      const inside =
        rect.top <= event.clientY &&
        event.clientY <= rect.top + rect.height &&
        rect.left <= event.clientX &&
        event.clientX <= rect.left + rect.width;
      if (!inside) {
        void closeTopLayer(dialog);
      }
    });
  }
}

bindDialogLightDismiss(serverDialog);
bindDialogLightDismiss(posterDialog);
bindDialogLightDismiss(uploadDialog);

function showToast(msg: string): void {
  toastBanner.textContent = msg;
  toastBanner.hidden = false;
  if (toastTimer) window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => {
    toastBanner.hidden = true;
  }, 2400);
}

function patchThumbnailImages(assetId: string, dataUrl: string): void {
  document.querySelectorAll<HTMLImageElement>(`img[data-thumb-id="${CSS.escape(assetId)}"]`).forEach((img) => {
    img.src = dataUrl;
    img.classList.add("is-ready");
    const skel = img.parentElement?.querySelector<HTMLElement>(".thumb-skeleton");
    if (skel) skel.hidden = true;
  });
}

// --------- 将 IndexedDB 中的自定义人台与自制/导入成衣合并进 ActiveCatalog ---------
function rebuildMergedCatalog(base: ActiveCatalog, stored: StoredCustomAsset[]): ActiveCatalog {
  const customPerson = stored.find((x) => x.assetType === "person" && x.active);
  let effectivePerson = base.person;
  if (customPerson) {
    const memUrl = `memory://${customPerson.id}`;
    viewer.registerMemoryGlb(memUrl, customPerson.glbBuffer);
    effectivePerson = {
      assetId: customPerson.id,
      assetType: "person",
      displayName: customPerson.displayName,
      tags: ["custom"],
      available: true,
      slot: "body",
      layer: 0,
      coversSlots: [],
      url: memUrl,
      isCustom: true,
    };
  }

  const baseIds = new Set(base.garments.map((g) => g.assetId));
  const customGarments: CatalogAsset[] = stored
    .filter((x) => x.assetType === "garment" && !baseIds.has(x.id))
    .map((x) => {
      const memUrl = `memory://${x.id}`;
      viewer.registerMemoryGlb(memUrl, x.glbBuffer);
      const short = x.displayName.slice(0, 7);
      const mini = x.displayName.slice(0, 4);
      return {
        assetId: x.id,
        assetType: "garment",
        displayName: x.displayName,
        tags: ["custom", x.slot],
        available: true,
        slot: x.slot,
        layer: x.slot === "outerwear" ? 2 : 1,
        coversSlots: x.slot === "outerwear" ? ["inner_top"] : [],
        url: memUrl,
        isCustom: true,
        isPhotoGenerated: x.styleTag === "照片定制",
        fitOffset: x.fitOffset || DEFAULT_FIT_OFFSET,
        customMeta: {
          shortName: short,
          miniName: mini,
          fabricNote: x.fabricNote,
          styleTag: x.styleTag,
          primaryColor: x.primaryColor,
          secondaryColor: x.primaryColor,
          hasWeave: false,
        },
      };
    });

  return {
    ...base,
    person: effectivePerson,
    garments: [...customGarments, ...base.garments],
  };
}

// --------- 渲染 UI 与同步 3D 场景 ---------
function getWornGarments(): CatalogAsset[] {
  if (!activeCatalog) return [];
  const byId = new Map(activeCatalog.garments.map((g) => [g.assetId, g]));
  return (["bottom", "inner_top", "outerwear"] as SlotName[])
    .map((slot) => selection[slot])
    .filter((id): id is string => Boolean(id))
    .map((id) => byId.get(id))
    .filter((g): g is CatalogAsset => Boolean(g));
}

function refreshFitAdjustPanel(): void {
  const worn = getWornGarments();
  // 优先针对穿在身上的外部自由 GLB（非标准版型贴图定制）弹出贴合微调滑块
  const adjustable = worn.find((g) => g.isCustom && !g.isPhotoGenerated);
  if (!adjustable) {
    activeFitTargetId = null;
    fitAdjustBar.hidden = true;
    return;
  }
  activeFitTargetId = adjustable.assetId;
  const off = adjustable.fitOffset || DEFAULT_FIT_OFFSET;
  fitAdjustTitle.textContent = `贴合微调 · ${resolveGarmentMeta(adjustable).miniName}`;
  fitYRange.value = off.y.toFixed(2);
  fitZRange.value = off.z.toFixed(2);
  fitScaleRange.value = off.scale.toFixed(2);
  fitYVal.textContent = off.y.toFixed(2);
  fitZVal.textContent = off.z.toFixed(2);
  fitScaleVal.textContent = off.scale.toFixed(2);
  fitAdjustBar.hidden = false;
}

async function syncStageScene(overrideOpts?: {
  personId?: string;
  personUrl?: string;
  personIsCustom?: boolean;
  adaptedUrlBySlot?: Partial<Record<SlotName, string>>;
}): Promise<boolean> {
  if (!activeCatalog) return false;
  const worn = getWornGarments();
  const headers: Record<string, string> | undefined =
    activeCatalog.source === "remote"
      ? {
          "ngrok-skip-browser-warning": "true",
          ...(activeCatalog.token ? { Authorization: `Bearer ${activeCatalog.token}` } : {}),
        }
      : undefined;

  const bodyOv = overrideOpts?.personUrl
    ? {
        personId: overrideOpts.personId || activeCatalog.person.assetId,
        personUrl: overrideOpts.personUrl,
        isCustom: Boolean(overrideOpts.personIsCustom),
      }
    : v2ConsumerBar.getActiveBodyOverride();

  const effectivePersonKey = bodyOv?.personId || activeCatalog.person.assetId;
  const effectivePersonUrl = bodyOv?.personUrl || activeCatalog.person.url;
  const adaptedUrls = overrideOpts?.adaptedUrlBySlot ?? v2ConsumerBar.getActiveAdaptedUrls();

  const specs: LayerMeshSpec[] = [
    {
      key: effectivePersonKey,
      url: effectivePersonUrl,
      headers: activeCatalog.person.isCustom && !bodyOv ? undefined : headers,
      // 严禁对标准预设 S/M/L 自动归一化高度，否则会抵消不同体型真实身高差
      normalizePerson: Boolean(activeCatalog.person.isCustom && !bodyOv),
    },
    ...worn.map((g) => {
      const slotKey = g.slot as SlotName;
      const adaptedUrl = adaptedUrls[slotKey];
      return {
        key: g.assetId,
        url: adaptedUrl || g.url,
        headers: g.isCustom && !adaptedUrl ? undefined : headers,
        fitOffset: adaptedUrl ? undefined : g.fitOffset,
      };
    }),
  ];

  stageLoader.hidden = false;
  stageLoaderText.textContent = worn.length
    ? `正在更换 ${worn.map((g) => resolveGarmentMeta(g).shortName).join(" + ")}…`
    : "正在加载试衣模型…";
  let renderedOk = false;
  try {
    const seq = await viewer.setOutfitLayers(specs, effectivePersonKey);
    renderedOk = await viewer.awaitRenderedFrame(seq);
  } catch (err) {
    showToast(err instanceof Error ? err.message : "试衣模型加载失败");
  } finally {
    stageLoader.hidden = true;
  }
  updateStatusBadges();
  refreshFitAdjustPanel();
  return renderedOk;
}

function updateStatusBadges(): void {
  if (!activeCatalog) return;
  const worn = getWornGarments();
  wornSummaryText.textContent = worn.length
    ? worn.map((g) => resolveGarmentMeta(g).shortName).join(" · ")
    : "尚未挑选单品";
  outfitCountNote.textContent = `已搭 ${worn.length} 件`;
}

function renderActiveOutfitStrip(): void {
  if (!activeCatalog) return;
  const byId = new Map(activeCatalog.garments.map((g) => [g.assetId, g]));
  const slots: SlotName[] = ["inner_top", "outerwear", "bottom"];
  activeOutfitStrip.innerHTML = "";

  for (const slot of slots) {
    const assetId = selection[slot];
    const garment = assetId ? byId.get(assetId) : undefined;
    const meta = garment ? resolveGarmentMeta(garment) : null;
    const thumb = garment ? thumbUrls.get(garment.assetId) : undefined;
    const isFilterHit = activeFilter === slot;

    const slotCard = document.createElement("div");
    slotCard.className = `slot-mini-card${garment ? "" : " is-empty"}${isFilterHit ? " is-filter-active" : ""}`;
    slotCard.setAttribute("role", "button");
    slotCard.tabIndex = 0;
    slotCard.title = `筛选${SLOT_SHORT_LABELS[slot]}`;

    slotCard.innerHTML = `
      <div class="slot-mini-thumb">
        ${
          garment
            ? `<img class="garment-thumb-img${thumb ? " is-ready" : ""}" data-thumb-id="${escapeHtml(garment.assetId)}" ${thumb ? `src="${safeImageUrl(thumb)}"` : ""} alt="${escapeHtml(meta!.shortName)}" />`
            : `<span class="slot-mini-placeholder">—</span>`
        }
      </div>
      <div class="slot-mini-info">
        <span class="slot-mini-label">${escapeHtml(SLOT_SHORT_LABELS[slot])}</span>
        <span class="slot-mini-name">${escapeHtml(meta ? meta.miniName : "未穿外套")}</span>
      </div>
      ${
        slot === "outerwear" && garment
          ? `<button type="button" class="slot-mini-clear" aria-label="脱掉外套" title="脱掉外套">✕</button>`
          : ""
      }
    `;

    slotCard.addEventListener("click", (e) => {
      const target = e.target as HTMLElement;
      if (target.closest(".slot-mini-clear")) {
        selection.outerwear = null;
        renderActiveOutfitStrip();
        renderGarmentGrid();
        void syncStageScene();
        showToast("已脱掉外套，仅展示内搭与下装");
        return;
      }
      setActiveFilter(activeFilter === slot ? "all" : slot);
    });

    slotCard.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        setActiveFilter(activeFilter === slot ? "all" : slot);
      }
    });

    activeOutfitStrip.appendChild(slotCard);
  }
}

function setActiveFilter(next: FilterValue): void {
  activeFilter = next;
  document.querySelectorAll<HTMLButtonElement>(".filter-btn").forEach((b) => {
    b.classList.toggle("is-active", b.dataset.filter === next);
  });
  renderActiveOutfitStrip();
  renderGarmentGrid();
}

async function handleDeleteCustomGarment(g: CatalogAsset): Promise<void> {
  if (!baseCatalog || !activeCatalog) return;
  if (g.isCustom) {
    await deleteCustomAsset(g.assetId);
    customStoredAssets = await listCustomAssets();
  } else if (activeCatalog.source === "remote") {
    baseCatalog = await deleteRemoteGarment(baseCatalog, g.assetId);
  }
  activeCatalog = rebuildMergedCatalog(baseCatalog, customStoredAssets);
  const slotKey = g.slot as SlotName;
  if (selection[slotKey] === g.assetId) {
    const fallback = activeCatalog.garments.find((x) => x.slot === slotKey);
    selection[slotKey] = slotKey === "outerwear" ? null : (fallback?.assetId ?? null);
  }
  renderActiveOutfitStrip();
  renderGarmentGrid();
  renderLookbook();
  void syncStageScene();
  showToast(`已移除「${resolveGarmentMeta(g).shortName}」`);
}

function renderGarmentGrid(): void {
  if (!activeCatalog) return;
  const slotOrder: Record<string, number> = { inner_top: 0, outerwear: 1, bottom: 2 };
  const filtered = activeCatalog.garments
    .filter((g) => activeFilter === "all" || g.slot === activeFilter)
    .sort((a, b) => {
      const customDiff = (b.isCustom ? 1 : 0) - (a.isCustom ? 1 : 0);
      if (customDiff !== 0) return customDiff;
      return (slotOrder[a.slot] ?? 9) - (slotOrder[b.slot] ?? 9);
    });

  garmentCountMeta.textContent = `${filtered.length} 件单品`;
  garmentGrid.innerHTML = "";

  if (activeFilter === "outerwear") {
    const noOuter = selection.outerwear === null;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `garment-card remove-outer-card${noOuter ? " is-selected" : ""}`;
    btn.innerHTML = `
      <div>
        <div class="card-title">${noOuter ? "当前已脱掉外套" : "脱掉外套"}</div>
        <div class="card-sub">单穿内搭与下装展示轮廓</div>
      </div>
      <span class="card-tag">${noOuter ? "已生效" : "点击切换"}</span>
    `;
    btn.addEventListener("click", () => {
      if (selection.outerwear !== null) {
        selection.outerwear = null;
        renderActiveOutfitStrip();
        renderGarmentGrid();
        void syncStageScene();
      }
    });
    garmentGrid.appendChild(btn);
  }

  for (const g of filtered) {
    const meta = resolveGarmentMeta(g);
    const slotKey = (g.slot in SLOT_SHORT_LABELS ? g.slot : "inner_top") as SlotName;
    const isSel = selection[slotKey] === g.assetId;
    const thumb = thumbUrls.get(g.assetId);
    const canDelete = Boolean(g.isCustom || g.assetId.startsWith("custom-"));

    const card = document.createElement("div");
    card.className = `garment-card${isSel ? " is-selected" : ""}`;
    card.setAttribute("role", "button");
    card.tabIndex = 0;
    card.innerHTML = `
      <div class="garment-thumb-well">
        <div class="thumb-skeleton" ${thumb ? "hidden" : ""}></div>
        <img
          class="garment-thumb-img${thumb ? " is-ready" : ""}"
          data-thumb-id="${escapeHtml(g.assetId)}"
          ${thumb ? `src="${safeImageUrl(thumb)}"` : ""}
          alt="${escapeHtml(meta.shortName)}"
        />
        <span class="garment-slot-chip">${escapeHtml(SLOT_SHORT_LABELS[slotKey])}</span>
        <button type="button" class="garment-float-btn" aria-label="3D 细看 ${escapeHtml(meta.shortName)}" title="3D 细看">3D 细看</button>
        ${isSel ? '<span class="selected-check" aria-label="已上身">✓</span>' : ""}
        ${canDelete ? '<button type="button" class="delete-custom-btn" aria-label="删除此自定义单品" title="删除">✕</button>' : ""}
      </div>
      <div class="card-body">
        <div class="card-title-row">
          <span class="card-title-main">
            <span class="fabric-dot" style="background:${escapeHtml(meta.primaryColor)}" aria-hidden="true"></span>
            <span class="card-title">${escapeHtml(meta.shortName)}</span>
          </span>
          <span class="card-tag">${escapeHtml(meta.styleTag)}</span>
        </div>
        <span class="card-sub">${escapeHtml(meta.fabricNote)}</span>
      </div>
    `;

    const floatBtn = card.querySelector<HTMLButtonElement>(".garment-float-btn");
    const floatItemForCard = buildFloatingGarmentItem(g);
    floatingGarmentStage.observeCardForPreload(card, floatItemForCard);
    floatBtn?.addEventListener("pointerdown", () => {
      floatingGarmentStage.preloadItem(buildFloatingGarmentItem(g));
    });

    card.addEventListener("click", (e) => {
      const target = e.target as HTMLElement;
      if (target.closest(".garment-float-btn")) {
        e.stopPropagation();
        const originEl = (card.querySelector<HTMLElement>(".garment-thumb-well") ?? card) as HTMLElement;
        openFloatingGarmentInspect(g, originEl);
        return;
      }
      if (target.closest(".delete-custom-btn")) {
        e.stopPropagation();
        void handleDeleteCustomGarment(g).catch((err) => {
          showToast(err instanceof Error ? err.message : "删除失败");
        });
        return;
      }
      if (slotKey === "outerwear" && selection.outerwear === g.assetId) {
        selection.outerwear = null;
        showToast("已脱掉外套");
      } else {
        selection[slotKey] = g.assetId;
      }
      renderActiveOutfitStrip();
      renderGarmentGrid();
      if (activeCatalog?.source === "remote") {
        // 远端模式统一经由 adapt -> setOutfitLayers -> awaitRenderedFrame -> 上报试穿事件
        void v2ConsumerBar.refreshFitForSelection();
      } else {
        void syncStageScene();
      }
    });

    card.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        card.click();
      }
    });
    garmentGrid.appendChild(card);
  }
}

function renderCustomPersonList(): void {
  const persons = customStoredAssets.filter((x) => x.assetType === "person");
  const hasCustomActive = persons.some((x) => x.active);
  customPersonList.innerHTML = "";

  const defaultRow = document.createElement("div");
  defaultRow.className = `custom-person-row${!hasCustomActive ? " is-active" : ""}`;
  const baseLabel = baseCatalog
    ? `${baseCatalog.personDisplayName}（${baseCatalog.source === "remote" ? "云端当前模特" : "本地标准模特"}）`
    : "基础默认人台";
  defaultRow.innerHTML = `
    <span>${escapeHtml(baseLabel)}</span>
    <div class="custom-person-actions">
      ${
        !hasCustomActive
          ? '<span class="card-tag">使用中</span>'
          : '<button type="button" class="text-action" data-use-default="1">切回默认</button>'
      }
    </div>
  `;
  defaultRow.querySelector("[data-use-default]")?.addEventListener("click", async () => {
    await setActiveCustomPerson(null);
    customStoredAssets = await listCustomAssets();
    if (baseCatalog) {
      activeCatalog = rebuildMergedCatalog(baseCatalog, customStoredAssets);
      void syncStageScene();
    }
    renderCustomPersonList();
    showToast("已切回默认人台");
  });
  customPersonList.appendChild(defaultRow);

  for (const p of persons) {
    const row = document.createElement("div");
    row.className = `custom-person-row${p.active ? " is-active" : ""}`;
    row.innerHTML = `
      <span>${escapeHtml(p.displayName)}</span>
      <div class="custom-person-actions">
        ${
          p.active
            ? '<span class="card-tag">使用中</span>'
            : '<button type="button" class="text-action" data-activate="1">启用</button>'
        }
        <button type="button" class="text-action" data-del="1" style="color:var(--coral)">删除</button>
      </div>
    `;
    row.querySelector("[data-activate]")?.addEventListener("click", async () => {
      await setActiveCustomPerson(p.id);
      customStoredAssets = await listCustomAssets();
      if (baseCatalog) {
        activeCatalog = rebuildMergedCatalog(baseCatalog, customStoredAssets);
        void syncStageScene();
      }
      renderCustomPersonList();
      showToast(`已切换人台为「${p.displayName}」`);
    });
    row.querySelector("[data-del]")?.addEventListener("click", async () => {
      await deleteCustomAsset(p.id);
      customStoredAssets = await listCustomAssets();
      if (baseCatalog) {
        activeCatalog = rebuildMergedCatalog(baseCatalog, customStoredAssets);
        void syncStageScene();
      }
      renderCustomPersonList();
      showToast(`已移除人台「${p.displayName}」`);
    });
    customPersonList.appendChild(row);
  }
}

function pickRandomOutfit(): void {
  if (!activeCatalog) return;
  const inners = activeCatalog.garments.filter((g) => g.slot === "inner_top");
  const bottoms = activeCatalog.garments.filter((g) => g.slot === "bottom");
  const outers = activeCatalog.garments.filter((g) => g.slot === "outerwear");
  if (!inners.length || !bottoms.length) return;

  const outerOptions: Array<CatalogAsset | null> = [null, ...outers];
  const currentSig = `${selection.inner_top}|${selection.bottom}|${selection.outerwear ?? ""}`;

  const combos: Array<{ inner: CatalogAsset; bottom: CatalogAsset; outer: CatalogAsset | null }> = [];
  for (const i of inners) {
    for (const b of bottoms) {
      for (const o of outerOptions) {
        const sig = `${i.assetId}|${b.assetId}|${o?.assetId ?? ""}`;
        if (sig !== currentSig) combos.push({ inner: i, bottom: b, outer: o });
      }
    }
  }
  if (!combos.length) return;

  const picked = combos[Math.floor(Math.random() * combos.length)];
  selection.inner_top = picked.inner.assetId;
  selection.bottom = picked.bottom.assetId;
  selection.outerwear = picked.outer?.assetId ?? null;
  lastReason = "";
  renderActiveOutfitStrip();
  renderGarmentGrid();
  void syncStageScene();
  const label = [picked.inner, picked.bottom, picked.outer]
    .filter((x): x is CatalogAsset => Boolean(x))
    .map((x) => resolveGarmentMeta(x).miniName)
    .join(" + ");
  showToast(`已切换随机灵感：${label}`);
}

async function generatePosterPreview(): Promise<void> {
  const worn = getWornGarments();
  if (!worn.length) {
    showToast("请先挑选至少一件成衣");
    return;
  }
  const headers: Record<string, string> | undefined =
    activeCatalog?.source === "remote"
      ? {
          "ngrok-skip-browser-warning": "true",
          ...(activeCatalog.token ? { Authorization: `Bearer ${activeCatalog.token}` } : {}),
        }
      : undefined;

  const items = await Promise.all(
    worn.map(async (g) => {
      const meta = resolveGarmentMeta(g);
      let thumb = thumbUrls.get(g.assetId);
      if (!thumb) {
        thumb = await viewer.renderGarmentThumbnail(g.url, g.isCustom ? undefined : headers).catch(() => "");
        if (thumb) {
          thumbUrls.set(g.assetId, thumb);
          patchThumbnailImages(g.assetId, thumb);
        }
      }
      return {
        shortName: meta.shortName,
        fabricNote: meta.fabricNote,
        colorHex: meta.primaryColor,
        thumbUrl: thumb,
      };
    })
  );

  const stageCanvas = viewer.captureTransparentStageCanvas();
  latestPosterDataUrl = await renderEditorialPoster({
    stageCanvas,
    theme: activePosterTheme,
    sceneLabel: sceneInput.value.trim() || "日常穿搭",
    reasonText: lastReason,
    items,
  });
  posterPreviewImg.src = latestPosterDataUrl;
}

function renderOccasionsAndChips(): void {
  occasionGrid.innerHTML = "";
  for (const card of OCCASION_CARDS) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "occasion-card";
    btn.innerHTML = `<strong>${escapeHtml(card.title)}</strong><span>${escapeHtml(card.subtitle)}</span>`;
    btn.addEventListener("click", () => {
      sceneInput.value = card.scene;
      prefInput.value = card.preference;
      renderQuickChips();
      applyGarmentIdList(card.garmentIds);
      lastReason = `${card.title}（${card.scene} · ${card.preference}）：${card.subtitle}`;
      aiModeBadge.textContent = "场景精选方案";
      aiReasonText.textContent = lastReason;
      aiResultCard.hidden = false;
    });
    occasionGrid.appendChild(btn);
  }
  renderQuickChips();
}

function renderQuickChips(): void {
  quickChips.innerHTML = "";
  for (const s of QUICK_SCENES) {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = `chip${sceneInput.value.trim() === s ? " is-picked" : ""}`;
    chip.textContent = s;
    chip.addEventListener("click", () => {
      sceneInput.value = s;
      renderQuickChips();
    });
    quickChips.appendChild(chip);
  }
  for (const p of QUICK_PREFERENCES) {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = `chip${prefInput.value.trim() === p ? " is-picked" : ""}`;
    chip.textContent = p;
    chip.addEventListener("click", () => {
      prefInput.value = p;
      renderQuickChips();
    });
    quickChips.appendChild(chip);
  }
}

function renderLookbook(): void {
  const looks = loadSavedLooks();
  const byId = new Map((activeCatalog?.garments || []).map((g) => [g.assetId, g]));
  lookbookList.innerHTML = "";

  for (const look of looks) {
    const card = document.createElement("article");
    card.className = "look-card";
    const collageHtml = look.garmentIds
      .map((gid) => {
        const g = byId.get(gid) || { assetId: gid, displayName: gid, slot: "inner_top" };
        const meta = resolveGarmentMeta(g);
        const thumb = thumbUrls.get(gid);
        return `
          <div class="look-collage-item">
            <img class="garment-thumb-img${thumb ? " is-ready" : ""}" data-thumb-id="${escapeHtml(gid)}" ${thumb ? `src="${safeImageUrl(thumb)}"` : ""} alt="${escapeHtml(meta.shortName)}" />
            <span>${escapeHtml(meta.miniName)}</span>
          </div>
        `;
      })
      .join("");

    card.innerHTML = `
      <div class="look-head">
        <strong>${escapeHtml(look.title)}</strong>
        <span class="look-badge">${look.isBuiltIn ? "编辑精选" : "个人收藏"}</span>
      </div>
      <div class="look-collage">${collageHtml}</div>
      ${look.reason ? `<p class="look-reason">${escapeHtml(look.reason)}</p>` : ""}
      <div class="look-actions">
        ${
          look.isBuiltIn
            ? "<span></span>"
            : '<button type="button" class="text-action" data-action="delete" style="color:var(--coral)">删除</button>'
        }
        <button type="button" class="btn btn-ink" data-action="apply" style="padding:7px 14px;font-size:12px">换上这套</button>
      </div>
    `;

    card.querySelector('[data-action="apply"]')?.addEventListener("click", () => {
      sceneInput.value = look.scene || sceneInput.value;
      prefInput.value = look.preference || prefInput.value;
      lastReason = look.reason || "";
      applyGarmentIdList(look.garmentIds);
      showToast(`已换上「${look.title}」`);
    });

    card.querySelector('[data-action="delete"]')?.addEventListener("click", () => {
      deleteCustomLook(look.id);
      renderLookbook();
    });

    lookbookList.appendChild(card);
  }
}

function applyGarmentIdList(ids: string[]): void {
  if (!activeCatalog) return;
  const byId = new Map(activeCatalog.garments.map((g) => [g.assetId, g]));
  const hasOuter = ids.some((id) => byId.get(id)?.slot === "outerwear");
  if (!hasOuter) selection.outerwear = null;
  for (const id of ids) {
    const g = byId.get(id);
    if (g && (g.slot === "inner_top" || g.slot === "outerwear" || g.slot === "bottom")) {
      selection[g.slot] = g.assetId;
    }
  }
  renderActiveOutfitStrip();
  renderGarmentGrid();
  void syncStageScene();
}

function saveCurrentOutfit(): void {
  const worn = getWornGarments();
  if (!worn.length) {
    showToast("请先挑选要收藏的衣物");
    return;
  }
  const names = worn.map((g) => resolveGarmentMeta(g).miniName);
  const title = `${sceneInput.value.trim() || "日常"} · ${names[names.length - 1]}`;
  saveCustomLook({
    id: `look-${Date.now()}`,
    title,
    scene: sceneInput.value.trim(),
    preference: prefInput.value.trim(),
    garmentIds: worn.map((g) => g.assetId),
    reason: lastReason,
  });
  renderLookbook();
  showToast(`已收藏「${title}」到灵感集`);
}

function renderRemotePersonBar(): void {
  if (!baseCatalog || baseCatalog.source !== "remote" || remotePersonsList.length === 0) {
    remotePersonBar.hidden = true;
    return;
  }
  remotePersonBar.hidden = false;
  const activePersonId = baseCatalog.personId;
  remotePersonSelect.innerHTML = "";
  for (const p of remotePersonsList) {
    const opt = document.createElement("option");
    opt.value = p.personId;
    const hText = p.bodyHeightCm !== null ? `${p.bodyHeightCm.toFixed(0)}cm` : "未测身高";
    opt.textContent = `${p.displayName} (${p.personId} · ${hText} · ${p.garmentCount}件)`;
    opt.selected = p.personId === activePersonId;
    remotePersonSelect.appendChild(opt);
  }
  const cur = remotePersonsList.find((x) => x.personId === activePersonId);
  const hLabel =
    baseCatalog.bodyHeightCm !== null
      ? `${baseCatalog.bodyHeightCm.toFixed(1)}cm`
      : cur?.bodyHeightCm !== null && cur?.bodyHeightCm !== undefined
        ? `${cur.bodyHeightCm.toFixed(1)}cm`
        : "未测身高";
  const wLabel =
    baseCatalog.bodyWeightKg !== null
      ? `${baseCatalog.bodyWeightKg.toFixed(1)}kg`
      : cur?.bodyWeightKg !== null && cur?.bodyWeightKg !== undefined
        ? `${cur.bodyWeightKg.toFixed(1)}kg`
        : "未测体重";
  remotePersonSpecs.textContent = `${hLabel} / ${wLabel}`;
}

function renderCatalogInfo(cat: ActiveCatalog): void {
  baseCatalog = cat;
  const merged = rebuildMergedCatalog(cat, customStoredAssets);
  activeCatalog = merged;
  sourceDot.className = `status-dot ${merged.source === "remote" ? "is-remote" : "is-local"}`;
  sourceLabel.textContent = merged.source === "remote" ? "已连云端" : "设置";
  if (merged.source === "remote" && merged.baseUrl) {
    const baseClean = merged.baseUrl.replace(/\/+$/, "");
    void fetch(`${baseClean}/v1/health`, { headers: { "ngrok-skip-browser-warning": "true" } })
      .then((r) => (r.ok ? r.json() : null))
      .then((h: { asset_overlay?: string; algo_version?: string } | null) => {
        if (!h || activeCatalog?.source !== "remote") return;
        const overlay = (h.asset_overlay || "original-8sku").trim();
        sourceLabel.textContent = `已连云端 · ${overlay}`;
        sourceLabel.title = `算法版本：${h.algo_version || "—"} | 生效资产：${overlay}（移除 --candidate-overlay-dir 即可回退 original-8sku）`;
      })
      .catch(() => undefined);
  }

  const byId = new Set(merged.garments.map((g) => g.assetId));
  // 切换人物/目录时，立即清除不再属于当前人物目录的衣物选择，避免跨人物资产串用
  if (selection.inner_top && !byId.has(selection.inner_top)) selection.inner_top = null;
  if (selection.bottom && !byId.has(selection.bottom)) selection.bottom = null;
  if (selection.outerwear && !byId.has(selection.outerwear)) selection.outerwear = null;

  if (!selection.inner_top) {
    selection.inner_top = byId.has("top-002") ? "top-002" : merged.garments.find((g) => g.slot === "inner_top")?.assetId ?? null;
  }
  if (!selection.bottom) {
    selection.bottom = byId.has("bottom-002") ? "bottom-002" : merged.garments.find((g) => g.slot === "bottom")?.assetId ?? null;
  }
  if (selection.outerwear === null && byId.has("outer-001") && merged.garments.length === cat.garments.length) {
    selection.outerwear = "outer-001";
  }

  const heightStr = merged.bodyHeightCm !== null ? `${merged.bodyHeightCm.toFixed(1)}cm` : "未测身高";
  const weightStr = merged.bodyWeightKg !== null ? `${merged.bodyWeightKg.toFixed(1)}kg` : "未测体重";
  const sourceNote = merged.person.assetSource ? ` · 来源 ${merged.person.assetSource}` : "";

  techSpecsBody.innerHTML = `
    <div>当前人台：<strong>${escapeHtml(merged.personDisplayName)}</strong>（${escapeHtml(heightStr)} / ${escapeHtml(weightStr)}）</div>
    <div>衣橱单品：共 ${merged.garments.length} 件可 360° 试穿的 3D 衣服</div>
    <div>运行方式：用实时 3D 引擎直接渲染，支持电脑和手机网页打开</div>
  `;

  renderRemotePersonBar();
  renderActiveOutfitStrip();
  renderGarmentGrid();
  renderLookbook();
  renderCustomPersonList();
  merchantWorkbench.syncCatalog(merged);
  void v2ConsumerBar.syncCatalog(merged);
  scanRemoteNotice.hidden = merged.source === "remote";

  const hdrs: Record<string, string> | undefined =
    merged.source === "remote"
      ? {
          "ngrok-skip-browser-warning": "true",
          ...(merged.token ? { Authorization: `Bearer ${merged.token}` } : {}),
        }
      : undefined;

  const keepUrls = new Set<string>([
    ...(merged.person?.url ? [merged.person.url] : []),
    ...merged.garments.map((g) => g.url),
  ]);
  viewer.evictUnusedModels(keepUrls);

  void syncStageScene().then(() => {
    const garmentSpecs = merged.garments.map((g) => ({
      key: g.assetId,
      url: g.url,
      headers: g.isCustom ? undefined : hdrs,
    }));
    viewer.prefetchModels(garmentSpecs);
    window.setTimeout(() => {
      void viewer.generateAllThumbnails(garmentSpecs, (key, dataUrl) => {
        thumbUrls.set(key, dataUrl);
        patchThumbnailImages(key, dataUrl);
      });
    }, 120);
  });
}

// --------- 照片烘焙实时预览与生成 3D 成衣逻辑 ---------
async function refreshPhotoBakePreview(): Promise<void> {
  if (!selectedPhotoFile) return;
  try {
    latestBakedPhoto = await analyzeAndBakeClothingTexture(selectedPhotoFile, {
      mode: selectedPhotoMode,
      zoom: Number(photoZoomInput.value) || 1,
      offsetY: Number(photoOffsetYInput.value) || 0,
    });
    photoTexturePreview.src = latestBakedPhoto.previewDataUrl;
    photoTexturePreview.hidden = false;
    photoDropPlaceholder.hidden = true;
    photoUploadErr.hidden = true;
  } catch (err) {
    photoUploadErr.textContent = err instanceof Error ? err.message : "图片处理失败";
    photoUploadErr.hidden = false;
  }
}

function switchSidebarTab(targetTab: string): void {
  document.querySelectorAll<HTMLButtonElement>(".tab-btn").forEach((b) => {
    const active = b.dataset.tab === targetTab;
    b.classList.toggle("is-active", active);
    b.setAttribute("aria-selected", String(active));
  });
  document.querySelectorAll<HTMLElement>(".tab-panel").forEach((panel) => {
    panel.hidden = panel.id !== `tab-${targetTab}`;
  });
}

function openUploadDialog(tab: "photo" | "glb" = "photo"): void {
  const isRemote = activeCatalog?.source === "remote";
  photoSyncRemoteRow.hidden = !isRemote;
  glbSyncRemoteRow.hidden = !isRemote;
  photoUploadErr.hidden = true;
  glbUploadErr.hidden = true;
  renderCustomPersonList();

  document.querySelectorAll<HTMLButtonElement>("[data-upload-tab]").forEach((b) => {
    b.classList.toggle("is-active", b.dataset.uploadTab === tab);
  });
  document.getElementById("uploadTabPhoto")!.hidden = tab !== "photo";
  document.getElementById("uploadTabGlb")!.hidden = tab !== "glb";

  uploadDialog.showModal();
}

// --------- 事件绑定 ---------
viewer.onFirstInteract(() => {
  gestureHint.classList.add("is-hidden");
});

document.querySelectorAll<HTMLButtonElement>("[data-backdrop]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const mode = (btn.dataset.backdrop || "gallery") as StudioBackdrop;
    viewer.setBackdrop(mode);
    stagePane.dataset.stageTheme = mode === "obsidian" ? "dark" : "light";
    stagePane.dataset.backdropMode = mode;
    document.querySelectorAll("[data-backdrop]").forEach((b) => b.classList.toggle("is-active", b === btn));
  });
});

document.querySelectorAll<HTMLButtonElement>("[data-cam]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const cam = (btn.dataset.cam || "full") as CameraPreset;
    viewer.focusCamera(cam);
    document.querySelectorAll("[data-cam]").forEach((b) => b.classList.toggle("is-active", b === btn));
  });
});

const autoRotateBtn = document.getElementById("autoRotateBtn")!;
autoRotateBtn.addEventListener("click", () => {
  const next = autoRotateBtn.getAttribute("aria-pressed") !== "true";
  autoRotateBtn.setAttribute("aria-pressed", String(next));
  viewer.setAutoRotate(next);
});

document.getElementById("resetViewBtn")!.addEventListener("click", () => {
  viewer.resetView();
  document.querySelectorAll("[data-cam]").forEach((b) => {
    b.classList.toggle("is-active", (b as HTMLButtonElement).dataset.cam === "full");
  });
});

document.getElementById("randomLookBtn")!.addEventListener("click", pickRandomOutfit);

document.getElementById("openUploadBtn")!.addEventListener("click", () => openUploadDialog("photo"));
document.getElementById("inlineUploadBtn")!.addEventListener("click", () => openUploadDialog("photo"));
document.getElementById("jumpPhotoGlbBtn")!.addEventListener("click", () => openUploadDialog("photo"));
document.getElementById("closeUploadX")!.addEventListener("click", () => void closeTopLayer(uploadDialog));

document.getElementById("uploadJumpScanTabBtn")!.addEventListener("click", () => {
  void closeTopLayer(uploadDialog);
  switchSidebarTab("merchant");
  merchantWorkbench.switchSubtab("scan");
});

document.querySelectorAll<HTMLButtonElement>("[data-upload-tab]").forEach((btn) => {
  if (!btn.dataset.uploadTab) return;
  btn.addEventListener("click", () => {
    const tab = (btn.dataset.uploadTab || "photo") as "photo" | "glb";
    document.querySelectorAll<HTMLButtonElement>("[data-upload-tab]").forEach((b) => {
      b.classList.toggle("is-active", b === btn);
    });
    document.getElementById("uploadTabPhoto")!.hidden = tab !== "photo";
    document.getElementById("uploadTabGlb")!.hidden = tab !== "glb";
  });
});

document.querySelectorAll<HTMLButtonElement>("#templateGrid .template-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    selectedTemplateId = btn.dataset.templateId || "top-001";
    selectedTemplateSlot = (btn.dataset.slot || "inner_top") as SlotName;
    document.querySelectorAll("#templateGrid .template-btn").forEach((b) => b.classList.toggle("is-active", b === btn));
  });
});

document.querySelectorAll<HTMLButtonElement>("[data-photo-mode]").forEach((btn) => {
  btn.addEventListener("click", () => {
    selectedPhotoMode = (btn.dataset.photoMode || "full") as PhotoBakeMode;
    document.querySelectorAll("[data-photo-mode]").forEach((b) => b.classList.toggle("is-active", b === btn));
    void refreshPhotoBakePreview();
  });
});

photoFileInput.addEventListener("change", () => {
  const file = photoFileInput.files?.[0];
  if (!file) return;
  selectedPhotoFile = file;
  const stem = file.name.replace(/\.[^.]+$/, "").slice(0, 12);
  if (stem && (!photoNameInput.value.trim() || photoNameInput.value === "我的自定义上衣")) {
    photoNameInput.value = stem;
  }
  void refreshPhotoBakePreview();
});

photoZoomInput.addEventListener("input", () => void refreshPhotoBakePreview());
photoOffsetYInput.addEventListener("input", () => void refreshPhotoBakePreview());

buildPhotoGarmentBtn.addEventListener("click", async () => {
  if (!activeCatalog || !baseCatalog) return;
  if (!selectedPhotoFile) {
    photoUploadErr.textContent = "请先选择一张衣服照片（JPG / PNG）";
    photoUploadErr.hidden = false;
    return;
  }
  const cleanName = photoNameInput.value.trim() || "我的定制衣物";
  photoUploadErr.hidden = true;
  buildPhotoGarmentBtn.disabled = true;
  buildPhotoGarmentBtn.textContent = "正在生成三维成衣…";

  try {
    if (!latestBakedPhoto) {
      await refreshPhotoBakePreview();
    }
    if (!latestBakedPhoto) throw new Error("照片处理失败");

    const templateAsset =
      baseCatalog.garments.find((g) => g.assetId === selectedTemplateId) || baseCatalog.garments[0];
    if (!templateAsset) throw new Error("未找到基础 3D 版型模板");

    const headers: Record<string, string> | undefined =
      baseCatalog.source === "remote"
        ? {
            "ngrok-skip-browser-warning": "true",
            ...(baseCatalog.token ? { Authorization: `Bearer ${baseCatalog.token}` } : {}),
          }
        : undefined;

    const templateGroup = await viewer.getLoadedTemplate(templateAsset.url, headers);
    const glbBuffer = await buildCustomGarmentGlb(templateGroup, latestBakedPhoto.textureCanvas);

    let newAssetId = `custom-${selectedTemplateSlot.replace("_", "-")}-${Date.now().toString(36)}`;
    if (baseCatalog.source === "remote" && photoSyncRemoteChk.checked) {
      const uploaded = await uploadAssetToServer(
        baseCatalog,
        {
          assetType: "garment",
          displayName: cleanName,
          slot: selectedTemplateSlot,
          tags: ["custom"],
        },
        glbBuffer
      );
      baseCatalog = uploaded.catalog;
      newAssetId = uploaded.uploadedAssetId;
    } else {
      await putCustomAsset({
        id: newAssetId,
        assetType: "garment",
        displayName: cleanName,
        slot: selectedTemplateSlot,
        styleTag: "照片定制",
        fabricNote: `个人照片定制 · ${SLOT_SHORT_LABELS[selectedTemplateSlot]}`,
        primaryColor: latestBakedPhoto.primaryHex,
        glbBuffer,
        createdAt: Date.now(),
        fitOffset: { ...DEFAULT_FIT_OFFSET },
      });
      customStoredAssets = await listCustomAssets();
    }

    activeCatalog = rebuildMergedCatalog(baseCatalog, customStoredAssets);
    selection[selectedTemplateSlot] = newAssetId;
    if (selectedTemplateSlot === "inner_top") {
      // 单穿看清照片定制的新上衣图案，用户可随时再叠穿外套
      selection.outerwear = null;
    }

    const createdItem = activeCatalog.garments.find((x) => x.assetId === newAssetId);
    if (createdItem) {
      const thumbUrl = await viewer.renderGarmentThumbnail(createdItem.url).catch(() => "");
      if (thumbUrl) thumbUrls.set(newAssetId, thumbUrl);
    }

    renderActiveOutfitStrip();
    renderGarmentGrid();
    await closeTopLayer(uploadDialog);
    await syncStageScene();
    showToast(`已生成 3D 成衣「${cleanName}」并穿上身`);
  } catch (err) {
    photoUploadErr.textContent = err instanceof Error ? err.message : "生成失败";
    photoUploadErr.hidden = false;
  } finally {
    buildPhotoGarmentBtn.disabled = false;
    buildPhotoGarmentBtn.textContent = "生成 3D 成衣并立即试穿";
  }
});

// --------- 导入自定义 .glb 模型逻辑 ---------
document.querySelectorAll<HTMLButtonElement>("#glbRoleGroup .template-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    selectedGlbRole = (btn.dataset.glbRole || "person") as "person" | SlotName;
    document.querySelectorAll("#glbRoleGroup .template-btn").forEach((b) => b.classList.toggle("is-active", b === btn));
  });
});

glbFileInput.addEventListener("change", () => {
  const file = glbFileInput.files?.[0];
  if (!file) return;
  if (file.size > MAX_GLB_UPLOAD_BYTES) {
    selectedGlbFile = null;
    glbFileInput.value = "";
    glbUploadErr.textContent = `GLB 文件过大（${(file.size / (1024 * 1024)).toFixed(1)} MiB），最大允许 ${MAX_GLB_UPLOAD_BYTES / (1024 * 1024)} MiB`;
    glbUploadErr.hidden = false;
    return;
  }
  selectedGlbFile = file;
  const mb = (file.size / (1024 * 1024)).toFixed(2);
  setFileSummary(glbFileSummary, file.name, `文件大小：${mb} MiB · 已就绪`);
  if (!glbNameInput.value.trim()) {
    glbNameInput.value = file.name.replace(/\.glb$/i, "").slice(0, 14) || "我的三维模型";
  }
  glbUploadErr.hidden = true;
});

importGlbBtn.addEventListener("click", async () => {
  if (!activeCatalog || !baseCatalog) return;
  if (!selectedGlbFile) {
    glbUploadErr.textContent = "请先选择一个本地 .glb 模型文件";
    glbUploadErr.hidden = false;
    return;
  }
  const cleanName = glbNameInput.value.trim() || "自定义模型";
  glbUploadErr.hidden = true;
  importGlbBtn.disabled = true;
  importGlbBtn.textContent = "正在解析并载入模型…";

  try {
    const buf = await selectedGlbFile.arrayBuffer();
    const header = new Uint8Array(buf.slice(0, 4));
    const magic = String.fromCharCode(...header);
    if (magic !== "glTF") {
      throw new Error("文件不是有效的二进制 .glb（glTF 2.0）格式");
    }

    const role = selectedGlbRole;
    const isPerson = role === "person";
    const slot: SlotName = role === "person" ? "inner_top" : role;
    let newId = isPerson
      ? `custom-person-${Date.now().toString(36)}`
      : `custom-glb-${slot.replace("_", "-")}-${Date.now().toString(36)}`;

    // 先做本地加载预检，确保 Three.js 可解析再持久化
    const probeKey = `memory://probe-${Date.now()}`;
    viewer.registerMemoryGlb(probeKey, buf);
    await viewer.getLoadedTemplate(probeKey);

    if (baseCatalog.source === "remote" && glbSyncRemoteChk.checked) {
      const uploaded = await uploadAssetToServer(
        baseCatalog,
        {
          assetType: isPerson ? "person" : "garment",
          displayName: cleanName,
          slot,
          tags: ["custom"],
        },
        buf
      );
      baseCatalog = uploaded.catalog;
      newId = uploaded.uploadedAssetId;
    } else {
      if (isPerson) {
        await setActiveCustomPerson(null);
      }
      await putCustomAsset({
        id: newId,
        assetType: isPerson ? "person" : "garment",
        displayName: cleanName,
        slot,
        styleTag: "自定义 3D",
        fabricNote: isPerson ? "个人三维人台" : `自定义 GLB · ${SLOT_SHORT_LABELS[slot]}`,
        primaryColor: "#485264",
        glbBuffer: buf,
        createdAt: Date.now(),
        fitOffset: { ...DEFAULT_FIT_OFFSET },
        active: isPerson,
      });
      customStoredAssets = await listCustomAssets();
    }

    activeCatalog = rebuildMergedCatalog(baseCatalog, customStoredAssets);
    if (!isPerson) {
      selection[slot] = newId;
      const created = activeCatalog.garments.find((x) => x.assetId === newId);
      if (created) {
        const thumbUrl = await viewer.renderGarmentThumbnail(created.url).catch(() => "");
        if (thumbUrl) thumbUrls.set(newId, thumbUrl);
      }
    }

    renderActiveOutfitStrip();
    renderGarmentGrid();
    renderCustomPersonList();
    await closeTopLayer(uploadDialog);
    await syncStageScene();
    showToast(isPerson ? `已切换人台为「${cleanName}」` : `已导入并穿戴「${cleanName}」`);
  } catch (err) {
    glbUploadErr.textContent = err instanceof Error ? err.message : "模型导入失败";
    glbUploadErr.hidden = false;
  } finally {
    importGlbBtn.disabled = false;
    importGlbBtn.textContent = "导入模型并立即试穿";
  }
});

// --------- 破框第 0 帧真 3D 悬浮细看模块 ---------
const floatingGarmentStage = new FloatingGarmentStage({
  onTryOnRequest: (item) => {
    const g = activeCatalog?.garments.find((x) => x.assetId === item.assetId);
    if (!g) return;
    const slotKey = (g.slot in SLOT_SHORT_LABELS ? g.slot : "inner_top") as SlotName;
    selection[slotKey] = g.assetId;
    renderActiveOutfitStrip();
    renderGarmentGrid();
    if (activeCatalog?.source === "remote") {
      void v2ConsumerBar.refreshFitForSelection();
    } else {
      void syncStageScene();
    }
    showToast(`已穿上「${item.title}」`);
  },
  onLoadError: (msg) => showToast(msg),
});

function buildFloatingGarmentItem(garment: CatalogAsset): FloatingGarmentItem {
  const meta = resolveGarmentMeta(garment);
  const stored = garment.isCustom
    ? customStoredAssets.find((x) => x.id === garment.assetId)
    : undefined;
  const headers: Record<string, string> | undefined =
    activeCatalog?.source === "remote" && !garment.isCustom
      ? {
          "ngrok-skip-browser-warning": "true",
          ...(activeCatalog.token ? { Authorization: `Bearer ${activeCatalog.token}` } : {}),
        }
      : undefined;
  return {
    id: `studio-${garment.assetId}`,
    assetId: garment.assetId,
    title: meta.shortName,
    subtitle: meta.fabricNote,
    slot: garment.slot,
    image2d: thumbUrls.get(garment.assetId),
    glbUrl: garment.url || null,
    glbBuffer: stored?.glbBuffer ?? null,
    headers,
    primaryColor: meta.primaryColor,
    accentColor: meta.secondaryColor,
  };
}

function openFloatingGarmentInspect(garment: CatalogAsset, originEl: HTMLElement): void {
  floatingGarmentStage.openFromElement(originEl, buildFloatingGarmentItem(garment));
}

// 模块五黑幕拦截已在 FloatingGarmentStage 内部默认启用（rgba(0,0,0,0.44) + 点衣物外仅收回绝不连弹）

// --------- 商家 3D 上新工作台控制器（B-2） ---------
const merchantWorkbench = createMerchantWorkbenchController({
  elements: {
    modeBadge: document.getElementById("merchantModeBadge")!,
    shopSelect: document.getElementById("merchantShopSelect") as HTMLSelectElement,
    shopNameLabel: document.getElementById("merchantShopNameLabel")!,
    toggleShopEditBtn: document.getElementById("toggleShopEditBtn") as HTMLButtonElement,
    refreshBtn: document.getElementById("refreshMerchantBtn") as HTMLButtonElement,
    shopEditBox: document.getElementById("merchantShopEditBox")!,
    merchantIdInput: document.getElementById("merchantIdInput") as HTMLInputElement,
    shopNameInput: document.getElementById("shopNameInput") as HTMLInputElement,
    shopContactInput: document.getElementById("shopContactInput") as HTMLInputElement,
    saveShopBtn: document.getElementById("saveShopBtn") as HTMLButtonElement,
    kpiPublished: document.getElementById("kpiPublished")!,
    kpiDraftOffline: document.getElementById("kpiDraftOffline")!,
    kpiTryons: document.getElementById("kpiTryons")!,
    kpiPendingJobs: document.getElementById("kpiPendingJobs")!,
    subtabBtns: document.querySelectorAll<HTMLButtonElement>("[data-merchant-subtab]"),
    productsCard: document.getElementById("merchantProductsCard")!,
    scanCard: document.getElementById("merchantScanCard")!,
    quickNewBtn: document.getElementById("merchantQuickNewBtn") as HTMLButtonElement,
    formCard: document.getElementById("merchantFormCard")!,
    formTitle: document.getElementById("merchantFormTitle")!,
    productIdInput: document.getElementById("merchantProductIdInput") as HTMLInputElement,
    assetSelect: document.getElementById("merchantAssetSelect") as HTMLSelectElement,
    brandInput: document.getElementById("merchantBrandInput") as HTMLInputElement,
    priceYuanInput: document.getElementById("merchantPriceYuanInput") as HTMLInputElement,
    fabricInput: document.getElementById("merchantFabricInput") as HTMLInputElement,
    careTipInput: document.getElementById("merchantCareTipInput") as HTMLInputElement,
    styleTipInput: document.getElementById("merchantStyleTipInput") as HTMLInputElement,
    sizePresetBtns: document.querySelectorAll<HTMLButtonElement>("[data-size-preset]"),
    sizeTableWrap: document.getElementById("merchantSizeTableWrap")!,
    sizeChartInput: document.getElementById("merchantSizeChartInput") as HTMLTextAreaElement,
    formError: document.getElementById("merchantFormErr")!,
    saveDraftBtn: document.getElementById("merchantSaveDraftBtn") as HTMLButtonElement,
    savePublishBtn: document.getElementById("merchantSavePublishBtn") as HTMLButtonElement,
    cancelEditBtn: document.getElementById("merchantCancelEditBtn") as HTMLButtonElement,
    statusFilterBtns: document.querySelectorAll<HTMLButtonElement>("[data-merchant-filter]"),
    productCountNote: document.getElementById("merchantProductCount")!,
    productList: document.getElementById("merchantProductList")!,
  },
  getThumbUrl: (assetId) => thumbUrls.get(assetId),
  onPreviewGarment: (garment) => {
    const slotKey = (garment.slot in SLOT_SHORT_LABELS ? garment.slot : "inner_top") as SlotName;
    selection[slotKey] = garment.assetId;
    renderActiveOutfitStrip();
    renderGarmentGrid();
    void syncStageScene();
  },
  onInspectFloatingGarment: (garment, originEl) => {
    openFloatingGarmentInspect(garment, originEl);
  },
  onPreloadFloatingGarment: (garment, cardEl) => {
    const item = buildFloatingGarmentItem(garment);
    if (cardEl) {
      floatingGarmentStage.observeCardForPreload(cardEl, item);
    } else {
      floatingGarmentStage.preloadItem(item);
    }
  },
  onToast: (msg) => showToast(msg),
});

// --------- 3DGS 环拍视频重建并自动入库试穿（已抽离至 merchantUpload.ts） ---------
createMerchantUploadController({
  getBaseCatalog: () => baseCatalog,
  getActiveCatalog: () => activeCatalog,
  elements: {
    openServerBtn: document.getElementById("scanOpenServerBtn")!,
    modeGroup: document.querySelectorAll<HTMLButtonElement>("#scanModeGroup .template-btn"),
    slotGroup: document.querySelectorAll<HTMLButtonElement>("#scanSlotGroup .template-btn"),
    slotRow: scanSlotRow,
    remoteNotice: scanRemoteNotice,
    videoInput: scanVideoInput,
    fileSummary: scanFileSummary,
    nameInput: scanNameInput,
    fastChk: scanFastChk,
    progressCard: scanProgressCard,
    stageText: scanStageText,
    progressPct: scanProgressPct,
    progressFill: scanProgressFill,
    messageText: scanMessageText,
    errorBox: scanUploadErr,
    submitBtn: submitScanJobBtn,
    cancelBtn: cancelScanJobBtn,
  },
  onOpenServerSettings: () => {
    void closeTopLayer(uploadDialog);
    const cfg = loadServerConfig();
    serverUrlInput.value = cfg.baseUrl === "/api" ? "" : cfg.baseUrl;
    serverTokenInput.value = cfg.token;
    serverDialogError.hidden = true;
    serverDialog.showModal();
  },
  onJobSucceeded: async (targetCatalog, latest, slot, cleanName) => {
    baseCatalog = await fetchRemoteCatalog(targetCatalog.baseUrl, targetCatalog.token, targetCatalog.personId);
    activeCatalog = rebuildMergedCatalog(baseCatalog, customStoredAssets);
    if (latest.mode === "garment" && latest.published_asset_id) {
      selection[slot] = latest.published_asset_id;
      const created = activeCatalog.garments.find((x) => x.assetId === latest.published_asset_id);
      if (created) {
        const thumbUrl = await viewer.renderGarmentThumbnail(created.url).catch(() => "");
        if (thumbUrl) thumbUrls.set(created.assetId, thumbUrl);
      }
    }
    renderActiveOutfitStrip();
    renderGarmentGrid();
    merchantWorkbench.syncCatalog(activeCatalog);
    if (latest.mode === "garment" && latest.published_asset_id) {
      switchSidebarTab("merchant");
      merchantWorkbench.onAssetPublished(latest.published_asset_id, slot, cleanName);
    }
    await syncStageScene();
    showToast(`3D 衣服生成好了，已换上「${cleanName}」`);
  },
  onToast: (msg) => showToast(msg),
});

// --------- 外部 GLB 成衣贴合微调滑块 ---------
function onFitSliderInput(): void {
  if (!activeFitTargetId || !activeCatalog) return;
  const next: FitOffset = {
    y: Number(fitYRange.value) || 0,
    z: Number(fitZRange.value) || 0,
    scale: Number(fitScaleRange.value) || 1,
  };
  fitYVal.textContent = next.y.toFixed(2);
  fitZVal.textContent = next.z.toFixed(2);
  fitScaleVal.textContent = next.scale.toFixed(2);
  viewer.updateLayerFitOffset(activeFitTargetId, next);

  const g = activeCatalog.garments.find((x) => x.assetId === activeFitTargetId);
  if (g) g.fitOffset = next;
  void updateCustomFitOffset(activeFitTargetId, next);
}

fitYRange.addEventListener("input", onFitSliderInput);
fitZRange.addEventListener("input", onFitSliderInput);
fitScaleRange.addEventListener("input", onFitSliderInput);
document.getElementById("fitResetBtn")!.addEventListener("click", () => {
  fitYRange.value = "0";
  fitZRange.value = "0";
  fitScaleRange.value = "1";
  onFitSliderInput();
});

// --------- 杂志风 OOTD 海报弹窗 ---------
document.getElementById("snapshotBtn")!.addEventListener("click", () => {
  posterDialog.showModal();
  void generatePosterPreview();
});

document.getElementById("closePosterX")!.addEventListener("click", () => {
  void closeTopLayer(posterDialog);
});

document.querySelectorAll<HTMLButtonElement>("[data-poster-theme]").forEach((btn) => {
  btn.addEventListener("click", () => {
    activePosterTheme = (btn.dataset.posterTheme || "editorial") as PosterTheme;
    document.querySelectorAll("[data-poster-theme]").forEach((b) => b.classList.toggle("is-active", b === btn));
    void generatePosterPreview();
  });
});

document.getElementById("downloadPosterBtn")!.addEventListener("click", () => {
  if (!latestPosterDataUrl) return;
  const a = document.createElement("a");
  a.href = latestPosterDataUrl;
  a.download = `ootd-poster-${activePosterTheme}-${Date.now()}.png`;
  a.click();
  showToast("已下载高清 OOTD 杂志海报");
});

document.getElementById("downloadRawSnapshotBtn")!.addEventListener("click", () => {
  const dataUrl = viewer.captureSnapshotDataUrl();
  const a = document.createElement("a");
  a.href = dataUrl;
  a.download = `ootd-studio-${Date.now()}.png`;
  a.click();
  showToast("已下载纯 3D 试衣定妆照");
});

document.getElementById("bookmarkLookBtn")!.addEventListener("click", saveCurrentOutfit);
document.getElementById("quickSaveLookBtn")!.addEventListener("click", saveCurrentOutfit);
document.getElementById("saveAiLookBtn")!.addEventListener("click", saveCurrentOutfit);

document.querySelectorAll<HTMLButtonElement>(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    switchSidebarTab(btn.dataset.tab!);
  });
});

document.querySelectorAll<HTMLButtonElement>(".filter-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    setActiveFilter((btn.dataset.filter || "all") as FilterValue);
  });
});

document.getElementById("recommendForm")!.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!activeCatalog) return;
  const submitBtn = document.getElementById("recommendSubmitBtn") as HTMLButtonElement;
  submitBtn.disabled = true;
  submitBtn.textContent = "正在为你搭配…";
  try {
    const reply = await requestRecommendation(activeCatalog, sceneInput.value.trim(), prefInput.value.trim());
    lastReason = reply.reason;
    aiModeBadge.textContent =
      reply.mode === "ai" ? "AI 搭配师" : reply.mode === "mock" ? "云端搭配" : "智能搭配建议";
    aiReasonText.textContent = reply.reason;
    aiResultCard.hidden = false;
    if (reply.status === "ok" && reply.garmentIds.length > 0) {
      applyGarmentIdList(reply.garmentIds);
    }
  } catch (err) {
    showToast(err instanceof Error ? err.message : "搭配生成失败");
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = "生成今日搭配方案";
  }
});

// 设置与数据源弹窗交互
document.getElementById("openServerBtn")!.addEventListener("click", () => {
  const cfg = loadServerConfig();
  serverUrlInput.value = cfg.baseUrl === "/api" ? "" : cfg.baseUrl;
  serverTokenInput.value = cfg.token;
  serverDialogError.hidden = true;
  serverDialog.showModal();
});

document.getElementById("closeDialogX")!.addEventListener("click", () => {
  void closeTopLayer(serverDialog);
});

remotePersonSelect.addEventListener("change", async () => {
  if (!baseCatalog || baseCatalog.source !== "remote") return;
  const nextPersonId = remotePersonSelect.value;
  if (!nextPersonId || nextPersonId === baseCatalog.personId) return;

  remotePersonSelect.disabled = true;
  try {
    // 切换云端模特前先取消本地自定义人台激活，并清除旧人物的选择/缩略图/AI推荐，防止跨人物资产串用
    await setActiveCustomPerson(null);
    customStoredAssets = await listCustomAssets();
    selection.inner_top = null;
    selection.outerwear = null;
    selection.bottom = null;
    thumbUrls.clear();
    lastReason = "";
    aiResultCard.hidden = true;

    const cfg = loadServerConfig();
    const cat = await fetchRemoteCatalog(baseCatalog.baseUrl, baseCatalog.token, nextPersonId);
    saveServerConfig({ ...cfg, mode: "remote", baseUrl: baseCatalog.baseUrl, token: baseCatalog.token, personId: nextPersonId });
    renderCatalogInfo(cat);
    showToast(`已切换云端模特为「${cat.personDisplayName}」`);
  } catch (err) {
    remotePersonSelect.value = baseCatalog.personId;
    showToast(err instanceof Error ? err.message : "切换云端模特失败");
  } finally {
    remotePersonSelect.disabled = false;
  }
});

document.getElementById("useLocalBtn")!.addEventListener("click", async () => {
  saveServerConfig({ mode: "local", baseUrl: "/api", token: "", personId: "person-001" });
  remotePersonsList = [];
  selection.inner_top = null;
  selection.outerwear = null;
  selection.bottom = null;
  thumbUrls.clear();
  try {
    const cat = await fetchLocalCatalog();
    renderCatalogInfo(cat);
    await closeTopLayer(serverDialog);
    showToast("已切回内置离线衣橱");
  } catch (err) {
    serverDialogError.textContent = err instanceof Error ? err.message : "加载本地资产失败";
    serverDialogError.hidden = false;
  }
});

document.getElementById("connectRemoteBtn")!.addEventListener("click", async () => {
  const baseUrl = serverUrlInput.value.trim() || "/api";
  const token = serverTokenInput.value.trim();
  serverDialogError.hidden = true;
  try {
    const persons = await fetchRemotePersons(baseUrl, token).catch(() => [] as RemotePersonSummary[]);
    remotePersonsList = persons;
    const savedCfg = loadServerConfig();
    const targetPersonId =
      (savedCfg.personId && persons.some((p) => p.personId === savedCfg.personId)
        ? savedCfg.personId
        : persons[0]?.personId) || "person-001";
    const cat = await fetchRemoteCatalog(baseUrl, token, targetPersonId);
    selection.inner_top = null;
    selection.outerwear = null;
    selection.bottom = null;
    thumbUrls.clear();
    saveServerConfig({ mode: "remote", baseUrl, token, personId: targetPersonId });
    renderCatalogInfo(cat);
    await closeTopLayer(serverDialog);
    showToast(`已连上后端服务（${cat.personDisplayName}）`);
  } catch (err) {
    serverDialogError.textContent = err instanceof Error ? err.message : "无法连接到服务端";
    serverDialogError.hidden = false;
  }
});

// --------- 启动初始化 ---------
async function bootstrap(): Promise<void> {
  renderOccasionsAndChips();
  customStoredAssets = await listCustomAssets();
  const cfg = loadServerConfig();
  const hasShareParam =
    new URLSearchParams(window.location.search).has("share") ||
    /^\/share\/[A-Za-z0-9_-]+/.test(window.location.pathname);

  if (cfg.mode === "remote") {
    try {
      const persons = await fetchRemotePersons(cfg.baseUrl, cfg.token).catch(() => [] as RemotePersonSummary[]);
      remotePersonsList = persons;
      const targetPersonId =
        (cfg.personId && (persons.length === 0 || persons.some((p) => p.personId === cfg.personId))
          ? cfg.personId
          : persons[0]?.personId) || "person-001";
      const cat = await fetchRemoteCatalog(cfg.baseUrl, cfg.token, targetPersonId);
      if (hasShareParam) {
        activeCatalog = cat;
        await v2ConsumerBar.inspectShareFromUrl();
        return;
      }
      renderCatalogInfo(cat);
      return;
    } catch {
      remotePersonsList = [];
      showToast("后端服务暂时离线，已自动打开内置衣橱");
    }
  }
  const localCat = await fetchLocalCatalog();
  if (hasShareParam) {
    activeCatalog = localCat;
    await v2ConsumerBar.inspectShareFromUrl();
    return;
  }
  renderCatalogInfo(localCat);
}

const v2ConsumerBar = createV2ConsumerBar({
  getCatalog: () => activeCatalog,
  getSelection: () => ({ ...selection }),
  restoreSelection: (nextSel) => {
    selection.inner_top = nextSel.inner_top;
    selection.outerwear = nextSel.outerwear;
    selection.bottom = nextSel.bottom;
    renderActiveOutfitStrip();
    renderGarmentGrid();
  },
  applyAdaptedStage: async (opts) => {
    return syncStageScene({
      personId: opts.personId,
      personUrl: opts.personUrl,
      personIsCustom: opts.personIsCustom,
      adaptedUrlBySlot: opts.adaptedUrlBySlot,
    });
  },
  applyShareScene: async (share, baseUrl) => {
    const cleanBase = baseUrl.replace(/\/+$/, "");
    if (!share.public_body?.asset_url) {
      throw new Error("公开标准展示人台不可用，无法安全预览分享搭配");
    }
    const specs: LayerMeshSpec[] = [];
    const personUrl = resolveRemoteAssetUrl(cleanBase, share.public_body.asset_url);
    const personKey = share.public_body.preset_id || "share-public-body";
    specs.push({
      key: personKey,
      url: personUrl,
      // 公开分享路由严禁携带任何私有 Authorization token
      headers: { "ngrok-skip-browser-warning": "true" },
      normalizePerson: false,
    });
    const slotOrder: Record<string, number> = { inner_top: 0, bottom: 1, outerwear: 2 };
    const orderedGarments = [...(share.garments || [])]
      .filter((g) => g.recommended_client_action !== "keep_previous_and_prompt" && g.layer_conflict_level !== "incompatible")
      .sort((a, b) => (slotOrder[a.slot || "inner_top"] ?? 9) - (slotOrder[b.slot || "inner_top"] ?? 9));
    for (const g of orderedGarments) {
      const rawUrl = g.asset_url || g.url;
      if (!rawUrl) continue;
      // 带上适配后 sha256 查询参数防止浏览器复用旧未适配模型缓存
      const versionedUrl = resolveRemoteAssetUrl(cleanBase, rawUrl) + (g.sha256 ? `?v=${encodeURIComponent(g.sha256.slice(0, 16))}` : "");
      specs.push({
        key: g.asset_id,
        url: versionedUrl,
        headers: { "ngrok-skip-browser-warning": "true" },
      });
    }
    stageLoader.hidden = false;
    stageLoaderText.textContent = "正在打开朋友分享的 3D 穿搭…";
    try {
      const seq = await viewer.setOutfitLayers(specs, personKey);
      await viewer.awaitRenderedFrame(seq);
      const sharedNames = orderedGarments.map((g) => {
        const nm = g.display_name || g.asset_id;
        return g.size ? `${nm}(${g.size})` : nm;
      });
      if (sharedNames.length) {
        wornSummaryText.textContent = sharedNames.join(" · ");
      } else {
        wornSummaryText.textContent = "暂无可展示的已适配成衣";
      }
    } finally {
      stageLoader.hidden = true;
    }
  },
  getCameraState: () => viewer.getCameraState(),
  setCameraState: (st) => viewer.setCameraState(st),
  captureSnapshot: () => viewer.captureSnapshotDataUrl(),
  getDiagnostics: () => viewer.getStageDiagnostics(),
  resetLoadTimings: () => viewer.resetLoadTimings(),
  getLastPerfStats: () => viewer.getLastPerfStats(),
  onToast: (msg: string) => showToast(msg),
});

let authBooted = false;
createAuthPanelController({
  getBaseUrl: () => loadServerConfig().baseUrl,
  onSessionApplied: (baseUrl, accessToken) => {
    const prev = loadServerConfig();
    saveServerConfig({
      mode: "remote",
      baseUrl,
      token: accessToken,
      personId: prev.personId || "person-001",
    });
    if (authBooted) void bootstrap();
  },
  onSessionCleared: () => {
    const prev = loadServerConfig();
    saveServerConfig({
      ...prev,
      token: "",
    });
    if (authBooted) void bootstrap();
  },
  onToast: (msg) => showToast(msg),
});
authBooted = true;

// 网页端盲人语音 + 高对比无障碍一键切换（与 Android 端保持一致理念）
const toggleBlindWebBtn = document.getElementById("toggleBlindWebBtn") as HTMLButtonElement | null;
if (toggleBlindWebBtn) {
  let blindOn = localStorage.getItem("ootd_web_blind_mode") === "1";
  const speakWeb = (text: string) => {
    try {
      if ("speechSynthesis" in window) {
        window.speechSynthesis.cancel();
        const u = new SpeechSynthesisUtterance(text);
        u.lang = "zh-CN";
        u.rate = 1.0;
        window.speechSynthesis.speak(u);
      }
    } catch {
      // ignore unsupported browser TTS
    }
  };
  const applyBlindWeb = (announce: boolean) => {
    document.body.classList.toggle("is-blind-high-contrast", blindOn);
    toggleBlindWebBtn.setAttribute("aria-pressed", blindOn ? "true" : "false");
    toggleBlindWebBtn.textContent = blindOn ? "语音模式：开" : "语音模式";
    if (announce && blindOn) {
      const look = wornSummaryText.textContent || "当前试衣搭配";
      speakWeb(`语音和高对比模式已打开。现在身上穿着：${look}。`);
    } else if (announce && !blindOn && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
  };
  applyBlindWeb(false);
  toggleBlindWebBtn.addEventListener("click", () => {
    blindOn = !blindOn;
    localStorage.setItem("ootd_web_blind_mode", blindOn ? "1" : "0");
    applyBlindWeb(true);
    showToast(blindOn ? "已打开语音播报和高对比画面" : "已关闭语音模式");
  });
}

void bootstrap();
