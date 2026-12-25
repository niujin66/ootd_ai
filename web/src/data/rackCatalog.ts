/**
 * OOTD ATELIER — On-the-Rack Digital Showroom Catalog & 2D Asset Drop-In Contract
 * ================================================================================
 *
 * 【2D 衣服图无缝接入规范（无需改动任何交互代码）】
 * 1. 每件衣物（RackItem）的每个配色（RackColorway）均绑定透明背景 2D PNG：
 *      assets?: {
 *        sideUrl?: string;       // 侧面窄挂透明 PNG（推荐 180x720，挂钩顶点位于顶部居中 y=26）
 *        frontUrl: string;       // 正面挂衣透明 PNG（推荐 540x720，挂钩顶点顶部居中 y=26）
 *        backUrl?: string;       // 背面挂衣透明 PNG（同 540x720 像素对齐，保证 3D 翻面与羽化换色 100% 锁定）
 *        includesHanger?: boolean; // true 表示图片已自带实拍衣架与挂钩；false（如用户裸衣平铺图）则自动配金属衣架
 *      }
 * 2. 本版已全部内置由生图模型生成的影棚级实拍透明 PNG（正/背/侧 + 多配色像素锁定版），
 *    同时支持用户点右上角「+ 2D 挂衣」随时上传自己的 2D 衣服图立即挂架体验。
 */

import type { SlotName } from "../catalog";

export type GarmentSilhouette =
  | "tee"
  | "hoodie"
  | "jacket"
  | "shirt"
  | "cargo"
  | "denim"
  | "coat";

export interface RackAssetUrls {
  frontUrl: string;
  backUrl?: string;
  sideUrl?: string;
  /** 若为自带实拍衣架与挂钩的透明抠图 PNG 设为 true；纯衣服无衣架图设为 false 会自动配衣架 */
  includesHanger?: boolean;
}

export interface RackColorway {
  id: string;
  name: string;
  shortLabel: string;
  swatchHex: string;
  secondaryHex: string;
  inkHex: string;
  accentHex?: string;
  assets?: RackAssetUrls;
}

export interface RackItem {
  id: string;
  skuCode: string;
  title: string;
  subtitle: string;
  category: string;
  price: string;
  silhouette: GarmentSilhouette;
  linkedAssetId: string;
  linkedSlot: SlotName;
  sizes: string[];
  details: string[];
  colorways: RackColorway[];
  isUserUploaded?: boolean;
}

function photoSet(slug: string, cw: string): RackAssetUrls {
  return {
    frontUrl: `/rack-assets/${slug}_${cw}_front.png`,
    backUrl: `/rack-assets/${slug}_${cw}_back.png`,
    sideUrl: `/rack-assets/${slug}_${cw}_side.png`,
    includesHanger: true,
  };
}

export const RACK_MARQUEE_PHRASES: string[] = [
  "衣序 OOTD ATELIER SHOWROOM",
  "ON-THE-RACK 实拍数字衣架展厅",
  "悬停拨开衣架 • 点击 3D 翻面与羽化试色 • 一键 3D 试衣",
  "支持 2D 透明 PNG 无缝挂架 • V2.2 实时后端驱动",
];

export const INITIAL_RACK_CATALOG: RackItem[] = [
  {
    id: "atelier-heavy-tee",
    skuCode: "OA-01",
    title: "ATELIER HEAVYWEIGHT TEE",
    subtitle: "240G 精梳重磅落肩短袖",
    category: "INNER TOP",
    price: "¥ 280",
    silhouette: "tee",
    linkedAssetId: "top-001",
    linkedSlot: "inner_top",
    sizes: ["S", "M", "L", "XL"],
    details: [
      "240g 高密精梳纯棉，立体双针罗纹圆领不易变形",
      "前胸极简 OOTD ATELIER 印字，后背中缝与 ARCHIVE 01 工艺标",
      "已接入衣序 V2.2 3D 试衣间（支持与外套分层叠穿校验）",
      "炭黑 / 暖骨白 / 衣序晴川蓝三色像素锁定羽化试色",
    ],
    colorways: [
      {
        id: "carbon",
        name: "CARBON BLACK",
        shortLabel: "CARBON",
        swatchHex: "#1F2227",
        secondaryHex: "#2B2F36",
        inkHex: "#F2EFEA",
        accentHex: "#8CCCF4",
        assets: photoSet("tee", "carbon"),
      },
      {
        id: "chalk",
        name: "WARM CHALK",
        shortLabel: "CHALK",
        swatchHex: "#E9E5DC",
        secondaryHex: "#D4CEC2",
        inkHex: "#181A1E",
        accentHex: "#172540",
        assets: photoSet("tee", "chalk"),
      },
      {
        id: "glacier",
        name: "GLACIER BLUE",
        shortLabel: "GLACIER",
        swatchHex: "#94C8EC",
        secondaryHex: "#6FAAD4",
        inkHex: "#16202E",
        accentHex: "#172540",
        assets: photoSet("tee", "glacier"),
      },
    ],
  },
  {
    id: "2dgs-sculpt-hoodie",
    skuCode: "OA-02",
    title: "2DGS SCULPTED HOODIE",
    subtitle: "4K 实拍重建重磅连帽卫衣",
    category: "OUTERWEAR",
    price: "¥ 620",
    silhouette: "hoodie",
    linkedAssetId: "outer-001",
    linkedSlot: "outerwear",
    sizes: ["S", "M", "L", "XL"],
    details: [
      "460g 重磅毛圈纯棉，立体双层帽型与金属收口抽绳",
      "背面 ARCHIVE 02 / OOTD 极简印字，真实 3D Y 轴翻面检视",
      "对应衣序 2DGS 实拍三维重建主推资产（outer-001）",
      "深海军蓝 / 石英灰 / 松苔绿三款垂吊色卡自下而上渐变显色",
    ],
    colorways: [
      {
        id: "navy",
        name: "DEEP NAVY",
        shortLabel: "NAVY",
        swatchHex: "#1D304E",
        secondaryHex: "#132238",
        inkHex: "#EFF2F7",
        accentHex: "#8CCCF4",
        assets: photoSet("hoodie", "navy"),
      },
      {
        id: "quartz",
        name: "ASH QUARTZ",
        shortLabel: "QUARTZ",
        swatchHex: "#C9C4BA",
        secondaryHex: "#ADA89E",
        inkHex: "#1B1E23",
        accentHex: "#1B1E23",
        assets: photoSet("hoodie", "quartz"),
      },
      {
        id: "moss",
        name: "PINE MOSS",
        shortLabel: "MOSS",
        swatchHex: "#31443A",
        secondaryHex: "#212D27",
        inkHex: "#ECEAE3",
        accentHex: "#D4E89B",
        assets: photoSet("hoodie", "moss"),
      },
    ],
  },
  {
    id: "stand-collar-jacket",
    skuCode: "OA-03",
    title: "STAND-COLLAR SHELL JACKET",
    subtitle: "防风立领都市拉链夹克",
    category: "OUTERWEAR",
    price: "¥ 890",
    silhouette: "jacket",
    linkedAssetId: "outer-002",
    linkedSlot: "outerwear",
    sizes: ["S", "M", "L", "XL"],
    details: [
      "高密度防泼水哑光锦棉斜纹，挺括防风立领结构",
      "隐藏式门襟拉链 + 插肩微弧袖型，叠穿内搭不臃肿",
      "已内置 V2.2 分区域几何自适应与 2.5% 穿模安全检测",
      "背后防风覆片与立体中缝剪裁，翻转背面清晰可见",
    ],
    colorways: [
      {
        id: "graphite",
        name: "GRAPHITE",
        shortLabel: "GRAPH",
        swatchHex: "#32373E",
        secondaryHex: "#1E2228",
        inkHex: "#F0EEE8",
        accentHex: "#8CCCF4",
        assets: photoSet("jacket", "graphite"),
      },
      {
        id: "sand",
        name: "RAW SAND",
        shortLabel: "SAND",
        swatchHex: "#C6B59C",
        secondaryHex: "#AC9B82",
        inkHex: "#201D18",
        accentHex: "#2B2823",
        assets: photoSet("jacket", "sand"),
      },
    ],
  },
  {
    id: "oxford-atelier-shirt",
    skuCode: "OA-04",
    title: "OXFORD ARCHITECTURAL SHIRT",
    subtitle: "挺括通勤牛津纺衬衫",
    category: "INNER TOP",
    price: "¥ 420",
    silhouette: "shirt",
    linkedAssetId: "top-002",
    linkedSlot: "inner_top",
    sizes: ["S", "M", "L", "XL"],
    details: [
      "60 支双股珠地牛津纺，微光泽挺括质感",
      "贝母纽扣门襟 + 左胸几何贴袋 + 后背工字褶活动余量",
      "适配 S / M / L 三档人台与自定义五围尺寸建议",
      "冰川浅蓝 / 暖骨白 / 曜石黑三款经典色系快速挂签切换",
    ],
    colorways: [
      {
        id: "ice",
        name: "ICE OXFORD",
        shortLabel: "ICE",
        swatchHex: "#C4D7EB",
        secondaryHex: "#9BB3CE",
        inkHex: "#1A2534",
        accentHex: "#1D3B63",
        assets: photoSet("shirt", "ice"),
      },
      {
        id: "bone",
        name: "BONE WHITE",
        shortLabel: "BONE",
        swatchHex: "#F1EEE7",
        secondaryHex: "#DAD6CE",
        inkHex: "#1C1F24",
        accentHex: "#1C1F24",
        assets: photoSet("shirt", "bone"),
      },
      {
        id: "obsidian",
        name: "OBSIDIAN",
        shortLabel: "INK",
        swatchHex: "#262B34",
        secondaryHex: "#121418",
        inkHex: "#ECE9E2",
        accentHex: "#8CCCF4",
        assets: photoSet("shirt", "obsidian"),
      },
    ],
  },
  {
    id: "wide-pleated-cargo",
    skuCode: "OA-05",
    title: "WIDE PLEATED CARGO",
    subtitle: "水洗斜纹直筒工装长裤",
    category: "BOTTOM",
    price: "¥ 540",
    silhouette: "cargo",
    linkedAssetId: "bottom-001",
    linkedSlot: "bottom",
    sizes: ["S", "M", "L", "XL"],
    details: [
      "水洗斜纹卡其纯棉，双省腰褶塑造干净垂直裤线",
      "立体风琴侧袋 + 金属夹裤衣架精准垂挂",
      "与衣序 3D 试衣间 bottom-001 资产一对一打通",
      "燕麦卡其与炭黑双色挂签，轻松预览浅深下装搭配",
    ],
    colorways: [
      {
        id: "khaki",
        name: "OAT KHAKI",
        shortLabel: "KHAKI",
        swatchHex: "#C4B395",
        secondaryHex: "#A89678",
        inkHex: "#211E19",
        accentHex: "#3A352C",
        assets: photoSet("cargo", "khaki"),
      },
      {
        id: "charcoal",
        name: "CHARCOAL",
        shortLabel: "CHAR",
        swatchHex: "#30343B",
        secondaryHex: "#1B1E22",
        inkHex: "#F0EDE6",
        accentHex: "#8CCCF4",
        assets: photoSet("cargo", "charcoal"),
      },
    ],
  },
  {
    id: "raw-selvedge-denim",
    skuCode: "OA-06",
    title: "RAW SELVEDGE STRAIGHT DENIM",
    subtitle: "原色赤耳竹节直筒牛仔裤",
    category: "BOTTOM",
    price: "¥ 590",
    silhouette: "denim",
    linkedAssetId: "bottom-002",
    linkedSlot: "bottom",
    sizes: ["S", "M", "L", "XL"],
    details: [
      "13.5oz 日本风格竹节靛蓝丹宁，自然落色质感",
      "赭石色粗线明缝 + 哑光铜铆钉 + 经典五袋与后盾形袋",
      "与衣序 3D 试衣间 bottom-002 靛蓝牛仔实时同步",
      "翻转背面可检视后腰与双后袋车线细节",
    ],
    colorways: [
      {
        id: "indigo",
        name: "RAW INDIGO",
        shortLabel: "INDIGO",
        swatchHex: "#273752",
        secondaryHex: "#1B2B45",
        inkHex: "#EBD2A7",
        accentHex: "#D49B54",
        assets: photoSet("denim", "indigo"),
      },
    ],
  },
  {
    id: "wool-chore-coat",
    skuCode: "OA-07",
    title: "CROPPED WOOL CHORE COAT",
    subtitle: "建筑廓形短款羊毛工装大衣",
    category: "OUTERWEAR",
    price: "¥ 1,280",
    silhouette: "coat",
    linkedAssetId: "outer-002",
    linkedSlot: "outerwear",
    sizes: ["S", "M", "L", "XL"],
    details: [
      "70% 澳洲美丽奴精纺呢料，挺括方正建筑肩线",
      "三粒天然牛角扣 + 双下贴大口袋 + 后中开衩设计",
      "展厅点击一键直达 3D 影棚试穿并生成 OOTD 海报",
      "意式浓缩棕与橄榄灰绿双色自下而上渐变预览",
    ],
    colorways: [
      {
        id: "espresso",
        name: "ESPRESSO WOOL",
        shortLabel: "ESPR",
        swatchHex: "#3B2B23",
        secondaryHex: "#211A16",
        inkHex: "#F0E8DE",
        accentHex: "#B8936C",
        assets: photoSet("coat", "espresso"),
      },
      {
        id: "olive",
        name: "OLIVE DRAB",
        shortLabel: "OLIVE",
        swatchHex: "#454F3E",
        secondaryHex: "#2E352B",
        inkHex: "#EEECE5",
        accentHex: "#8CCCF4",
        assets: photoSet("coat", "olive"),
      },
    ],
  },
];
