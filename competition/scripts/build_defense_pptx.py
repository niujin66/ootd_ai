# -*- coding: utf-8 -*-
"""Generate the 12-slide OOTD AI defense deck (.pptx) using pure Python stdlib + Pillow.

Zero external python-pptx dependency required: emits valid ECMA-376 PresentationML
(.pptx) XML with 16:9 widescreen layout (12192000 x 6858000 EMU), Microsoft YaHei
typography, and aspect-preserving embedded high-DPI figures from docs/figures/.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
FIGURES_DIR = REPO_ROOT / "docs" / "figures"
OUT_PPTX = REPO_ROOT / "competition" / "OOTD-AI-答辩PPT-20261209.pptx"

SLIDE_W = 12192000  # 13.333 in (16:9)
SLIDE_H = 6858000   # 7.5 in
EMU_PER_PX = 9525   # 96 dpi logical grid: 1280 x 720

P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"


def _e(val_px: float) -> int:
    return int(round(val_px * EMU_PER_PX))


@dataclass
class SlideSpec:
    title: str
    subtitle: str
    page_tag: str
    is_cover: bool = False
    cards: list[tuple[float, float, float, float, str, str, list[str], str, str]] = field(default_factory=list)
    # card: (x_px, y_px, w_px, h_px, header_title, badge_text, bullets, accent_hex, bg_hex)
    figure: tuple[Path, float, float, float, float, str] | None = None
    # figure: (img_path, x_px, y_px, w_px, h_px, caption)
    footer_note: str = "衣序 OOTD AI · 端云协同高写实三维试衣与智能采集系统"


def _sp_text_box(
    sp_id: int,
    name: str,
    x: int,
    y: int,
    w: int,
    h: int,
    paragraphs: list[tuple[str, int, bool, str, str]],
    *,
    fill_hex: str | None = None,
    line_hex: str | None = None,
    line_w_pt: float = 1.0,
    round_rect: bool = False,
    anchor: str = "t",
    margins_px: tuple[int, int, int, int] = (10, 6, 10, 6),
    dash: bool = False,
) -> str:
    """Build a DrawingML shape (<p:sp>) with styled text paragraphs."""
    prst = "roundRect" if round_rect else "rect"
    av_lst = '<a:avLst><a:gd name="adj" fmla="val 4500"/></a:avLst>' if round_rect else "<a:avLst/>"
    fill_xml = f'<a:solidFill><a:srgbClr val="{fill_hex}"/></a:solidFill>' if fill_hex else "<a:noFill/>"
    if line_hex:
        dash_xml = '<a:prstDash val="dash"/>' if dash else ""
        ln_xml = (
            f'<a:ln w="{int(line_w_pt * 12700)}">'
            f'<a:solidFill><a:srgbClr val="{line_hex}"/></a:solidFill>'
            f"{dash_xml}"
            f"</a:ln>"
        )
    else:
        ln_xml = '<a:ln><a:noFill/></a:ln>'

    p_xml_parts: list[str] = []
    for text, pt_sz, bold, color_hex, align in paragraphs:
        b_attr = ' b="1"' if bold else ""
        sz_val = int(pt_sz * 100)
        safe = escape(text)
        p_xml_parts.append(
            f'<a:p><a:pPr algn="{align}" spcBef="400" spcAft="200"><a:lnSpc><a:spcPct val="118000"/></a:lnSpc></a:pPr>'
            f'<a:r><a:rPr lang="zh-CN" altLang="en-US" sz="{sz_val}"{b_attr} dirty="0">'
            f'<a:solidFill><a:srgbClr val="{color_hex}"/></a:solidFill>'
            f'<a:latin typeface="Microsoft YaHei"/>'
            f'<a:ea typeface="Microsoft YaHei"/>'
            f'<a:cs typeface="Microsoft YaHei"/>'
            f"</a:rPr><a:t>{safe}</a:t></a:r>"
            f'<a:endParaRPr lang="zh-CN" sz="{sz_val}"/></a:p>'
        )

    l_ins, t_ins, r_ins, b_ins = [_e(m) for m in margins_px]
    return (
        f'<p:sp>'
        f'<p:nvSpPr><p:cNvPr id="{sp_id}" name="{escape(name)}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
        f'<p:spPr>'
        f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
        f'<a:prstGeom prst="{prst}">{av_lst}</a:prstGeom>'
        f"{fill_xml}{ln_xml}"
        f"</p:spPr>"
        f'<p:txBody><a:bodyPr wrap="square" anchor="{anchor}" lIns="{l_ins}" tIns="{t_ins}" rIns="{r_ins}" bIns="{b_ins}"/>'
        f"<a:lstStyle/>{''.join(p_xml_parts)}</p:txBody>"
        f"</p:sp>"
    )


def _pic_xml(sp_id: int, name: str, rid: str, x: int, y: int, w: int, h: int) -> str:
    return (
        f'<p:pic>'
        f'<p:nvPicPr><p:cNvPr id="{sp_id}" name="{escape(name)}"/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
        f'<p:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
        f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        f'<a:ln w="9525"><a:solidFill><a:srgbClr val="CBD5E1"/></a:solidFill></a:ln>'
        f'</p:spPr>'
        f'</p:pic>'
    )


def _fit_box(img_path: Path, box_x: int, box_y: int, box_w: int, box_h: int) -> tuple[int, int, int, int]:
    with Image.open(img_path) as im:
        iw, ih = im.size
    ratio = min(box_w / iw, box_h / ih)
    fw = int(round(iw * ratio))
    fh = int(round(ih * ratio))
    fx = box_x + (box_w - fw) // 2
    fy = box_y + (box_h - fh) // 2
    return fx, fy, fw, fh


def build_slides_spec() -> list[SlideSpec]:
    fig1 = FIGURES_DIR / "fig1_system_architecture.png"
    fig2 = FIGURES_DIR / "fig2_v9_reconstruction_pipeline.png"
    fig3 = FIGURES_DIR / "fig3_capture_ablation_trajectory.png"
    fig4 = FIGURES_DIR / "fig4_ai_benchmark_30_20.png"
    fig5 = FIGURES_DIR / "fig5_modeling_comparison_tradeoff.png"
    fig6 = FIGURES_DIR / "fig6_reliability_engineering.png"
    fig7 = FIGURES_DIR / "fig7_incremental_reshoot_and_quality_gate.png"

    return [
        # P1 Cover
        SlideSpec(
            title="衣序 OOTD AI —— 端云协同高写实三维试衣与智能采集系统",
            subtitle="手机普通视频采集  ×  V9 多先验 2DGS 三维重建  ×  局部定向补拍  ×  Filament 零闪烁渲染",
            page_tag="P1 / 12",
            is_cover=True,
            cards=[
                (70, 415, 270, 150, "端侧采集智能引导", "Android / CameraX", [
                    "• 两段式 12 扇区三色+橙罗盘",
                    "• 曝光/逆光与防扭手腕视差拦截",
                    "• AI 建议一键跳转局部定向补拍",
                ], "2563EB", "EFF6FF"),
                (365, 415, 270, 150, "V9 多先验高写实重建", "2DGS / 纹理迁移", [
                    "• SuperPoint+LightGlue 双阶段 SfM",
                    "• head-v9 3.36 MB · 全身 4.03 MB",
                    "• 无位姿增量补拍背面 34.6%→91.1%",
                ], "0D9488", "F0FDFA"),
                (660, 415, 270, 150, "双模 AI 导购与门禁", "FastAPI / Hy4-flash", [
                    "• Hy4-flash 30+20 评测 0 条件违反",
                    "• invalid_retake 严禁复用护栏",
                    "• SHA-256 + GlbSanitizer + Probe",
                ], "6D28D9", "F5F3FF"),
                (955, 415, 255, 150, "参赛信息（待定稿确认）", "汇报 / 交付", [
                    "• 赛题：移动端三维虚拟试衣",
                    "• 汇报人 / 团队：[待 12/7 确认]",
                    "• 日期：2026 年 12 月",
                ], "475569", "F8FAFC"),
            ],
        ),
        # P2 Pain points
        SlideSpec(
            title="P2  行业痛点与场景定义",
            subtitle="围绕普通用户用手机就能拍、就能穿的三大落地瓶颈，建立对应技术破局路径",
            page_tag="P2 / 12",
            cards=[
                (60, 140, 370, 470, "痛点 1：纸片感 2D 换装失真", "体验瓶颈", [
                    "• 传统 2D 贴图换衣缺乏真实人体立体轮廓，转体即破功，领口、袖口、下摆贴合无法直观检视。",
                    "• 【本方案破局】：采用真人头部 2DGS V9 重建 + 标准素体长裤鞋拼装全身（4.03 MB），支持 360° 实时绕行试穿。",
                    "• 实测三件上衣在正/侧/背/斜侧 4 视角均无明显穿模或悬空，支持丝滑切换。",
                ], "2563EB", "EFF6FF"),
                (455, 140, 370, 470, "痛点 2：随手乱拍致 3D 重建失败", "采集瓶颈", [
                    "• 用户常原地扭手腕、逆光或距离过近导致 COLMAP 断层、2DGS 糊片，且局部缺块后往往只能全部重拍。",
                    "• 【本方案破局】：CameraX 实时检测曝光/逆光与光流视差，用灰/黄/绿/橙扇区引导真绕行。",
                    "• 若模型仍现缺块，支持 AI 一键定向补拍 + 无位姿 LightGlue+PnP 局部修补（不用重拍整套）。",
                ], "0D9488", "F0FDFA"),
                (850, 140, 370, 470, "痛点 3：端侧大模型崩溃与错乱覆盖", "工程瓶颈", [
                    "• 移动端渲染对 GLB 体积和材质扩展极其敏感（KHR_materials_specular/sheen 易致 Filament 崩溃）；弱网拉包与切换异步冲突易导致黑屏或丢人。",
                    "• 【本方案破局】：设计「暂存 → SHA 校验 → 扩展净化 → 真解码探测 → 双 Ready 上屏 → 原子切换」闭环。",
                    "• 实测故障注入 E01–E04 / X01–X02 零黑屏、零崩溃。",
                ], "D97706", "FFFBEB"),
            ],
        ),
        # P3 Architecture (fig1)
        SlideSpec(
            title="P3  端-云-重建三端协同总体架构",
            subtitle="Android 前端采集渲染  ↔  FastAPI 门禁与双模 AI 网关  ↔  V9 离线三维重建与资产交付",
            page_tag="P3 / 12",
            cards=[
                (40, 118, 285, 530, "架构要点与契约边界", "系统分工", [
                    "1. Android 采集试衣端：",
                    "   Filament 引擎本地渲染，双状态切换护栏 + CameraX 1080p 实时质控引导。",
                    "2. FastAPI 网关（唯一在线服务）：",
                    "   Bearer 鉴权、双模推荐/补拍指导（Hy4-flash / Mock）、每日配额防刷。",
                    "3. 离线三维重建（GPU 工作站）：",
                    "   V9 SfM + 2DGS + Open3D 烘焙 + 无位姿补拍优化 + 止损兜底打包。",
                    "4. 资产门禁：",
                    "   所有产物经 export_glb_guard 净化并生成内容摘要与校验清单。",
                ], "1E3A8A", "F8FAFC"),
            ],
            figure=(fig1, 345, 114, 895, 540, "图 1：OOTD AI 端-云-重建三端协同架构"),
        ),
        # P4 V9 Pipeline (fig2)
        SlideSpec(
            title="P4  核心技术 1：V9 多先验融合三维重建管线",
            subtitle="SuperPoint + LightGlue 双阶段 SfM  ×  多模型语义几何先验  ×  2DGS 法向一致性烘焙",
            page_tag="P4 / 12",
            cards=[
                (40, 118, 285, 530, "关键工程突破", "head-v9 · 3.36 MB", [
                    "1. 双阶段 SuperPoint + LightGlue：",
                    "   远景定环绕骨架，近景精准锚定五官与领口细节，攻克传统 SIFT 在纯色皮肤/衣物上的断层。",
                    "2. 三先验融合剔除噪点：",
                    "   SegFormer + BiRefNet 扣净背景并剥离腕带，DA2 深度约束消除悬浮飞点。",
                    "3. 2048px 烘焙 + 颈裁拼装：",
                    "   仅重纹理面部（head-v9 3.36 MB），与标准素体长裤鞋无缝融合得 person-001_v2（4.03 MB）。",
                ], "0D9488", "F0FDFA"),
            ],
            figure=(fig2, 345, 114, 895, 540, "图 2：V9 真人头部与服装三维重建全链路"),
        ),
        # P5 Capture Ablation (fig3)
        SlideSpec(
            title="P5  创新实证 1：App 引导 vs 无引导消融实验",
            subtitle="同室内环境同目标实拍 60 帧等参对比（COLMAP + 2DGS 7k 步 · 720p 吃亏条件下仍全面反超）",
            page_tag="P5 / 12",
            cards=[
                (40, 118, 285, 530, "真实定量收益", "+4.041 dB PSNR", [
                    "1. 相机配准率跃升：",
                    "   80.0%（48/60）→ 91.7%（55/60），消除轨道断裂，稀疏 3D 点云 +49.7%（4,071 → 6,093）。",
                    "2. 构图更安全稳健：",
                    "   阶段 1 切边率由 90.2% 砍半至 50.0%，丢帧率由 2.4% 降至 0.0%。",
                    "3. 2DGS 新视角合成质量反超：",
                    "   PSNR：19.710 → 23.751 dB（+4.041 dB）；SSIM：+0.0252；LPIPS 感知失真降低 19.9%。",
                    "4. 针对消融定位问题已二次升级至 1080p + 防扭手腕门控。",
                ], "2563EB", "EFF6FF"),
            ],
            figure=(fig3, 345, 114, 895, 540, "图 3：真实 COLMAP 相机轨道与 2DGS 渲染质量消融对照"),
        ),
        # P6 Stop-loss & Texture Transfer v2 (fig5)
        SlideSpec(
            title="P6  核心技术 2：止损闸门、全身拼装与纹理迁移 v2",
            subtitle="面对穿身遮挡扫描残缺果断止损兜底，并用软蒙皮纹理迁移 v2 找回真实褶皱与印花",
            page_tag="P6 / 12",
            cards=[
                (40, 118, 285, 530, "务实止损与视觉保真", "4/4 GLB Clean", [
                    "1. 自动止损闸门：",
                    "   top-003 穿身扫描诊断出 1,021 碎块（厚度比 0.543），果断切换模板改形兜底（1.08 MB，C_half 54.36 cm）。",
                    "2. Scan-to-Template 纹理迁移 v2：",
                    "   纯几何袖筒软蒙皮临时下垂 72.0° + 躯干 ICP，轮廓 IoU 由 0.7482 升至 0.8105（8 视角 0.8234），90 分位误差降至 0.2045 m。",
                    "3. 对称布料借用 + 零几何漂移：",
                    "   补齐 89,388 素色纹素（防单侧印花误镜像），PSNR +5.499 dB。",
                ], "D97706", "FFFBEB"),
            ],
            figure=(fig5, 345, 114, 895, 540, "图 5：建模路线定量对照、止损诊断与 fixture-face-04 体积分布"),
        ),
        # P7 Incremental Reshoot & Quality Gate (fig7)
        SlideSpec(
            title="P7  创新升级：端侧质控与无位姿“增量补拍”闭环",
            subtitle="解决实拍遗漏或局部糊块痛点：App 一键定向补拍（OOTD_patch_）→ 无位姿自动抠图局部精修",
            page_tag="P7 / 12",
            cards=[
                (40, 118, 285, 530, "全自动补缺实测成果", "13/13 (100%)", [
                    "1. 源头防遮挡与质量门控：",
                    "   衣架挂拍推荐 + 曝光/逆光防抖 + 视差防扭手腕 + 灰/黄/绿/橙扇区。",
                    "2. AI 建议一键定向补拍：",
                    "   自动映射缺失与弱区橙格；invalid_retake 强制完整重拍。",
                    "3. top-003 留出 41 帧背面实测：",
                    "   • 13/13 无位姿配准（2.83–4.28 px）",
                    "   • 背面命中 34.6% → 91.1%（ok）",
                    "   • 新填补 97,862 px，原正面漂移 0.0。",
                ], "0D9488", "F0FDFA"),
            ],
            figure=(fig7, 345, 114, 895, 540, "图 7：端侧质控升级与无位姿“增量补拍”闭环实测对比"),
        ),
        # P8 AI Benchmark (fig4)
        SlideSpec(
            title="P8  创新实证 2：AI 推荐护栏与 54+20 评测",
            subtitle="11/27 Hy4-flash 30+20 零违反实测基线  ×  12/09 v5-final 54+20 确定性护栏全量通过",
            page_tag="P8 / 12",
            cards=[
                (40, 118, 285, 530, "严守边界的实用 AI", "54/54 + 20/20", [
                    "1. 11/27 真实大模型实测（Hy4-flash）：",
                    "   推荐 30 条 + 引导 20 条全过，0 违反（P50 6.26 s / 8.66 s）。",
                    "2. 12/09 针对 Q04-ai 5 类故障加固：",
                    "   5 条硬规则 Prompt + 非颜色词（白天）与藏青消歧 + 禁止 no_match 夹带套装与同槽重复，layer 严格升序。",
                    "3. v5-final 54+20 批量评测（Mock + 模拟 LLM 纠偏）：",
                    "   本机无在线 Key 时实测 54/54（100%）零违规，配置 Key 后同脚本 --mode ai 一键复测。",
                ], "6D28D9", "F5F3FF"),
            ],
            figure=(fig4, 345, 114, 895, 540, "图 4：AI 接口评测统计基线与 54+20 护栏升级口径"),
        ),
        # P9 Engineering Reliability (fig6)
        SlideSpec(
            title="P9  工程质量：全端自动化回归、CI 与穿模门禁",
            subtitle="144 后端 + 43 重建 + 12 SMPL-X + 100 Android 单测  ×  5 路 GitHub Actions CI  ×  48.38 MB Release APK",
            page_tag="P9 / 12",
            cards=[
                (40, 118, 285, 530, "299 项自动化护城河", "全链 0 失败", [
                    "1. 后端与重建单测：",
                    "   server/tests 144 项（skipped=1）；reconstruction 43 项（skipped=1）；SMPL-X 实权重 12/12（0 跳过）。",
                    "2. 资产与穿模门禁（v5-final 7 件，27.77 MiB）：",
                    "   共线法线切平面穿模 1.6%–11.7%，7/7 零禁用扩展；RGBA 显存约 136 MB。",
                    "3. 双端与 CI 闭环：",
                    "   Android 19 类 100 项全过，arm64 Release APK 48.38 MB；Web E2E 双人物切换 0 报错；新增 5 路 CI 工作流。",
                ], "059669", "ECFDF5"),
            ],
            figure=(fig6, 345, 114, 895, 540, "图 6：端-云可靠性工程防线与发布治理闭环"),
        ),
        # P10 Live Demo Script & Video Slot
        SlideSpec(
            title="P10  v5 终版写实试穿与多模特切换实操演示",
            subtitle="v5-final（4K 水密人台 + 6 衣）Web E2E 全通  ×  Android arm64 Release 真机待录屏",
            page_tag="P10 / 12",
            cards=[
                (55, 130, 560, 510, "演示分镜与已验证流程（Web E2E）", "0 Error 实测", [
                    "• 0:00–0:20 进入试衣工作室：加载 fullbody-2dgs-v5-final 4K 水密 person-001（168 cm / 60 kg）。",
                    "• 0:20–0:50 6 件分级试穿与 360° 视角：内搭/长裤/2DGS 连帽卫衣与夹克分层叠穿无报错。",
                    "• 0:50–1:25 AI 导购实战：『深色稳重』精准搭配 bottom-002 + top-001；『红色西装』硬拒答。",
                    "• 1:25–2:00 远端多模特切换：person-001 ↔ person-002 (Stand-in，175 cm / 66 kg) 自动清旧选。",
                    "• 2:00–2:30 异步重建取消（409/413/422 护栏）与离线恢复本地已校验资产。",
                ], "2563EB", "EFF6FF"),
                (645, 130, 580, 510, "【Xiaomi 真机 Release 实录 MP4 嵌入位】", "待接真机录制补入", [
                    "",
                    "        ▶  arm64-v8a Release APK 已编译就绪（48.38 MB）",
                    "",
                    "  • 产物路径：app-arm64-v8a-release-unsigned.apk",
                    "  • SHA-256：23a8883dd6d589bc87109d9f330deb42...",
                    "  • 说明：Web E2E 360° 已实跑全通（0 报错）；因本机当前未连",
                    "    Xiaomi 真机，真机录屏待现场接入目标机后补拍嵌入",
                ], "475569", "F1F5F9"),
            ],
        ),
        # P11 Test Summary & Honest Boundaries
        SlideSpec(
            title="P11  测试总结与诚实工程边界声明",
            subtitle="严格区分自动化/Mock 验证与真人实拍/真机实体验收，不夸大、不包装",
            page_tag="P11 / 12",
            cards=[
                (60, 132, 570, 505, "已验证交付成果（截至 12/09）", "可复现依据", [
                    "• 终版资产包：fullbody-2dgs-v5-final（7 件，27.77 MiB），export_glb_guard 7/7 clean，保留 v4。",
                    "• 全链路回归：后端 144 + 重建 43 + SMPL-X 12 + Android 100 全过，Web E2E 0 console error。",
                    "• Android Release：arm64-v8a 单 ABI APK（48.38 MB）构建通过；全端支持 /v1/persons 动态切换。",
                    "• CI 与源码：新增 5 路 GitHub Actions CI；源码 ZIP 已重打并解压复验无私密与编译通过。",
                ], "059669", "ECFDF5"),
                (655, 132, 565, 505, "诚实边界与保留条件（不遮掩不包装）", "客观现状披露", [
                    "• 第二模特边界：person-002 已跑通真实 SMPL-X（kintree 规范化 + 正侧面拟合 12/12），但因缺真人采集与体测，仅完成 tech_verify_only 与客户端 stand-in 切换。",
                    "• 衣物来源边界：v5-final 含 2DGS 实拍（outer-001）与层壳模板；PR #66 区分点云重建与程序化模板。",
                    "• 外部待补条件：线上 AI Key 复测 54+20、Xiaomi 真机装 Release 录屏及 360° 人工目视终签。",
                ], "D97706", "FFFBEB"),
            ],
        ),
        # P12 Conclusion & Future Work
        SlideSpec(
            title="P12  核心成果总结与未来演进路线",
            subtitle="端云协同、严格门禁、诚实透明 —— 面向低门槛高保真 3D 穿搭试衣",
            page_tag="P12 / 12",
            cards=[
                (60, 134, 570, 500, "项目四大核心成果", "已落地实证", [
                    "1. v5-final 4K 水密全身与 6 衣试穿：头顶零破洞、解剖颈部焊接，穿模率可控（1.6%–11.7%）。",
                    "2. 数据驱动采集与无位姿增量补拍：2DGS PSNR +4.041 dB，背面命中率 34.6% → 91.1%。",
                    "3. 全栈多模特与异步任务安全治理：Web/Android 动态换人、409/413/422 护栏与 5 路 CI。",
                    "4. 严谨 AI 推荐与零崩溃客户端：5 条 Prompt 护栏 + 48.38 MB arm64 Release 零扩展渲染。",
                ], "1E3A8A", "EFF6FF"),
                (655, 134, 565, 500, "竞赛终审与后续 P2 长期研发", "欢迎专家指正", [
                    "• 赛前终检（12/10–14）：Xiaomi 真机装 arm64 Release 实录、线上 Key 复跑 54+20、人工目视终签。",
                    "• P2 长期规划：SMPL-X 完整骨骼绑定与动态姿态驱动、布料物理/神经服饰仿真（Draping）。",
                    "• 渲染加速：CUDA/nvdiffrast 秒级多视角烘焙、4K 贴图 KTX2/Basis 移动端硬件压缩优化。",
                    "",
                    "      感谢各位评委老师审阅！敬请提问交流（Q&A）",
                ], "0D9488", "F0FDFA"),
            ],
        ),
    ]


def _render_slide_xml(spec: SlideSpec) -> tuple[str, list[tuple[str, Path]]]:
    """Return slide XML string and list of (rId, image_path) media relationships."""
    shapes: list[str] = []
    media_rels: list[tuple[str, Path]] = []
    sp_id = 2

    # Subtle background rect
    bg_hex = "0F172A" if spec.is_cover else "F8FAFC"
    shapes.append(_sp_text_box(sp_id, "bg", 0, 0, SLIDE_W, SLIDE_H, [], fill_hex=bg_hex))
    sp_id += 1

    if spec.is_cover:
        # Cover top accent bar + hero banner
        shapes.append(_sp_text_box(sp_id, "accent", 0, 0, SLIDE_W, _e(12), [], fill_hex="2563EB"))
        sp_id += 1
        shapes.append(
            _sp_text_box(
                sp_id,
                "cover_hero",
                _e(70),
                _e(95),
                _e(1140),
                _e(270),
                [
                    ("衣序 OOTD AI", 40, True, "60A5FA", "l"),
                    ("端云协同高写实三维试衣与智能采集系统", 28, True, "FFFFFF", "l"),
                    (spec.subtitle, 15, False, "CBD5E1", "l"),
                ],
                fill_hex="1E293B",
                line_hex="334155",
                line_w_pt=1.25,
                round_rect=True,
                anchor="ctr",
                margins_px=(28, 18, 28, 18),
            )
        )
        sp_id += 1
    else:
        # Header bar
        shapes.append(_sp_text_box(sp_id, "hdr_bg", 0, 0, SLIDE_W, _e(96), [], fill_hex="0F172A"))
        sp_id += 1
        shapes.append(_sp_text_box(sp_id, "hdr_line", 0, _e(92), SLIDE_W, _e(4), [], fill_hex="2563EB"))
        sp_id += 1
        shapes.append(
            _sp_text_box(
                sp_id,
                "hdr_title",
                _e(40),
                _e(12),
                _e(1060),
                _e(76),
                [
                    (spec.title, 22, True, "FFFFFF", "l"),
                    (spec.subtitle, 12, False, "CBD5E1", "l"),
                ],
                margins_px=(4, 4, 4, 4),
            )
        )
        sp_id += 1
        shapes.append(
            _sp_text_box(
                sp_id,
                "page_pill",
                _e(1135),
                _e(24),
                _e(105),
                _e(38),
                [(spec.page_tag, 12, True, "93C5FD", "ctr")],
                fill_hex="1E293B",
                line_hex="3B82F6",
                round_rect=True,
                anchor="ctr",
            )
        )
        sp_id += 1

    # Cards
    for idx, (cx, cy, cw, ch, ctitle, cbadge, cbullets, accent_hex, cbg_hex) in enumerate(spec.cards):
        dash_box = "占位" in ctitle
        shapes.append(
            _sp_text_box(
                sp_id,
                f"card_{idx}",
                _e(cx),
                _e(cy),
                _e(cw),
                _e(ch),
                [],
                fill_hex=cbg_hex,
                line_hex=accent_hex,
                line_w_pt=1.5,
                round_rect=True,
                dash=dash_box,
            )
        )
        sp_id += 1
        shapes.append(
            _sp_text_box(
                sp_id,
                f"card_hdr_{idx}",
                _e(cx),
                _e(cy),
                _e(cw),
                _e(42),
                [(f"{ctitle}   [{cbadge}]", 13, True, "FFFFFF", "l")],
                fill_hex=accent_hex,
                anchor="ctr",
                margins_px=(14, 4, 14, 4),
            )
        )
        sp_id += 1
        paras = [
            (line if line else " ", 12 if len(spec.cards) > 1 or len(cbullets) > 5 else 13, False, "1E293B", "l")
            for line in cbullets
        ]
        shapes.append(
            _sp_text_box(
                sp_id,
                f"card_body_{idx}",
                _e(cx),
                _e(cy + 46),
                _e(cw),
                _e(ch - 52),
                paras,
                anchor="t",
                margins_px=(14, 8, 14, 8),
            )
        )
        sp_id += 1

    # Optional embedded figure
    if spec.figure is not None:
        img_path, fx, fy, fw, fh, cap = spec.figure
        if img_path.is_file():
            rid = "rId2"
            media_rels.append((rid, img_path))
            px, py, pw, ph = _fit_box(img_path, _e(fx), _e(fy), _e(fw), _e(fh - 26))
            shapes.append(_pic_xml(sp_id, f"fig_{img_path.stem}", rid, px, py, pw, ph))
            sp_id += 1
            shapes.append(
                _sp_text_box(
                    sp_id,
                    "fig_cap",
                    _e(fx),
                    _e(fy + fh - 26),
                    _e(fw),
                    _e(24),
                    [(cap, 10, True, "475569", "ctr")],
                    anchor="ctr",
                )
            )
            sp_id += 1

    # Footer
    footer_col = "94A3B8" if spec.is_cover else "64748B"
    shapes.append(
        _sp_text_box(
            sp_id,
            "footer",
            _e(40),
            _e(682),
            _e(1200),
            _e(28),
            [(spec.footer_note, 10, False, footer_col, "l")],
            anchor="ctr",
            margins_px=(0, 0, 0, 0),
        )
    )

    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:cSld><p:spTree>'
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        f"{''.join(shapes)}"
        "</p:spTree></p:cSld>"
        '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'
        "</p:sld>"
    )
    return xml, media_rels


def build_pptx(out_path: Path = OUT_PPTX) -> Path:
    slides = build_slides_spec()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
        "</Relationships>"
    )

    theme_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="OOTDTheme">'
        '<a:themeElements>'
        '<a:clrScheme name="OOTD">'
        '<a:dk1><a:srgbClr val="0F172A"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>'
        '<a:dk2><a:srgbClr val="1E3A8A"/></a:dk2><a:lt2><a:srgbClr val="F8FAFC"/></a:lt2>'
        '<a:accent1><a:srgbClr val="2563EB"/></a:accent1><a:accent2><a:srgbClr val="0D9488"/></a:accent2>'
        '<a:accent3><a:srgbClr val="D97706"/></a:accent3><a:accent4><a:srgbClr val="6D28D9"/></a:accent4>'
        '<a:accent5><a:srgbClr val="059669"/></a:accent5><a:accent6><a:srgbClr val="DC2626"/></a:accent6>'
        '<a:hlink><a:srgbClr val="2563EB"/></a:hlink><a:folHlink><a:srgbClr val="6D28D9"/></a:folHlink>'
        "</a:clrScheme>"
        '<a:fontScheme name="OOTDFonts">'
        '<a:majorFont><a:latin typeface="Microsoft YaHei"/><a:ea typeface="Microsoft YaHei"/><a:cs typeface="Microsoft YaHei"/></a:majorFont>'
        '<a:minorFont><a:latin typeface="Microsoft YaHei"/><a:ea typeface="Microsoft YaHei"/><a:cs typeface="Microsoft YaHei"/></a:minorFont>'
        "</a:fontScheme>"
        '<a:fmtScheme name="OOTDFmt"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'
        '<a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>'
        '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
        '<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme>'
        "</a:themeElements></a:theme>"
    )

    master_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:cSld><p:spTree>'
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        "</p:spTree></p:cSld>"
        '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
        'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
        '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
        "</p:sldMaster>"
    )
    master_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>'
        "</Relationships>"
    )

    layout_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1">'
        '<p:cSld name="Blank"><p:spTree>'
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        "</p:spTree></p:cSld>"
        '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'
        "</p:sldLayout>"
    )
    layout_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
        "</Relationships>"
    )

    pres_sld_ids = []
    pres_rels = [
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>'
    ]
    ct_overrides = [
        '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
        '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>',
        '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>',
    ]

    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("_rels/.rels", root_rels.encode("utf-8"))
        zf.writestr("ppt/theme/theme1.xml", theme_xml.encode("utf-8"))
        zf.writestr("ppt/slideMasters/slideMaster1.xml", master_xml.encode("utf-8"))
        zf.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", master_rels.encode("utf-8"))
        zf.writestr("ppt/slideLayouts/slideLayout1.xml", layout_xml.encode("utf-8"))
        zf.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels", layout_rels.encode("utf-8"))

        seen_media: dict[Path, str] = {}
        for idx, spec in enumerate(slides, start=1):
            pres_rid = f"rId{idx + 1}"
            pres_sld_ids.append(f'<p:sldId id="{255 + idx}" r:id="{pres_rid}"/>')
            pres_rels.append(
                f'<Relationship Id="{pres_rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{idx}.xml"/>'
            )
            ct_overrides.append(
                f'<Override PartName="/ppt/slides/slide{idx}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
            )

            sld_xml, media_list = _render_slide_xml(spec)
            s_rels = [
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
            ]
            for rid, img_path in media_list:
                if img_path not in seen_media:
                    media_name = f"media/{img_path.name}"
                    seen_media[img_path] = media_name
                    zf.writestr(f"ppt/{media_name}", img_path.read_bytes())
                else:
                    media_name = seen_media[img_path]
                s_rels.append(
                    f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../{media_name}"/>'
                )

            zf.writestr(f"ppt/slides/slide{idx}.xml", sld_xml.encode("utf-8"))
            zf.writestr(
                f"ppt/slides/_rels/slide{idx}.xml.rels",
                (
                    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                    f"{''.join(s_rels)}</Relationships>"
                ).encode("utf-8"),
            )

        pres_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
            f'<p:sldIdLst>{"".join(pres_sld_ids)}</p:sldIdLst>'
            f'<p:sldSz cx="{SLIDE_W}" cy="{SLIDE_H}" type="screen16x9"/>'
            '<p:notesSz cx="6858000" cy="9144000"/>'
            "</p:presentation>"
        )
        zf.writestr("ppt/presentation.xml", pres_xml.encode("utf-8"))
        zf.writestr(
            "ppt/_rels/presentation.xml.rels",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                f"{''.join(pres_rels)}</Relationships>"
            ).encode("utf-8"),
        )
        ct_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-officedocument.presentationml.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Default Extension="png" ContentType="image/png"/>'
            f"{''.join(ct_overrides)}</Types>"
        )
        zf.writestr("[Content_Types].xml", ct_xml.encode("utf-8"))

    return out_path


def verify_pptx(pptx_path: Path) -> dict[str, Any]:
    """Verify ZIP readability, well-formed XML in every entry, and zero dangling slide relationships."""
    with zipfile.ZipFile(pptx_path, "r") as zf:
        names = set(zf.namelist())
        xml_checked = 0
        for name in names:
            if name.endswith(".xml") or name.endswith(".rels"):
                ET.fromstring(zf.read(name))
                xml_checked += 1

        slides = sorted(n for n in names if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
        media_links = 0
        for sp in slides:
            rel_name = sp.replace("ppt/slides/", "ppt/slides/_rels/") + ".rels"
            assert rel_name in names, f"Missing rels {rel_name}"
            rel_root = ET.fromstring(zf.read(rel_name))
            for rel in rel_root:
                tgt = rel.attrib.get("Target", "")
                if tgt.startswith("../"):
                    resolved = "ppt/" + tgt[3:]
                    assert resolved in names, f"Dangling target {resolved} in {rel_name}"
                    if "/media/" in resolved:
                        media_links += 1

    return {
        "slides": len(slides),
        "xml_checked": xml_checked,
        "media_links": media_links,
        "size_mb": round(pptx_path.stat().st_size / 1048576.0, 3),
    }


def main() -> None:
    out = build_pptx(OUT_PPTX)
    stats = verify_pptx(out)
    print("GENERATED PPTX:", out)
    print("VERIFY STATS:", stats)


if __name__ == "__main__":
    main()
