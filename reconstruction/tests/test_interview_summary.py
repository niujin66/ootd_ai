# -*- coding: utf-8 -*-
"""小店主访谈汇总脚本的单元测试（A-5）。

覆盖：
  1. 样例数据聚合的字段与排序；
  2. 未填写记录（date 为空）被跳过；
  3. BOM 编码的 JSON 能读；
  4. 无记录时返回非零并给出提示。
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

RECON = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RECON))

import analyze_merchant_interviews as ami  # noqa: E402


class TestSummarize(unittest.TestCase):
    def test_sample_aggregates(self):
        s = ami.summarize(ami.SAMPLE)
        self.assertEqual(s["shops"], 3)
        self.assertEqual(s["new_sku_hours"]["median"], 4.0)
        self.assertEqual(s["new_sku_cost_cny"]["median"], 320)
        self.assertEqual(s["return_rate_pct"]["median"], 12)
        self.assertEqual(dict(s["return_reasons_top"])["尺码不合身"], 3)
        self.assertEqual(s["pricing_tiers"]["B"], 2)
        self.assertEqual((s["pilot_yes"], s["pilot_total"]), (2, 3))

    def test_render_marks_demo(self):
        md = ami.render_md(ami.summarize(ami.SAMPLE), ami.SAMPLE, demo=True)
        self.assertIn("SAMPLE", md)
        self.assertIn("非真实访谈", md)
        self.assertIn("不可", md)

    def test_render_forces_label(self):
        md = ami.render_md(ami.summarize(ami.SAMPLE), ami.SAMPLE, demo=False, label="SIMULATED")
        self.assertIn("SIMULATED", md)
        self.assertIn("非真实访谈", md)

    def test_simulated_flag_in_record_triggers_banner(self):
        rows = [dict(ami.SAMPLE[0]) | {"simulated": True}]
        md = ami.render_md(ami.summarize(rows), rows, demo=False)
        self.assertIn("非真实访谈", md)


class TestLoadRecords(unittest.TestCase):
    def _write(self, d: Path, name: str, payload: dict, bom: bool = False):
        text = json.dumps(payload, ensure_ascii=False)
        data = ("\ufeff" if bom else "") + text
        (d / name).write_text(data, encoding="utf-8")

    def test_skips_unfilled(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            self._write(d, "a.json", dict(ami.SAMPLE[0]) | {"date": ""})
            self._write(d, "b.json", ami.SAMPLE[1])
            rows = ami.load_records(d)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["shop_code"], "店 #S2")

    def test_reads_bom_json(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            self._write(d, "c.json", ami.SAMPLE[2], bom=True)
            rows = ami.load_records(d)
            self.assertEqual(len(rows), 1)

    def test_empty_dir_returns_empty(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(ami.load_records(Path(td)), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)