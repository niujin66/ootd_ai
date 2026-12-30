import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  applyCellEdit,
  collectSizeColumns,
  hasSizeChartDiff,
  safeParseSizeChartJson,
  validateDimensionValue,
  validateSizeChart,
} from "../src/sizeChartEditor.ts";

describe("sizeChartEditor (V2.3.4 data reliability)", () => {
  it("treats empty strings as empty (never coerces to 0)", () => {
    const r = validateDimensionValue("chest_cm", "");
    assert.equal(r.kind, "empty");
    const rSpace = validateDimensionValue("waist_cm", "   ");
    assert.equal(rSpace.kind, "empty");

    const base = { M: { chest_cm: 104, shoulder_cm: 46, length_cm: 68 } };
    const edited = applyCellEdit(base, "M", "shoulder_cm", "");
    assert.equal(edited.ok, true);
    assert.equal(edited.kind, "empty");
    assert.equal("shoulder_cm" in edited.chart.M, false);
    assert.equal(edited.chart.M.chest_cm, 104);
    // Original chart is never mutated
    assert.equal(base.M.shoulder_cm, 46);
  });

  it("rejects zero, negative, non-numeric, and out-of-range measurements", () => {
    assert.equal(validateDimensionValue("chest_cm", "0").kind, "error");
    assert.equal(validateDimensionValue("chest_cm", "-12").kind, "error");
    assert.equal(validateDimensionValue("waist_cm", "abc").kind, "error");
    assert.equal(validateDimensionValue("chest_cm", "25").kind, "error");
    assert.equal(validateDimensionValue("chest_cm", "250").kind, "error");
    assert.equal(validateDimensionValue("shoulder_cm", "99").kind, "error");
    assert.equal(validateDimensionValue("sleeve_cm", "5").kind, "error");

    const base = { M: { chest_cm: 104 } };
    const badZero = applyCellEdit(base, "M", "chest_cm", "0");
    assert.equal(badZero.ok, false);
    assert.equal(badZero.chart.M.chest_cm, 104);
  });

  it("normalizes decimal precision to 0.1 cm", () => {
    const res = validateDimensionValue("length_cm", "68.56");
    assert.deepEqual(res, { kind: "ok", value: 68.6 });
    const res2 = applyCellEdit({ S: { chest_cm: 90 } }, "S", "chest_cm", "91.24");
    assert.equal(res2.ok, true);
    assert.equal(res2.chart.S.chest_cm, 91.2);
  });

  it("preserves heterogeneous fields across different sizes", () => {
    const hetero = {
      S: { chest_cm: 98, length_cm: 65 },
      M: { chest_cm: 104, shoulder_cm: 46, length_cm: 68, sleeve_cm: 60 },
      L: { chest_cm: 110, length_cm: 70 },
    };
    const cols = collectSizeColumns(hetero);
    assert.deepEqual(cols, ["chest_cm", "length_cm", "shoulder_cm", "sleeve_cm"]);
    const updated = applyCellEdit(hetero, "S", "chest_cm", "99");
    assert.equal(updated.ok, true);
    assert.equal("shoulder_cm" in updated.chart.S, false);
    assert.equal("sleeve_cm" in updated.chart.S, false);
    assert.equal(updated.chart.M.sleeve_cm, 60);
  });

  it("safely handles invalid JSON, booleans, arrays, and recovers cleanly", () => {
    assert.equal(safeParseSizeChartJson("{broken").ok, false);
    assert.equal(safeParseSizeChartJson("[]").ok, false);
    assert.equal(safeParseSizeChartJson('{"M": 100}').ok, false);
    assert.equal(safeParseSizeChartJson('{"M":{"chest_cm":0}}').ok, false);
    assert.equal(safeParseSizeChartJson('{"M":{"chest_cm":true}}').ok, false);
    assert.equal(safeParseSizeChartJson('{"M":{"chest_cm":-5}}').ok, false);
    assert.deepEqual(safeParseSizeChartJson(""), { ok: true, chart: {} });

    const valid = safeParseSizeChartJson('{"M":{"chest_cm":108.46,"waist_cm":""}}');
    assert.equal(valid.ok, true);
    if (valid.ok) {
      assert.deepEqual(valid.chart, { M: { chest_cm: 108.5 } });
    }
  });

  it("blocks saving invalid or empty charts when required and detects diffs", () => {
    const emptyCheck = validateSizeChart({}, { requireNonEmpty: true });
    assert.equal(emptyCheck.ok, false);

    const dirtyCheck = validateSizeChart({ M: { chest_cm: 0, waist_cm: 80 } });
    assert.equal(dirtyCheck.ok, false);
    assert.equal(Boolean(dirtyCheck.cellErrors["M::chest_cm"]), true);

    assert.equal(
      hasSizeChartDiff({ M: { chest_cm: 104 } }, { M: { chest_cm: 104.0 } }),
      false,
    );
    assert.equal(
      hasSizeChartDiff({ M: { chest_cm: 104 } }, { M: { chest_cm: 105 } }),
      true,
    );
  });
});
