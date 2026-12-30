/**
 * 商家可视化平铺尺码表纯逻辑模块（V2.3.4）
 *
 * 目标：
 * 1) 杜绝 Number("") === 0 造成的静默零值污染；
 * 2) 区分空值（删除可选维度）、零/负/非数字/超范围（显式报错拦截保存）；
 * 3) 保留小数 1 位精度，支持不同尺码异构字段无损保留；
 * 4) 提供安全 JSON 解析、快照恢复与表单脏状态对比能力。
 *
 * 维度合理范围基于仓库真实 8-SKU 商品目录（catalog-v2-8products.json）
 * 的实际分布（chest 90–126、shoulder 42–54.5、waist 71–100、hip 94–116、
 * length 64–107、sleeve 19–65.5）并留足成衣常见冗余空间。
 */

import type { SizeChart } from "./merchantApi";

export const SIZE_FIELD_LABELS: Record<string, string> = {
  chest_cm: "胸围",
  shoulder_cm: "肩宽",
  waist_cm: "腰围",
  hip_cm: "臀围",
  length_cm: "衣长/裤长",
  sleeve_cm: "袖长",
};

export const SIZE_FIELD_BOUNDS_CM: Record<string, readonly [number, number]> = {
  chest_cm: [60, 180],
  shoulder_cm: [30, 70],
  waist_cm: [50, 150],
  hip_cm: [60, 160],
  length_cm: [35, 160],
  sleeve_cm: [10, 95],
};

const DEFAULT_BOUNDS_CM: readonly [number, number] = [1, 250];

export type DimensionCheckResult =
  | { kind: "empty" }
  | { kind: "ok"; value: number }
  | { kind: "error"; message: string };

export function sizeFieldLabel(dimKey: string): string {
  return SIZE_FIELD_LABELS[dimKey] || dimKey.replace(/_cm$/i, "");
}

export function sizeFieldBounds(dimKey: string): readonly [number, number] {
  return SIZE_FIELD_BOUNDS_CM[dimKey] ?? DEFAULT_BOUNDS_CM;
}

export function roundMeasurement(num: number): number {
  return Math.round(num * 10) / 10;
}

export function cloneSizeChart(chart: SizeChart): SizeChart {
  const out: SizeChart = {};
  for (const [sz, dims] of Object.entries(chart || {})) {
    out[sz] = { ...(dims || {}) };
  }
  return out;
}

export function collectSizeColumns(chart: SizeChart): string[] {
  const cols: string[] = [];
  for (const dims of Object.values(chart || {})) {
    for (const k of Object.keys(dims || {})) {
      if (!cols.includes(k)) cols.push(k);
    }
  }
  return cols;
}

const STRICT_DECIMAL_RE = /^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$/;

export function validateDimensionValue(
  dimKey: string,
  raw: unknown,
): DimensionCheckResult {
  if (raw === null || raw === undefined) {
    return { kind: "empty" };
  }
  let num: number;
  if (typeof raw === "number") {
    num = raw;
  } else if (typeof raw === "string") {
    const text = raw.trim();
    if (text === "") {
      return { kind: "empty" };
    }
    if (!STRICT_DECIMAL_RE.test(text)) {
      return { kind: "error", message: `${sizeFieldLabel(dimKey)}须为有效数字（不支持单位、科学计数法或特殊格式）` };
    }
    num = Number(text);
  } else {
    // 严格拒绝数组（如 [108]）、嵌套对象、布尔值、symbol 等一切非数字/字符串类型，绝不隐式调用 String(raw)
    return { kind: "error", message: `${sizeFieldLabel(dimKey)}须为有效数字（不接受数组、对象或布尔值）` };
  }
  if (!Number.isFinite(num)) {
    return { kind: "error", message: `${sizeFieldLabel(dimKey)}须为有效数字` };
  }
  if (num <= 0) {
    return { kind: "error", message: `${sizeFieldLabel(dimKey)}须大于 0 cm（不可填 0 或负数）` };
  }
  const [min, max] = sizeFieldBounds(dimKey);
  const rounded = roundMeasurement(num);
  if (rounded < min || rounded > max) {
    return {
      kind: "error",
      message: `${sizeFieldLabel(dimKey)}超出合理范围（${min}–${max} cm）`,
    };
  }
  return { kind: "ok", value: rounded };
}

export interface CellEditOutcome {
  ok: boolean;
  kind: "empty" | "ok" | "error";
  value?: number;
  error?: string;
  chart: SizeChart;
}

/**
 * 不可变地将单元格输入应用到尺码表快照：
 * - empty：删除该尺码下的对应可选字段，绝不写入 0，保留其余字段与其他尺码异构列；
 * - error：保持原快照不变并返回中文错误说明；
 * - ok：按 0.1 cm 精度写入并返回新快照。
 */
export function applyCellEdit(
  chart: SizeChart,
  sizeKey: string,
  dimKey: string,
  raw: string,
): CellEditOutcome {
  const check = validateDimensionValue(dimKey, raw);
  const next = cloneSizeChart(chart);
  if (check.kind === "empty") {
    if (next[sizeKey] && Object.prototype.hasOwnProperty.call(next[sizeKey], dimKey)) {
      delete next[sizeKey][dimKey];
    }
    return { ok: true, kind: "empty", chart: next };
  }
  if (check.kind === "error") {
    return { ok: false, kind: "error", error: check.message, chart };
  }
  next[sizeKey] = { ...(next[sizeKey] || {}), [dimKey]: check.value };
  return { ok: true, kind: "ok", value: check.value, chart: next };
}

export interface SizeChartValidation {
  ok: boolean;
  errors: string[];
  cellErrors: Record<string, string>;
  chart: SizeChart;
}

export function validateSizeChart(
  chart: SizeChart,
  opts: { requireNonEmpty?: boolean } = {},
): SizeChartValidation {
  const errors: string[] = [];
  const cellErrors: Record<string, string> = {};
  const clean: SizeChart = {};
  let dimCount = 0;

  for (const [sz, dims] of Object.entries(chart || {})) {
    const cleanSize = sz.trim();
    if (!cleanSize) {
      errors.push("尺码名称不能为空");
      continue;
    }
    if (!dims || typeof dims !== "object" || Array.isArray(dims)) {
      errors.push(`尺码 ${cleanSize} 的数据必须是对象`);
      continue;
    }
    const cleanRow: Record<string, number> = {};
    for (const [dimKey, rawVal] of Object.entries(dims)) {
      const check = validateDimensionValue(dimKey, rawVal as unknown);
      if (check.kind === "empty") {
        // 显式跳过空值，不填 0
        continue;
      }
      if (check.kind === "error") {
        const msg = `${cleanSize} 码${check.message}`;
        errors.push(msg);
        cellErrors[`${cleanSize}::${dimKey}`] = check.message;
        continue;
      }
      cleanRow[dimKey] = check.value;
      dimCount += 1;
    }
    if (Object.keys(cleanRow).length > 0) {
      clean[cleanSize] = cleanRow;
    }
  }

  if (opts.requireNonEmpty && dimCount === 0 && errors.length === 0) {
    errors.push("请至少填写一项有效的尺码测量值");
  }

  return {
    ok: errors.length === 0,
    errors,
    cellErrors,
    chart: clean,
  };
}

export type SafeParseOutcome =
  | { ok: true; chart: SizeChart }
  | { ok: false; error: string; cellErrors?: Record<string, string> };

export function safeParseSizeChartJson(raw: string): SafeParseOutcome {
  const trimmed = raw.trim();
  if (!trimmed) {
    return { ok: true, chart: {} };
  }
  let parsed: unknown;
  try {
    parsed = JSON.parse(trimmed);
  } catch {
    return { ok: false, error: "尺码表高级编辑格式有误，请检查括号、逗号与引号是否正确" };
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    return { ok: false, error: '尺码表必须是对象结构，例如 {"M":{"chest_cm":108}}' };
  }
  const candidate: SizeChart = {};
  for (const [sz, dims] of Object.entries(parsed as Record<string, unknown>)) {
    if (!dims || typeof dims !== "object" || Array.isArray(dims)) {
      return { ok: false, error: `尺码 ${sz} 的测量值必须是对象` };
    }
    const row: Record<string, number> = {};
    for (const [dimKey, val] of Object.entries(dims as Record<string, unknown>)) {
      const check = validateDimensionValue(dimKey, val);
      if (check.kind === "empty") {
        continue;
      }
      if (check.kind === "error") {
        return {
          ok: false,
          error: `${sz} 码${check.message}`,
          cellErrors: { [`${sz}::${dimKey}`]: check.message },
        };
      }
      row[dimKey] = check.value;
    }
    candidate[sz] = row;
  }
  return { ok: true, chart: candidate };
}

export function stableSizeChartSignature(chart: SizeChart): string {
  const sizeKeys = Object.keys(chart || {}).sort();
  const normalized: Record<string, Record<string, number>> = {};
  for (const sz of sizeKeys) {
    const row = chart[sz] || {};
    const dimKeys = Object.keys(row).sort();
    normalized[sz] = {};
    for (const dk of dimKeys) {
      normalized[sz][dk] = roundMeasurement(Number(row[dk]));
    }
  }
  return JSON.stringify(normalized);
}

export function hasSizeChartDiff(a: SizeChart, b: SizeChart): boolean {
  return stableSizeChartSignature(a) !== stableSizeChartSignature(b);
}
