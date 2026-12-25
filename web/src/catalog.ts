import type { FitOffset } from "./customStore";

export type SlotName = "inner_top" | "outerwear" | "bottom";

export interface CatalogAsset {
  assetId: string;
  assetType: "person" | "garment";
  displayName: string;
  assetSource?: string;
  tags: string[];
  available: boolean;
  slot: string;
  layer: number;
  coversSlots: string[];
  url: string;
  sizeBytes?: number;
  isCustom?: boolean;
  isPhotoGenerated?: boolean;
  customMeta?: GarmentMeta;
  fitOffset?: FitOffset;
}

export interface BodyMeasurementsPayload {
  measured?: {
    height_cm?: number;
    height_mm?: number;
    weight_kg?: number;
    chest_cm?: number;
    waist_cm?: number;
    hip_cm?: number;
  };
  target?: {
    height_cm?: number;
    height_mm?: number;
    weight_kg?: number;
  };
  height_cm?: number;
  height_mm?: number;
  weight_kg?: number;
}

export interface RemotePersonSummary {
  personId: string;
  displayName: string;
  catalogVersion: string;
  poseId: string;
  publishedAt: string;
  garmentCount: number;
  bodyHeightCm: number | null;
  bodyWeightKg: number | null;
  personSource: string;
}

export interface ActiveCatalog {
  source: "local" | "remote";
  baseUrl: string;
  token: string;
  personId: string;
  personDisplayName: string;
  catalogVersion: string;
  poseId: string;
  bodyHeightCm: number | null;
  bodyWeightKg: number | null;
  bodyMeasurements?: BodyMeasurementsPayload;
  person: CatalogAsset;
  garments: CatalogAsset[];
}

export interface GarmentMeta {
  shortName: string;
  miniName: string;
  fabricNote: string;
  styleTag: string;
  primaryColor: string;
  secondaryColor: string;
  hasWeave: boolean;
}

export interface OccasionCard {
  id: string;
  title: string;
  subtitle: string;
  scene: string;
  preference: string;
  garmentIds: string[];
}

export interface SavedLook {
  id: string;
  title: string;
  scene: string;
  preference: string;
  garmentIds: string[];
  reason: string;
  isBuiltIn: boolean;
}

export interface RecommendationReply {
  mode: "ai" | "mock" | "local-demo";
  status: "ok" | "no_match";
  garmentIds: string[];
  reason: string;
}

export interface ServerConfig {
  mode: "local" | "remote";
  baseUrl: string;
  token: string;
  personId?: string;
}

const SERVER_CFG_KEY = "ootd_web_server_cfg_v1";
const LOOKBOOK_KEY = "ootd_web_lookbook_v1";

export const QUICK_SCENES = ["上班", "约会", "休闲", "聚会"];
export const QUICK_PREFERENCES = ["优先浅色", "深色稳重", "清爽简约", "层次叠穿"];

export const OCCASION_CARDS: OccasionCard[] = [
  {
    id: "occ-commute",
    title: "职场通勤",
    subtitle: "立领夹克 · 利落深色",
    scene: "上班",
    preference: "深色稳重",
    garmentIds: ["top-001", "bottom-002", "outer-002"],
  },
  {
    id: "occ-bright",
    title: "清透日常",
    subtitle: "开襟叠穿 · 浅色层次",
    scene: "上班",
    preference: "优先浅色",
    garmentIds: ["top-002", "bottom-001", "outer-001"],
  },
  {
    id: "occ-casual",
    title: "周末出街",
    subtitle: "纯棉白 T · 靛蓝牛仔",
    scene: "休闲",
    preference: "清爽简约",
    garmentIds: ["top-002", "bottom-002"],
  },
  {
    id: "occ-date",
    title: "质感约会",
    subtitle: "藏青开襟 · 呼吸感前襟",
    scene: "约会",
    preference: "层次叠穿",
    garmentIds: ["top-002", "bottom-002", "outer-001"],
  },
];

export const BUILTIN_LOOKS: SavedLook[] = [
  {
    id: "builtin-navy-layered",
    title: "通勤叠穿 · 藏青层次",
    scene: "上班",
    preference: "优先浅色",
    garmentIds: ["top-002", "bottom-001", "outer-001"],
    reason: "藏青立领开襟外套叠穿浅灰印花短袖与米白工装裤，领口与前襟保留通透呼吸感。",
    isBuiltIn: true,
  },
  {
    id: "builtin-charcoal-zip",
    title: "都市利落 · 深灰夹克",
    scene: "通勤",
    preference: "深色稳重",
    garmentIds: ["top-001", "bottom-002", "outer-002"],
    reason: "深灰防风拉链夹克搭配炭黑短袖与靛蓝水洗直筒牛仔，线条干脆耐看。",
    isBuiltIn: true,
  },
  {
    id: "builtin-minimal-denim",
    title: "清透日常 · 白 T 牛仔",
    scene: "休闲",
    preference: "清爽简约",
    garmentIds: ["top-002", "bottom-002"],
    reason: "双纱纯棉浅灰短袖搭原色靛蓝直筒牛仔裤，轻量耐看，不显冗余。",
    isBuiltIn: true,
  },
];

export function resolveGarmentMeta(
  g: Pick<CatalogAsset, "assetId" | "displayName" | "slot" | "customMeta">
): GarmentMeta {
  if (g.customMeta) return g.customMeta;
  const id = g.assetId.toLowerCase();
  const name = g.displayName;
  if (id === "top-001") {
    return {
      shortName: "炭黑重磅短袖",
      miniName: "炭黑短袖",
      fabricNote: "240g 精梳纯棉 · 利落合身剪裁",
      styleTag: "经典百搭",
      primaryColor: "#1b2230",
      secondaryColor: "#2d374b",
      hasWeave: false,
    };
  }
  if (id === "top-002") {
    return {
      shortName: "浅灰印花 T",
      miniName: "印花白 T",
      fabricNote: "双纱纯棉 · 立体罗纹领口",
      styleTag: "清透日常",
      primaryColor: "#ece9e2",
      secondaryColor: "#d6d1c6",
      hasWeave: false,
    };
  }
  if (id === "bottom-001") {
    return {
      shortName: "米白工装裤",
      miniName: "米白工装",
      fabricNote: "水洗斜纹卡其棉 · 垂坠直筒",
      styleTag: "松弛廓形",
      primaryColor: "#dad3c4",
      secondaryColor: "#c2b9a7",
      hasWeave: true,
    };
  }
  if (id === "bottom-002") {
    return {
      shortName: "靛蓝牛仔裤",
      miniName: "靛蓝牛仔",
      fabricNote: "竹节斜纹丹宁 · 挺括直筒",
      styleTag: "复古丹宁",
      primaryColor: "#334d74",
      secondaryColor: "#21334f",
      hasWeave: true,
    };
  }
  if (id === "outer-001") {
    if (name.includes("卫衣") || name.includes("连帽") || name.includes("2DGS")) {
      return {
        shortName: "2DGS 藏青连帽卫衣",
        miniName: "藏青卫衣",
        fabricNote: "4K 实拍 2DGS 三维重建 · 重磅卫衣棉",
        styleTag: "2DGS 实拍",
        primaryColor: "#1d3258",
        secondaryColor: "#12213b",
        hasWeave: true,
      };
    }
    return {
      shortName: "藏青开襟外套",
      miniName: "藏青外套",
      fabricNote: "立体翻领前襟 · 叠穿层次剪裁",
      styleTag: "开襟叠穿",
      primaryColor: "#1d3762",
      secondaryColor: "#122341",
      hasWeave: true,
    };
  }
  if (id === "outer-002") {
    return {
      shortName: "深灰拉链夹克",
      miniName: "深灰夹克",
      fabricNote: "防风哑光面料 · 极简金属门襟",
      styleTag: "都市利落",
      primaryColor: "#363c46",
      secondaryColor: "#232831",
      hasWeave: true,
    };
  }
  if (id === "top-003") {
    return {
      shortName: "实拍挂版卫衣 T",
      miniName: "挂版卫衣",
      fabricNote: "2DGS 点云实拍重建 · 立体肌理",
      styleTag: "2DGS 实拍",
      primaryColor: "#495463",
      secondaryColor: "#2f3845",
      hasWeave: true,
    };
  }
  if (id === "top-004") {
    return {
      shortName: "精梳针织短袖",
      miniName: "针织短袖",
      fabricNote: "透气细针织 · 贴合日常剪裁",
      styleTag: "舒爽轻盈",
      primaryColor: "#5d6b62",
      secondaryColor: "#3e4a42",
      hasWeave: true,
    };
  }
  if (id === "outer-003") {
    return {
      shortName: "2DGS 重建卫衣",
      miniName: "实拍卫衣",
      fabricNote: "2DGS 实拍连帽外套 · 立体落肩",
      styleTag: "2DGS 实拍",
      primaryColor: "#243a5e",
      secondaryColor: "#16253e",
      hasWeave: true,
    };
  }
  if (id === "outer-004") {
    return {
      shortName: "机能立领外套",
      miniName: "立领外套",
      fabricNote: "斜纹防风面料 · 利落立领门襟",
      styleTag: "机能通勤",
      primaryColor: "#3a4440",
      secondaryColor: "#252c29",
      hasWeave: true,
    };
  }
  if (id === "bottom-003") {
    return {
      shortName: "深咖直筒西裤",
      miniName: "深咖西裤",
      fabricNote: "垂坠精纺斜纹 · 修饰腿型廓形",
      styleTag: "质感通勤",
      primaryColor: "#52463e",
      secondaryColor: "#362e29",
      hasWeave: true,
    };
  }
  if (id === "bottom-004") {
    return {
      shortName: "炭灰针织长裤",
      miniName: "炭灰长裤",
      fabricNote: "高支针织棉 · 柔软松弛裤脚",
      styleTag: "休闲百搭",
      primaryColor: "#3e434d",
      secondaryColor: "#272b32",
      hasWeave: true,
    };
  }
  if (name.includes("工装") || name.includes("米白")) {
    return {
      shortName: "米白工装裤",
      miniName: "米白工装",
      fabricNote: "水洗斜纹卡其棉 · 垂坠直筒",
      styleTag: "松弛廓形",
      primaryColor: "#dad3c4",
      secondaryColor: "#c2b9a7",
      hasWeave: true,
    };
  }
  if (name.includes("牛仔")) {
    return {
      shortName: "靛蓝牛仔裤",
      miniName: "靛蓝牛仔",
      fabricNote: "竹节斜纹丹宁 · 挺括直筒",
      styleTag: "复古丹宁",
      primaryColor: "#334d74",
      secondaryColor: "#21334f",
      hasWeave: true,
    };
  }
  if (name.includes("炭黑")) {
    return {
      shortName: "炭黑重磅短袖",
      miniName: "炭黑短袖",
      fabricNote: "240g 精梳纯棉 · 利落合身剪裁",
      styleTag: "经典百搭",
      primaryColor: "#1b2230",
      secondaryColor: "#2d374b",
      hasWeave: false,
    };
  }
  if (name.includes("浅灰") || name.includes("印花短袖")) {
    return {
      shortName: "浅灰印花 T",
      miniName: "印花白 T",
      fabricNote: "双纱纯棉 · 立体罗纹领口",
      styleTag: "清透日常",
      primaryColor: "#ece9e2",
      secondaryColor: "#d6d1c6",
      hasWeave: false,
    };
  }
  if (name.includes("藏青") || name.includes("开襟")) {
    return {
      shortName: "藏青开襟外套",
      miniName: "藏青外套",
      fabricNote: "立体翻领前襟 · 叠穿层次剪裁",
      styleTag: "开襟叠穿",
      primaryColor: "#1d3762",
      secondaryColor: "#122341",
      hasWeave: true,
    };
  }
  if (name.includes("深灰") || name.includes("拉链")) {
    return {
      shortName: "深灰拉链夹克",
      miniName: "深灰夹克",
      fabricNote: "防风哑光面料 · 极简金属门襟",
      styleTag: "都市利落",
      primaryColor: "#363c46",
      secondaryColor: "#232831",
      hasWeave: true,
    };
  }
  const clean = name.trim() || id;
  let primary = "#303846";
  let secondary = "#1f2530";
  if (clean.includes("黑") || clean.includes("炭")) {
    primary = "#1f242d";
    secondary = "#12161c";
  } else if (clean.includes("白") || clean.includes("米") || clean.includes("杏")) {
    primary = "#e5dfd3";
    secondary = "#cec6b6";
  } else if (clean.includes("绿") || clean.includes("橄榄") || clean.includes("军")) {
    primary = "#435346";
    secondary = "#2b362e";
  } else if (clean.includes("棕") || clean.includes("咖") || clean.includes("驼") || clean.includes("卡其")) {
    primary = "#5c4b3f";
    secondary = "#3d322a";
  } else if (clean.includes("蓝") || clean.includes("青") || clean.includes("靛")) {
    primary = "#284166";
    secondary = "#192b45";
  } else if (clean.includes("灰")) {
    primary = "#4b515b";
    secondary = "#30353d";
  } else {
    const palettes: Array<[string, string]> = [
      ["#2b3a4e", "#1a2433"],
      ["#47524a", "#2e3630"],
      ["#5a4e43", "#3e352d"],
      ["#3c4654", "#262d37"],
    ];
    let hash = 0;
    for (let i = 0; i < id.length; i += 1) {
      hash = (hash * 31 + id.charCodeAt(i)) >>> 0;
    }
    [primary, secondary] = palettes[hash % palettes.length];
  }
  const styleTag =
    clean.toUpperCase().includes("2DGS") || clean.includes("实拍")
      ? "2DGS 实拍"
      : clean.includes("卫衣") || clean.includes("连帽")
        ? "卫衣叠穿"
        : clean.includes("冲锋") || clean.includes("机能")
          ? "机能风"
          : clean.includes("针织") || clean.includes("毛衣")
            ? "针织质感"
            : g.slot === "outerwear"
              ? "外搭"
              : g.slot === "bottom"
                ? "下装"
                : "内搭";
  const fabricNote =
    g.slot === "outerwear"
      ? "立体版型外搭 · 自动适配图层遮挡"
      : g.slot === "bottom"
        ? "垂坠直筒下装 · 适配全身搭配"
        : "贴合身形内搭 · 可叠加外套穿着";
  return {
    shortName: clean.slice(0, 8),
    miniName: clean.slice(0, 4) || id.slice(0, 4),
    fabricNote,
    styleTag,
    primaryColor: primary,
    secondaryColor: secondary,
    hasWeave: g.slot !== "inner_top",
  };
}

export function formatPersonLabel(personId: string): string {
  const m = /^person-0*([0-9]+)$/i.exec(personId.trim());
  if (m) return `模特 ${m[1].padStart(2, "0")}`;
  return personId || "默认模特";
}

export function resolveDefaultBackendUrl(): string {
  if (typeof window !== "undefined" && window.location) {
    const { protocol, origin, port } = window.location;
    // 在 Vite 本地开发端口 5173 走 /api 代理；部署或由 FastAPI 同源托管时直接连当前后端域名
    if (protocol.startsWith("http") && port !== "5173") {
      return origin;
    }
  }
  return "/api";
}

export function loadServerConfig(): ServerConfig {
  const defaultUrl = resolveDefaultBackendUrl();
  try {
    const raw = localStorage.getItem(SERVER_CFG_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<ServerConfig>;
      const savedBase = typeof parsed.baseUrl === "string" && parsed.baseUrl.trim() ? parsed.baseUrl.trim() : defaultUrl;
      // 若此前保存的是 Vite 开发态 /api，而当前实际运行在同源后端域名上，自动升级为同源地址
      const effectiveBase = savedBase === "/api" && defaultUrl !== "/api" ? defaultUrl : savedBase;
      return {
        mode: parsed.mode === "remote" ? "remote" : "local",
        baseUrl: effectiveBase,
        token: typeof parsed.token === "string" ? parsed.token.trim() : "",
        personId: typeof parsed.personId === "string" && parsed.personId.trim() ? parsed.personId.trim() : "person-001",
      };
    }
  } catch {
    // 忽略损坏缓存
  }
  return { mode: "local", baseUrl: defaultUrl, token: "", personId: "person-001" };
}

export function saveServerConfig(cfg: ServerConfig): void {
  localStorage.setItem(SERVER_CFG_KEY, JSON.stringify(cfg));
}

export function loadSavedLooks(): SavedLook[] {
  let custom: SavedLook[] = [];
  try {
    const raw = localStorage.getItem(LOOKBOOK_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as SavedLook[];
      if (Array.isArray(parsed)) {
        custom = parsed.filter((x) => x && x.id && Array.isArray(x.garmentIds) && x.garmentIds.length > 0);
      }
    }
  } catch {
    custom = [];
  }
  return [...custom, ...BUILTIN_LOOKS];
}

export function saveCustomLook(look: Omit<SavedLook, "isBuiltIn">): SavedLook[] {
  const current = loadSavedLooks().filter((x) => !x.isBuiltIn);
  const sig = [...new Set(look.garmentIds)].sort().join("|");
  const filtered = current.filter((x) => [...new Set(x.garmentIds)].sort().join("|") !== sig && x.id !== look.id);
  const nextCustom = [{ ...look, garmentIds: [...new Set(look.garmentIds)], isBuiltIn: false }, ...filtered].slice(0, 16);
  localStorage.setItem(LOOKBOOK_KEY, JSON.stringify(nextCustom));
  return [...nextCustom, ...BUILTIN_LOOKS];
}

export function deleteCustomLook(id: string): SavedLook[] {
  const nextCustom = loadSavedLooks().filter((x) => !x.isBuiltIn && x.id !== id);
  localStorage.setItem(LOOKBOOK_KEY, JSON.stringify(nextCustom));
  return [...nextCustom, ...BUILTIN_LOOKS];
}

export function buildHeaders(token: string, jsonBody = false): Record<string, string> {
  const headers: Record<string, string> = {
    Accept: "application/json",
    "ngrok-skip-browser-warning": "true",
  };
  if (jsonBody) headers["Content-Type"] = "application/json; charset=utf-8";
  if (token) headers.Authorization = `Bearer ${token}`;
  return headers;
}

export function resolveRemoteAssetUrl(baseUrl: string, assetUrl: string): string {
  if (/^https?:\/\//i.test(assetUrl)) return assetUrl;
  const cleanBase = baseUrl.replace(/\/+$/, "");
  const cleanPath = assetUrl.startsWith("/") ? assetUrl : `/${assetUrl}`;
  return `${cleanBase}${cleanPath}`;
}

function parseHeightCmAndWeightKg(bm?: BodyMeasurementsPayload): {
  bodyHeightCm: number | null;
  bodyWeightKg: number | null;
} {
  if (!bm) return { bodyHeightCm: null, bodyWeightKg: null };
  const rawHeightCm =
    bm.measured?.height_cm ??
    bm.target?.height_cm ??
    bm.height_cm ??
    (bm.measured?.height_mm !== undefined ? bm.measured.height_mm / 10 : undefined) ??
    (bm.target?.height_mm !== undefined ? bm.target.height_mm / 10 : undefined) ??
    (bm.height_mm !== undefined ? bm.height_mm / 10 : undefined);
  const rawWeightKg = bm.measured?.weight_kg ?? bm.target?.weight_kg ?? bm.weight_kg;
  return {
    bodyHeightCm: typeof rawHeightCm === "number" && Number.isFinite(rawHeightCm) ? rawHeightCm : null,
    bodyWeightKg: typeof rawWeightKg === "number" && Number.isFinite(rawWeightKg) ? rawWeightKg : null,
  };
}

export async function fetchLocalCatalog(): Promise<ActiveCatalog> {
  const resp = await fetch("/demo-assets/manifest.json", { cache: "no-store" });
  if (!resp.ok) throw new Error(`内置示范清单加载失败（HTTP ${resp.status}）`);
  const data = (await resp.json()) as {
    person_id: string;
    person_display_name?: string;
    catalog_version: string;
    pose_id: string;
    body_measurements?: BodyMeasurementsPayload;
    assets: Array<{
      asset_id: string;
      asset_type: "person" | "garment";
      relative_file: string;
      source?: string;
      display_name?: string;
      tags?: string[];
      available?: boolean;
      slot?: string;
      layer?: number;
      covers_slots?: string[];
    }>;
  };

  const mapped: CatalogAsset[] = data.assets.map((a) => ({
    assetId: a.asset_id,
    assetType: a.asset_type,
    displayName: a.display_name || a.asset_id,
    assetSource: a.source,
    tags: a.tags || [],
    available: a.available ?? true,
    slot: a.slot || (a.asset_type === "person" ? "body" : "inner_top"),
    layer: a.layer ?? (a.asset_type === "person" ? 0 : 1),
    coversSlots: a.covers_slots || [],
    url: `/demo-assets/${a.relative_file}`,
  }));

  const person = mapped.find((x) => x.assetType === "person");
  if (!person) throw new Error("本地清单缺少 person 资产");
  const { bodyHeightCm, bodyWeightKg } = parseHeightCmAndWeightKg(data.body_measurements);

  return {
    source: "local",
    baseUrl: "",
    token: "",
    personId: data.person_id,
    personDisplayName: data.person_display_name || person.displayName || data.person_id,
    catalogVersion: data.catalog_version,
    poseId: data.pose_id || "standing-001",
    bodyHeightCm,
    bodyWeightKg,
    bodyMeasurements: data.body_measurements,
    person,
    garments: mapped.filter((x) => x.assetType === "garment" && x.available),
  };
}

export async function fetchRemotePersons(baseUrl: string, token: string): Promise<RemotePersonSummary[]> {
  const url = `${baseUrl.replace(/\/+$/, "")}/v1/persons`;
  const resp = await fetch(url, { headers: buildHeaders(token) });
  if (!resp.ok) {
    throw new Error(`拉取云端模特列表失败（HTTP ${resp.status}）`);
  }
  const data = (await resp.json()) as {
    persons?: Array<{
      person_id: string;
      display_name?: string;
      catalog_version: string;
      pose_id?: string;
      published_at?: string;
      garment_count?: number;
      body_measurements?: BodyMeasurementsPayload;
      person_source?: string;
    }>;
  };
  return (data.persons || []).map((p) => {
    const { bodyHeightCm, bodyWeightKg } = parseHeightCmAndWeightKg(p.body_measurements);
    return {
      personId: p.person_id,
      displayName: p.display_name || p.person_id,
      catalogVersion: p.catalog_version,
      poseId: p.pose_id || "standing-001",
      publishedAt: p.published_at || "",
      garmentCount: p.garment_count ?? 0,
      bodyHeightCm,
      bodyWeightKg,
      personSource: p.person_source || "",
    };
  });
}

export async function fetchRemoteCatalog(baseUrl: string, token: string, personId = "person-001"): Promise<ActiveCatalog> {
  const url = `${baseUrl.replace(/\/+$/, "")}/v1/catalog?person_id=${encodeURIComponent(personId)}`;
  const resp = await fetch(url, { headers: buildHeaders(token) });
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const errBody = await resp.json();
      detail = errBody?.error?.message || detail;
    } catch {
      // keep status text
    }
    throw new Error(detail);
  }
  const data = (await resp.json()) as {
    person_id: string;
    display_name?: string;
    catalog_version: string;
    pose_id: string;
    body_measurements?: BodyMeasurementsPayload;
    assets: Array<{
      asset_id: string;
      asset_type: "person" | "garment";
      display_name?: string;
      source?: string;
      tags?: string[];
      available?: boolean;
      slot?: string;
      layer?: number;
      covers_slots?: string[];
      asset_url: string;
      size_bytes?: number;
    }>;
  };

  const mapped: CatalogAsset[] = data.assets.map((a) => ({
    assetId: a.asset_id,
    assetType: a.asset_type,
    displayName: a.display_name || a.asset_id,
    assetSource: a.source,
    tags: a.tags || [],
    available: a.available ?? true,
    slot: a.slot || (a.asset_type === "person" ? "body" : "inner_top"),
    layer: a.layer ?? (a.asset_type === "person" ? 0 : 1),
    coversSlots: a.covers_slots || [],
    url: resolveRemoteAssetUrl(baseUrl, a.asset_url),
    sizeBytes: a.size_bytes,
  }));

  const person = mapped.find((x) => x.assetType === "person");
  if (!person) throw new Error("远端目录缺少 person 资产");
  const { bodyHeightCm, bodyWeightKg } = parseHeightCmAndWeightKg(data.body_measurements);

  return {
    source: "remote",
    baseUrl,
    token,
    personId: data.person_id,
    personDisplayName: data.display_name || person.displayName || data.person_id,
    catalogVersion: data.catalog_version,
    poseId: data.pose_id || "standing-001",
    bodyHeightCm,
    bodyWeightKg,
    bodyMeasurements: data.body_measurements,
    person,
    garments: mapped.filter((x) => x.assetType === "garment" && x.available),
  };
}

export async function requestRecommendation(
  catalog: ActiveCatalog,
  scene: string,
  preference: string
): Promise<RecommendationReply> {
  if (catalog.source === "remote") {
    const requestId = `web-${crypto.randomUUID().slice(0, 8)}`;
    const url = `${catalog.baseUrl.replace(/\/+$/, "")}/v1/recommendations`;
    const resp = await fetch(url, {
      method: "POST",
      headers: {
        ...buildHeaders(catalog.token, true),
        "X-Request-Id": requestId,
      },
      body: JSON.stringify({
        request_id: requestId,
        person_id: catalog.personId,
        catalog_version: catalog.catalogVersion,
        scene,
        preference,
      }),
    });
    if (!resp.ok) {
      let detail = `HTTP ${resp.status}`;
      try {
        const errBody = await resp.json();
        detail = errBody?.error?.message || detail;
      } catch {
        // ignore
      }
      throw new Error(detail);
    }
    const body = (await resp.json()) as {
      status: "ok" | "no_match";
      garment_id?: string | null;
      outfit_garment_ids?: string[];
      reason?: string;
      mode?: "ai" | "mock";
    };
    const ids = body.outfit_garment_ids?.length
      ? body.outfit_garment_ids
      : body.garment_id
        ? [body.garment_id]
        : [];
    return {
      mode: body.mode === "ai" ? "ai" : "mock",
      status: body.status,
      garmentIds: ids,
      reason: body.reason || "",
    };
  }

  // 本地演示规则（明确标注 local-demo，不冒充远程真实 AI）
  const query = `${scene} ${preference}`;
  if (/(红|粉|绿|紫)/.test(preference)) {
    return {
      mode: "local-demo",
      status: "no_match",
      garmentIds: [],
      reason: `本地示范衣橱（6 件定稿成衣）暂未包含「${preference}」色系单品；连接服务端后可调用大模型推荐。`,
    };
  }
  const wantDark = /(深|黑|暗|酷|稳重)/.test(query);
  const wantLight = /(浅|白|亮|清透)/.test(query);
  const wantOuter = /(外套|夹克|上班|通勤|约会|聚会|风|冷|叠穿|层次)/.test(query);

  const pick = (slot: SlotName, preferDark: boolean): CatalogAsset | undefined => {
    const pool = catalog.garments.filter((g) => g.slot === slot);
    if (!pool.length) return undefined;
    const hit = pool.find((g) =>
      preferDark
        ? g.tags.some((t) => t === "dark" || t === "black" || t === "blue")
        : g.tags.some((t) => t === "white" || t === "light" || t === "khaki")
    );
    return hit ?? pool[0];
  };

  const inner = pick("inner_top", wantDark && !wantLight);
  const bottom = pick("bottom", wantDark || /牛仔/.test(query));
  const outer = wantOuter ? pick("outerwear", !wantLight) : undefined;
  const chosen = [inner, bottom, outer].filter((x): x is CatalogAsset => Boolean(x));
  const names = chosen.map((x) => resolveGarmentMeta(x).shortName).join(" + ");
  return {
    mode: "local-demo",
    status: "ok",
    garmentIds: chosen.map((x) => x.assetId),
    reason: `已按「${scene} · ${preference}」为你搭配：${names}`,
  };
}

export const MAX_GLB_UPLOAD_BYTES = 50 * 1024 * 1024; // 50 MiB
export const MAX_VIDEO_UPLOAD_BYTES = 200 * 1024 * 1024; // 200 MiB

export async function uploadAssetToServer(
  catalog: ActiveCatalog,
  params: {
    personId?: string;
    assetType: "person" | "garment";
    displayName: string;
    slot: SlotName;
    tags?: string[];
    assetId?: string;
  },
  glbBuffer: ArrayBuffer
): Promise<{ catalog: ActiveCatalog; uploadedAssetId: string }> {
  if (glbBuffer.byteLength > MAX_GLB_UPLOAD_BYTES) {
    throw new Error(`GLB 模型文件过大（最大允许 ${MAX_GLB_UPLOAD_BYTES / (1024 * 1024)} MiB）`);
  }
  const cleanBase = catalog.baseUrl.replace(/\/+$/, "");
  const q = new URLSearchParams({
    person_id: params.personId || catalog.personId || "person-001",
    asset_type: params.assetType,
    display_name: params.displayName,
    slot: params.slot,
    tags: (params.tags || []).join(","),
  });
  if (params.assetId) q.set("asset_id", params.assetId);

  const resp = await fetch(`${cleanBase}/v1/assets/upload?${q.toString()}`, {
    method: "POST",
    headers: {
      ...buildHeaders(catalog.token, false),
      "Content-Type": "model/gltf-binary",
    },
    body: glbBuffer,
  });
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const errBody = await resp.json();
      detail = errBody?.error?.message || detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  const body = (await resp.json()) as {
    asset_id: string;
    catalog: {
      person_id: string;
      catalog_version: string;
      pose_id: string;
      assets: Array<{
        asset_id: string;
        asset_type: "person" | "garment";
        display_name?: string;
        tags?: string[];
        available?: boolean;
        slot?: string;
        layer?: number;
        covers_slots?: string[];
        asset_url: string;
        size_bytes?: number;
      }>;
    };
  };

  const mapped: CatalogAsset[] = body.catalog.assets.map((a) => ({
    assetId: a.asset_id,
    assetType: a.asset_type,
    displayName: a.display_name || a.asset_id,
    tags: a.tags || [],
    available: a.available ?? true,
    slot: a.slot || (a.asset_type === "person" ? "body" : "inner_top"),
    layer: a.layer ?? (a.asset_type === "person" ? 0 : 1),
    coversSlots: a.covers_slots || [],
    url: resolveRemoteAssetUrl(catalog.baseUrl, a.asset_url),
    sizeBytes: a.size_bytes,
  }));
  const person = mapped.find((x) => x.assetType === "person") || catalog.person;
  return {
    uploadedAssetId: body.asset_id,
    catalog: {
      ...catalog,
      personId: body.catalog.person_id,
      catalogVersion: body.catalog.catalog_version,
      poseId: body.catalog.pose_id || catalog.poseId,
      person,
      garments: mapped.filter((x) => x.assetType === "garment" && x.available),
    },
  };
}

export async function deleteRemoteGarment(
  catalog: ActiveCatalog,
  assetId: string
): Promise<ActiveCatalog> {
  const cleanBase = catalog.baseUrl.replace(/\/+$/, "");
  const url = `${cleanBase}/v1/assets/${encodeURIComponent(catalog.personId)}/${encodeURIComponent(assetId)}`;
  const resp = await fetch(url, {
    method: "DELETE",
    headers: buildHeaders(catalog.token, false),
  });
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const errBody = await resp.json();
      detail = errBody?.error?.message || detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return fetchRemoteCatalog(catalog.baseUrl, catalog.token, catalog.personId);
}

export interface ReconstructJobStatus {
  job_id: string;
  mode: "garment" | "head";
  person_id: string;
  asset_id: string;
  display_name: string;
  slot: string;
  fast: boolean;
  status: "queued" | "running" | "succeeded" | "failed" | "cancelled";
  stage: string;
  progress: number;
  message: string;
  catalog_version: string | null;
  published_asset_id: string | null;
  error: string | null;
  created_at: string;
  updated_at: string;
  finished_at?: string | null;
}

export async function submitReconstructJob(
  catalog: ActiveCatalog,
  params: {
    mode: "garment" | "head";
    displayName: string;
    slot: SlotName;
    fast?: boolean;
    tags?: string[];
  },
  videoFile: File
): Promise<ReconstructJobStatus> {
  if (videoFile.size > MAX_VIDEO_UPLOAD_BYTES) {
    throw new Error(`环拍视频过大（最大允许 ${MAX_VIDEO_UPLOAD_BYTES / (1024 * 1024)} MiB）`);
  }
  if (params.mode === "garment" && params.slot === "bottom") {
    throw new Error("当前暂不支持对下装执行视频自动重建，请选择外套或内搭上衣");
  }
  const cleanBase = catalog.baseUrl.replace(/\/+$/, "");
  const q = new URLSearchParams({
    mode: params.mode,
    person_id: catalog.personId || "person-001",
    display_name: params.displayName,
    slot: params.slot,
    tags: (params.tags || ["2dgs", "custom"]).join(","),
    fast: String(Boolean(params.fast)),
  });
  const videoBytes = await videoFile.arrayBuffer();
  const resp = await fetch(`${cleanBase}/v1/reconstruct/jobs?${q.toString()}`, {
    method: "POST",
    headers: {
      ...buildHeaders(catalog.token, false),
      "Content-Type": videoFile.type || "video/mp4",
    },
    body: videoBytes,
  });
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const errBody = await resp.json();
      detail = errBody?.error?.message || detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return (await resp.json()) as ReconstructJobStatus;
}

export async function fetchReconstructJob(
  catalog: ActiveCatalog,
  jobId: string
): Promise<ReconstructJobStatus> {
  const cleanBase = catalog.baseUrl.replace(/\/+$/, "");
  const resp = await fetch(`${cleanBase}/v1/reconstruct/jobs/${encodeURIComponent(jobId)}`, {
    headers: buildHeaders(catalog.token, false),
  });
  if (!resp.ok) {
    throw new Error(`查询重建进度失败（HTTP ${resp.status}）`);
  }
  return (await resp.json()) as ReconstructJobStatus;
}

export async function cancelReconstructJob(
  catalog: ActiveCatalog,
  jobId: string
): Promise<ReconstructJobStatus> {
  const cleanBase = catalog.baseUrl.replace(/\/+$/, "");
  const resp = await fetch(`${cleanBase}/v1/reconstruct/jobs/${encodeURIComponent(jobId)}/cancel`, {
    method: "POST",
    headers: buildHeaders(catalog.token, false),
  });
  if (!resp.ok) {
    let detail = `取消重建任务失败（HTTP ${resp.status}）`;
    try {
      const errBody = await resp.json();
      detail = errBody?.error?.message || detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return (await resp.json()) as ReconstructJobStatus;
}
