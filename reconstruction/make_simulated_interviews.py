# -*- coding: utf-8 -*-
"""生成 10 份「模拟访谈」记录（A-5）。

用途：真实店主普遍拒访（6 家触达 0 家有效），用**明确标注的模拟样本**支撑：
  1) 汇总脚本的端到端演示；
  2) 报告里的"情景假设/敏感度分析"（不是证据）。

每份记录都带 `simulated: true` 与 `simulation_basis`（假设依据），
页眉由 analyze_merchant_interviews.py --label SIMULATED 强制打标。

用法：python reconstruction/make_simulated_interviews.py
"""
from __future__ import annotations

import json
from pathlib import Path

OUT = Path("docs/v2-ecommerce/interviews/simulated")

COMMON = dict(simulated=True, date="2026-12-29", consent="simulated_no_consent_needed")

SHOPS = [
    dict(shop_code="模拟店 #A（女装快时尚）", channel="淘宝女装小店",
         basis="女装快时尚：周上新 2–3 款、客单 100–200、退货以尺码为主（行业常见区间 20%–35%）",
         category="女装连衣裙 / 上衣", avg_price_cny=139, monthly_new_skus=10,
         hours=3.0, cny=260, note="模特+拍摄+修图+详情页",
         return_rate=25, reasons=["尺码不合身", "色差", "版型与预期不符"],
         praise="能按身高体重看上身效果，比看模特图直观",
         blocker="担心身材不还原，反而误导买家",
         tier="C", pricing_note="单件 2–5 元可接受，按上新量打包更好",
         metrics=["退货率", "试穿转化率"], pilot=True,
         verbatim="退货里尺码占一半，客服一天到晚在回穿什么码。"),
    dict(shop_code="模拟店 #B（校园文创定制）", channel="校园文创 / 班服定制",
         basis="校园定制：小批量多批次、客单 60–120、上新靠设计改稿+平铺拍（退货率 5%–10%）",
         category="班服 / 文创 T 恤", avg_price_cny=79, monthly_new_skus=4,
         hours=2.0, cny=150, note="设计改稿 + 平铺拍摄",
         return_rate=8, reasons=["尺码不合身", "印花位置与预期不符"],
         praise="班级统一订购时能先看效果，减少来回沟通",
         blocker="定制图案在 3D 上会不会变形",
         tier="B", pricing_note="单件 5–10 元，按班级批量谈",
         metrics=["咨询转化率"], pilot=True,
         verbatim="我们最怕印出来和图片不一样，先看 3D 能省很多解释。"),
    dict(shop_code="模拟店 #C（大码女装）", channel="淘宝大码女装",
         basis="大码女装：尺码焦虑最重、退货率常高于均值（25%–40%）、客单 120–220",
         category="大码连衣裙 / 阔腿裤", avg_price_cny=169, monthly_new_skus=8,
         hours=3.5, cny=320, note="大码模特难找，拍摄周期长",
         return_rate=32, reasons=["尺码不合身", "版型显胖", "面料厚薄不符"],
         praise="能看到 160 斤穿上的效果会很有说服力",
         blocker="体型不真实的话，退货更多",
         tier="C", pricing_note="按件 3 元左右，量大再谈",
         metrics=["退货率", "客服咨询量"], pilot=True,
         verbatim="大码买家最怕穿上显胖，图片根本看不出来。"),
    dict(shop_code="模拟店 #D（男装通勤）", channel="天猫男装",
         basis="男装通勤：客单 200–400、上新少而精、退货率低（8%–15%）但极看重版型",
         category="衬衫 / 西裤", avg_price_cny=289, monthly_new_skus=5,
         hours=5.0, cny=600, note="外景+模特，一套图反复用",
         return_rate=12, reasons=["尺码不合身", "版型偏紧", "色差"],
         praise="能看肩宽和衣长的比例，比尺码表直观",
         blocker="深色面料细节糊、看不出质感",
         tier="B", pricing_note="单件 5–10 元，按年框谈",
         metrics=["转化率", "客单价"], pilot=False,
         verbatim="我们退货不多，但客户对版型很挑，图不真实就白拍。"),
    dict(shop_code="模拟店 #E（工装牛仔裤）", channel="淘宝工装店",
         basis="工装/牛仔：版型敏感、裤长与裆深咨询多、退货率 15%–25%",
         category="直筒牛仔 / 工装裤", avg_price_cny=199, monthly_new_skus=6,
         hours=4.0, cny=380, note="平铺+上身各一套",
         return_rate=20, reasons=["尺码不合身", "裤长偏短", "色差"],
         praise="能看裤长落在哪，减少改裤脚咨询",
         blocker="裤子的垂感和硬挺度拍不出来",
         tier="C", pricing_note="按件 3–5 元",
         metrics=["退货率"], pilot=True,
         verbatim="十条退货里三条是裤长，客户量不准。"),
    dict(shop_code="模拟店 #F（JK / 汉服）", channel="淘宝小众设计",
         basis="小众制服/汉服：客单高（300–600）、版型要求严、退货率 15%–25% 且多为版型争议",
         category="JK 制服 / 改良汉服", avg_price_cny=459, monthly_new_skus=3,
         hours=6.0, cny=900, note="外景+细节特写，一套图成本最高",
         return_rate=18, reasons=["版型与预期不符", "尺码不合身", "细节做工"],
         praise="能看裙长和腰线的相对位置",
         blocker="形制细节经不起放大看",
         tier="A", pricing_note="单件 10 元以上也能接受，一年只上几次新",
         metrics=["收藏量", "转化率"], pilot=False,
         verbatim="我们卖的是形制，图不精细客户一眼就看出来。"),
    dict(shop_code="模拟店 #G（运动瑜伽服）", channel="淘宝运动店",
         basis="运动服：弹力面料尺码容错高、退货率相对低（10%–18%）、更关心显瘦与版型",
         category="瑜伽裤 / 运动上衣", avg_price_cny=159, monthly_new_skus=7,
         hours=2.5, cny=280, note="室内棚拍+模特动作",
         return_rate=14, reasons=["尺码不合身", "色差", "面料手感不符"],
         praise="能看贴合度和长度",
         blocker="运动姿态下会不会穿模、拉扯",
         tier="C", pricing_note="单件 2–5 元",
         metrics=["转化率"], pilot=True,
         verbatim="瑜伽服看的是贴身效果，静态图不太够。"),
    dict(shop_code="模拟店 #H（轻奢真丝）", channel="天猫轻奢",
         basis="轻奢真丝：客单高（600–1200）、上新慢、退货率低但单件损失大（6%–12%）",
         category="真丝衬衫 / 连衣裙", avg_price_cny=899, monthly_new_skus=2,
         hours=8.0, cny=1500, note="专业摄影+模特+后期，周期一周",
         return_rate=9, reasons=["色差", "面料手感不符", "尺码不合身"],
         praise="能提前看垂坠感会更敢下单",
         blocker="光泽和质感完全做不出来就不如不拍",
         tier="B", pricing_note="单件 10 元以内可接受，退货一单就回本",
         metrics=["客单价", "退货损失"], pilot=False,
         verbatim="我们一单退货的物流和折旧，够付你们一年。"),
    dict(shop_code="模拟店 #I（抖音直播店）", channel="抖音小店 / 直播",
         basis="直播带货：冲动下单、退货率高（30%–45%）、最看重即时转化与停留时长",
         category="女装直播款", avg_price_cny=99, monthly_new_skus=20,
         hours=1.0, cny=80, note="主播现场穿，几乎不拍图",
         return_rate=38, reasons=["尺码不合身", "与直播效果不符", "冲动下单"],
         praise="直播间能直接挂 3D 让观众自己转，停留会涨",
         blocker="加载慢一点观众就划走了",
         tier="D", pricing_note="超过 2 元一件就难谈，除非能证明降退货",
         metrics=["停留时长", "转化率"], pilot=False,
         verbatim="我们退货四成，但只要能降五个点，多少钱都值。"),
    dict(shop_code="模拟店 #J（拼多多白牌）", channel="拼多多白牌",
         basis="低价白牌：客单 30–80、价格极敏感、退货率 10%–20% 但利润薄",
         category="基础 T 恤 / 家居服", avg_price_cny=49, monthly_new_skus=15,
         hours=1.5, cny=90, note="档口拿图+简单修",
         return_rate=15, reasons=["尺码不合身", "面料薄", "色差"],
         praise="有 3D 能少点仅退款",
         blocker="我们连详情页都懒得做，太复杂用不起来",
         tier="D", pricing_note="一件几毛钱才考虑，最好免费换流量",
         metrics=["仅退款率", "动销"], pilot=False,
         verbatim="我们利润一件不到十块，工具比衣服贵就不做。"),
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for i, s in enumerate(SHOPS, 1):
        rec = dict(COMMON)
        rec.update(
            shop_code=s["shop_code"], simulation_basis=s["basis"], channel=s["channel"],
            category=s["category"], avg_price_cny=s["avg_price_cny"],
            monthly_new_skus=s["monthly_new_skus"],
            new_sku_cost=dict(hours=s["hours"], cny=s["cny"], note=s["note"]),
            return_rate_pct=s["return_rate"], return_reasons=s["reasons"],
            demo_feedback=dict(praise=s["praise"], blocker=s["blocker"]),
            pricing_tier=s["tier"], pricing_note=s["pricing_note"],
            metrics_interest=s["metrics"], willing_to_pilot=s["pilot"],
            verbatim=s["verbatim"],
        )
        p = OUT / ("merchant-sim-%02d.json" % i)
        p.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("生成 %d 份模拟记录 -> %s" % (len(SHOPS), OUT))


if __name__ == "__main__":
    main()