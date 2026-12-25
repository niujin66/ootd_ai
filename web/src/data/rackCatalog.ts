/**
 * OOTD ATELIER — On-the-Rack Digital Showroom Catalog & 2D Asset Drop-In Contract
 * ================================================================================
 *
 * 【后续用户提供 2D 衣服图无缝接入规范（无需改动任何交互代码）】
 * 1. 每件衣物（RackItem）的每个配色（RackColorway）均预留了透明 PNG / 2D 图片插槽：
 *      assets?: {
 *        sideUrl?: string;   // 侧面窄挂图（推荐透明 PNG，画布 160x560，挂钩顶点位于 x=80, y=26）
 *        frontUrl: string;   // 正面挂衣图（推荐透明 PNG，画布 420x560，挂钩顶点 x=210, y=26，肩线 y=14%，下摆 y=92%）
 *        backUrl?: string;   // 背面挂衣图（同 420x560 对齐，保证 3D Y 轴翻转与自下而上渐变换色严丝合缝）
 *      }
 * 2. 若仅提供单张正面 2D 透明图（frontUrl）：
 *      - 未提供 sideUrl 时，展厅自动对该正面图做优雅侧面窄切与光影收敛；
 *      - 未提供 backUrl 时，翻转背面自动展示同轮廓净面背影与材质标签；
 *      - 同一件衣服的多配色 PNG 只要共享相同轮廓尺寸（420x560），自下而上羽化换色幕布即 100% 像素锁定。
 * 3. 用户也可直接在展厅右上角点击「+ 2D 挂衣」现场上传本地 PNG/JPG 衣服图，立即挂载到金属衣架上体验全部交互。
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
}

export interface RackColorway {
  id: string;
  name: string;
  shortLabel: string;
  swatchHex: string;
  secondaryHex: string;
  inkHex: string;
  accentHex?: string;
  /** 可选：替换为真实透明 2D PNG 时仅需填入此处，留空则使用像素对齐的内置工作室级 SVG 视觉 */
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
  /** 与衣序后端 / 3D 试衣间 GLB 资产 ID 联动，实现展厅一键 3D 上身试穿 */
  linkedAssetId: string;
  linkedSlot: SlotName;
  sizes: string[];
  details: string[];
  colorways: RackColorway[];
  isUserUploaded?: boolean;
}

export const RACK_MARQUEE_PHRASES: string[] = [
  "OOTD ATELIER SHOWROOM",
  "ON-THE-RACK DIGITAL GARMENT ARCHIVE",
  "HOVER RAIL TO PART • CLICK TO INSPECT • 3D TRY-ON READY",
  "2D PNG DROP-IN & REAL-TIME V2.2 FIT ENGINE",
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
      "前胸极简工作室编号印记，后背中心明线与工艺尺码标",
      "已接入衣序 V2.2 3D 试衣间（支持与外套分层叠穿校验）",
      "支持替换 420×560 透明 2D PNG 正反面图无缝换色",
    ],
    colorways: [
      {
        id: "carbon",
        name: "CARBON BLACK",
        shortLabel: "CARBON",
        swatchHex: "#1C1E22",
        secondaryHex: "#2B2F36",
        inkHex: "#EDEBE6",
        accentHex: "#6CE418",
      },
      {
        id: "chalk",
        name: "WARM CHALK",
        shortLabel: "CHALK",
        swatchHex: "#EAE6DD",
        secondaryHex: "#D4CEC2",
        inkHex: "#181A1E",
        accentHex: "#1F4278",
      },
      {
        id: "acid-slate",
        name: "SLATE / ACID",
        shortLabel: "SLATE",
        swatchHex: "#444D55",
        secondaryHex: "#31383F",
        inkHex: "#6CE418",
        accentHex: "#6CE418",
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
      "460g 重磅毛圈纯棉，立体双层帽型不塌肩",
      "金属收口抽绳 + 袋鼠兜加固打枣工艺，自然垂坠廓形",
      "对应衣序 2DGS 实拍三维重建主推资产（outer-001）",
      "多配色支持自下而上羽化渐变显色，同步映射正反双面",
    ],
    colorways: [
      {
        id: "navy",
        name: "DEEP NAVY",
        shortLabel: "NAVY",
        swatchHex: "#1D314F",
        secondaryHex: "#132238",
        inkHex: "#E8ECF2",
        accentHex: "#6CE418",
      },
      {
        id: "ash",
        name: "ASH QUARTZ",
        shortLabel: "QUARTZ",
        swatchHex: "#C7C3BA",
        secondaryHex: "#ADA89E",
        inkHex: "#181A1E",
        accentHex: "#181A1E",
      },
      {
        id: "moss",
        name: "PINE MOSS",
        shortLabel: "MOSS",
        swatchHex: "#2F3E37",
        secondaryHex: "#212D27",
        inkHex: "#E7E4DC",
        accentHex: "#D4E89B",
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
      "背后防风覆片与立体省道剪裁，翻转背面清晰可见",
    ],
    colorways: [
      {
        id: "graphite",
        name: "GRAPHITE",
        shortLabel: "GRAPH",
        swatchHex: "#2E333A",
        secondaryHex: "#1E2228",
        inkHex: "#ECEAE4",
        accentHex: "#6CE418",
      },
      {
        id: "raw-sand",
        name: "RAW SAND",
        shortLabel: "SAND",
        swatchHex: "#C6B69F",
        secondaryHex: "#AC9B82",
        inkHex: "#1E1C19",
        accentHex: "#2B2823",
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
      "支持三款经典色系快速挂签切换与正反面 3D 翻阅",
    ],
    colorways: [
      {
        id: "ice-blue",
        name: "ICE OXFORD",
        shortLabel: "ICE",
        swatchHex: "#BDD0E4",
        secondaryHex: "#9BB3CE",
        inkHex: "#16202C",
        accentHex: "#1D3B63",
      },
      {
        id: "bone-white",
        name: "BONE WHITE",
        shortLabel: "BONE",
        swatchHex: "#F1EFEA",
        secondaryHex: "#DAD6CE",
        inkHex: "#181A1E",
        accentHex: "#181A1E",
      },
      {
        id: "obsidian",
        name: "OBSIDIAN",
        shortLabel: "INK",
        swatchHex: "#1D2025",
        secondaryHex: "#121418",
        inkHex: "#E8E6DF",
        accentHex: "#6CE418",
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
      "立体风琴侧袋 + 后双嵌线袋，金属夹裤衣架精准垂挂",
      "与衣序 3D 试衣间 bottom-001 资产一对一打通",
      "提供米白与炭黑双色挂签，轻松预览浅深下装搭配",
    ],
    colorways: [
      {
        id: "oat-khaki",
        name: "OAT KHAKI",
        shortLabel: "KHAKI",
        swatchHex: "#D8D0C1",
        secondaryHex: "#BFB5A3",
        inkHex: "#201E1A",
        accentHex: "#3A352C",
      },
      {
        id: "charcoal",
        name: "CHARCOAL",
        shortLabel: "CHAR",
        swatchHex: "#2A2D32",
        secondaryHex: "#1B1E22",
        inkHex: "#ECE9E2",
        accentHex: "#6CE418",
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
      "13.5oz 日本风格竹节靛蓝丹宁，自然落色养牛质感",
      "赭石色粗线明缝 + 哑光铜铆钉 + 经典五袋与后盾形袋",
      "与衣序 3D 试衣间 bottom-002 靛蓝牛仔实时同步",
      "翻转背面可检视后腰皮牌与双后袋车线细节",
    ],
    colorways: [
      {
        id: "raw-indigo",
        name: "RAW INDIGO",
        shortLabel: "INDIGO",
        swatchHex: "#293F61",
        secondaryHex: "#1B2B45",
        inkHex: "#E6C792",
        accentHex: "#D49B54",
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
      "支持咖啡棕与橄榄灰绿双色自下而上渐变预览",
    ],
    colorways: [
      {
        id: "espresso",
        name: "ESPRESSO WOOL",
        shortLabel: "ESPR",
        swatchHex: "#312722",
        secondaryHex: "#211A16",
        inkHex: "#ECE5DB",
        accentHex: "#B8936C",
      },
      {
        id: "olive-drab",
        name: "OLIVE DRAB",
        shortLabel: "OLIVE",
        swatchHex: "#424A3E",
        secondaryHex: "#2E352B",
        inkHex: "#EAE8E1",
        accentHex: "#6CE418",
      },
    ],
  },
];
