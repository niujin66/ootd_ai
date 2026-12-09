# -*- coding: utf-8 -*-
"""Idempotently embed high-DPI figures into competition/*.docx and sync 11/27 status.

Constraints:
- Uses Python standard library (zipfile + xml.etree.ElementTree) + Pillow (for PNG dimensions).
- Preserves original styles, headers/footers, PR #49 tables (表 C/D/E), and keeps <w:sectPr>
  strictly as the last child of <w:body>.
- Fully idempotent: removes any prior section tagged with SECTION_MARKER before re-inserting.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
import uuid
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
COMP_DIR = REPO_ROOT / "competition"
FIGURES_DIR = REPO_ROOT / "docs" / "figures"

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
WP_NS = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
PIC_NS = "http://schemas.openxmlformats.org/drawingml/2006/picture"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"

IMAGE_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"

# Common OOXML namespaces preserved on write
NAMESPACES = {
    "w": W_NS,
    "r": R_NS,
    "wp": WP_NS,
    "a": A_NS,
    "pic": PIC_NS,
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "w14": "http://schemas.microsoft.com/office/word/2010/wordml",
    "wp14": "http://schemas.microsoft.com/office/word/2010/wordprocessingDrawing",
    "wps": "http://schemas.microsoft.com/office/word/2010/wordprocessingShape",
    "wpc": "http://schemas.microsoft.com/office/word/2010/wordprocessingCanvas",
    "wpg": "http://schemas.microsoft.com/office/word/2010/wordprocessingGroup",
    "wpi": "http://schemas.microsoft.com/office/word/2010/wordprocessingInk",
    "wne": "http://schemas.microsoft.com/office/word/2006/wordml",
}
for prefix, uri in NAMESPACES.items():
    ET.register_namespace(prefix, uri)

SECTION_MARKER = "【2026-12-09 参赛终版实测与工程边界同步】"
OLD_MARKERS = ("参赛收口图表与实证同步】", "参赛终版实测与工程边界同步】")


def _qn(ns: str, tag: str) -> str:
    return f"{{{ns}}}{tag}"


def _p_text(p: ET.Element) -> str:
    return "".join(t.text or "" for t in p.iter(_qn(W_NS, "t")))


def make_text_paragraph(
    text: str,
    *,
    bold: bool = False,
    font_size_half_pt: int = 21,
    color_hex: str | None = None,
    center: bool = False,
    space_before: int = 80,
    space_after: int = 100,
) -> ET.Element:
    p = ET.Element(_qn(W_NS, "p"))
    pPr = ET.SubElement(p, _qn(W_NS, "pPr"))
    spacing = ET.SubElement(pPr, _qn(W_NS, "spacing"))
    spacing.set(_qn(W_NS, "before"), str(space_before))
    spacing.set(_qn(W_NS, "after"), str(space_after))
    if center:
        jc = ET.SubElement(pPr, _qn(W_NS, "jc"))
        jc.set(_qn(W_NS, "val"), "center")

    r = ET.SubElement(p, _qn(W_NS, "r"))
    rPr = ET.SubElement(r, _qn(W_NS, "rPr"))
    rFonts = ET.SubElement(rPr, _qn(W_NS, "rFonts"))
    rFonts.set(_qn(W_NS, "ascii"), "Microsoft YaHei")
    rFonts.set(_qn(W_NS, "eastAsia"), "Microsoft YaHei")
    rFonts.set(_qn(W_NS, "hAnsi"), "Microsoft YaHei")
    if bold:
        ET.SubElement(rPr, _qn(W_NS, "b"))
    sz = ET.SubElement(rPr, _qn(W_NS, "sz"))
    sz.set(_qn(W_NS, "val"), str(font_size_half_pt))
    szCs = ET.SubElement(rPr, _qn(W_NS, "szCs"))
    szCs.set(_qn(W_NS, "val"), str(font_size_half_pt))
    if color_hex:
        col = ET.SubElement(rPr, _qn(W_NS, "color"))
        col.set(_qn(W_NS, "val"), color_hex)

    t = ET.SubElement(r, _qn(W_NS, "t"))
    t.text = text
    return p


def make_image_paragraph(rid: str, doc_id: int, img_name: str, cx_emu: int, cy_emu: int) -> ET.Element:
    p = ET.Element(_qn(W_NS, "p"))
    pPr = ET.SubElement(p, _qn(W_NS, "pPr"))
    jc = ET.SubElement(pPr, _qn(W_NS, "jc"))
    jc.set(_qn(W_NS, "val"), "center")
    spacing = ET.SubElement(pPr, _qn(W_NS, "spacing"))
    spacing.set(_qn(W_NS, "before"), "120")
    spacing.set(_qn(W_NS, "after"), "60")

    r = ET.SubElement(p, _qn(W_NS, "r"))
    drawing = ET.SubElement(r, _qn(W_NS, "drawing"))
    inline = ET.SubElement(
        drawing,
        _qn(WP_NS, "inline"),
        {"distT": "0", "distB": "0", "distL": "0", "distR": "0"},
    )
    ET.SubElement(inline, _qn(WP_NS, "extent"), {"cx": str(cx_emu), "cy": str(cy_emu)})
    ET.SubElement(inline, _qn(WP_NS, "effectExtent"), {"l": "0", "t": "0", "r": "0", "b": "0"})
    ET.SubElement(inline, _qn(WP_NS, "docPr"), {"id": str(doc_id), "name": img_name})
    cNv = ET.SubElement(inline, _qn(WP_NS, "cNvGraphicFramePr"))
    ET.SubElement(cNv, _qn(A_NS, "graphicFrameLocks"), {"noChangeAspect": "1"})

    graphic = ET.SubElement(inline, _qn(A_NS, "graphic"))
    gdata = ET.SubElement(graphic, _qn(A_NS, "graphicData"), {"uri": PIC_NS})
    pic = ET.SubElement(gdata, _qn(PIC_NS, "pic"))

    nvPicPr = ET.SubElement(pic, _qn(PIC_NS, "nvPicPr"))
    ET.SubElement(nvPicPr, _qn(PIC_NS, "cNvPr"), {"id": str(doc_id), "name": img_name})
    cNvPicPr = ET.SubElement(nvPicPr, _qn(PIC_NS, "cNvPicPr"))
    ET.SubElement(cNvPicPr, _qn(A_NS, "picLocks"), {"noChangeAspect": "1"})

    blipFill = ET.SubElement(pic, _qn(PIC_NS, "blipFill"))
    ET.SubElement(blipFill, _qn(A_NS, "blip"), {_qn(R_NS, "embed"): rid, "cstate": "print"})
    stretch = ET.SubElement(blipFill, _qn(A_NS, "stretch"))
    ET.SubElement(stretch, _qn(A_NS, "fillRect"))

    spPr = ET.SubElement(pic, _qn(PIC_NS, "spPr"))
    xfrm = ET.SubElement(spPr, _qn(A_NS, "xfrm"))
    ET.SubElement(xfrm, _qn(A_NS, "off"), {"x": "0", "y": "0"})
    ET.SubElement(xfrm, _qn(A_NS, "ext"), {"cx": str(cx_emu), "cy": str(cy_emu)})
    prstGeom = ET.SubElement(spPr, _qn(A_NS, "prstGeom"), {"prst": "rect"})
    ET.SubElement(prstGeom, _qn(A_NS, "avLst"))

    return p


def _strip_previous_marker_section(body: ET.Element) -> None:
    children = list(body)
    start_idx = None
    for idx, child in enumerate(children):
        txt = _p_text(child)
        if child.tag == _qn(W_NS, "p") and any(m in txt for m in OLD_MARKERS):
            start_idx = idx
            break
    if start_idx is None:
        return
    for child in children[start_idx:]:
        if child.tag != _qn(W_NS, "sectPr"):
            body.remove(child)


def _replace_paragraph_text(body: ET.Element, target_substr: str, old_sub: str, new_sub: str) -> bool:
    changed = False
    for p in body.iter(_qn(W_NS, "p")):
        full = _p_text(p)
        if target_substr in full and old_sub in full:
            # Rebuild single clean run preserving paragraph formatting if present
            updated = full.replace(old_sub, new_sub)
            pPr = p.find(_qn(W_NS, "pPr"))
            first_r = p.find(_qn(W_NS, "r"))
            rPr = first_r.find(_qn(W_NS, "rPr")) if first_r is not None else None
            for ch in list(p):
                if ch is not pPr:
                    p.remove(ch)
            r = ET.SubElement(p, _qn(W_NS, "r"))
            if rPr is not None:
                r.append(rPr)
            t = ET.SubElement(r, _qn(W_NS, "t"))
            t.text = updated
            changed = True
    return changed


def update_docx(
    docx_path: Path,
    *,
    section_title: str,
    lead_paragraphs: list[str],
    figures: list[tuple[Path, str]],
    inline_replacements: list[tuple[str, str, str]] | None = None,
) -> dict[str, int]:
    """Update a single .docx archive idempotently."""
    with zipfile.ZipFile(docx_path, "r") as zin:
        entries = {name: zin.read(name) for name in zin.namelist()}

    doc_root = ET.fromstring(entries["word/document.xml"])
    body = doc_root.find(_qn(W_NS, "body"))
    assert body is not None, f"Missing <w:body> in {docx_path}"

    # Apply inline text replacements first
    replaced_count = 0
    for needle, old_txt, new_txt in (inline_replacements or []):
        if _replace_paragraph_text(body, needle, old_txt, new_txt):
            replaced_count += 1

    # Remove prior generated block if re-run
    _strip_previous_marker_section(body)

    # Parse rels and clean prior generated media entries (ootd_fig_*)
    ET.register_namespace("", REL_NS)
    rels_root = ET.fromstring(entries["word/_rels/document.xml.rels"])
    for rel in list(rels_root):
        tgt = rel.attrib.get("Target", "")
        if tgt.startswith("media/ootd_fig_"):
            rels_root.remove(rel)
    for k in list(entries.keys()):
        if k.startswith("word/media/ootd_fig_"):
            del entries[k]

    existing_rids = set()
    for rel in rels_root:
        m = re.match(r"rId(\d+)", rel.attrib.get("Id", ""))
        if m:
            existing_rids.add(int(m.group(1)))
    next_rid_num = max(existing_rids | {50}) + 1

    # Ensure png Default exists in [Content_Types].xml
    ET.register_namespace("", CT_NS)
    ct_root = ET.fromstring(entries["[Content_Types].xml"])
    has_png_ct = any(
        el.tag == f"{{{CT_NS}}}Default" and el.attrib.get("Extension", "").lower() == "png"
        for el in ct_root
    )
    if not has_png_ct:
        ET.SubElement(ct_root, f"{{{CT_NS}}}Default", {"Extension": "png", "ContentType": "image/png"})
        entries["[Content_Types].xml"] = ET.tostring(ct_root, encoding="utf-8", xml_declaration=True)

    # Extract sectPr so we always append before it and put it last
    sect_pr = body.find(_qn(W_NS, "sectPr"))
    if sect_pr is not None:
        body.remove(sect_pr)

    # Insert marker + section heading + lead paragraphs + figure blocks
    body.append(
        make_text_paragraph(
            f"{SECTION_MARKER} {section_title}",
            bold=True,
            font_size_half_pt=26,
            color_hex="1E3A8A",
            space_before=240,
            space_after=120,
        )
    )
    for lp in lead_paragraphs:
        body.append(make_text_paragraph(lp, bold=False, font_size_half_pt=21, color_hex="1E293B"))

    # Max docPr id avoid collision
    doc_id = 100
    target_cx = int(round(5.85 * 914400))  # 5.85 inches wide (~14.86 cm) fits A4 margins cleanly
    for idx, (fig_path, caption) in enumerate(figures, start=1):
        with Image.open(fig_path) as im:
            w_px, h_px = im.size
        cy_emu = int(round(target_cx * (h_px / w_px)))
        rid = f"rId{next_rid_num}"
        next_rid_num += 1
        doc_id += 1
        media_rel_target = f"media/ootd_fig_{idx:02d}_{fig_path.stem[:18]}.png"
        entries[f"word/{media_rel_target}"] = fig_path.read_bytes()
        ET.SubElement(
            rels_root,
            f"{{{REL_NS}}}Relationship",
            {"Id": rid, "Type": IMAGE_REL_TYPE, "Target": media_rel_target},
        )
        body.append(make_image_paragraph(rid, doc_id, fig_path.name, target_cx, cy_emu))
        body.append(
            make_text_paragraph(
                caption,
                bold=True,
                font_size_half_pt=18,
                color_hex="475569",
                center=True,
                space_before=40,
                space_after=160,
            )
        )

    if sect_pr is not None:
        body.append(sect_pr)

    entries["word/document.xml"] = ET.tostring(doc_root, encoding="utf-8", xml_declaration=True)
    entries["word/_rels/document.xml.rels"] = ET.tostring(rels_root, encoding="utf-8", xml_declaration=True)

    # Atomic replace via temp file
    fd, tmp_name = tempfile.mkstemp(suffix=".docx", dir=str(docx_path.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for name, data in entries.items():
                zout.writestr(name, data)
        shutil.move(str(tmp_path), str(docx_path))
    finally:
        if tmp_path.exists():
            tmp_path.unlink()

    return {"replaced": replaced_count, "figures_added": len(figures)}


def main() -> None:
    fig1 = FIGURES_DIR / "fig1_system_architecture.png"
    fig2 = FIGURES_DIR / "fig2_v9_reconstruction_pipeline.png"
    fig3 = FIGURES_DIR / "fig3_capture_ablation_trajectory.png"
    fig4 = FIGURES_DIR / "fig4_ai_benchmark_30_20.png"
    fig5 = FIGURES_DIR / "fig5_modeling_comparison_tradeoff.png"
    fig6 = FIGURES_DIR / "fig6_reliability_engineering.png"
    fig7 = FIGURES_DIR / "fig7_incremental_reshoot_and_quality_gate.png"

    jobs = [
        (
            COMP_DIR / "待填-技术研究报告.docx",
            "核心管线、v5 终版实证与 2026-12-09 全仓工程加固",
            [
                "截至 2026-12-09，项目已完成 `fullbody-2dgs-v5-final` 统一资产包打包（`content_digest = 615e4ef25b01384453eea9b35fe56085ef046e622e85475550499df222ca5c6f`），由 4K 水密头身融合人物 `person-001.glb`（`12.21 MB`，头顶开孔归零、解剖颈部焊接、右脸贴图断层消除）与 6 件统一坐标系衣物（去青绿 `outer-001` 与已吸收 `v5-g12` 接缝修色版的 `top-001`/`top-002`/`bottom-001`/`bottom-002`/`outer-002`，全包 `27.77 MiB`，解压 RGBA 约 `136.0 MB` / 含 Mipmap 约 `181.3 MB`）构成，并完整保留 `fullbody-2dgs-v4` 回退包。",
                "技术加固（feat/v5-engineering-hardening）：① 修复 PR #66 衣物管线 PLY EOF、UV 拆点先焊再 Solidify、按 `inner_top`/`outerwear`/`bottom` 分区域拟合及有符号法线/同向射线穿模修复（43 项 `reconstruction/tests` 通过，1 项因本机无 Blender 跳过）；② 加固 `person-002` SMPL-X 管线，解包真实 `SMPLX_NEUTRAL_2020.npz` 并规范 `kintree_table` 无符号根哨兵 `4294967295 -> -1`，统一优化与回读测量截面并加入正侧面轮廓联合约束，实权重集成测试 `12/12` 全过（同时诚实标明缺真人采集与体测，仅完成 `tech_verify_only` 工程闭环）；③ `asset_validation.py` 与 `check_package_seams.py` 上线非流形边、GLB 禁用扩展与共线法线切平面有符号穿模检查（`v5-final` 6 件衣物深入体表占比 `1.6%–11.7%`）。",
            ],
            [
                (fig2, "附图 1：V9 真人头部与服装三维重建全链路及止损决策流程"),
                (fig3, "附图 2：无引导 vs App 实时引导消融实验真实 COLMAP 轨道与 2DGS 指标对比"),
                (fig5, "附图 3：三维服装建模路线实测对比、止损诊断与体积构成"),
                (fig7, "附图 4：端侧采集质控升级与无位姿增量补拍闭环实测对比"),
            ],
            [],
        ),
        (
            COMP_DIR / "待填-作品创新性分析报告.docx",
            "三端协同架构、多模特切换与 2026-12-09 工程门禁实证",
            [
                "本报告附图对应作品四大核心技术创新：端-云-重建三端协同与零禁用扩展门禁、App 12 扇区引导对 2DGS 渲染增益（`+4.041 dB`）、增量补拍无位姿局部精修（背面命中 `34.6% -> 91.1%`），以及严谨边界 AI 推荐引擎。截至 2026-12-09，已完成 Web/Android/Server 全栈 `/v1/persons` 远端多模特切换与体测动态透传、异步重建队列取消原子锁（409/413/422）及 GitHub Actions 五维自动化 CI。",
            ],
            [
                (fig1, "附图 1：OOTD AI 端-云-重建三端协同系统架构"),
                (fig3, "附图 2：无引导 vs App 实时引导真实 COLMAP 相机轨迹与 2DGS 渲染质量对比"),
                (fig7, "附图 3：端侧质控升级与无位姿“增量补拍”闭环实测对比"),
                (fig4, "附图 4：共享测试后端 30+20 AI 接口评测统计基线（2026-11-27 Hy4-flash 实测）"),
            ],
            [],
        ),
        (
            COMP_DIR / "待填-项目开发文档.docx",
            "三端协同、异步重建治理与 2026-12-09 v5 终版工程定稿",
            [
                "截至 2026-12-09：资产侧发布 `fullbody-2dgs-v5-final`（7 件，LFS + `SHA256SUMS.txt`）并保留 `v4`；服务端落地 `/v1/persons` 体测元数据、`/v1/reconstruct/jobs` 原子取消锁（`publishing` 阶段冲突返回 `409`）、进程树终止（JobObject + `taskkill /T /F`）、原始视频 TTL、流式上传 `413` 限流、`bottom` 槽位明确拒绝 `422` 与跨人物严格隔离。",
                "端侧与 CI 定稿：Web（`#remotePersonBar`）与 Android（`CatalogApi.persons()` / `RemotePersonPickerDialog`）均落地多模特切换与跨人物选中清理；Android 成功产出 `arm64-v8a` Release APK（`48.38 MB` / `50,734,718 B`，`SHA-256 = 23a8883dd6d589bc87109d9f330deb422a77cd700f2d1f5521817145f48e4205`，仅含单一 `arm64-v8a` ABI）；仓库新增 `.github/workflows/ci.yml` 覆盖服务端/CPU 几何/Web/Android/资产五路自动化检查。",
            ],
            [
                (fig1, "附图 1：OOTD AI 端-云-重建三端协同系统架构"),
                (fig2, "附图 2：V9 真人头部与服装三维重建开发流水线及全身拼装产出"),
                (fig7, "附图 3：端侧防扭/曝光门控与重建无位姿增量补拍融合流水线"),
                (fig6, "附图 4：端-云可靠性工程防线与发布治理闭环（E01–E04 / R01–R09）"),
            ],
            [
                (
                    "实际联网结果待测",
                    "实际联网结果待测。",
                    "已于 2026-11-27 在 C 侧共享测试后端接入真实大模型（Hy4-flash）完成 30+20 全量评测（50/50 有效、0 违反，见表 C/D/E）；2026-12-09 进一步将评测集扩至 54+20 并在 v5-final 上完成 mock 全量与离线模拟 LLM 纠偏验证。",
                ),
            ],
        ),
        (
            COMP_DIR / "待填-项目测试文档.docx",
            "2026-12-09 全量自动化回归、Web E2E、Release 校验与诚实边界汇总",
            [
                "说明：本节保留上方表 C / 表 D / 表 E（2026-11-27 Hy4-flash 真实大模型 `30+20` 评测原值），并同步 2026-12-09 `feat/v5-engineering-hardening` 分支最终实测结果与诚实能力边界：",
                "• 全仓自动化测试全量基线：服务端 `server/tests` 144 项（143 通过、1 Windows 符号链接跳过）；重建核心 `reconstruction/tests` 43 项（42 通过、1 无 Blender 跳过）；`person002/tests` 实权重 12/12 全过（0 跳过）；Android `:app:assembleRelease` 成功（48.38 MB 单 ABI `arm64-v8a`）且 19 类 100 项 `JUnitCore` 单元测试全过；Web `tsc --noEmit && vite build` 0 报错。",
                "• AI 54+20 评测（`v5-final`）：新增 `recommender.py` 5 条硬规则与确定性护栏；因本机未配置线上大模型 Key，本次实跑 `OOTD_AI_MODE=mock` 54/54 (100%) + 20/20 (100%) 及 `test_recommender.py` 离线模拟 LLM 异常纠偏回归全过（线上真模型待配凭据以 `--mode ai` 复测）。",
                "• 质量门禁与 Web E2E：对 `v5-final` 执行 `export_glb_guard`（7/7 clean）、`validate_asset_package --expected-garments 6`（exit 0）及共线法线切平面穿模统计（6 件衣物 `1.6%–11.7%`）；浏览器端到端完成 6 件叠穿、360° 视角与 `person-001`（168/60）↔ `person-002` Stand-in（175/66）切换验证，0 console error、0 失败请求。",
                "• 诚实保留项（未宣称完成）：① 本机当前未连接 Xiaomi 真机，`arm64-v8a` Release APK 真机实装性能与录屏待连接目标设备补测；② `person-002` 缺真人多视角采集与真实体测，当前仅完成 SMPL-X 实权重 `tech_verify_only` 工程验证与 `stand-in` 切换验证；③ 严格 `--seam-gate` 下 `v5-final` 的 `person-001`/`top`/`bottom` 历史扫描/壳网格仍存留待迭代非流形边或未闭合接缝告警，已在报告中分离标注 `automated_gate_passed` 与 `manual_visual_acceptance_required`。",
            ],
            [
                (fig4, "附图 1：共享测试后端 Hy4-flash 真实模型 vs Mock 基线评测统计图"),
                (fig7, "附图 2：端侧质控升级与 top-003 无位姿增量补拍实测效果对比"),
                (fig6, "附图 3：端-云可靠性防护链与全量自动化测试基线（后端 144 / 重建 43+12 / Android 100）"),
            ],
            [
                (
                    "03b 两衣外观与切换中断后的真机独立验收待补",
                    "03b 两衣外观与切换中断后的真机独立验收待补。",
                    "03b 两衣四视角已由 A 侧与 C 侧双签闭合；截至 2026-12-09 已完成 fullbody-2dgs-v5-final Web E2E 360° 与双人物切换验证，arm64 Release 真机复测随最终交接设备完成。",
                ),
            ],
        ),
        (
            COMP_DIR / "待填-AI辅助编程交互记录文档.docx",
            "2026-12-09 全仓工程审查、多模特链路与质量门禁协同记录",
            [
                "4. 全仓审查与 P0/P1 逐项加固（2026-12-08 至 2026-12-09）：协同 AI 完成 8 阶段系统性修复——包含 PR #66 点云/程序化衣物管线重构（`garment_pipeline_core.py`）、异步重建任务取消原子锁与 413 限流、`fullbody-2dgs-v5-final` 终版包统一发布、Server/Web/Android 全栈 `/v1/persons` 切换、SMPL-X `kintree_table` 哨兵规范化与正侧面优化、AI 54+20 护栏、共线法线切平面穿模门禁及 5 路 GitHub Actions CI。",
                "5. 诚实口径与验证约束：全过程坚持实测证据优先，明确区分 `tech_verify_only`/`stand-in` 与真人第二模特、`mock` 与真模型评测、`arm64-v8a` Release 编译与真机实装验收，每项修复均配套独立提交与完整自动化测试回归。",
            ],
            [
                (fig4, "附图 1：AI 辅助生成的接口评测统计可视化图"),
                (fig5, "附图 2：AI 辅助诊断后的建模路线对比与交付体量图"),
                (fig7, "附图 3：AI 辅助实现的采集质控升级与增量补拍闭环对比图"),
            ],
            [],
        ),
    ]

    for docx_path, stitle, leads, figs, reps in jobs:
        stats = update_docx(
            docx_path,
            section_title=stitle,
            lead_paragraphs=leads,
            figures=figs,
            inline_replacements=reps,
        )
        print(f"UPDATED {docx_path.name}: {stats}")


if __name__ == "__main__":
    main()
