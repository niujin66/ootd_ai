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
  it("treats empty strings, null, and undefined as empty (never coerces to 0)", () => {
    assert.equal(validateDimensionValue("chest_cm", "").kind, "empty");
    assert.equal(validateDimensionValue("waist_cm", "   ").kind, "empty");
    assert.equal(validateDimensionValue("chest_cm", null).kind, "empty");
    assert.equal(validateDimensionValue("chest_cm", undefined).kind, "empty");

    const base = { M: { chest_cm: 104, shoulder_cm: 46, length_cm: 68 } };
    const edited = applyCellEdit(base, "M", "shoulder_cm", "");
    assert.equal(edited.ok, true);
    assert.equal(edited.kind, "empty");
    assert.equal("shoulder_cm" in edited.chart.M, false);
    assert.equal(edited.chart.M.chest_cm, 104);
    assert.equal(base.M.shoulder_cm, 46);
  });

  it("rejects zero, negative, non-numeric, non-finite, and malformed string formats", () => {
    for (const bad of ["0", "-12", "abc", "108cm", "1e2", "0x6c", "Infinity", "NaN", "10..2", "25", "250"]) {
      assert.equal(
        validateDimensionValue("chest_cm", bad).kind,
        "error",
        `expected error for string ${bad}`,
      );
    }
    assert.equal(validateDimensionValue("chest_cm", Infinity).kind, "error");
    assert.equal(validateDimensionValue("chest_cm", NaN).kind, "error");
    assert.equal(validateDimensionValue("shoulder_cm", "99").kind, "error");
    assert.equal(validateDimensionValue("sleeve_cm", "5").kind, "error");

    const base = { M: { chest_cm: 104 } };
    const badZero = applyCellEdit(base, "M", "chest_cm", "0");
    assert.equal(badZero.ok, false);
    assert.equal(badZero.chart.M.chest_cm, 104);
  });

  it("strictly rejects arrays, nested objects, booleans, and symbols (no JS implicit coercion)", () => {
    for (const bad of [[108], ["108"], [], { value: 108 }, {}, true, false, Symbol("x")]) {
      assert.equal(
        validateDimensionValue("chest_cm", bad).kind,
        "error",
        `expected error for non-scalar value ${String(bad)}`,
      );
    }

    assert.equal(safeParseSizeChartJson('{"M":{"chest_cm":[108]}}').ok, false);
    assert.equal(safeParseSizeChartJson('{"M":{"chest_cm":["108"]}}').ok, false);
    assert.equal(safeParseSizeChartJson('{"M":{"chest_cm":{"v":108}}}').ok, false);
    assert.equal(safeParseSizeChartJson('{"M":{"chest_cm":true}}').ok, false);
    assert.equal(safeParseSizeChartJson('{"M":{"chest_cm":false}}').ok, false);
    assert.equal(safeParseSizeChartJson('{"M":{"chest_cm":"1e2"}}').ok, false);
    assert.equal(safeParseSizeChartJson('{"M":{"chest_cm":"0x6c"}}').ok, false);
    assert.equal(safeParseSizeChartJson('{"M":{"chest_cm":"108cm"}}').ok, false);

    // Direct validateSizeChart call also rejects leaked array/object values
    const arrayDirect = validateSizeChart({ M: { chest_cm: [108] } } as unknown as Record<string, Record<string, number>>);
    assert.equal(arrayDirect.ok, false);
    assert.equal(Boolean(arrayDirect.cellErrors["M::chest_cm"]), true);
  });

  it("normalizes decimal precision to 0.1 cm", () => {
    const res = validateDimensionValue("length_cm", "68.56");
    assert.deepEqual(res, { kind: "ok", value: 68.6 });
    const res2 = applyCellEdit({ S: { chest_cm: 90 } }, "S", "chest_cm", "91.24");
    assert.equal(res2.ok, true);
    assert.equal(res2.chart.S.chest_cm, 91.2);
    const resStr = validateDimensionValue("chest_cm", "108.3");
    assert.deepEqual(resStr, { kind: "ok", value: 108.3 });
  });

  it("preserves heterogeneous fields and computes dynamic table headers", () => {
    const hetero = {
      S: { chest_cm: 98, length_cm: 65 },
      M: { chest_cm: 104, shoulder_cm: 46, length_cm: 68, sleeve_cm: 60 },
      L: { chest_cm: 110, length_cm: 70 },
    };
    assert.deepEqual(collectSizeColumns(hetero), ["chest_cm", "length_cm", "shoulder_cm", "sleeve_cm"]);
    const updated = applyCellEdit(hetero, "S", "chest_cm", "99");
    assert.equal(updated.ok, true);
    assert.equal("shoulder_cm" in updated.chart.S, false);
    assert.equal("sleeve_cm" in updated.chart.S, false);
    assert.equal(updated.chart.M.sleeve_cm, 60);

    // Removing the only sleeve_cm removes that column dynamically
    const removed = applyCellEdit(hetero, "M", "sleeve_cm", "");
    assert.deepEqual(collectSizeColumns(removed.chart), ["chest_cm", "length_cm", "shoulder_cm"]);
  });

  it("safely handles invalid JSON syntax vs optional empty vs valid strings", () => {
    assert.equal(safeParseSizeChartJson("{broken").ok, false);
    assert.equal(safeParseSizeChartJson("[]").ok, false);
    assert.equal(safeParseSizeChartJson('{"M": 100}').ok, false);
    assert.equal(safeParseSizeChartJson('{"M":{"chest_cm":0}}').ok, false);
    assert.equal(safeParseSizeChartJson('{"M":{"chest_cm":-5}}').ok, false);
    assert.deepEqual(safeParseSizeChartJson(""), { ok: true, chart: {} });

    const valid = safeParseSizeChartJson('{"M":{"chest_cm":108.46,"waist_cm":"","shoulder_cm":null}}');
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

    assert.equal(hasSizeChartDiff({ M: { chest_cm: 104 } }, { M: { chest_cm: 104.0 } }), false);
    assert.equal(hasSizeChartDiff({ M: { chest_cm: 104 } }, { M: { chest_cm: 105 } }), true);
  });
});
