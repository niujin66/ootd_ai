import "./styles.css";
import {
  ActiveCatalog,
  CatalogAsset,
  OCCASION_CARDS,
  QUICK_PREFERENCES,
  QUICK_SCENES,
  SlotName,
  deleteCustomLook,
  fetchLocalCatalog,
  fetchRemoteCatalog,
  loadSavedLooks,
  loadServerConfig,
  requestRecommendation,
  resolveGarmentMeta,
  saveCustomLook,
  saveServerConfig,
} from "./catalog";
import { PosterTheme, renderEditorialPoster } from "./poster";
import { CameraPreset, LayerMeshSpec, OotdStageViewer, StudioBackdrop } from "./viewer";

const SLOT_SHORT_LABELS: Record<SlotName, string> = {
  inner_top: "内搭",
  outerwear: "外套",
  bottom: "下装",
};

type FilterValue = "all" | SlotName;

// --------- 状态管理与 UI 引用 ---------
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

const serverDialog = document.getElementById("serverDialog") as HTMLDialogElement;
const serverUrlInput = document.getElementById("serverUrlInput") as HTMLInputElement;
const serverTokenInput = document.getElementById("serverTokenInput") as HTMLInputElement;
const serverDialogError = document.getElementById("serverDialogError")!;

const posterDialog = document.getElementById("posterDialog") as HTMLDialogElement;
const posterPreviewImg = document.getElementById("posterPreviewImg") as HTMLImageElement;

const viewer = new OotdStageViewer(stageMount);

let activeCatalog: ActiveCatalog | null = null;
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

function showToast(msg: string): void {
  toastBanner.textContent = msg;
  toastBanner.hidden = false;
  if (toastTimer) window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => {
    toastBanner.hidden = true;
  }, 2400);
}

// --------- 工具方法：定向更新所有绑定了 data-thumb-id 的真实 3D 缩略图 ---------
function patchThumbnailImages(assetId: string, dataUrl: string): void {
  document.querySelectorAll<HTMLImageElement>(`img[data-thumb-id="${CSS.escape(assetId)}"]`).forEach((img) => {
    img.src = dataUrl;
    img.classList.add("is-ready");
    const skel = img.parentElement?.querySelector<HTMLElement>(".thumb-skeleton");
    if (skel) skel.hidden = true;
  });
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

async function syncStageScene(): Promise<void> {
  if (!activeCatalog) return;
  const worn = getWornGarments();
  const headers: Record<string, string> | undefined =
    activeCatalog.source === "remote"
      ? {
          "ngrok-skip-browser-warning": "true",
          ...(activeCatalog.token ? { Authorization: `Bearer ${activeCatalog.token}` } : {}),
        }
      : undefined;

  const specs: LayerMeshSpec[] = [
    { key: activeCatalog.person.assetId, url: activeCatalog.person.url, headers },
    ...worn.map((g) => ({ key: g.assetId, url: g.url, headers })),
  ];

  stageLoader.hidden = false;
  stageLoaderText.textContent = worn.length
    ? `正在更换 ${worn.map((g) => resolveGarmentMeta(g).shortName).join(" + ")}…`
    : "正在加载试衣模型…";
  try {
    await viewer.setOutfitLayers(specs, activeCatalog.person.assetId);
  } catch (err) {
    showToast(err instanceof Error ? err.message : "试衣模型加载失败");
  } finally {
    stageLoader.hidden = true;
  }
  updateStatusBadges();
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
            ? `<img class="garment-thumb-img${thumb ? " is-ready" : ""}" data-thumb-id="${garment.assetId}" ${thumb ? `src="${thumb}"` : ""} alt="${meta!.shortName}" />`
            : `<span class="slot-mini-placeholder">—</span>`
        }
      </div>
      <div class="slot-mini-info">
        <span class="slot-mini-label">${SLOT_SHORT_LABELS[slot]}</span>
        <span class="slot-mini-name">${meta ? meta.miniName : "未穿外套"}</span>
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

function renderGarmentGrid(): void {
  if (!activeCatalog) return;
  const slotOrder: Record<string, number> = { inner_top: 0, outerwear: 1, bottom: 2 };
  const filtered = activeCatalog.garments
    .filter((g) => activeFilter === "all" || g.slot === activeFilter)
    .sort((a, b) => (slotOrder[a.slot] ?? 9) - (slotOrder[b.slot] ?? 9));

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

    const card = document.createElement("button");
    card.type = "button";
    card.className = `garment-card${isSel ? " is-selected" : ""}`;
    card.innerHTML = `
      <div class="garment-thumb-well">
        <div class="thumb-skeleton" ${thumb ? "hidden" : ""}></div>
        <img
          class="garment-thumb-img${thumb ? " is-ready" : ""}"
          data-thumb-id="${g.assetId}"
          ${thumb ? `src="${thumb}"` : ""}
          alt="${meta.shortName}"
        />
        <span class="garment-slot-chip">${SLOT_SHORT_LABELS[slotKey]}</span>
        ${isSel ? '<span class="selected-check" aria-label="已上身">✓</span>' : ""}
      </div>
      <div class="card-body">
        <div class="card-title-row">
          <span class="card-title-main">
            <span class="fabric-dot" style="background:${meta.primaryColor}" aria-hidden="true"></span>
            <span class="card-title">${meta.shortName}</span>
          </span>
          <span class="card-tag">${meta.styleTag}</span>
        </div>
        <span class="card-sub">${meta.fabricNote}</span>
      </div>
    `;

    card.addEventListener("click", () => {
      if (slotKey === "outerwear" && selection.outerwear === g.assetId) {
        selection.outerwear = null;
        showToast("已脱掉外套");
      } else {
        selection[slotKey] = g.assetId;
      }
      renderActiveOutfitStrip();
      renderGarmentGrid();
      void syncStageScene();
    });
    garmentGrid.appendChild(card);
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

  // 若仍有尚未出图的单品，按需补渲染再出海报
  const items = await Promise.all(
    worn.map(async (g) => {
      const meta = resolveGarmentMeta(g);
      let thumb = thumbUrls.get(g.assetId);
      if (!thumb) {
        thumb = await viewer.renderGarmentThumbnail(g.url, headers).catch(() => "");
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
    btn.innerHTML = `<strong>${card.title}</strong><span>${card.subtitle}</span>`;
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
            <img class="garment-thumb-img${thumb ? " is-ready" : ""}" data-thumb-id="${gid}" ${thumb ? `src="${thumb}"` : ""} alt="${meta.shortName}" />
            <span>${meta.miniName}</span>
          </div>
        `;
      })
      .join("");

    card.innerHTML = `
      <div class="look-head">
        <strong>${look.title}</strong>
        <span class="look-badge">${look.isBuiltIn ? "编辑精选" : "个人收藏"}</span>
      </div>
      <div class="look-collage">${collageHtml}</div>
      ${look.reason ? `<p class="look-reason">${look.reason}</p>` : ""}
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

function renderCatalogInfo(cat: ActiveCatalog): void {
  activeCatalog = cat;
  sourceDot.className = `status-dot ${cat.source === "remote" ? "is-remote" : "is-local"}`;
  sourceLabel.textContent = cat.source === "remote" ? "已连云端" : "设置";

  // 默认穿戴：浅灰复古印花 T + 靛蓝水洗牛仔裤 + 藏青立领开襟外套
  const byId = new Set(cat.garments.map((g) => g.assetId));
  selection.inner_top = byId.has("top-002") ? "top-002" : cat.garments.find((g) => g.slot === "inner_top")?.assetId ?? null;
  selection.bottom = byId.has("bottom-002") ? "bottom-002" : cat.garments.find((g) => g.slot === "bottom")?.assetId ?? null;
  selection.outerwear = byId.has("outer-001") ? "outer-001" : null;

  techSpecsBody.innerHTML = `
    <div>目录版本：<strong>${cat.catalogVersion}</strong>（姿态 ${cat.poseId}）</div>
    <div>标准人台：${cat.bodyHeightCm.toFixed(0)}cm / ${cat.bodyWeightKg.toFixed(0)}kg · 共 ${cat.garments.length} 件成衣</div>
    <div>三维规范：glTF 2.0 二进制 GLB（多层遮挡穿戴 · ACES 影棚色域）</div>
  `;

  renderActiveOutfitStrip();
  renderGarmentGrid();
  renderLookbook();

  const hdrs: Record<string, string> | undefined =
    cat.source === "remote"
      ? {
          "ngrok-skip-browser-warning": "true",
          ...(cat.token ? { Authorization: `Bearer ${cat.token}` } : {}),
        }
      : undefined;

  void syncStageScene().then(() => {
    const garmentSpecs = cat.garments.map((g) => ({ key: g.assetId, url: g.url, headers: hdrs }));
    viewer.prefetchModels(garmentSpecs);
    window.setTimeout(() => {
      void viewer.generateAllThumbnails(garmentSpecs, (key, dataUrl) => {
        thumbUrls.set(key, dataUrl);
        patchThumbnailImages(key, dataUrl);
      });
    }, 120);
  });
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

document.getElementById("randomLookBtn")!.addEventListener("click", pickRandomOutfit);

// 生成并预览杂志风 OOTD 分享海报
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
    const targetTab = btn.dataset.tab!;
    document.querySelectorAll(".tab-btn").forEach((b) => {
      const active = b === btn;
      b.classList.toggle("is-active", active);
      b.setAttribute("aria-selected", String(active));
    });
    document.querySelectorAll<HTMLElement>(".tab-panel").forEach((panel) => {
      panel.hidden = panel.id !== `tab-${targetTab}`;
    });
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

document.getElementById("useLocalBtn")!.addEventListener("click", async () => {
  saveServerConfig({ mode: "local", baseUrl: "/api", token: "" });
  try {
    const cat = await fetchLocalCatalog();
    renderCatalogInfo(cat);
    await closeTopLayer(serverDialog);
    showToast("已切回本地高保真试衣资产");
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
    const cat = await fetchRemoteCatalog(baseUrl, token);
    saveServerConfig({ mode: "remote", baseUrl, token });
    renderCatalogInfo(cat);
    await closeTopLayer(serverDialog);
    showToast("已接入云端搭配服务");
  } catch (err) {
    serverDialogError.textContent = err instanceof Error ? err.message : "无法连接到服务端";
    serverDialogError.hidden = false;
  }
});

// --------- 启动初始化 ---------
async function bootstrap(): Promise<void> {
  renderOccasionsAndChips();
  const cfg = loadServerConfig();
  if (cfg.mode === "remote") {
    try {
      const cat = await fetchRemoteCatalog(cfg.baseUrl, cfg.token);
      renderCatalogInfo(cat);
      return;
    } catch {
      showToast("云端服务离线，已自动载入本地试衣资产");
    }
  }
  const localCat = await fetchLocalCatalog();
  renderCatalogInfo(localCat);
}

void bootstrap();
