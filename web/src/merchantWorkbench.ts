/**
 * 衣序 2.0 · 商家 3D 上新工作台控制器（B-2）
 *
 * 完整串联：
 * 1) 轻量数据看板（已上架 / 草稿与下架 / 累计试穿 / 待建档任务）；
 * 2) SKU / 价格 / 面料 / 护洗与穿搭建议 / 平铺尺码表录入（含 3 套一键预设）；
 * 3) 商品库筛选、一键上下架、编辑与联动 3D 圆形展示台预览。
 *
 * 双模式存储策略：
 * - 连接远端后端（`source === "remote"`）：直调 `/v1/merchants`、`/v1/merchant/overview`、
 *   `/v1/merchant/products`（草稿/已上架/已下架全状态直读服务端）；若旧版远端未实现
 *   `GET /v1/merchant/products` 返回 404，自动回退 `/v1/store/products` + 本地草稿缓存；
 *   若远端尚未升级 2.0（概览也返回 404），自动降级到本地演示工作台并提示。
 * - 本地离线演示（`source === "local"`）：读写 `localStorage` 并预置 3 条绑定真实本地 GLB
 *   的示范商品，开箱即可完整演示「录入 → 草稿 → 上架 → 圆台试穿 → 下架」。
 */

import { resolveGarmentMeta, type ActiveCatalog, type CatalogAsset, type SlotName } from "./catalog";
import { escapeHtml, safeImageUrl } from "./dom";
import {
  applyCellEdit,
  cloneSizeChart,
  collectSizeColumns,
  hasSizeChartDiff,
  safeParseSizeChartJson,
  sizeFieldBounds,
  sizeFieldLabel,
  validateSizeChart,
} from "./sizeChartEditor";
import {
  MerchantApiError,
  createMerchantProduct,
  fetchMerchantOverview,
  fetchMerchantProducts,
  fetchMerchants,
  fetchStoreProducts,
  formatPriceYuan,
  patchMerchantProduct,
  upsertMerchant,
  type ListingStatus,
  type MerchantOverview,
  type MerchantProduct,
  type MerchantRecord,
  type SizeChart,
} from "./merchantApi";

const DEMO_STORE_KEY = "ootd_v2_merchant_demo_v2";
const LEGACY_DEMO_STORE_KEY = "ootd_v2_merchant_demo_v1";
const REMOTE_DRAFT_CACHE_KEY = "ootd_v2_merchant_drafts_v1";

const PRESET_SHOPS: ShopProfile[] = [
  {
    merchant_id: "merchant-csu-atelier",
    shop_name: "麓南原创服饰工作室",
    contact_hint: "示范店铺（校园休闲与日常基础款）",
  },
  {
    merchant_id: "merchant-urban-craft",
    shop_name: "轻工装通勤严选店",
    contact_hint: "示范店铺（通勤外套、衬衫与裤装）",
  },
  {
    merchant_id: "shop-atelier-demo",
    shop_name: "衣序示范概念店",
    contact_hint: "本地演示店铺",
  },
];

const SLOT_LABELS: Record<string, string> = {
  inner_top: "内搭",
  outerwear: "外套",
  bottom: "下装",
};

const STATUS_LABELS: Record<ListingStatus, string> = {
  published: "已上架",
  draft: "草稿",
  offline: "已下架",
};

export const SIZE_CHART_PRESETS: Record<"inner_top" | "outerwear" | "bottom", SizeChart> = {
  inner_top: {
    S: { chest_cm: 98, shoulder_cm: 44, length_cm: 65 },
    M: { chest_cm: 104, shoulder_cm: 46, length_cm: 68 },
    L: { chest_cm: 110, shoulder_cm: 48, length_cm: 70 },
    XL: { chest_cm: 116, shoulder_cm: 50, length_cm: 72 },
  },
  outerwear: {
    S: { chest_cm: 108, shoulder_cm: 48, length_cm: 66 },
    M: { chest_cm: 114, shoulder_cm: 50, length_cm: 69 },
    L: { chest_cm: 120, shoulder_cm: 52, length_cm: 71 },
    XL: { chest_cm: 126, shoulder_cm: 54, length_cm: 73 },
  },
  bottom: {
    S: { waist_cm: 72, hip_cm: 96, length_cm: 98 },
    M: { waist_cm: 78, hip_cm: 102, length_cm: 100 },
    L: { waist_cm: 84, hip_cm: 108, length_cm: 102 },
    XL: { waist_cm: 90, hip_cm: 114, length_cm: 104 },
  },
};

interface ShopProfile {
  merchant_id: string;
  shop_name: string;
  contact_hint: string;
}

interface LocalDemoPayload {
  shop: ShopProfile;
  products: MerchantProduct[];
  shops?: ShopProfile[];
}

export interface MerchantWorkbenchElements {
  modeBadge: HTMLElement;
  shopSelect: HTMLSelectElement;
  shopNameLabel: HTMLElement;
  toggleShopEditBtn: HTMLButtonElement;
  refreshBtn: HTMLButtonElement;
  shopEditBox: HTMLElement;
  merchantIdInput: HTMLInputElement;
  shopNameInput: HTMLInputElement;
  shopContactInput: HTMLInputElement;
  saveShopBtn: HTMLButtonElement;

  kpiPublished: HTMLElement;
  kpiDraftOffline: HTMLElement;
  kpiTryons: HTMLElement;
  kpiPendingJobs: HTMLElement;

  subtabBtns: NodeListOf<HTMLButtonElement>;
  productsCard: HTMLElement;
  scanCard: HTMLElement;
  quickNewBtn: HTMLButtonElement;
  formCard: HTMLElement;
  formTitle: HTMLElement;
  productIdInput: HTMLInputElement;
  assetSelect: HTMLSelectElement;
  brandInput: HTMLInputElement;
  priceYuanInput: HTMLInputElement;
  fabricInput: HTMLInputElement;
  careTipInput: HTMLInputElement;
  styleTipInput: HTMLInputElement;
  sizePresetBtns: NodeListOf<HTMLButtonElement>;
  sizeTableWrap: HTMLElement;
  sizeChartInput: HTMLTextAreaElement;
  formError: HTMLElement;
  saveDraftBtn: HTMLButtonElement;
  savePublishBtn: HTMLButtonElement;
  cancelEditBtn: HTMLButtonElement;

  statusFilterBtns: NodeListOf<HTMLButtonElement>;
  productCountNote: HTMLElement;
  productList: HTMLElement;
}

export interface MerchantWorkbenchDeps {
  elements: MerchantWorkbenchElements;
  getThumbUrl: (assetId: string) => string | undefined;
  onPreviewGarment: (garment: CatalogAsset) => void;
  onInspectFloatingGarment?: (garment: CatalogAsset, originEl: HTMLElement) => void;
  onPreloadFloatingGarment?: (garment: CatalogAsset, cardEl?: HTMLElement) => void;
  onToast: (message: string) => void;
}

export interface MerchantWorkbenchController {
  syncCatalog: (catalog: ActiveCatalog) => void;
  onAssetPublished: (assetId: string, slot: SlotName, displayName: string) => void;
  switchSubtab: (tab: "products" | "form" | "scan") => void;
  dispose: () => void;
}

function defaultShopProfile(): ShopProfile {
  return { ...PRESET_SHOPS[0] };
}

function mergeShopsList(base: ShopProfile[], extra: ShopProfile[] = []): ShopProfile[] {
  const byId = new Map<string, ShopProfile>();
  for (const s of [...base, ...extra]) {
    if (!s.merchant_id) continue;
    byId.set(s.merchant_id, {
      merchant_id: s.merchant_id,
      shop_name: s.shop_name || s.merchant_id,
      contact_hint: s.contact_hint || "",
    });
  }
  return [...byId.values()];
}

function buildSeedProducts(catalog: ActiveCatalog): MerchantProduct[] {
  const garments = catalog.garments;
  const pick = (preferredId: string, fallbackSlot: SlotName): CatalogAsset | undefined =>
    garments.find((g) => g.assetId === preferredId) ?? garments.find((g) => g.slot === fallbackSlot);

  const now = new Date().toISOString();
  const seeds: MerchantProduct[] = [];

  const pushSeed = (
    item: CatalogAsset | undefined,
    merchantId: string,
    brand: string,
    priceCents: number,
    fabric: string,
    careTip: string,
    styleTip: string,
    status: ListingStatus,
    tryonCount: number,
    suffix = "",
  ) => {
    if (!item) return;
    const meta = resolveGarmentMeta(item);
    const slotKey = (item.slot in SIZE_CHART_PRESETS ? item.slot : "outerwear") as
      | "inner_top"
      | "outerwear"
      | "bottom";
    seeds.push({
      product_id: `sku-${item.assetId}${suffix}`,
      merchant_id: merchantId,
      person_id: catalog.personId,
      catalog_version: catalog.catalogVersion,
      asset_id: item.assetId,
      slot: item.slot,
      display_name: meta.shortName,
      brand,
      price_cents: priceCents,
      currency: "CNY",
      fabric,
      care_tip: careTip,
      style_tip: styleTip,
      size_chart: SIZE_CHART_PRESETS[slotKey],
      listing_status: status,
      tryon_count: tryonCount,
      updated_at: now,
    });
  };

  // 示范店 1：麓南原创服饰工作室
  pushSeed(
    pick("outer-001", "outerwear"),
    "merchant-csu-atelier",
    "麓南原创",
    19900,
    "100% 纯棉 · 380g 重磅毛圈",
    "冷水反面轻柔机洗，避免暴晒",
    "建议内搭浅色短袖形成层次感",
    "published",
    142,
  );
  pushSeed(
    pick("top-002", "inner_top"),
    "merchant-csu-atelier",
    "麓南原创",
    8900,
    "精梳长绒棉 · 220g 透气织",
    "中性洗涤剂常温清洗，平铺晾干",
    "通勤外搭外套或单穿工装裤皆宜",
    "published",
    96,
  );
  pushSeed(
    pick("bottom-001", "bottom"),
    "merchant-csu-atelier",
    "麓南原创",
    15900,
    "斜纹棉弹混纺 · 微阔直筒",
    "建议低温熨烫裤线，深浅分洗",
    "搭配德训鞋或复古跑鞋显腿长",
    "draft",
    18,
  );

  // 示范店 2：轻工装通勤严选店
  pushSeed(
    pick("outer-002", "outerwear"),
    "merchant-urban-craft",
    "轻工装严选",
    26900,
    "防风微皱斜纹尼龙 · 立领拉链",
    "轻柔冷水手洗，悬挂阴干",
    "内搭基础白/黑 T 打造利落通勤风",
    "published",
    118,
    "-uc",
  );
  pushSeed(
    pick("bottom-002", "bottom"),
    "merchant-urban-craft",
    "轻工装严选",
    18900,
    "水洗直筒牛仔 · 12oz 棉弹",
    "首次单独冷水浸泡，反面晾晒",
    "配夹克或宽松衬衫都耐穿",
    "published",
    84,
    "-uc",
  );
  pushSeed(
    pick("top-001", "inner_top"),
    "merchant-urban-craft",
    "轻工装严选",
    7900,
    "高密精梳棉 · 240g 抗变形",
    "常规轻柔机洗，避免高温烘干",
    "作为内搭打底显利落",
    "draft",
    12,
    "-uc",
  );

  return seeds;
}

function readLocalDemo(catalog: ActiveCatalog): LocalDemoPayload {
  try {
    const raw = localStorage.getItem(DEMO_STORE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<LocalDemoPayload>;
      if (parsed.shop && Array.isArray(parsed.products)) {
        const shops = mergeShopsList(PRESET_SHOPS, parsed.shops || [parsed.shop]);
        return {
          shop: {
            merchant_id: parsed.shop.merchant_id || defaultShopProfile().merchant_id,
            shop_name: parsed.shop.shop_name || defaultShopProfile().shop_name,
            contact_hint: parsed.shop.contact_hint || "",
          },
          products: parsed.products,
          shops,
        };
      }
    }
  } catch {
    // Ignore corrupted v2 local demo cache.
  }

  // 平滑迁移旧版 v1 localStorage（保留用户自定义店铺与商品，并合入两家示范店种子）
  const baseSeeds = buildSeedProducts(catalog);
  try {
    const legacyRaw = localStorage.getItem(LEGACY_DEMO_STORE_KEY);
    if (legacyRaw) {
      const legacy = JSON.parse(legacyRaw) as Partial<LocalDemoPayload>;
      if (legacy.shop && Array.isArray(legacy.products) && legacy.products.length > 0) {
        const legacyShop: ShopProfile = {
          merchant_id: legacy.shop.merchant_id || "shop-atelier-demo",
          shop_name: legacy.shop.shop_name || "衣序示范概念店",
          contact_hint: legacy.shop.contact_hint || "",
        };
        const mergedProducts = [...baseSeeds];
        const existingKeys = new Set(
          mergedProducts.map((p) => `${p.merchant_id}::${p.product_id}`),
        );
        for (const item of legacy.products) {
          const itemMerchant = item.merchant_id || legacyShop.merchant_id;
          const k = `${itemMerchant}::${item.product_id}`;
          if (!existingKeys.has(k)) {
            existingKeys.add(k);
            mergedProducts.push({ ...item, merchant_id: itemMerchant });
          }
        }
        const migrated: LocalDemoPayload = {
          shop: legacyShop,
          products: mergedProducts,
          shops: mergeShopsList(PRESET_SHOPS, [legacyShop]),
        };
        writeLocalDemo(migrated);
        return migrated;
      }
    }
  } catch {
    // Ignore corrupted legacy v1 cache.
  }

  const shop = defaultShopProfile();
  const payload: LocalDemoPayload = {
    shop,
    products: baseSeeds,
    shops: [...PRESET_SHOPS],
  };
  writeLocalDemo(payload);
  return payload;
}

function writeLocalDemo(payload: LocalDemoPayload): void {
  try {
    localStorage.setItem(DEMO_STORE_KEY, JSON.stringify(payload));
  } catch {
    // Ignore quota errors in restricted browsing contexts.
  }
}

function readRemoteDraftCache(cacheKey: string): MerchantProduct[] {
  try {
    const raw = localStorage.getItem(REMOTE_DRAFT_CACHE_KEY);
    if (!raw) return [];
    const map = JSON.parse(raw) as Record<string, MerchantProduct[]>;
    return Array.isArray(map[cacheKey]) ? map[cacheKey] : [];
  } catch {
    return [];
  }
}

function writeRemoteDraftCache(cacheKey: string, items: MerchantProduct[]): void {
  try {
    const raw = localStorage.getItem(REMOTE_DRAFT_CACHE_KEY);
    const map = raw ? (JSON.parse(raw) as Record<string, MerchantProduct[]>) : {};
    map[cacheKey] = items;
    localStorage.setItem(REMOTE_DRAFT_CACHE_KEY, JSON.stringify(map));
  } catch {
    // Ignore storage errors.
  }
}

function formatSizeChart(chart: SizeChart): string {
  return JSON.stringify(chart, null, 2);
}

function priceYuanToCents(raw: string): number {
  const num = Number(raw.trim());
  if (!Number.isFinite(num) || num < 0) {
    throw new Error("售价必须是大于等于 0 的数字（单位：元）");
  }
  return Math.round(num * 100);
}

function slugifyProductId(assetId: string): string {
  const cleaned = assetId.replace(/[^a-zA-Z0-9_-]/g, "-").replace(/-+/g, "-").replace(/^-|-$/g, "");
  return `sku-${cleaned || Date.now().toString(36)}`.slice(0, 48);
}

export function createMerchantWorkbenchController(
  deps: MerchantWorkbenchDeps,
): MerchantWorkbenchController {
  const { elements } = deps;

  let currentCatalog: ActiveCatalog | null = null;
  let useRemoteApi = false;
  let serverSupportsMerchantList = false;
  let remoteFallbackNotified = false;
  let knownShops: ShopProfile[] = [...PRESET_SHOPS];
  let shop: ShopProfile = defaultShopProfile();
  let authorizedMerchants: MerchantRecord[] = [];
  let allLocalProducts: MerchantProduct[] = [];
  let products: MerchantProduct[] = [];
  let overview: MerchantOverview = {
    total_products: 0,
    published_products: 0,
    draft_products: 0,
    offline_products: 0,
    total_tryon_count: 0,
    pending_jobs: 0,
  };
  let statusFilter: "all" | ListingStatus = "all";
  let editingProductId: string | null = null;
  let submitting = false;
  let formDirty = false;
  let sizeChartManuallyEdited = false;
  let lastSelectedAssetId = "";
  let lastValidChart: SizeChart = cloneSizeChart(SIZE_CHART_PRESETS.outerwear);
  let sizeJsonInvalidError: string | null = null;
  const sizeCellErrors = new Map<string, string>();

  function hasUnsavedFormEdits(): boolean {
    return formDirty || sizeChartManuallyEdited || sizeCellErrors.size > 0 || sizeJsonInvalidError !== null;
  }

  function confirmDiscardIfDirty(actionLabel: string): boolean {
    if (!hasUnsavedFormEdits()) return true;
    return window.confirm(`当前商品表单有未保存的修改，确定放弃并${actionLabel}吗？`);
  }

  const cleanupFns: Array<() => void> = [];
  const listen = <K extends keyof HTMLElementEventMap>(
    el: HTMLElement,
    type: K,
    handler: (ev: HTMLElementEventMap[K]) => void,
  ) => {
    const wrapped = handler as EventListener;
    el.addEventListener(type, wrapped);
    cleanupFns.push(() => el.removeEventListener(type, wrapped));
  };

  function showError(msg: string): void {
    elements.formError.textContent = msg;
    elements.formError.hidden = false;
  }

  function clearError(): void {
    elements.formError.textContent = "";
    elements.formError.hidden = true;
  }

  function remoteCacheKey(cat: ActiveCatalog): string {
    return `${cat.baseUrl.replace(/\/+$/, "")}::${shop.merchant_id}`;
  }

  function recomputeLocalOverview(items: MerchantProduct[]): MerchantOverview {
    let published = 0;
    let draft = 0;
    let offline = 0;
    let tryons = 0;
    for (const p of items) {
      if (p.listing_status === "published") published++;
      else if (p.listing_status === "draft") draft++;
      else offline++;
      tryons += Number(p.tryon_count || 0);
    }
    return {
      total_products: items.length,
      published_products: published,
      draft_products: draft,
      offline_products: offline,
      total_tryon_count: tryons,
      pending_jobs: 0,
    };
  }

  function renderShopSelect(): void {
    if (useRemoteApi) {
      // 远端模式严格仅展示 /v1/merchants 返回的已授权店铺，绝不混入本地 PRESET_SHOPS
      if (authorizedMerchants.length > 0) {
        elements.shopSelect.hidden = false;
        elements.shopSelect.innerHTML = "";
        for (const m of authorizedMerchants) {
          const opt = document.createElement("option");
          opt.value = m.merchant_id;
          opt.textContent = m.shop_name || m.merchant_id;
          opt.selected = m.merchant_id === shop.merchant_id;
          elements.shopSelect.appendChild(opt);
        }
        elements.shopNameLabel.classList.add("sr-only");
      } else {
        elements.shopSelect.hidden = true;
        elements.shopSelect.innerHTML = "";
        elements.shopNameLabel.classList.remove("sr-only");
      }
      return;
    }

    // 本地离线演示模式：展示按店铺隔离的预设与自定义演示店铺
    knownShops = mergeShopsList(knownShops, [shop]);
    elements.shopSelect.hidden = false;
    elements.shopSelect.innerHTML = "";
    for (const s of knownShops) {
      const opt = document.createElement("option");
      opt.value = s.merchant_id;
      opt.textContent = s.shop_name || s.merchant_id;
      opt.title = `${s.shop_name} (${s.merchant_id})`;
      opt.selected = s.merchant_id === shop.merchant_id;
      elements.shopSelect.appendChild(opt);
    }
    elements.shopNameLabel.classList.add("sr-only");
  }

  function applyLocalShopView(): void {
    products = allLocalProducts.filter((p) => p.merchant_id === shop.merchant_id);
    overview = recomputeLocalOverview(products);
  }

  function renderHeaderAndKpis(): void {
    renderShopSelect();
    elements.shopNameLabel.textContent = shop.shop_name;
    elements.merchantIdInput.value = shop.merchant_id;
    elements.shopNameInput.value = shop.shop_name;
    elements.shopContactInput.value = shop.contact_hint;

    if (useRemoteApi) {
      elements.modeBadge.textContent = "在线店铺";
      elements.modeBadge.className = "merchant-mode-badge is-remote";
    } else {
      elements.modeBadge.textContent = "本地演示";
      elements.modeBadge.className = "merchant-mode-badge is-local";
    }

    elements.kpiPublished.textContent = String(overview.published_products ?? 0);
    elements.kpiDraftOffline.textContent = String(
      (overview.draft_products ?? 0) + (overview.offline_products ?? 0),
    );
    elements.kpiTryons.textContent = String(overview.total_tryon_count ?? 0);
    elements.kpiPendingJobs.textContent = String(overview.pending_recon_jobs ?? overview.pending_jobs ?? 0);
  }

  function switchSubtab(tab: "products" | "form" | "scan"): void {
    elements.productsCard.hidden = tab !== "products";
    elements.formCard.hidden = tab !== "form";
    elements.scanCard.hidden = tab !== "scan";
    elements.subtabBtns.forEach((btn) => {
      const active = btn.dataset.merchantSubtab === tab;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-selected", String(active));
    });
  }

  function renderSizeChartTable(): void {
    const wrap = elements.sizeTableWrap;
    const parsed = safeParseSizeChartJson(elements.sizeChartInput.value);
    if (!parsed.ok) {
      sizeJsonInvalidError = parsed.error;
      wrap.innerHTML = "";
      const row = document.createElement("div");
      row.className = "merchant-size-hint-row";
      const msg = document.createElement("span");
      msg.textContent = `高级编辑格式错误：${parsed.error}`;
      const recoverBtn = document.createElement("button");
      recoverBtn.type = "button";
      recoverBtn.className = "btn-chip-action is-soft";
      recoverBtn.textContent = "恢复上次有效尺码表";
      recoverBtn.addEventListener("click", () => {
        elements.sizeChartInput.value = formatSizeChart(lastValidChart);
        sizeJsonInvalidError = null;
        sizeCellErrors.clear();
        clearError();
        renderSizeChartTable();
        deps.onToast("已恢复上次有效的尺码表");
      });
      row.appendChild(msg);
      row.appendChild(recoverBtn);
      wrap.appendChild(row);
      return;
    }

    sizeJsonInvalidError = null;
    const chart: SizeChart = cloneSizeChart(parsed.chart);
    if (Object.keys(chart).length > 0) {
      lastValidChart = cloneSizeChart(chart);
    }
    const sizeNames = Object.keys(chart);
    if (sizeNames.length === 0) {
      wrap.innerHTML = '<div class="merchant-size-hint">暂无尺码数据，请点击上方预设模板填充。</div>';
      return;
    }
    const cols = collectSizeColumns(chart);
    wrap.innerHTML = "";
    const table = document.createElement("table");
    table.className = "merchant-size-table";
    const thead = document.createElement("thead");
    const hr = document.createElement("tr");
    const thSize = document.createElement("th");
    thSize.textContent = "尺码";
    hr.appendChild(thSize);
    for (const col of cols) {
      const th = document.createElement("th");
      const [minCm, maxCm] = sizeFieldBounds(col);
      th.textContent = sizeFieldLabel(col);
      th.title = `合理范围：${minCm}–${maxCm} cm`;
      hr.appendChild(th);
    }
    thead.appendChild(hr);
    table.appendChild(thead);

    const errSummary = document.createElement("p");
    errSummary.className = "merchant-size-error";
    errSummary.hidden = true;
    const updateErrSummary = () => {
      const msgs = [...sizeCellErrors.values()];
      if (msgs.length === 0) {
        errSummary.hidden = true;
        errSummary.textContent = "";
      } else {
        errSummary.hidden = false;
        errSummary.textContent = `请修正尺码表：${msgs.slice(0, 3).join("；")}${msgs.length > 3 ? ` 等 ${msgs.length} 处` : ""}`;
      }
    };

    const tbody = document.createElement("tbody");
    for (const sz of sizeNames) {
      const tr = document.createElement("tr");
      const tdName = document.createElement("td");
      tdName.className = "size-row-label";
      tdName.textContent = sz;
      tr.appendChild(tdName);
      for (const col of cols) {
        const td = document.createElement("td");
        const input = document.createElement("input");
        input.type = "number";
        input.step = "0.1";
        const [minCm, maxCm] = sizeFieldBounds(col);
        input.min = String(minCm);
        input.max = String(maxCm);
        input.placeholder = "—";
        input.className = "size-cell-input";
        const val = chart[sz]?.[col];
        input.value = typeof val === "number" && Number.isFinite(val) ? String(val) : "";
        input.setAttribute("aria-label", `${sz} ${sizeFieldLabel(col)}`);
        const cellKey = `${sz}::${col}`;
        if (sizeCellErrors.has(cellKey)) {
          input.classList.add("is-invalid");
          input.setAttribute("aria-invalid", "true");
          input.title = sizeCellErrors.get(cellKey) || "";
        }

        const handleCellUpdate = (normalizeInputText: boolean) => {
          formDirty = true;
          sizeChartManuallyEdited = true;
          if (input.validity?.badInput) {
            const msg = `${sz} 码${sizeFieldLabel(col)}须为有效数字`;
            sizeCellErrors.set(cellKey, msg);
            input.classList.add("is-invalid");
            input.setAttribute("aria-invalid", "true");
            input.title = msg;
            updateErrSummary();
            return;
          }
          const outcome = applyCellEdit(lastValidChart, sz, col, input.value);
          if (!outcome.ok) {
            const msg = `${sz} 码${outcome.error || "数值无效"}`;
            sizeCellErrors.set(cellKey, msg);
            input.classList.add("is-invalid");
            input.setAttribute("aria-invalid", "true");
            input.title = msg;
            updateErrSummary();
            return;
          }
          sizeCellErrors.delete(cellKey);
          input.classList.remove("is-invalid");
          input.removeAttribute("aria-invalid");
          input.title = "";
          lastValidChart = outcome.chart;
          elements.sizeChartInput.value = formatSizeChart(lastValidChart);
          if (normalizeInputText && outcome.kind === "ok" && outcome.value !== undefined) {
            input.value = String(outcome.value);
          }
          updateErrSummary();
          if (sizeCellErrors.size === 0) clearError();
        };

        input.addEventListener("input", () => handleCellUpdate(false));
        input.addEventListener("change", () => handleCellUpdate(true));
        td.appendChild(input);
        tr.appendChild(td);
      }
      tbody.appendChild(tr);
    }
    table.appendChild(tbody);
    wrap.appendChild(table);
    wrap.appendChild(errSummary);
    updateErrSummary();
  }

  function populateAssetSelect(preferredId?: string): void {
    if (!currentCatalog) return;
    const prev = preferredId ?? elements.assetSelect.value;
    elements.assetSelect.innerHTML = "";
    for (const g of currentCatalog.garments) {
      const meta = resolveGarmentMeta(g);
      const opt = document.createElement("option");
      opt.value = g.assetId;
      const slotText = SLOT_LABELS[g.slot] || g.slot;
      opt.textContent = `${meta.shortName} · ${slotText}`;
      elements.assetSelect.appendChild(opt);
    }
    if (prev && currentCatalog.garments.some((g) => g.assetId === prev)) {
      elements.assetSelect.value = prev;
    }
    lastSelectedAssetId = elements.assetSelect.value;
  }

  function resetForm(slotHint: "inner_top" | "outerwear" | "bottom" = "outerwear"): void {
    editingProductId = null;
    elements.formTitle.textContent = "录入新商品与尺码表";
    elements.productIdInput.disabled = false;
    elements.assetSelect.disabled = false;
    const firstAsset = currentCatalog?.garments.find((g) => g.slot === slotHint) ?? currentCatalog?.garments[0];
    if (firstAsset) {
      elements.assetSelect.value = firstAsset.assetId;
      lastSelectedAssetId = firstAsset.assetId;
      elements.productIdInput.value = slugifyProductId(firstAsset.assetId);
      const meta = resolveGarmentMeta(firstAsset);
      elements.fabricInput.value = meta.fabricNote;
    } else {
      lastSelectedAssetId = "";
      elements.productIdInput.value = "";
      elements.fabricInput.value = "";
    }
    elements.brandInput.value = shop.shop_name || "衣序 · OOTD";
    elements.priceYuanInput.value = "199";
    elements.careTipInput.value = "冷水反面轻柔机洗，避免暴晒";
    elements.styleTipInput.value = "配基础款裤子就很好看";
    elements.sizeChartInput.value = formatSizeChart(SIZE_CHART_PRESETS[slotHint]);
    sizeCellErrors.clear();
    sizeJsonInvalidError = null;
    lastValidChart = cloneSizeChart(SIZE_CHART_PRESETS[slotHint]);
    renderSizeChartTable();
    elements.saveDraftBtn.textContent = "存为草稿";
    elements.savePublishBtn.textContent = "保存并上架";
    elements.cancelEditBtn.hidden = true;
    formDirty = false;
    sizeChartManuallyEdited = false;
    clearError();
  }

  function enterEditMode(product: MerchantProduct): void {
    if (editingProductId === product.product_id) {
      if (hasUnsavedFormEdits()) {
        const reload = window.confirm(
          `当前正在编辑「${product.display_name || "该商品"}」且有未保存修改，确定放弃修改并重新载入原数据吗？`,
        );
        if (!reload) {
          switchSubtab("form");
          elements.formCard.scrollIntoView({ behavior: "smooth", block: "nearest" });
          return;
        }
      } else {
        switchSubtab("form");
        elements.formCard.scrollIntoView({ behavior: "smooth", block: "nearest" });
        return;
      }
    } else if (!confirmDiscardIfDirty(`编辑「${product.display_name || "该商品"}」`)) {
      return;
    }
    editingProductId = product.product_id;
    elements.formTitle.textContent = `编辑商品 · ${product.display_name || product.product_id}`;
    elements.productIdInput.value = product.product_id;
    elements.productIdInput.disabled = true;
    if (currentCatalog?.garments.some((g) => g.assetId === product.asset_id)) {
      elements.assetSelect.value = product.asset_id;
      lastSelectedAssetId = product.asset_id;
    }
    elements.assetSelect.disabled = true;
    elements.brandInput.value = product.brand || "";
    elements.priceYuanInput.value = ((product.price_cents || 0) / 100).toFixed(
      (product.price_cents || 0) % 100 === 0 ? 0 : 2,
    );
    elements.fabricInput.value = product.fabric || "";
    elements.careTipInput.value = product.care_tip || "";
    elements.styleTipInput.value = product.style_tip || "";
    elements.sizeChartInput.value = formatSizeChart(product.size_chart || {});
    sizeCellErrors.clear();
    sizeJsonInvalidError = null;
    lastValidChart = cloneSizeChart(product.size_chart || {});
    renderSizeChartTable();
    elements.saveDraftBtn.textContent = "保存修改";
    elements.savePublishBtn.textContent =
      product.listing_status === "published" ? "保存并保持上架" : "保存并上架";
    elements.cancelEditBtn.hidden = false;
    formDirty = false;
    sizeChartManuallyEdited = false;
    clearError();
    switchSubtab("form");
    elements.formCard.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function renderProductList(): void {
    const filtered =
      statusFilter === "all"
        ? products
        : products.filter((p) => p.listing_status === statusFilter);
    elements.productCountNote.textContent = `${filtered.length} 件商品`;
    elements.productList.innerHTML = "";

    if (filtered.length === 0) {
      const empty = document.createElement("div");
      empty.className = "merchant-empty";
      empty.textContent =
        statusFilter === "all"
          ? "暂无商品，请在上方录入第一件 3D 商品。"
          : `当前筛选「${STATUS_LABELS[statusFilter]}」下暂无商品。`;
      elements.productList.appendChild(empty);
      return;
    }

    const byAssetId = new Map((currentCatalog?.garments ?? []).map((g) => [g.assetId, g]));

    for (const p of filtered) {
      const garment = byAssetId.get(p.asset_id);
      const meta = garment ? resolveGarmentMeta(garment) : null;
      const thumb = deps.getThumbUrl(p.asset_id);
      const displayName = p.display_name || meta?.shortName || p.asset_id;
      const slotText = SLOT_LABELS[String(p.slot || garment?.slot || "")] || "成衣";
      const sizeKeys = Object.keys(p.size_chart || {});
      const isPublished = p.listing_status === "published";

      const card = document.createElement("article");
      card.className = `merchant-product-card is-${p.listing_status}`;
      card.title = `商品款号：${p.product_id}`;
      card.innerHTML = `
        <div class="merchant-prod-main">
          <div class="merchant-prod-thumb">
            <img
              class="garment-thumb-img${thumb ? " is-ready" : ""}"
              data-thumb-id="${escapeHtml(p.asset_id)}"
              ${thumb ? `src="${safeImageUrl(thumb)}"` : ""}
              alt="${escapeHtml(displayName)}"
            />
          </div>
          <div class="merchant-prod-info">
            <div class="merchant-prod-top">
              <strong class="merchant-prod-name">${escapeHtml(displayName)}</strong>
              <span class="status-pill is-${escapeHtml(p.listing_status)}">${escapeHtml(STATUS_LABELS[p.listing_status])}</span>
            </div>
            <div class="merchant-prod-meta">
              <span class="merchant-price">${escapeHtml(formatPriceYuan(p.price_cents, p.currency))}</span>
              <span>· ${escapeHtml(slotText)}</span>
              <span>· 试穿 ${escapeHtml(String(p.tryon_count ?? 0))}</span>
            </div>
            <div class="merchant-prod-sub">
              <span>${escapeHtml(p.brand || shop.shop_name)}</span>
              ${p.fabric ? `<span> · ${escapeHtml(p.fabric)}</span>` : ""}
            </div>
            ${sizeKeys.length > 0 ? `<div class="merchant-prod-sku"><span>尺码：${escapeHtml(sizeKeys.join(" / "))}</span></div>` : ""}
          </div>
        </div>
        <div class="merchant-prod-actions">
          <button type="button" class="btn-chip-action is-soft" data-act="preview">3D 试穿</button>
          <button type="button" class="btn-chip-action is-float-3d" data-act="float3d">3D 细看</button>
          <button type="button" class="btn-chip-action" data-act="edit">编辑</button>
          <button type="button" class="btn-chip-action ${isPublished ? "is-warn" : "is-primary"}" data-act="toggle">
            ${isPublished ? "下架" : "上架"}
          </button>
        </div>
      `;

      if (garment) {
        deps.onPreloadFloatingGarment?.(garment, card);
      }

      card.querySelector('[data-act="preview"]')?.addEventListener("click", () => {
        if (!garment) {
          deps.onToast(`当前目录暂未找到「${displayName}」对应的 3D 模型`);
          return;
        }
        deps.onPreviewGarment(garment);
        deps.onToast(`已在人台上试穿「${displayName}」`);
      });

      const floatBtn = card.querySelector<HTMLButtonElement>('[data-act="float3d"]');
      floatBtn?.addEventListener("pointerdown", () => {
        if (garment) deps.onPreloadFloatingGarment?.(garment);
      });
      floatBtn?.addEventListener("click", (ev) => {
        ev.stopPropagation();
        if (!garment) {
          deps.onToast(`没找到这件 3D 衣服：${p.asset_id}`);
          return;
        }
        const thumbEl = (card.querySelector<HTMLElement>(".merchant-prod-thumb img, .merchant-prod-thumb") ?? card) as HTMLElement;
        deps.onInspectFloatingGarment?.(garment, thumbEl);
      });

      card.querySelector('[data-act="edit"]')?.addEventListener("click", () => {
        enterEditMode(p);
      });

      card.querySelector('[data-act="toggle"]')?.addEventListener("click", (ev) => {
        const btn = ev.currentTarget as HTMLButtonElement;
        btn.disabled = true;
        const nextStatus: ListingStatus = isPublished ? "offline" : "published";
        void handleStatusToggle(p, nextStatus).finally(() => {
          btn.disabled = false;
        });
      });

      elements.productList.appendChild(card);
    }
  }

  function renderAll(): void {
    renderHeaderAndKpis();
    renderProductList();
  }

  function persistCurrentLocalState(): void {
    if (!currentCatalog) return;
    if (useRemoteApi) {
      if (serverSupportsMerchantList) {
        writeRemoteDraftCache(remoteCacheKey(currentCatalog), []);
        return;
      }
      const nonPublished = products.filter((p) => p.listing_status !== "published");
      writeRemoteDraftCache(remoteCacheKey(currentCatalog), nonPublished);
    } else {
      allLocalProducts = [
        ...products,
        ...allLocalProducts.filter((p) => p.merchant_id !== shop.merchant_id),
      ];
      writeLocalDemo({ shop, products: allLocalProducts, shops: knownShops });
    }
  }

  async function loadRemoteWorkbenchData(cat: ActiveCatalog): Promise<boolean> {
    const isNotFoundErr = (err: unknown): boolean => {
      const status = err instanceof MerchantApiError ? err.status : 0;
      const msg = err instanceof Error ? err.message : "";
      return status === 404 || msg.includes("404") || msg.includes("Not Found");
    };

    try {
      // 仅拉取当前可信身份授权的店铺列表（旧版服务端返回 404 时平滑回退单店标题）
      const mList = await fetchMerchants(cat.baseUrl, cat.token).catch((err) => {
        if (isNotFoundErr(err)) return null;
        throw err;
      });
      if (mList && mList.length > 0) {
        authorizedMerchants = mList;
        const matched = mList.find((m) => m.merchant_id === shop.merchant_id);
        const activeShop = matched ?? mList[0];
        shop = {
          merchant_id: activeShop.merchant_id,
          shop_name: activeShop.shop_name,
          contact_hint: activeShop.contact_hint || "",
        };
      } else {
        authorizedMerchants = [];
      }

      const [ov, merchantListResult] = await Promise.all([
        fetchMerchantOverview(cat.baseUrl, cat.token, shop.merchant_id),
        fetchMerchantProducts(cat.baseUrl, cat.token, { merchantId: shop.merchant_id })
          .then((items) => ({ ok: true as const, items }))
          .catch((err) => {
            if (isNotFoundErr(err)) return { ok: false as const, items: null };
            throw err;
          }),
      ]);

      useRemoteApi = true;
      overview = ov;

      if (merchantListResult.ok) {
        serverSupportsMerchantList = true;
        products = merchantListResult.items;
        writeRemoteDraftCache(remoteCacheKey(cat), []);
      } else {
        serverSupportsMerchantList = false;
        const publishedItems = await fetchStoreProducts(cat.baseUrl, cat.token, {
          merchantId: shop.merchant_id,
        });
        const cached = readRemoteDraftCache(remoteCacheKey(cat));
        const publishedIds = new Set(publishedItems.map((p) => p.product_id));
        products = [
          ...publishedItems,
          ...cached.filter((c) => !publishedIds.has(c.product_id)),
        ];
      }
      renderAll();
      return true;
    } catch (err) {
      const status = err instanceof MerchantApiError ? err.status : 0;
      const msg = err instanceof Error ? err.message : "刷新商家看板失败";
      if (status === 401 || status === 403) {
        authorizedMerchants = [];
        elements.shopSelect.hidden = true;
        elements.shopNameLabel.classList.remove("sr-only");
        deps.onToast(`鉴权失败（HTTP ${status}）：请检查访问令牌或店铺权限`);
        return false;
      }
      if ((status === 404 && msg.includes("Not Found")) || isNotFoundErr(err)) {
        useRemoteApi = false;
        serverSupportsMerchantList = false;
        authorizedMerchants = [];
        const demo = readLocalDemo(cat);
        knownShops = mergeShopsList(PRESET_SHOPS, demo.shops || [demo.shop]);
        shop = demo.shop;
        allLocalProducts = demo.products;
        applyLocalShopView();
        if (!remoteFallbackNotified) {
          remoteFallbackNotified = true;
          deps.onToast("当前远端尚未部署 2.0 商家接口（HTTP 404），已切至离线演示工作台（仅本地缓存）");
        }
        renderAll();
        return false;
      }
      if (status >= 500) {
        deps.onToast(`服务端异常（HTTP ${status}）：${msg}（未回退覆盖）`);
        return false;
      }
      deps.onToast(`连接远端失败：${msg}`);
      return false;
    }
  }

  async function handleSaveShop(): Promise<void> {
    const nextId = elements.merchantIdInput.value.trim();
    const nextName = elements.shopNameInput.value.trim();
    const nextContact = elements.shopContactInput.value.trim();
    if (!nextId || !nextName) {
      deps.onToast("店铺 ID 与店铺名称不能为空");
      return;
    }
    elements.saveShopBtn.disabled = true;
    try {
      if (useRemoteApi && currentCatalog) {
        await upsertMerchant(currentCatalog, {
          merchant_id: nextId,
          shop_name: nextName,
          contact_hint: nextContact,
          status: "active",
        });
        shop = { merchant_id: nextId, shop_name: nextName, contact_hint: nextContact };
        await loadRemoteWorkbenchData(currentCatalog);
      } else {
        shop = { merchant_id: nextId, shop_name: nextName, contact_hint: nextContact };
        knownShops = mergeShopsList(knownShops, [shop]);
        applyLocalShopView();
        persistCurrentLocalState();
        renderAll();
      }
      elements.shopEditBox.hidden = true;
      deps.onToast(`已保存店铺「${shop.shop_name}」`);
    } catch (err) {
      deps.onToast(err instanceof Error ? err.message : "保存店铺失败");
    } finally {
      elements.saveShopBtn.disabled = false;
    }
  }

  async function handleFormSubmit(targetStatus: ListingStatus): Promise<void> {
    if (!currentCatalog || submitting) return;
    clearError();

    const productId = elements.productIdInput.value.trim();
    const assetId = elements.assetSelect.value.trim();
    const brand = elements.brandInput.value.trim() || shop.shop_name;
    const fabric = elements.fabricInput.value.trim();
    const careTip = elements.careTipInput.value.trim();
    const styleTip = elements.styleTipInput.value.trim();

    if (!productId) {
      showError("请填写商品编号（比如 hoodie-001）");
      return;
    }
    if (!assetId) {
      showError("请先选一件 3D 衣服");
      return;
    }

    if (sizeJsonInvalidError) {
      showError(`尺码表格式有误，无法保存：${sizeJsonInvalidError}`);
      return;
    }
    if (sizeCellErrors.size > 0) {
      showError(`尺码表存在非法数值，请修正后再保存：${[...sizeCellErrors.values()][0]}`);
      return;
    }

    let priceCents = 0;
    let sizeChart: SizeChart = {};
    try {
      priceCents = priceYuanToCents(elements.priceYuanInput.value);
      const parsedChart = safeParseSizeChartJson(elements.sizeChartInput.value);
      if (!parsedChart.ok) {
        showError(parsedChart.error);
        return;
      }
      const checkedChart = validateSizeChart(parsedChart.chart, {
        requireNonEmpty: targetStatus === "published",
      });
      if (!checkedChart.ok) {
        showError(checkedChart.errors[0] || "尺码表数据无效");
        return;
      }
      sizeChart = checkedChart.chart;
    } catch (err) {
      showError(err instanceof Error ? err.message : "表单字段格式不正确");
      return;
    }

    submitting = true;
    elements.saveDraftBtn.disabled = true;
    elements.savePublishBtn.disabled = true;

    try {
      const garment = currentCatalog.garments.find((g) => g.assetId === assetId);
      const displayName = garment ? resolveGarmentMeta(garment).shortName : assetId;

      if (editingProductId) {
        const existing = products.find((p) => p.product_id === editingProductId);
        const nextStatus = targetStatus === "published" ? "published" : (existing?.listing_status ?? "draft");
        if (useRemoteApi) {
          const updated = await patchMerchantProduct(currentCatalog, editingProductId, {
            brand,
            price_cents: priceCents,
            currency: "CNY",
            fabric,
            care_tip: careTip,
            style_tip: styleTip,
            size_chart: sizeChart,
            listing_status: nextStatus,
          });
          products = products.map((p) => (p.product_id === editingProductId ? { ...p, ...updated } : p));
          persistCurrentLocalState();
          await loadRemoteWorkbenchData(currentCatalog);
        } else {
          products = products.map((p) =>
            p.product_id === editingProductId
              ? {
                  ...p,
                  brand,
                  price_cents: priceCents,
                  fabric,
                  care_tip: careTip,
                  style_tip: styleTip,
                  size_chart: sizeChart,
                  listing_status: nextStatus,
                  updated_at: new Date().toISOString(),
                }
              : p,
          );
          overview = recomputeLocalOverview(products);
          persistCurrentLocalState();
          renderAll();
        }
        const savedLabel = existing?.display_name || displayName || "该商品";
        deps.onToast(`已更新商品「${savedLabel}」`);
        resetForm();
        switchSubtab("products");
        return;
      }

      if (useRemoteApi) {
        await upsertMerchant(currentCatalog, {
          merchant_id: shop.merchant_id,
          shop_name: shop.shop_name,
          contact_hint: shop.contact_hint,
          status: "active",
        });
        const created = await createMerchantProduct(currentCatalog, {
          product_id: productId,
          merchant_id: shop.merchant_id,
          person_id: currentCatalog.personId,
          catalog_version: currentCatalog.catalogVersion,
          asset_id: assetId,
          brand,
          price_cents: priceCents,
          currency: "CNY",
          fabric,
          care_tip: careTip,
          style_tip: styleTip,
          size_chart: sizeChart,
          listing_status: targetStatus,
        });
        const hydrated: MerchantProduct = {
          ...created,
          slot: created.slot ?? garment?.slot,
          display_name: created.display_name ?? displayName,
        };
        products = [hydrated, ...products.filter((p) => p.product_id !== hydrated.product_id)];
        persistCurrentLocalState();
        await loadRemoteWorkbenchData(currentCatalog);
      } else {
        if (products.some((p) => p.product_id === productId)) {
          showError(`SKU 编号「${productId}」已存在，请换一个编号或点击列表里的「编辑」`);
          return;
        }
        const created: MerchantProduct = {
          product_id: productId,
          merchant_id: shop.merchant_id,
          person_id: currentCatalog.personId,
          catalog_version: currentCatalog.catalogVersion,
          asset_id: assetId,
          slot: garment?.slot ?? "outerwear",
          display_name: displayName,
          brand,
          price_cents: priceCents,
          currency: "CNY",
          fabric,
          care_tip: careTip,
          style_tip: styleTip,
          size_chart: sizeChart,
          listing_status: targetStatus,
          tryon_count: 0,
          updated_at: new Date().toISOString(),
        };
        products = [created, ...products];
        overview = recomputeLocalOverview(products);
        persistCurrentLocalState();
        renderAll();
      }

      deps.onToast(
        targetStatus === "published"
          ? `已上架「${displayName}」`
          : `已保存草稿「${displayName}」`,
      );
      resetForm((garment?.slot as "inner_top" | "outerwear" | "bottom") || "outerwear");
      switchSubtab("products");
    } catch (err) {
      showError(err instanceof Error ? err.message : "保存商品失败");
    } finally {
      submitting = false;
      elements.saveDraftBtn.disabled = false;
      elements.savePublishBtn.disabled = false;
    }
  }

  async function handleStatusToggle(product: MerchantProduct, nextStatus: ListingStatus): Promise<void> {
    if (!currentCatalog) return;
    try {
      if (useRemoteApi) {
        const updated = await patchMerchantProduct(currentCatalog, product.product_id, {
          listing_status: nextStatus,
        });
        products = products.map((p) =>
          p.product_id === product.product_id ? { ...p, ...updated, listing_status: nextStatus } : p,
        );
        persistCurrentLocalState();
        await loadRemoteWorkbenchData(currentCatalog);
      } else {
        products = products.map((p) =>
          p.product_id === product.product_id
            ? { ...p, listing_status: nextStatus, updated_at: new Date().toISOString() }
            : p,
        );
        overview = recomputeLocalOverview(products);
        persistCurrentLocalState();
        renderAll();
      }
      deps.onToast(
        nextStatus === "published"
          ? `「${product.display_name || product.product_id}」已上架`
          : `「${product.display_name || product.product_id}」已下架`,
      );
    } catch (err) {
      deps.onToast(err instanceof Error ? err.message : "切换上下架状态失败");
    }
  }

  // --------- 绑定控件事件 ---------
  elements.subtabBtns.forEach((btn) => {
    listen(btn, "click", () => {
      const target = (btn.dataset.merchantSubtab || "products") as "products" | "form" | "scan";
      switchSubtab(target);
    });
  });

  listen(elements.quickNewBtn, "click", () => {
    if (!confirmDiscardIfDirty("新建商品")) return;
    resetForm();
    switchSubtab("form");
  });

  [
    elements.productIdInput,
    elements.brandInput,
    elements.priceYuanInput,
    elements.fabricInput,
    elements.careTipInput,
    elements.styleTipInput,
  ].forEach((input) => {
    listen(input, "input", () => {
      formDirty = true;
    });
  });

  listen(elements.sizeChartInput, "input", () => {
    formDirty = true;
    sizeChartManuallyEdited = true;
    sizeCellErrors.clear();
    renderSizeChartTable();
  });

  listen(elements.shopSelect, "change", () => {
    const nextId = elements.shopSelect.value.trim();
    if (!nextId || nextId === shop.merchant_id) return;
    if (!confirmDiscardIfDirty("切换店铺")) {
      elements.shopSelect.value = shop.merchant_id;
      return;
    }
    if (useRemoteApi && currentCatalog) {
      const found = authorizedMerchants.find((m) => m.merchant_id === nextId);
      if (!found) return;
      const prevShop = { ...shop };
      shop = {
        merchant_id: found.merchant_id,
        shop_name: found.shop_name,
        contact_hint: found.contact_hint || "",
      };
      if (editingProductId) {
        resetForm();
      }
      void loadRemoteWorkbenchData(currentCatalog).then((ok) => {
        if (ok) {
          deps.onToast(`已切换店铺「${shop.shop_name}」`);
        } else {
          shop = prevShop;
          renderShopSelect();
        }
      });
      return;
    }

    const foundLocal = knownShops.find((s) => s.merchant_id === nextId);
    if (!foundLocal) return;
    shop = { ...foundLocal };
    if (editingProductId) {
      resetForm();
    }
    applyLocalShopView();
    persistCurrentLocalState();
    renderAll();
    deps.onToast(`已切换店铺「${shop.shop_name}」`);
  });

  listen(elements.toggleShopEditBtn, "click", () => {
    elements.shopEditBox.hidden = !elements.shopEditBox.hidden;
  });

  listen(elements.saveShopBtn, "click", () => {
    void handleSaveShop();
  });

  listen(elements.refreshBtn, "click", () => {
    if (!currentCatalog) return;
    if (currentCatalog.source === "remote") {
      void loadRemoteWorkbenchData(currentCatalog);
    } else {
      const demo = readLocalDemo(currentCatalog);
      knownShops = mergeShopsList(PRESET_SHOPS, demo.shops || [demo.shop]);
      shop = demo.shop;
      allLocalProducts = demo.products;
      applyLocalShopView();
      renderAll();
      deps.onToast("已刷新本地演示看板");
    }
  });

  listen(elements.assetSelect, "change", () => {
    if (!currentCatalog || editingProductId) return;
    const prevAssetId = lastSelectedAssetId;
    const prevAsset = currentCatalog.garments.find((x) => x.assetId === prevAssetId);
    const g = currentCatalog.garments.find((x) => x.assetId === elements.assetSelect.value);
    if (!g) return;
    const prevSlot = (prevAsset && prevAsset.slot in SIZE_CHART_PRESETS ? prevAsset.slot : "outerwear") as
      | "inner_top"
      | "outerwear"
      | "bottom";
    const slotKey = (g.slot in SIZE_CHART_PRESETS ? g.slot : "outerwear") as
      | "inner_top"
      | "outerwear"
      | "bottom";
    const hasInvalidSize = sizeCellErrors.size > 0 || sizeJsonInvalidError !== null;
    const hasManualSize =
      sizeChartManuallyEdited ||
      hasSizeChartDiff(lastValidChart, SIZE_CHART_PRESETS[prevSlot]);

    if (hasInvalidSize) {
      const ok = window.confirm(
        "当前尺码表存在未修正的错误，确定放弃当前尺码修改并切换关联 3D 款式吗？",
      );
      if (!ok) {
        elements.assetSelect.value = prevAssetId;
        return;
      }
      elements.sizeChartInput.value = formatSizeChart(SIZE_CHART_PRESETS[slotKey]);
      sizeCellErrors.clear();
      sizeJsonInvalidError = null;
      lastValidChart = cloneSizeChart(SIZE_CHART_PRESETS[slotKey]);
      sizeChartManuallyEdited = false;
      renderSizeChartTable();
    } else if (hasManualSize) {
      if (prevSlot === slotKey) {
        // 同品类切换优先保留用户已填写的尺码表
        deps.onToast("已切换关联 3D 款式，并保留您已填写的尺码表");
      } else {
        const ok = window.confirm(
          "已手动修改尺码表，跨品类切换将重置为新衣物的默认尺码模板。确定切换吗？",
        );
        if (!ok) {
          elements.assetSelect.value = prevAssetId;
          return;
        }
        elements.sizeChartInput.value = formatSizeChart(SIZE_CHART_PRESETS[slotKey]);
        sizeCellErrors.clear();
        sizeJsonInvalidError = null;
        lastValidChart = cloneSizeChart(SIZE_CHART_PRESETS[slotKey]);
        sizeChartManuallyEdited = false;
        renderSizeChartTable();
      }
    } else {
      elements.sizeChartInput.value = formatSizeChart(SIZE_CHART_PRESETS[slotKey]);
      sizeCellErrors.clear();
      sizeJsonInvalidError = null;
      lastValidChart = cloneSizeChart(SIZE_CHART_PRESETS[slotKey]);
      renderSizeChartTable();
    }

    lastSelectedAssetId = g.assetId;
    elements.productIdInput.value = slugifyProductId(g.assetId);
    const meta = resolveGarmentMeta(g);
    if (!elements.fabricInput.value.trim()) {
      elements.fabricInput.value = meta.fabricNote;
    }
    formDirty = true;
    deps.onPreviewGarment(g);
  });

  elements.sizePresetBtns.forEach((btn) => {
    listen(btn, "click", () => {
      const preset = (btn.dataset.sizePreset || "outerwear") as "inner_top" | "outerwear" | "bottom";
      if (!confirmDiscardIfDirty("套用预设尺码模板")) return;
      elements.sizeChartInput.value = formatSizeChart(SIZE_CHART_PRESETS[preset]);
      sizeCellErrors.clear();
      sizeJsonInvalidError = null;
      lastValidChart = cloneSizeChart(SIZE_CHART_PRESETS[preset]);
      formDirty = true;
      sizeChartManuallyEdited = true;
      renderSizeChartTable();
      elements.sizePresetBtns.forEach((b) => b.classList.toggle("is-active", b === btn));
      clearError();
    });
  });

  listen(elements.saveDraftBtn, "click", () => {
    void handleFormSubmit("draft");
  });

  listen(elements.savePublishBtn, "click", () => {
    void handleFormSubmit("published");
  });

  listen(elements.cancelEditBtn, "click", () => {
    if (!confirmDiscardIfDirty("取消编辑")) return;
    resetForm();
  });

  elements.statusFilterBtns.forEach((btn) => {
    listen(btn, "click", () => {
      statusFilter = (btn.dataset.merchantFilter || "all") as "all" | ListingStatus;
      elements.statusFilterBtns.forEach((b) => b.classList.toggle("is-active", b === btn));
      renderProductList();
    });
  });

  return {
    syncCatalog: (catalog: ActiveCatalog) => {
      currentCatalog = catalog;
      populateAssetSelect();
      if (catalog.source === "remote") {
        useRemoteApi = true;
        remoteFallbackNotified = false;
        void loadRemoteWorkbenchData(catalog).finally(() => {
          if (!editingProductId && !elements.productIdInput.value.trim()) {
            resetForm();
          }
        });
      } else {
        useRemoteApi = false;
        authorizedMerchants = [];
        const demo = readLocalDemo(catalog);
        knownShops = mergeShopsList(PRESET_SHOPS, demo.shops || [demo.shop]);
        shop = demo.shop;
        allLocalProducts = demo.products;
        applyLocalShopView();
        renderAll();
        if (!editingProductId && !elements.productIdInput.value.trim()) {
          resetForm();
        }
      }
    },
    onAssetPublished: (assetId: string, slot: SlotName, displayName: string) => {
      if (!currentCatalog) return;
      const keepPrevId = lastSelectedAssetId;
      if (hasUnsavedFormEdits()) {
        const overwrite = window.confirm(
          `3D 建档「${displayName}」已完成。当前表单有未保存修改，确定放弃当前修改并预填新商品吗？`,
        );
        if (!overwrite) {
          populateAssetSelect(keepPrevId);
          deps.onToast(`新 3D 款式「${displayName}」已加入可选列表，当前未保存表单已保留`);
          return;
        }
      }
      editingProductId = null;
      elements.productIdInput.disabled = false;
      elements.assetSelect.disabled = false;
      elements.cancelEditBtn.hidden = true;
      populateAssetSelect(assetId);
      lastSelectedAssetId = elements.assetSelect.value;
      elements.productIdInput.value = slugifyProductId(assetId);
      elements.brandInput.value = displayName || shop.shop_name;
      const presetKey = (slot in SIZE_CHART_PRESETS ? slot : "outerwear") as
        | "inner_top"
        | "outerwear"
        | "bottom";
      elements.sizeChartInput.value = formatSizeChart(SIZE_CHART_PRESETS[presetKey]);
      sizeCellErrors.clear();
      sizeJsonInvalidError = null;
      lastValidChart = cloneSizeChart(SIZE_CHART_PRESETS[presetKey]);
      formDirty = false;
      sizeChartManuallyEdited = false;
      renderSizeChartTable();
      elements.formTitle.textContent = `新建 3D 商品 · ${displayName}`;
      clearError();
      switchSubtab("form");
      elements.formCard.scrollIntoView({ behavior: "smooth", block: "center" });
      deps.onToast(`3D 衣服生成好了！已填好「${displayName}」，写上价格就能上架`);
    },
    switchSubtab,
    dispose: () => {
      cleanupFns.forEach((fn) => fn());
      cleanupFns.length = 0;
    },
  };
}
