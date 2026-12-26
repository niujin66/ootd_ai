/**
 * 衣序 2.0（B2B2C 电商版）服务端 API 客户端
 *
 * 对齐 `docs/v2-ecommerce/03-b2b2c-architecture-protocol.md` 与 C 岗
 * `server/app.py` 接口契约（`feat/v2-c2-c3-c4-backend`）。
 */

import { buildHeaders, type ActiveCatalog, type BodyMeasurementsPayload, type SlotName } from "./catalog";

export type ListingStatus = "draft" | "published" | "offline";

export interface BodyPreset {
  preset_id: string;
  preset_kind: "standard" | "personal" | string;
  display_name: string;
  height_cm: number;
  weight_kg: number;
  chest_cm: number;
  waist_cm: number;
  hip_cm: number;
  shoulder_cm?: number;
  body_person_id: string;
  body_asset_url?: string | null;
  asset_available?: boolean;
  sha256?: string | null;
}

export type SizeChart = Record<string, Record<string, number>>;

export interface MerchantRecord {
  merchant_id: string;
  shop_name: string;
  contact_hint: string;
  status: "active" | "suspended";
  created_at?: string;
}

export interface MerchantUpsertInput {
  merchant_id: string;
  shop_name: string;
  contact_hint?: string;
  status?: "active" | "suspended";
}

export interface MerchantProduct {
  product_id: string;
  merchant_id: string;
  person_id: string;
  catalog_version: string;
  asset_id: string;
  slot?: SlotName | string;
  display_name?: string;
  brand: string;
  price_cents: number;
  currency: string;
  fabric: string;
  care_tip: string;
  style_tip: string;
  size_chart: SizeChart;
  listing_status: ListingStatus;
  tryon_count: number;
  tags?: string[];
  url?: string;
  updated_at?: string;
}

export interface MerchantProductCreateInput {
  product_id: string;
  merchant_id: string;
  person_id?: string;
  catalog_version?: string | null;
  asset_id: string;
  brand?: string;
  price_cents?: number;
  currency?: string;
  fabric?: string;
  care_tip?: string;
  style_tip?: string;
  size_chart?: SizeChart;
  listing_status?: ListingStatus;
}

export interface MerchantProductPatchInput {
  brand?: string;
  price_cents?: number;
  currency?: string;
  fabric?: string;
  care_tip?: string;
  style_tip?: string;
  size_chart?: SizeChart;
  listing_status?: ListingStatus;
}

export interface StoreProductQuery {
  slot?: SlotName | "";
  style?: string;
  minPriceCents?: number;
  maxPriceCents?: number;
  merchantId?: string;
  personId?: string;
  q?: string;
}

export interface MerchantProductListQuery {
  merchantId?: string;
  listingStatus?: ListingStatus | "";
  slot?: SlotName | "";
  personId?: string;
}

export interface MerchantOverview {
  merchant_id?: string | null;
  merchants_count?: number;
  total_products: number;
  published_products: number;
  draft_products: number;
  offline_products: number;
  total_tryon_count: number;
  pending_recon_jobs?: number;
  pending_jobs?: number;
  by_slot?: Record<string, number>;
}

export interface FitEvaluateInput {
  product_id: string;
  body_measurements?: Partial<BodyMeasurementsPayload> & { shoulder_cm?: number };
  preset_id?: string;
  fit_type?: "slim" | "regular" | "relaxed" | "oversized";
  stretch?: "none" | "low" | "medium" | "high";
  fit_preference?: "修身" | "合身" | "微宽松" | "宽松";
}

export interface FitDetailItem {
  ease_cm?: number;
  label: string;
}

export interface FitEvaluateResult {
  product_id?: string;
  recommended_size: string;
  alternative_size?: string | null;
  fit_summary: string;
  explanation?: string;
  risks?: string[];
  missing_measurements?: string[];
  data_completeness?: number;
  details: Record<string, FitDetailItem>;
  disclaimer: string;
}

export class MerchantApiError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = "MerchantApiError";
    this.status = status;
  }
}

export interface OutfitShareCreateInput {
  person_id: string;
  catalog_version: string;
  garment_ids: string[];
  garment_sizes?: Record<string, string>;
  title?: string;
  reason?: string;
  weather_context?: Record<string, unknown> | null;
  ttl_hours?: number;
}

export interface OutfitShareRecord {
  share_id: string;
  person_id?: string;
  catalog_version?: string;
  garment_ids?: string[];
  title?: string;
  reason?: string;
  weather_context?: Record<string, unknown> | null;
  expires_at?: string;
  public_body?: {
    preset_id: string;
    display_name?: string;
    asset_url: string;
  } | null;
  layer_conflict_level?: LayerConflictLevel;
  layer_validation_status?: "verified" | "unverified" | "not_applicable";
  recommended_client_action?: RecommendedClientAction;
  layer_conflict_reasons?: string[];
  garments?: Array<{
    asset_id: string;
    product_id?: string | null;
    asset_version?: string;
    size?: string | null;
    slot?: string;
    display_name?: string;
    asset_url?: string;
    url?: string;
    sha256?: string;
    adapted?: boolean;
    adaptation_status?: string;
    preset_id?: string;
    size_label?: string | null;
    layer_conflict_level?: LayerConflictLevel;
    layer_validation_status?: "verified" | "unverified" | "not_applicable";
    recommended_client_action?: RecommendedClientAction;
    layer_conflict_reasons?: string[];
  }>;
  unavailable_garments?: Array<{
    asset_id: string;
    product_id?: string;
    display_name?: string;
    slot?: string;
    size?: string;
    reason: string;
    conflict_level?: LayerConflictLevel;
    recommended_client_action?: RecommendedClientAction;
    conflict_reasons?: string[];
  }>;
}

function endpointBase(catalog: Pick<ActiveCatalog, "baseUrl">): string {
  return catalog.baseUrl.replace(/\/+$/, "");
}

async function readJsonOrThrow<T>(res: Response, fallbackMsg: string): Promise<T> {
  if (!res.ok) {
    let msg = `${fallbackMsg}（HTTP ${res.status}）`;
    try {
      const errBody = await res.json();
      const detail = errBody?.error?.message || errBody?.detail || errBody?.message;
      if (typeof detail === "string" && detail.trim()) {
        msg = detail.trim();
      }
    } catch {
      // Ignore non-JSON error body.
    }
    throw new MerchantApiError(res.status, msg);
  }
  return (await res.json()) as T;
}

/** 金额格式化：分 → 元（如 19900 → ¥199.00）。 */
export function formatPriceYuan(priceCents: number, currency = "CNY"): string {
  const safeCents = Number.isFinite(priceCents) ? Math.max(0, priceCents) : 0;
  const amount = (safeCents / 100).toFixed(safeCents % 100 === 0 ? 0 : 2);
  if (currency.toUpperCase() === "CNY") return `¥${amount}`;
  return `${currency.toUpperCase()} ${amount}`;
}

/** 容错解析商家录入的平铺尺码表 JSON（键为尺码，值为数值尺寸表）。 */
export function parseSizeChartInput(raw: string): SizeChart {
  const trimmed = raw.trim();
  if (!trimmed) return {};
  const parsed = JSON.parse(trimmed) as unknown;
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error("尺码表必须是 JSON 对象，例如 {\"M\":{\"chest_cm\":108}}");
  }
  const out: SizeChart = {};
  for (const [sizeKey, dims] of Object.entries(parsed as Record<string, unknown>)) {
    if (!dims || typeof dims !== "object" || Array.isArray(dims)) {
      throw new Error(`尺码 ${sizeKey} 的测量值必须是对象`);
    }
    const cleanDims: Record<string, number> = {};
    for (const [dimKey, val] of Object.entries(dims as Record<string, unknown>)) {
      const num = Number(val);
      if (!Number.isFinite(num) || num <= 0) {
        throw new Error(`尺码 ${sizeKey}.${dimKey} 必须是正数`);
      }
      cleanDims[dimKey] = num;
    }
    out[sizeKey] = cleanDims;
  }
  return out;
}

/** GET /v1/presets/bodies */
export async function fetchBodyPresets(
  baseUrl: string,
  token: string,
  kind: "all" | "standard" | "personal" = "all",
): Promise<BodyPreset[]> {
  const qs = `?kind=${encodeURIComponent(kind)}`;
  const res = await fetch(`${baseUrl.replace(/\/+$/, "")}/v1/presets/bodies${qs}`, {
    headers: buildHeaders(token),
  });
  const data = await readJsonOrThrow<{ presets?: BodyPreset[] }>(res, "获取体型预设失败");
  return Array.isArray(data.presets) ? data.presets : [];
}

/** GET /v1/store/products */
export async function fetchStoreProducts(
  baseUrl: string,
  token: string,
  query: StoreProductQuery = {},
): Promise<MerchantProduct[]> {
  const params = new URLSearchParams();
  if (query.slot) params.set("slot", query.slot);
  if (query.style) params.set("style", query.style);
  if (typeof query.minPriceCents === "number") params.set("min_price_cents", String(query.minPriceCents));
  if (typeof query.maxPriceCents === "number") params.set("max_price_cents", String(query.maxPriceCents));
  if (query.merchantId && query.merchantId.trim()) params.set("merchant_id", query.merchantId.trim());
  if (query.personId && query.personId.trim()) params.set("person_id", query.personId.trim());
  if (query.q && query.q.trim()) params.set("q", query.q.trim());
  const qs = params.toString() ? `?${params.toString()}` : "";
  const res = await fetch(`${baseUrl.replace(/\/+$/, "")}/v1/store/products${qs}`, {
    headers: buildHeaders(token),
  });
  const data = await readJsonOrThrow<{ products?: MerchantProduct[] }>(res, "获取商城商品失败");
  return Array.isArray(data.products) ? data.products : [];
}

/** POST /v1/store/products/{product_id}/tryon（支持 event_id 幂等防重复计数） */
export async function recordProductTryOn(
  catalog: Pick<ActiveCatalog, "baseUrl" | "token">,
  productId: string,
  eventId?: string,
): Promise<{ product_id: string; tryon_count: number; deduplicated?: boolean }> {
  const res = await fetch(
    `${endpointBase(catalog)}/v1/store/products/${encodeURIComponent(productId)}/tryon`,
    {
      method: "POST",
      headers: {
        ...buildHeaders(catalog.token),
        ...(eventId ? { "Content-Type": "application/json" } : {}),
      },
      body: eventId ? JSON.stringify({ event_id: eventId }) : undefined,
    },
  );
  return readJsonOrThrow(res, "记录试穿次数失败");
}

/** GET /v1/merchants（按服务端可信身份返回授权店铺列表） */
export async function fetchMerchants(
  baseUrl: string,
  token: string,
): Promise<MerchantRecord[]> {
  const res = await fetch(`${baseUrl.replace(/\/+$/, "")}/v1/merchants`, {
    headers: buildHeaders(token),
  });
  const data = await readJsonOrThrow<{ merchants?: MerchantRecord[] }>(res, "获取店铺列表失败");
  return Array.isArray(data.merchants) ? data.merchants : [];
}

/** POST /v1/merchants */
export async function upsertMerchant(
  catalog: Pick<ActiveCatalog, "baseUrl" | "token">,
  input: MerchantUpsertInput,
): Promise<MerchantRecord> {
  const res = await fetch(`${endpointBase(catalog)}/v1/merchants`, {
    method: "POST",
    headers: {
      ...buildHeaders(catalog.token),
      "Content-Type": "application/json",
    },
    body: JSON.stringify(input),
  });
  const data = await readJsonOrThrow<MerchantRecord | { merchant?: MerchantRecord }>(res, "保存商家店铺失败");
  return (data as { merchant?: MerchantRecord }).merchant ?? (data as MerchantRecord);
}

/** GET /v1/merchant/products（返回商家全状态商品：draft / published / offline） */
export async function fetchMerchantProducts(
  baseUrl: string,
  token: string,
  query: MerchantProductListQuery = {},
): Promise<MerchantProduct[]> {
  const params = new URLSearchParams();
  if (query.merchantId && query.merchantId.trim()) params.set("merchant_id", query.merchantId.trim());
  if (query.listingStatus) params.set("listing_status", query.listingStatus);
  if (query.slot) params.set("slot", query.slot);
  if (query.personId && query.personId.trim()) params.set("person_id", query.personId.trim());
  const qs = params.toString() ? `?${params.toString()}` : "";
  const res = await fetch(`${baseUrl.replace(/\/+$/, "")}/v1/merchant/products${qs}`, {
    headers: buildHeaders(token),
  });
  const data = await readJsonOrThrow<{ products?: MerchantProduct[] }>(res, "获取商家商品列表失败");
  return Array.isArray(data.products) ? data.products : [];
}

/** POST /v1/merchant/products */
export async function createMerchantProduct(
  catalog: Pick<ActiveCatalog, "baseUrl" | "token">,
  input: MerchantProductCreateInput,
): Promise<MerchantProduct> {
  const res = await fetch(`${endpointBase(catalog)}/v1/merchant/products`, {
    method: "POST",
    headers: {
      ...buildHeaders(catalog.token),
      "Content-Type": "application/json",
    },
    body: JSON.stringify(input),
  });
  const data = await readJsonOrThrow<MerchantProduct | { product?: MerchantProduct }>(res, "创建商家商品失败");
  return (data as { product?: MerchantProduct }).product ?? (data as MerchantProduct);
}

/** PATCH /v1/merchant/products/{product_id} */
export async function patchMerchantProduct(
  catalog: Pick<ActiveCatalog, "baseUrl" | "token">,
  productId: string,
  patch: MerchantProductPatchInput,
): Promise<MerchantProduct> {
  const res = await fetch(
    `${endpointBase(catalog)}/v1/merchant/products/${encodeURIComponent(productId)}`,
    {
      method: "PATCH",
      headers: {
        ...buildHeaders(catalog.token),
        "Content-Type": "application/json",
      },
      body: JSON.stringify(patch),
    },
  );
  const data = await readJsonOrThrow<MerchantProduct | { product?: MerchantProduct }>(res, "更新商品状态失败");
  return (data as { product?: MerchantProduct }).product ?? (data as MerchantProduct);
}

/** GET /v1/merchant/overview */
export async function fetchMerchantOverview(
  baseUrl: string,
  token: string,
  merchantId?: string,
): Promise<MerchantOverview> {
  const qs = merchantId && merchantId.trim()
    ? `?merchant_id=${encodeURIComponent(merchantId.trim())}`
    : "";
  const res = await fetch(`${baseUrl.replace(/\/+$/, "")}/v1/merchant/overview${qs}`, {
    headers: buildHeaders(token),
  });
  const data = await readJsonOrThrow<MerchantOverview>(res, "获取商家概览失败");
  return {
    ...data,
    pending_jobs: data.pending_recon_jobs ?? data.pending_jobs ?? 0,
  };
}

/** POST /v1/fit/evaluate */
export async function evaluateProductFit(
  catalog: Pick<ActiveCatalog, "baseUrl" | "token">,
  input: FitEvaluateInput,
): Promise<FitEvaluateResult> {
  const res = await fetch(`${endpointBase(catalog)}/v1/fit/evaluate`, {
    method: "POST",
    headers: {
      ...buildHeaders(catalog.token),
      "Content-Type": "application/json",
    },
    body: JSON.stringify(input),
  });
  return readJsonOrThrow<FitEvaluateResult>(res, "尺码余量评估失败");
}

/** POST /v1/share/outfits */
export async function createOutfitShare(
  catalog: Pick<ActiveCatalog, "baseUrl" | "token">,
  input: OutfitShareCreateInput,
): Promise<OutfitShareRecord> {
  const res = await fetch(`${endpointBase(catalog)}/v1/share/outfits`, {
    method: "POST",
    headers: {
      ...buildHeaders(catalog.token),
      "Content-Type": "application/json",
    },
    body: JSON.stringify(input),
  });
  return readJsonOrThrow<OutfitShareRecord>(res, "生成搭配分享链失败");
}

/** GET /v1/share/{share_id}（公开只读，无需鉴权） */
export async function fetchPublicOutfitShare(
  baseUrl: string,
  shareId: string,
): Promise<OutfitShareRecord> {
  const res = await fetch(
    `${baseUrl.replace(/\/+$/, "")}/v1/share/${encodeURIComponent(shareId)}`,
    {
      headers: {
        Accept: "application/json",
        "ngrok-skip-browser-warning": "true",
      },
    },
  );
  return readJsonOrThrow<OutfitShareRecord>(res, "读取分享造型失败");
}

/** DELETE /v1/share/{share_id}（主动取消/失效分享链接） */
export async function deleteOutfitShare(
  catalog: Pick<ActiveCatalog, "baseUrl" | "token">,
  shareId: string,
): Promise<{ deleted: boolean; share_id: string }> {
  const res = await fetch(
    `${endpointBase(catalog)}/v1/share/${encodeURIComponent(shareId)}`,
    {
      method: "DELETE",
      headers: buildHeaders(catalog.token),
    },
  );
  return readJsonOrThrow(res, "取消分享失败");
}

export interface GarmentAdaptRequest {
  product_id: string;
  size: string;
  preset_id?: string;
  person_id?: string;
  inner_asset_id?: string;
  inner_adaptation_key?: string;
  expected_inner_product_id?: string;
  expected_inner_size?: string;
  reference_size?: string;
  adaptation_config?: Record<string, unknown>;
}

export type LayerConflictLevel = "none" | "warning" | "incompatible" | "unverified";
export type RecommendedClientAction = "render" | "render_with_warning" | "keep_previous_and_prompt";

export interface GarmentAdaptReport {
  algo_version?: string;
  metric_version?: string;
  slot?: string;
  target_size?: string;
  confidence_level?: "high" | "medium" | "low";
  estimated_mode?: boolean;
  ease_cm?: Record<string, number>;
  fit_warnings?: string[];
  recommended_alternative?: string | null;
  clamped_regions?: string[];
  collision_before?: Record<string, number | string>;
  collision_after?: Record<string, number | string>;
  collision_final?: Record<string, number | string>;
  quality?: Record<string, unknown>;
  layer_metrics?: Record<string, number>;
  layer_conflict_level?: LayerConflictLevel;
  layer_conflict_reasons?: string[];
  recommended_client_action?: RecommendedClientAction;
  layer_validation_status?: "verified" | "unverified" | "not_applicable";
  vertical_anchor_shift_mm?: number;
  disclaimer?: string;
}

export interface GarmentAdaptResponse {
  cache_key: string;
  cached: boolean;
  adapted_asset_url: string;
  size_bytes: number;
  glb_sha256?: string;
  body_digest?: string;
  confidence_level: "high" | "medium" | "low";
  fit_warnings: string[];
  layer_conflict_level?: LayerConflictLevel;
  recommended_client_action?: RecommendedClientAction;
  layer_conflict_reasons?: string[];
  layer_validation_status?: "verified" | "unverified" | "not_applicable";
  disclaimer: string;
  report?: GarmentAdaptReport;
}

/** POST /v1/garments/adapt（按体型与尺码生成并缓存适配服装 GLB） */
export async function adaptGarmentForBody(
  catalog: Pick<ActiveCatalog, "baseUrl" | "token">,
  payload: GarmentAdaptRequest,
  signal?: AbortSignal,
): Promise<GarmentAdaptResponse> {
  const res = await fetch(`${endpointBase(catalog)}/v1/garments/adapt`, {
    method: "POST",
    signal,
    headers: {
      ...buildHeaders(catalog.token),
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  return readJsonOrThrow<GarmentAdaptResponse>(res, "服装自适应变形失败");
}

export interface GenerateBodyPayload {
  person_id?: string;
  display_name?: string;
  height_cm: number;
  weight_kg: number;
  chest_cm: number;
  waist_cm: number;
  hip_cm: number;
  shoulder_cm?: number;
  engine?: "auto" | "parametric" | "smplx";
  register_preset?: boolean;
}

export interface GenerateBodyResponse {
  person_id: string;
  catalog_version: string;
  pose_id: string;
  asset_url: string;
  preset_id: string | null;
  generation_engine: "parametric-deform" | "smplx-fitted";
  source: string;
  base_template: string;
  neck_seam_max_gap_m: number;
  fallback_reason: string | null;
  body_measurements: {
    target: Record<string, number>;
    measured: Record<string, number>;
  };
  next_steps: string[];
  disclaimer: string;
}

/** POST /v1/persons/generate-body（按五围在线生成专属全身人台） */
export async function generateCustomBody(
  catalog: Pick<ActiveCatalog, "baseUrl" | "token">,
  payload: GenerateBodyPayload,
): Promise<GenerateBodyResponse> {
  const res = await fetch(`${endpointBase(catalog)}/v1/persons/generate-body`, {
    method: "POST",
    headers: {
      ...buildHeaders(catalog.token),
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  return readJsonOrThrow<GenerateBodyResponse>(res, "生成专属全身人台失败");
}
