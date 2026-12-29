/**
 * 衣序 2.2 Web 消费者真实自适应试衣控制器（双快照原子提交 + 分层冲突三态交互 + 公开只读分享）：
 * - 维护 lastCommittedSnapshot 与 pendingRequest，整套准备与判定完成前绝不替换任何 3D 层；
 * - 严格遵守依赖顺序：人体 -> (上衣 || 下装) -> 外套(携带 inner_adaptation_key + expected_inner_*)；
 * - 内搭适配失败时中止整套并保留上一套，绝不当作未选内搭继续；
 * - report 缺失 V2.2 字段或 layer_validation_status=unverified 时显式显示「叠穿尚未校验」；
 * - keep_previous_and_prompt 时保留上一整套搭配、不增试穿计数，提供「换外套尺码 / 移除冲突外套 / 取消」；
 * - 仅在首帧渲染确认后以稳定 event_id 上报试穿事件。
 */

import { resolveGarmentMeta, resolveRemoteAssetUrl, type ActiveCatalog, type SlotName } from "./catalog";
import {
  adaptGarmentForBody,
  createOutfitShare,
  deleteOutfitShare,
  evaluateProductFit,
  fetchBodyPresets,
  fetchPublicOutfitShare,
  fetchStoreProducts,
  generateCustomBody,
  recordProductTryOn,
  type BodyPreset,
  type FitEvaluateResult,
  type GarmentAdaptResponse,
  type LayerConflictLevel,
  type MerchantProduct,
  type OutfitShareRecord,
  type RecommendedClientAction,
} from "./merchantApi";
import type { StageDiagnostics } from "./viewer";

const SLOT_LABELS: Record<SlotName, string> = {
  inner_top: "上衣",
  bottom: "下装",
  outerwear: "外套",
};

const UNVERIFIED_TEXT = "叠穿尚未校验";

export interface SlotAdaptState {
  status: "idle" | "adapting" | "ready" | "error";
  size: string;
  productId?: string;
  cacheKey?: string;
  adaptedUrl?: string;
  glbSha256?: string;
  report?: GarmentAdaptResponse["report"];
  confidenceLevel?: "high" | "medium" | "low";
  fitWarnings: string[];
  error?: string;
}

interface CommittedSnapshot {
  presetId: string;
  bodyUrlOverride: string | null;
  selection: Record<SlotName, string | null>;
  sizeBySlot: Record<SlotName, string>;
  adaptedUrlBySlot: Partial<Record<SlotName, string>>;
  adaptStateBySlot: Record<SlotName, SlotAdaptState>;
  fitBySlot: Partial<Record<SlotName, FitEvaluateResult>>;
}

type TryOnEventState = "CREATED" | "LOADING" | "RENDERED" | "REPORTED" | "FAILED" | "CANCELLED" | "STALE" | "BLOCKED_CONFLICT";

interface TryOnEventRecord {
  eventId: string;
  productId: string;
  slot: SlotName;
  generation: number;
  state: TryOnEventState;
}

interface CompareSnapshot {
  label: string;
  imgDataUrl: string;
  camera: { pos: [number, number, number]; target: [number, number, number] };
  diag: StageDiagnostics;
}

interface PendingConflictPrompt {
  level: LayerConflictLevel;
  reasons: string[];
  attemptedOuterSize: string;
  recommendedOuterSize: string | null;
  attemptedInnerSize: string;
  attemptedOuterProductId: string;
  previousSelection: Record<SlotName, string | null> | null;
}

export interface V2ConsumerBarDeps {
  getCatalog: () => ActiveCatalog | null;
  getSelection: () => Record<SlotName, string | null>;
  restoreSelection?: (nextSel: Record<SlotName, string | null>) => void;
  applyAdaptedStage: (opts: {
    personId: string;
    personUrl: string;
    personIsCustom: boolean;
    adaptedUrlBySlot: Partial<Record<SlotName, string>>;
    generation: number;
  }) => Promise<boolean>;
  applyShareScene: (share: OutfitShareRecord, baseUrl: string) => Promise<void>;
  getCameraState: () => { pos: [number, number, number]; target: [number, number, number] };
  setCameraState: (state: { pos: [number, number, number]; target: [number, number, number] }) => void;
  captureSnapshot: () => string;
  getDiagnostics: () => StageDiagnostics;
  resetLoadTimings?: () => void;
  getLastPerfStats?: () => { download_ms: number; parse_ms: number; render_ms: number; cache_hits: number; model_loads: number };
  onToast: (msg: string) => void;
}

export function createV2ConsumerBar(deps: V2ConsumerBarDeps) {
  const bar = document.getElementById("v2ConsumerBar") as HTMLElement | null;
  const chipsEl = document.getElementById("v2PresetChips") as HTMLElement | null;
  const activeSlotLabelEl = document.getElementById("v2ActiveSlotLabel") as HTMLElement | null;
  const sizeChipsEl = document.getElementById("v2SizeChips") as HTMLElement | null;
  const adaptDetailEl = document.getElementById("v2AdaptDetail") as HTMLElement | null;
  const fitStatusEl = document.getElementById("v2FitStatus") as HTMLElement | null;
  const conflictBarEl = document.getElementById("v2LayerConflictBar") as HTMLElement | null;
  const conflictTitleEl = document.getElementById("v2LayerConflictTitle") as HTMLElement | null;
  const conflictReasonsEl = document.getElementById("v2LayerConflictReasons") as HTMLElement | null;
  const conflictActionsEl = document.getElementById("v2LayerConflictActions") as HTMLElement | null;
  const upsizeOuterBtn = document.getElementById("v2ConflictUpsizeOuterBtn") as HTMLButtonElement | null;
  const removeOuterBtn = document.getElementById("v2ConflictRemoveOuterBtn") as HTMLButtonElement | null;
  const cancelConflictBtn = document.getElementById("v2ConflictCancelBtn") as HTMLButtonElement | null;

  const openBodyBtn = document.getElementById("v2OpenBodyGenBtn") as HTMLButtonElement | null;
  const shareBtn = document.getElementById("v2ShareOutfitBtn") as HTMLButtonElement | null;
  const cancelShareBtn = document.getElementById("v2CancelShareBtn") as HTMLButtonElement | null;
  const shareHintEl = document.getElementById("v2ShareHint") as HTMLElement | null;
  const shareBannerEl = document.getElementById("shareReadonlyBanner") as HTMLElement | null;
  const shareDecisionBannerEl = document.getElementById("shareDecisionBanner") as HTMLElement | null;

  const compareBtnA = document.getElementById("v2CompareBtnA") as HTMLButtonElement | null;
  const compareBtnB = document.getElementById("v2CompareBtnB") as HTMLButtonElement | null;
  const compareClearBtn = document.getElementById("v2CompareClearBtn") as HTMLButtonElement | null;
  const compareBox = document.getElementById("v2CompareBox") as HTMLElement | null;
  const compareImgA = document.getElementById("v2CompareImgA") as HTMLImageElement | null;
  const compareImgB = document.getElementById("v2CompareImgB") as HTMLImageElement | null;
  const compareMetaA = document.getElementById("v2CompareMetaA") as HTMLElement | null;
  const compareMetaB = document.getElementById("v2CompareMetaB") as HTMLElement | null;
  const compareDelta = document.getElementById("v2CompareDelta") as HTMLElement | null;

  const dialog = document.getElementById("v2BodyGenDialog") as HTMLDialogElement | null;
  const closeX = document.getElementById("v2CloseBodyGenX") as HTMLButtonElement | null;
  const form = document.getElementById("v2BodyGenForm") as HTMLFormElement | null;
  const errEl = document.getElementById("v2BodyGenErr") as HTMLElement | null;
  const submitBtn = document.getElementById("v2BodyGenSubmit") as HTMLButtonElement | null;

  let presets: BodyPreset[] = [];
  let products: MerchantProduct[] = [];
  let activePresetId = "person-001";
  let activeBodyUrlOverride: string | null = null;
  let activeSlot: SlotName = "inner_top";

  let sizeBySlot: Record<SlotName, string> = {
    inner_top: "M",
    bottom: "M",
    outerwear: "M",
  };
  let fitBySlot: Partial<Record<SlotName, FitEvaluateResult>> = {};
  let adaptStateBySlot: Record<SlotName, SlotAdaptState> = {
    inner_top: { status: "idle", size: "M", fitWarnings: [] },
    bottom: { status: "idle", size: "M", fitWarnings: [] },
    outerwear: { status: "idle", size: "M", fitWarnings: [] },
  };
  let adaptedUrlBySlot: Partial<Record<SlotName, string>> = {};
  let lastCommitted: CommittedSnapshot | null = null;
  let activeConflict: PendingConflictPrompt | null = null;
  let adaptingBusy = false;

  let generationSeq = 0;
  let activeAbort: AbortController | null = null;
  let lastShareId: string | null = null;
  let compareA: CompareSnapshot | null = null;
  let compareB: CompareSnapshot | null = null;
  const eventLedger = new Map<string, TryOnEventRecord>();

  function cloneStates(src: Record<SlotName, SlotAdaptState>): Record<SlotName, SlotAdaptState> {
    return {
      inner_top: { ...src.inner_top, fitWarnings: [...src.inner_top.fitWarnings] },
      bottom: { ...src.bottom, fitWarnings: [...src.bottom.fitWarnings] },
      outerwear: { ...src.outerwear, fitWarnings: [...src.outerwear.fitWarnings] },
    };
  }

  function findProductForAsset(assetId: string | null): MerchantProduct | undefined {
    if (!assetId) return undefined;
    return products.find((p) => p.asset_id === assetId);
  }

  function resolveBodyTarget(cat: ActiveCatalog, presetId = activePresetId, bodyOverride = activeBodyUrlOverride): { bodyId: string; bodyUrl: string; isPreset: boolean } {
    const preset = presets.find((p) => p.preset_id.toLowerCase() === presetId.toLowerCase());
    if (bodyOverride) {
      return {
        bodyId: presetId,
        bodyUrl: bodyOverride,
        isPreset: Boolean(preset && preset.preset_kind === "standard"),
      };
    }
    if (cat.source === "remote" && preset?.body_asset_url && preset.asset_available !== false) {
      return {
        bodyId: preset.preset_id,
        bodyUrl: resolveRemoteAssetUrl(cat.baseUrl, preset.body_asset_url),
        isPreset: preset.preset_kind === "standard",
      };
    }
    return {
      bodyId: cat.personId,
      bodyUrl: cat.person.url,
      isPreset: false,
    };
  }

  function hideConflictBar(): void {
    activeConflict = null;
    if (!conflictBarEl) return;
    conflictBarEl.hidden = true;
    conflictBarEl.className = "v2-conflict-bar";
    if (conflictActionsEl) conflictActionsEl.hidden = true;
    if (conflictReasonsEl) conflictReasonsEl.innerHTML = "";
    if (conflictTitleEl) conflictTitleEl.textContent = "";
  }

  function showConflictBar(opts: {
    mode: "warning" | "incompatible" | "unverified";
    title: string;
    reasons: string[];
    showActions?: boolean;
    upsizeLabel?: string;
  }): void {
    if (!conflictBarEl || !conflictTitleEl || !conflictReasonsEl) return;
    conflictBarEl.hidden = false;
    conflictBarEl.className = `v2-conflict-bar${opts.mode === "incompatible" ? " is-incompatible" : opts.mode === "unverified" ? " is-unverified" : ""}`;
    conflictTitleEl.textContent = opts.title;
    conflictReasonsEl.innerHTML = "";
    for (const r of opts.reasons) {
      const li = document.createElement("li");
      li.textContent = r;
      conflictReasonsEl.appendChild(li);
    }
    if (conflictActionsEl) {
      conflictActionsEl.hidden = !opts.showActions;
    }
    if (upsizeOuterBtn) {
      if (opts.upsizeLabel) {
        upsizeOuterBtn.hidden = false;
        upsizeOuterBtn.textContent = opts.upsizeLabel;
      } else {
        upsizeOuterBtn.hidden = true;
      }
    }
  }

  function findNextLargerSize(prod: MerchantProduct | undefined, currentSize: string, preferred?: string | null): string | null {
    const keys = Object.keys(prod?.size_chart || {}).map((k) => k.toUpperCase());
    if (!keys.length) return null;
    if (preferred && keys.includes(preferred.toUpperCase()) && preferred.toUpperCase() !== currentSize.toUpperCase()) {
      return preferred.toUpperCase();
    }
    const order = ["XS", "S", "M", "L", "XL", "XXL", "2XL", "3XL"];
    const curIdx = order.indexOf(currentSize.toUpperCase());
    if (curIdx >= 0) {
      for (let i = curIdx + 1; i < order.length; i++) {
        if (keys.includes(order[i])) return order[i];
      }
    }
    const fallbackIdx = keys.indexOf(currentSize.toUpperCase());
    return fallbackIdx >= 0 && fallbackIdx + 1 < keys.length ? keys[fallbackIdx + 1] : null;
  }

  function restoreFromCommitted(reasonMsg?: string): void {
    if (!lastCommitted) {
      if (reasonMsg) deps.onToast(reasonMsg);
      return;
    }
    activePresetId = lastCommitted.presetId;
    activeBodyUrlOverride = lastCommitted.bodyUrlOverride;
    sizeBySlot = { ...lastCommitted.sizeBySlot };
    adaptedUrlBySlot = { ...lastCommitted.adaptedUrlBySlot };
    adaptStateBySlot = cloneStates(lastCommitted.adaptStateBySlot);
    fitBySlot = { ...lastCommitted.fitBySlot };
    deps.restoreSelection?.({ ...lastCommitted.selection });
    renderPresets();
    renderSlotControls();
    if (reasonMsg) deps.onToast(reasonMsg);
  }

  function renderPresets(): void {
    if (!chipsEl) return;
    chipsEl.innerHTML = "";
    const list: Array<{ id: string; label: string; available: boolean }> = presets.length
      ? presets.map((p) => ({
          id: p.preset_id,
          label: p.display_name,
          available: p.asset_available !== false,
        }))
      : [
          { id: "preset-s", label: "偏瘦 S", available: true },
          { id: "preset-m", label: "标准 M", available: true },
          { id: "preset-l", label: "微胖 L", available: true },
          { id: "person-001", label: "我的形象", available: true },
        ];
    for (const item of list) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `chip-btn${activePresetId.toLowerCase() === item.id.toLowerCase() ? " is-active" : ""}`;
      btn.textContent = item.label;
      btn.dataset.presetId = item.id;
      btn.disabled = !item.available;
      btn.addEventListener("click", () => {
        if (activePresetId.toLowerCase() === item.id.toLowerCase()) return;
        const nextPreset = item.id;
        const cat = deps.getCatalog();
        if (cat && cat.source === "remote") {
          void scheduleAdaptation("body-switch", undefined, { presetId: nextPreset, bodyUrlOverride: null });
        } else {
          activePresetId = nextPreset;
          activeBodyUrlOverride = null;
          renderPresets();
          deps.onToast("当前处于离线静态预览模式，连接远端服务后可真实切换体型人台");
        }
      });
      chipsEl.appendChild(btn);
    }
  }

  function renderSlotControls(): void {
    document.querySelectorAll<HTMLButtonElement>("[data-v2-slot]").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.v2Slot === activeSlot);
    });

    const cat = deps.getCatalog();
    const sel = deps.getSelection();
    const assetId = sel[activeSlot];
    const prod = findProductForAsset(assetId);
    const st = adaptStateBySlot[activeSlot];
    const fit = fitBySlot[activeSlot];

    if (activeSlotLabelEl) {
      if (!assetId) {
        activeSlotLabelEl.innerHTML = `<strong>${SLOT_LABELS[activeSlot]}</strong> · 未穿着`;
      } else if (prod) {
        const recText = fit?.recommended_size ? ` · 推荐 ${fit.recommended_size}` : "";
        activeSlotLabelEl.innerHTML = `<strong>${SLOT_LABELS[activeSlot]}</strong> · ${prod.display_name || prod.product_id}${recText}`;
      } else {
        const garment = cat?.garments.find((g) => g.assetId === assetId);
        const friendlyName = garment ? resolveGarmentMeta(garment).shortName : assetId;
        activeSlotLabelEl.innerHTML = `<strong>${SLOT_LABELS[activeSlot]}</strong> · ${friendlyName}`;
      }
    }

    if (sizeChipsEl) {
      sizeChipsEl.innerHTML = "";
      const isRemote = cat?.source === "remote";
      const sizes = prod?.size_chart ? Object.keys(prod.size_chart) : ["S", "M", "L", "XL"];
      for (const sz of sizes) {
        const upper = sz.toUpperCase();
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `chip-btn${sizeBySlot[activeSlot].toUpperCase() === upper ? " is-active" : ""}`;
        btn.dataset.v2Size = upper;
        btn.dataset.v2SlotTarget = activeSlot;
        const isRec = fit?.recommended_size?.toUpperCase() === upper;
        btn.textContent = isRec ? `${upper}·荐` : upper;
        btn.disabled = !assetId || !prod || !isRemote;
        btn.addEventListener("click", () => {
          if (sizeBySlot[activeSlot] === upper && st.status === "ready" && !activeConflict) return;
          const nextSizes = { ...sizeBySlot, [activeSlot]: upper };
          void scheduleAdaptation("size-switch", activeSlot, { sizeBySlot: nextSizes });
        });
        sizeChipsEl.appendChild(btn);
      }
      if (!isRemote) {
        const note = document.createElement("span");
        note.className = "muted-note";
        note.textContent = "连接云端后支持实时尺码试穿";
        sizeChipsEl.appendChild(note);
      } else if (adaptingBusy) {
        const note = document.createElement("span");
        note.className = "muted-note";
        note.textContent = "正在整套校验与适配…";
        sizeChipsEl.appendChild(note);
      }
    }

    if (adaptDetailEl) {
      if (!cat || cat.source !== "remote" || !prod) {
        adaptDetailEl.hidden = true;
      } else if (st.status === "error") {
        adaptDetailEl.hidden = false;
        adaptDetailEl.className = "v2-adapt-detail is-error";
        adaptDetailEl.innerHTML = `适配失败：${st.error || "网络异常"} <button type="button" class="text-action" id="v2RetryAdaptBtn">重试</button>`;
        adaptDetailEl.querySelector("#v2RetryAdaptBtn")?.addEventListener("click", () => {
          void scheduleAdaptation("retry", activeSlot);
        });
      } else if (st.status === "ready" && st.report) {
        const easeEntries = Object.entries(st.report.ease_cm || {})
          .map(([k, v]) => {
            const label =
              k === "chest_cm" ? "胸围" : k === "shoulder_cm" ? "肩宽" : k === "waist_cm" ? "腰围" : k === "hip_cm" ? "臀围" : k;
            return `${label} ${v >= 0 ? "+" : ""}${v}cm`;
          })
          .join(" · ");
        const col = st.report.collision_final || st.report.collision_after;
        const clipVal =
          typeof col?.outer_surface_visible_clip_rate === "number"
            ? `${(col.outer_surface_visible_clip_rate * 100).toFixed(2)}%`
            : "—";
        const confLabel =
          st.confidenceLevel === "high" ? "高" : st.confidenceLevel === "medium" ? "中" : "低";
        adaptDetailEl.hidden = false;
        adaptDetailEl.className = "v2-adapt-detail";
        const friendlySummary =
          `当前 ${st.size} 码｜松紧余量：${easeEntries || "已按尺码表匹配"}` +
          `${st.fitWarnings.length ? `｜提醒：${st.fitWarnings.join("；")}` : "｜版型自然"}`;
        const techMeta =
          `cache=${st.cacheKey?.slice(0, 12) || "—"} | outer_clip=${clipVal} | confidence=${confLabel} | algo=${st.report.algo_version || "—"}`;
        adaptDetailEl.innerHTML = "";
        const sumSpan = document.createElement("div");
        sumSpan.textContent = friendlySummary;
        const details = document.createElement("details");
        details.className = "v2-tech-details";
        const summary = document.createElement("summary");
        summary.textContent = "查看技术参数";
        const body = document.createElement("div");
        body.className = "v2-tech-body";
        body.textContent = techMeta;
        details.appendChild(summary);
        details.appendChild(body);
        adaptDetailEl.appendChild(sumSpan);
        adaptDetailEl.appendChild(details);
      } else {
        adaptDetailEl.hidden = true;
      }
    }

    if (fitStatusEl) {
      if (!cat || cat.source !== "remote" || !prod || !fit) {
        fitStatusEl.hidden = true;
      } else {
        fitStatusEl.hidden = false;
        fitStatusEl.textContent =
          `尺码参考（${prod.display_name || prod.product_id}）：推荐 ${fit.recommended_size} 码 · ${fit.explanation || fit.fit_summary}`;
      }
    }
  }

  function createOrUpdateTryOnEvent(productId: string, bodyId: string, slot: SlotName, gen: number): TryOnEventRecord {
    const key = `${productId}|${bodyId}|${slot}`;
    const existing = eventLedger.get(key);
    if (existing && (existing.state === "REPORTED" || existing.state === "LOADING")) {
      return existing;
    }
    const rec: TryOnEventRecord = {
      eventId: `web-${productId}-${bodyId}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`,
      productId,
      slot,
      generation: gen,
      state: "CREATED",
    };
    eventLedger.set(key, rec);
    return rec;
  }

  async function reportRenderedEvents(cat: ActiveCatalog, gen: number, touchedEvents: TryOnEventRecord[]): Promise<void> {
    if (gen !== generationSeq) {
      for (const ev of touchedEvents) {
        if (ev.state !== "REPORTED") ev.state = "STALE";
      }
      return;
    }
    for (const ev of touchedEvents) {
      if (ev.state === "REPORTED" || ev.state === "BLOCKED_CONFLICT" || ev.state === "CANCELLED" || ev.state === "FAILED") {
        continue;
      }
      ev.state = "RENDERED";
      try {
        await recordProductTryOn(cat, ev.productId, ev.eventId);
        ev.state = "REPORTED";
      } catch {
        ev.state = "FAILED";
      }
    }
  }

  function resolveLayeredDecision(outerResp: GarmentAdaptResponse | null, hasInner: boolean): {
    action: RecommendedClientAction;
    level: LayerConflictLevel;
    reasons: string[];
    isUnverified: boolean;
  } {
    if (!outerResp || !hasInner) {
      return { action: "render", level: "none", reasons: [], isUnverified: false };
    }
    const rep = outerResp.report;
    const rawAction = rep?.recommended_client_action ?? outerResp.recommended_client_action;
    const rawLevel = rep?.layer_conflict_level ?? outerResp.layer_conflict_level;
    const reasons = rep?.layer_conflict_reasons ?? outerResp.layer_conflict_reasons ?? [];
    const valStatus = rep?.layer_validation_status ?? outerResp.layer_validation_status;

    if (!rawAction || !rawLevel || rawLevel === "unverified" || valStatus === "unverified") {
      return {
        action: "render_with_warning",
        level: "unverified",
        reasons: reasons.length ? reasons : [`${UNVERIFIED_TEXT}（服务端未返回完整叠穿判定字段）`],
        isUnverified: true,
      };
    }
    return {
      action: rawAction,
      level: rawLevel,
      reasons,
      isUnverified: false,
    };
  }

  async function scheduleAdaptation(
    reason: "body-switch" | "size-switch" | "selection-change" | "retry" | "initial",
    focusSlot?: SlotName,
    overrides?: {
      presetId?: string;
      bodyUrlOverride?: string | null;
      sizeBySlot?: Record<SlotName, string>;
      selection?: Record<SlotName, string | null>;
    },
  ): Promise<void> {
    const cat = deps.getCatalog();
    if (!cat || cat.source !== "remote") {
      renderSlotControls();
      return;
    }
    if (focusSlot) activeSlot = focusSlot;
    const gen = ++generationSeq;
    activeAbort?.abort();
    const controller = new AbortController();
    activeAbort = controller;

    // 全部基于局部 staged 快照运行，判定通过并渲染确认前绝不改动已提交状态
    const targetPresetId = overrides?.presetId ?? activePresetId;
    const targetBodyOverride = overrides?.bodyUrlOverride !== undefined ? overrides.bodyUrlOverride : activeBodyUrlOverride;
    const sel: Record<SlotName, string | null> = overrides?.selection ? { ...overrides.selection } : { ...deps.getSelection() };
    const stagedSizes: Record<SlotName, string> = overrides?.sizeBySlot ? { ...overrides.sizeBySlot } : { ...sizeBySlot };
    const { bodyId, bodyUrl } = resolveBodyTarget(cat, targetPresetId, targetBodyOverride);
    const isPresetBody = bodyId.toLowerCase().startsWith("preset-");

    const stagedUrls: Partial<Record<SlotName, string>> = {};
    const stagedFits: Partial<Record<SlotName, FitEvaluateResult>> = {};
    const stagedStates: Record<SlotName, SlotAdaptState> = cloneStates(adaptStateBySlot);
    const touchedEvents: TryOnEventRecord[] = [];
    let outerRespRef: GarmentAdaptResponse | null = null;
    let innerMetaForOuter: { key: string; productId: string; size: string } | null = null;

    const tClick = performance.now();
    deps.resetLoadTimings?.();
    const reusedSlots: SlotName[] = [];
    const requestedSlots: SlotName[] = [];
    const requestMsBySlot: Partial<Record<SlotName, number>> = {};
    let queueWaitMs = 0;

    adaptingBusy = true;
    renderSlotControls();

    const canReuseSlot = (slot: SlotName, resolvedSize: string, prodId: string): boolean => {
      if (!lastCommitted || reason === "retry") return false;
      if (lastCommitted.presetId.toLowerCase() !== targetPresetId.toLowerCase()) return false;
      if ((lastCommitted.bodyUrlOverride || null) !== (targetBodyOverride || null)) return false;
      if (lastCommitted.selection[slot] !== sel[slot]) return false;
      if (lastCommitted.sizeBySlot[slot]?.toUpperCase() !== resolvedSize.toUpperCase()) return false;
      const prevSt = lastCommitted.adaptStateBySlot[slot];
      if (!prevSt || prevSt.status !== "ready" || !prevSt.adaptedUrl || !prevSt.cacheKey) return false;
      if (prevSt.productId !== prodId) return false;
      if (slot === "outerwear") {
        const prevInnerKey = lastCommitted.adaptStateBySlot.inner_top?.cacheKey ?? null;
        const curInnerKey = innerMetaForOuter?.key ?? null;
        if (prevInnerKey !== curInnerKey) return false;
      }
      return true;
    };

    const runSlotAdapt = async (slot: SlotName): Promise<{ ok: boolean; resp?: GarmentAdaptResponse; size?: string; productId?: string; errMsg?: string }> => {
      const prod = findProductForAsset(sel[slot]);
      if (!prod) {
        stagedStates[slot] = { status: "idle", size: stagedSizes[slot], fitWarnings: [] };
        return { ok: true };
      }

      const availableSizes = Object.keys(prod.size_chart || {}).map((k) => k.toUpperCase());
      const requested = stagedSizes[slot].toUpperCase();
      const resolvedSize = availableSizes.includes(requested) ? requested : (availableSizes[0] || "M");
      stagedSizes[slot] = resolvedSize;

      // Fast path: reuse unchanged committed slot instead of hammering /v1/garments/adapt & /fit
      if (canReuseSlot(slot, resolvedSize, prod.product_id) && lastCommitted) {
        const prevSt = lastCommitted.adaptStateBySlot[slot];
        reusedSlots.push(slot);
        stagedUrls[slot] = prevSt.adaptedUrl!;
        stagedStates[slot] = { ...prevSt, fitWarnings: [...prevSt.fitWarnings] };
        if (lastCommitted.fitBySlot[slot]) stagedFits[slot] = lastCommitted.fitBySlot[slot];
        return {
          ok: true,
          size: resolvedSize,
          productId: prod.product_id,
          resp: {
            cache_key: prevSt.cacheKey!,
            adapted_asset_url: prevSt.adaptedUrl!,
            glb_sha256: prevSt.glbSha256 || "",
            report: prevSt.report,
            confidence_level: prevSt.confidenceLevel,
            fit_warnings: prevSt.fitWarnings,
          } as GarmentAdaptResponse,
        };
      }

      requestedSlots.push(slot);
      const ev = createOrUpdateTryOnEvent(prod.product_id, bodyId, slot, gen);
      ev.state = "LOADING";
      touchedEvents.push(ev);

      try {
        const tReq = performance.now();
        const fitReq = evaluateProductFit(cat, { product_id: prod.product_id, preset_id: bodyId }).catch(() => null);
        const adaptResp = await adaptGarmentForBody(
          cat,
          {
            product_id: prod.product_id,
            size: resolvedSize,
            ...(isPresetBody ? { preset_id: bodyId } : { person_id: bodyId }),
            ...(slot === "outerwear" && innerMetaForOuter
              ? {
                  inner_adaptation_key: innerMetaForOuter.key,
                  expected_inner_product_id: innerMetaForOuter.productId,
                  expected_inner_size: innerMetaForOuter.size,
                }
              : {}),
          },
          controller.signal,
        );
        const fit = await fitReq;
        requestMsBySlot[slot] = Math.round((performance.now() - tReq) * 100) / 100;
        if (controller.signal.aborted || gen !== generationSeq) {
          ev.state = "STALE";
          return { ok: false, errMsg: "aborted" };
        }
        if (fit) stagedFits[slot] = fit;
        const fullUrl = resolveRemoteAssetUrl(cat.baseUrl, adaptResp.adapted_asset_url);
        stagedUrls[slot] = fullUrl;
        stagedStates[slot] = {
          status: "ready",
          size: resolvedSize,
          productId: prod.product_id,
          cacheKey: adaptResp.cache_key,
          adaptedUrl: fullUrl,
          glbSha256: adaptResp.glb_sha256,
          report: adaptResp.report,
          confidenceLevel: adaptResp.confidence_level,
          fitWarnings: adaptResp.fit_warnings || [],
        };
        return { ok: true, resp: adaptResp, size: resolvedSize, productId: prod.product_id };
      } catch (err) {
        if (controller.signal.aborted || gen !== generationSeq) {
          ev.state = "CANCELLED";
          return { ok: false, errMsg: "aborted" };
        }
        ev.state = "FAILED";
        const msg = err instanceof Error ? err.message : "适配请求失败";
        stagedStates[slot] = { ...stagedStates[slot], status: "error", size: stagedSizes[slot], error: msg };
        return { ok: false, errMsg: msg };
      }
    };

    try {
      // 1) 并行准备基础层（inner_top || bottom）
      const tQueue = performance.now();
      const [innerRes, bottomRes] = await Promise.all([
        runSlotAdapt("inner_top"),
        runSlotAdapt("bottom"),
      ]);
      queueWaitMs = Math.round((performance.now() - tQueue) * 100) / 100;
      if (controller.signal.aborted || gen !== generationSeq) return;

      // 关键红线：内搭已选但失败 -> 整套中止并保持上一套，绝不当作未选内搭继续适配外套
      if (sel.inner_top && findProductForAsset(sel.inner_top) && !innerRes.ok) {
        adaptingBusy = false;
        restoreFromCommitted(`内搭适配失败（${innerRes.errMsg || "网络异常"}），已保留原搭配`);
        return;
      }
      if (sel.bottom && findProductForAsset(sel.bottom) && !bottomRes.ok) {
        adaptingBusy = false;
        restoreFromCommitted(`下装适配失败（${bottomRes.errMsg || "网络异常"}），已保留原搭配`);
        return;
      }

      if (innerRes.resp && innerRes.productId && innerRes.size) {
        innerMetaForOuter = {
          key: innerRes.resp.cache_key,
          productId: innerRes.productId,
          size: innerRes.size,
        };
      }

      // 2) 外套严格携带已校验内搭元数据
      const outerRes = await runSlotAdapt("outerwear");
      if (controller.signal.aborted || gen !== generationSeq) return;
      if (sel.outerwear && findProductForAsset(sel.outerwear) && !outerRes.ok) {
        adaptingBusy = false;
        restoreFromCommitted(`外套适配失败（${outerRes.errMsg || "网络异常"}），已保留原搭配`);
        return;
      }
      outerRespRef = outerRes.resp || null;

      // 3) 整套判定（render / render_with_warning / keep_previous_and_prompt / unverified）
      const decision = resolveLayeredDecision(outerRespRef, Boolean(innerMetaForOuter));
      if (decision.action === "keep_previous_and_prompt") {
        for (const ev of touchedEvents) {
          if (ev.state !== "REPORTED") ev.state = "BLOCKED_CONFLICT";
        }
        adaptingBusy = false;
        const outerProd = findProductForAsset(sel.outerwear);
        const recSize = findNextLargerSize(outerProd, stagedSizes.outerwear, outerRespRef?.report?.recommended_alternative);
        activeConflict = {
          level: decision.level,
          reasons: decision.reasons.length ? decision.reasons : ["外套与内搭存在严重物理冲突"],
          attemptedOuterSize: stagedSizes.outerwear,
          recommendedOuterSize: recSize,
          attemptedInnerSize: stagedSizes.inner_top,
          attemptedOuterProductId: outerProd?.product_id || "",
          previousSelection: lastCommitted ? { ...lastCommitted.selection } : null,
        };
        // 回滚至上一整套成功展示（若无上一套则保留人台并提示未成功穿上）
        if (lastCommitted) {
          restoreFromCommitted();
        } else {
          renderPresets();
          renderSlotControls();
        }
        showConflictBar({
          mode: "incompatible",
          title: lastCommitted
            ? "叠穿冲突，已保留上一套搭配"
            : "叠穿冲突，未穿上冲突外套（当前保留人台）",
          reasons: activeConflict.reasons,
          showActions: true,
          upsizeLabel: recSize ? `换外套 ${recSize} 码重试` : undefined,
        });
        // 将尝试的新内搭尺码挂在冲突对象上，供用户点击“换外套尺码”时一起应用
        (activeConflict as PendingConflictPrompt & { stagedSelection: Record<SlotName, string | null>; stagedSizes: Record<SlotName, string> }).stagedSelection = { ...sel };
        (activeConflict as PendingConflictPrompt & { stagedSizes: Record<SlotName, string> }).stagedSizes = { ...stagedSizes };
        return;
      }

      // 4) 判定允许展示：原子提交 Three.js 场景并等待首帧渲染确认
      const renderedOk = await deps.applyAdaptedStage({
        personId: bodyId,
        personUrl: bodyUrl,
        personIsCustom: bodyId !== cat.personId && !isPresetBody,
        adaptedUrlBySlot: { ...stagedUrls },
        generation: gen,
      });
      if (gen !== generationSeq) return;
      adaptingBusy = false;

      if (!renderedOk) {
        restoreFromCommitted("三维场景渲染未完成，已保留上一套搭配");
        return;
      }

      // 仅在渲染确认成功后提交新状态并上报事件
      const totalMs = Math.round((performance.now() - tClick) * 100) / 100;
      const vStats = deps.getLastPerfStats?.() ?? { download_ms: 0, parse_ms: 0, render_ms: 0, cache_hits: 0, model_loads: 0 };
      const reqSum = Object.values(requestMsBySlot).reduce((s, n) => s + (n || 0), 0);
      const perfRecord = {
        reason,
        focus_slot: focusSlot || null,
        preset: bodyId,
        sizes: { ...stagedSizes },
        reused_slots: reusedSlots,
        requested_slots: requestedSlots,
        request_ms: Math.round(reqSum * 100) / 100,
        queue_ms: queueWaitMs,
        download_ms: vStats.download_ms,
        parse_ms: vStats.parse_ms,
        render_ms: vStats.render_ms,
        cache_hits: vStats.cache_hits,
        total_ms: totalMs,
        ok: true,
        timestamp: Date.now(),
      };
      (window as unknown as { __ootdLastSwitchPerf?: unknown }).__ootdLastSwitchPerf = perfRecord;
      adaptDetailEl?.setAttribute("data-last-perf", JSON.stringify(perfRecord));
      if (new URLSearchParams(window.location.search).get("debug_perf") === "1") {
        console.info("[OOTD_PERF]", JSON.stringify(perfRecord));
      }

      activePresetId = targetPresetId;
      activeBodyUrlOverride = targetBodyOverride;
      sizeBySlot = { ...stagedSizes };
      adaptedUrlBySlot = { ...stagedUrls };
      adaptStateBySlot = cloneStates(stagedStates);
      fitBySlot = { ...stagedFits };
      lastCommitted = {
        presetId: activePresetId,
        bodyUrlOverride: activeBodyUrlOverride,
        selection: { ...sel },
        sizeBySlot: { ...sizeBySlot },
        adaptedUrlBySlot: { ...adaptedUrlBySlot },
        adaptStateBySlot: cloneStates(adaptStateBySlot),
        fitBySlot: { ...fitBySlot },
      };

      renderPresets();
      renderSlotControls();

      if (decision.isUnverified) {
        showConflictBar({
          mode: "unverified",
          title: UNVERIFIED_TEXT,
          reasons: decision.reasons,
          showActions: false,
        });
      } else if (decision.action === "render_with_warning") {
        showConflictBar({
          mode: "warning",
          title: "已穿上新搭配（存在偏紧或局部贴合提醒）",
          reasons: decision.reasons,
          showActions: false,
        });
      } else {
        hideConflictBar();
      }

      await reportRenderedEvents(cat, gen, touchedEvents);
      if (reason === "size-switch" && focusSlot) {
        deps.onToast(`已更新${SLOT_LABELS[focusSlot]}为 ${sizeBySlot[focusSlot]} 码真实三维网格`);
      } else if (reason === "body-switch") {
        deps.onToast(`已切换人台至 ${bodyId} 并完成已穿衣物重适配`);
      }
    } finally {
      if (gen === generationSeq) {
        adaptingBusy = false;
      }
    }
  }

  function renderCompare(): void {
    if (!compareBox) return;
    if (!compareA && !compareB) {
      compareBox.hidden = true;
      if (compareClearBtn) compareClearBtn.hidden = true;
      if (compareImgA) {
        compareImgA.removeAttribute("src");
        compareImgA.hidden = true;
      }
      if (compareImgB) {
        compareImgB.removeAttribute("src");
        compareImgB.hidden = true;
      }
      return;
    }
    compareBox.hidden = false;
    if (compareClearBtn) compareClearBtn.hidden = false;
    if (compareA && compareImgA && compareMetaA) {
      compareImgA.src = compareA.imgDataUrl;
      compareImgA.hidden = false;
      compareMetaA.textContent = compareA.label;
    }
    if (compareB && compareImgB && compareMetaB) {
      compareImgB.src = compareB.imgDataUrl;
      compareImgB.hidden = false;
      compareMetaB.textContent = compareB.label;
    } else if (compareImgB && compareMetaB) {
      compareImgB.removeAttribute("src");
      compareImgB.hidden = true;
      compareMetaB.textContent = "等待捕获对比 B";
    }
    if (compareA && compareB && compareDelta) {
      const sel = deps.getSelection();
      const targetId = sel[activeSlot];
      const la = compareA.diag.layers.find((l) => l.key === targetId);
      const lb = compareB.diag.layers.find((l) => l.key === targetId);
      if (la && lb) {
        const dw = ((lb.bboxSize[0] - la.bboxSize[0]) * 100).toFixed(2);
        const dh = ((lb.bboxSize[1] - la.bboxSize[1]) * 100).toFixed(2);
        const dd = ((lb.bboxSize[2] - la.bboxSize[2]) * 100).toFixed(2);
        const changed = la.positionDigest !== lb.positionDigest ? "顶点已真实变化" : "顶点摘要相同";
        compareDelta.textContent = `${SLOT_LABELS[activeSlot]} BBox 差值：宽 ${dw}cm · 高 ${dh}cm · 深 ${dd}cm（${changed}：${la.positionDigest.slice(0, 6)}→${lb.positionDigest.slice(0, 6)}）`;
      } else {
        compareDelta.textContent = `人台高度：${(compareA.diag.personHeightM * 100).toFixed(1)}cm → ${(compareB.diag.personHeightM * 100).toFixed(1)}cm`;
      }
    } else if (compareDelta) {
      compareDelta.textContent = "已锁定对比视图 A，请切换尺码或体型后点击「对比当前 B」";
    }
  }

  function getActiveAdaptedUrls(): Partial<Record<SlotName, string>> {
    return { ...adaptedUrlBySlot };
  }

  function getActiveBodyOverride(): { personId: string; personUrl: string; isCustom: boolean } | null {
    const cat = deps.getCatalog();
    if (!cat || cat.source !== "remote") return null;
    const t = resolveBodyTarget(cat);
    if (t.bodyId === cat.personId && !activeBodyUrlOverride) return null;
    return {
      personId: t.bodyId,
      personUrl: t.bodyUrl,
      isCustom: !t.isPreset && t.bodyId !== cat.personId,
    };
  }

  async function refreshFitForSelection(): Promise<void> {
    const cat = deps.getCatalog();
    if (!cat || cat.source !== "remote") {
      renderSlotControls();
      return;
    }
    await scheduleAdaptation("selection-change");
  }

  async function syncCatalog(cat: ActiveCatalog): Promise<void> {
    if (!bar) return;
    activePresetId = cat.personId || "person-001";
    activeBodyUrlOverride = null;
    lastCommitted = null;
    hideConflictBar();
    renderPresets();
    if (cat.source !== "remote") {
      products = [];
      adaptedUrlBySlot = {};
      fitBySlot = {};
      adaptStateBySlot = {
        inner_top: { status: "idle", size: sizeBySlot.inner_top, fitWarnings: [] },
        bottom: { status: "idle", size: sizeBySlot.bottom, fitWarnings: [] },
        outerwear: { status: "idle", size: sizeBySlot.outerwear, fitWarnings: [] },
      };
      renderSlotControls();
      return;
    }
    try {
      const [ps, prods] = await Promise.all([
        fetchBodyPresets(cat.baseUrl, cat.token).catch(() => [] as BodyPreset[]),
        fetchStoreProducts(cat.baseUrl, cat.token).catch(() => [] as MerchantProduct[]),
      ]);
      presets = ps;
      products = prods;
      renderPresets();
      await scheduleAdaptation("initial");
    } catch {
      renderSlotControls();
    }
  }

  async function inspectShareFromUrl(): Promise<boolean> {
    const params = new URLSearchParams(window.location.search);
    let shareId = params.get("share");
    if (!shareId) {
      const m = /^\/share\/([A-Za-z0-9_-]+)/.exec(window.location.pathname);
      if (m) shareId = m[1];
    }
    if (!shareId) {
      document.getElementById("app")?.classList.remove("is-share-readonly");
      return false;
    }
    document.getElementById("app")?.classList.add("is-share-readonly");
    // Allow unauthenticated public share links to specify ?api=<url> (same-origin or loopback only, no token ever sent)
    const rawApiParam = (params.get("api") || "").trim();
    let safeApiParam = "";
    if (rawApiParam) {
      if (rawApiParam.startsWith("/") && !rawApiParam.startsWith("//")) {
        safeApiParam = rawApiParam;
      } else {
        try {
          const parsed = new URL(rawApiParam);
          const isSameOrigin = parsed.origin === window.location.origin;
          const isLoopback =
            (parsed.protocol === "http:" || parsed.protocol === "https:") &&
            (parsed.hostname === "127.0.0.1" || parsed.hostname === "localhost" || parsed.hostname === "[::1]");
          if (isSameOrigin || isLoopback) {
            safeApiParam = parsed.origin + parsed.pathname.replace(/\/+$/, "");
          }
        } catch {
          safeApiParam = "";
        }
      }
    }
    const cat = deps.getCatalog();
    const baseUrl = safeApiParam || cat?.baseUrl || "/api";
    if (shareBannerEl) {
      shareBannerEl.hidden = false;
      shareBannerEl.textContent = `正在加载公开只读搭配分享（${shareId}）…`;
    }
    if (shareDecisionBannerEl) {
      shareDecisionBannerEl.hidden = true;
      shareDecisionBannerEl.className = "share-decision-banner";
      shareDecisionBannerEl.textContent = "";
    }
    try {
      hideConflictBar();
      const rec = await fetchPublicOutfitShare(baseUrl, shareId);
      const count = rec.garments?.length ?? rec.garment_ids?.length ?? 0;
      const unavailable = rec.unavailable_garments ?? [];
      await deps.applyShareScene(rec, baseUrl);
      const hasIncompatible =
        rec.layer_conflict_level === "incompatible" ||
        unavailable.some((u) => u.conflict_level === "incompatible");
      const hasWarning = rec.layer_conflict_level === "warning";
      const hasUnverified = rec.layer_conflict_level === "unverified" || rec.layer_validation_status === "unverified";
      const conflictReasons = rec.layer_conflict_reasons || [];
      if (hasIncompatible) {
        const conflictItems = unavailable.filter((u) => u.conflict_level === "incompatible");
        const detailReasons = conflictItems.flatMap((u) =>
          u.conflict_reasons?.length ? u.conflict_reasons : [u.reason],
        );
        const reasonsToShow = detailReasons.length
          ? detailReasons
          : conflictReasons.length
            ? conflictReasons
            : ["已保留其余可展示商品，未加载冲突外套"];
        showConflictBar({
          mode: "incompatible",
          title: "这件外套与内搭尺码冲突，暂未展示",
          reasons: reasonsToShow,
          showActions: false,
        });
        if (shareDecisionBannerEl) {
          shareDecisionBannerEl.hidden = false;
          shareDecisionBannerEl.className = "share-decision-banner is-incompatible";
          shareDecisionBannerEl.textContent = `这件外套与内搭尺码冲突，暂未展示（${reasonsToShow.slice(0, 2).join("；")}）`;
        }
      } else if (hasUnverified) {
        const reasonsToShow = conflictReasons.length ? conflictReasons : ["当前公开分享未能完成内搭与外套叠穿校验"];
        showConflictBar({
          mode: "unverified",
          title: UNVERIFIED_TEXT,
          reasons: reasonsToShow,
          showActions: false,
        });
        if (shareDecisionBannerEl) {
          shareDecisionBannerEl.hidden = false;
          shareDecisionBannerEl.className = "share-decision-banner is-unverified";
          shareDecisionBannerEl.textContent = `${UNVERIFIED_TEXT}（${reasonsToShow.slice(0, 2).join("；")}）`;
        }
      } else if (hasWarning) {
        const reasonsToShow = conflictReasons.length ? conflictReasons : ["当前搭配存在局部贴合或尺码提醒，仅供参考"];
        showConflictBar({
          mode: "warning",
          title: "只读分享提醒：存在偏紧或局部贴合风险",
          reasons: reasonsToShow,
          showActions: false,
        });
        if (shareDecisionBannerEl) {
          shareDecisionBannerEl.hidden = false;
          shareDecisionBannerEl.className = "share-decision-banner is-warning";
          shareDecisionBannerEl.textContent = `只读提醒：当前搭配存在偏紧或局部贴合风险（${reasonsToShow.slice(0, 2).join("；")}）`;
        }
      }
      const unavailNote = unavailable.length
        ? ` · 暂未展示 ${unavailable.length} 件（${unavailable.map((u) => `${u.display_name || u.asset_id}：${u.reason}`).join("；")}）`
        : "";
      if (shareBannerEl) {
        const prefix = hasIncompatible
          ? `只读公开分享「${rec.title || shareId}」（已保留 ${count} 件可展示成衣`
          : `只读公开分享「${rec.title || shareId}」（${count} 件成衣`;
        shareBannerEl.textContent = `${prefix} · 已按公共标准人台独立适配，已隐藏私人人台与身体测量数据${unavailNote}）`;
      }
      if (shareHintEl) {
        shareHintEl.textContent = `只读分享「${rec.title || shareId}」（${count} 件成衣${unavailNote}）`;
      }
      const toastMsg = hasIncompatible
        ? `已部分还原公开分享：这件外套与内搭尺码冲突，暂未展示`
        : `已还原公开 3D 分享搭配：${rec.title || shareId}${unavailNote}`;
      deps.onToast(toastMsg);
      return true;
    } catch (err) {
      hideConflictBar();
      const msg = err instanceof Error ? err.message : "分享链接已失效或已取消";
      if (shareBannerEl) {
        shareBannerEl.hidden = false;
        shareBannerEl.textContent = `无法打开分享：${msg}`;
      }
      if (shareHintEl) shareHintEl.textContent = msg;
      deps.onToast(msg);
      return true;
    }
  }

  // 冲突处理三按钮事件
  upsizeOuterBtn?.addEventListener("click", () => {
    if (!activeConflict || !activeConflict.recommendedOuterSize) return;
    const ext = activeConflict as PendingConflictPrompt & {
      stagedSelection?: Record<SlotName, string | null>;
      stagedSizes?: Record<SlotName, string>;
    };
    const nextSel = ext.stagedSelection ? { ...ext.stagedSelection } : { ...deps.getSelection() };
    const nextSizes: Record<SlotName, string> = ext.stagedSizes
      ? { ...ext.stagedSizes, outerwear: activeConflict.recommendedOuterSize }
      : { ...sizeBySlot, outerwear: activeConflict.recommendedOuterSize };
    hideConflictBar();
    deps.restoreSelection?.(nextSel);
    void scheduleAdaptation("size-switch", "outerwear", { selection: nextSel, sizeBySlot: nextSizes });
  });

  removeOuterBtn?.addEventListener("click", () => {
    const ext = activeConflict as (PendingConflictPrompt & {
      stagedSelection?: Record<SlotName, string | null>;
      stagedSizes?: Record<SlotName, string>;
    }) | null;
    const nextSel: Record<SlotName, string | null> = ext?.stagedSelection
      ? { ...ext.stagedSelection, outerwear: null }
      : { ...deps.getSelection(), outerwear: null };
    const nextSizes: Record<SlotName, string> = ext?.stagedSizes ? { ...ext.stagedSizes } : { ...sizeBySlot };
    hideConflictBar();
    deps.restoreSelection?.(nextSel);
    void scheduleAdaptation("selection-change", "inner_top", { selection: nextSel, sizeBySlot: nextSizes });
  });

  cancelConflictBtn?.addEventListener("click", () => {
    hideConflictBar();
    restoreFromCommitted("已取消本次修改，保留上一套搭配");
  });

  // 槽位切换事件
  document.querySelectorAll<HTMLButtonElement>("[data-v2-slot]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const s = btn.dataset.v2Slot as SlotName | undefined;
      if (s && s in SLOT_LABELS) {
        activeSlot = s;
        renderSlotControls();
      }
    });
  });

  // 同机位对比 A / B
  compareBtnA?.addEventListener("click", () => {
    const diag = deps.getDiagnostics();
    compareA = {
      label: `A · ${activePresetId} · ${SLOT_LABELS[activeSlot]} ${sizeBySlot[activeSlot]}`,
      imgDataUrl: deps.captureSnapshot(),
      camera: deps.getCameraState(),
      diag,
    };
    renderCompare();
    deps.onToast("已锁定当前机位为对比 A");
  });

  compareBtnB?.addEventListener("click", () => {
    if (!compareA) {
      deps.onToast("请先点击「锁定对比 A」");
      return;
    }
    deps.setCameraState(compareA.camera);
    const diag = deps.getDiagnostics();
    compareB = {
      label: `B · ${activePresetId} · ${SLOT_LABELS[activeSlot]} ${sizeBySlot[activeSlot]}`,
      imgDataUrl: deps.captureSnapshot(),
      camera: compareA.camera,
      diag,
    };
    renderCompare();
    deps.onToast("已完成同机位 A/B 对比");
  });

  compareClearBtn?.addEventListener("click", () => {
    compareA = null;
    compareB = null;
    renderCompare();
  });

  openBodyBtn?.addEventListener("click", () => {
    if (errEl) errEl.hidden = true;
    dialog?.showModal();
  });
  closeX?.addEventListener("click", () => dialog?.close());

  form?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const cat = deps.getCatalog();
    if (!cat || cat.source !== "remote") {
      if (errEl) {
        errEl.textContent = "请先连接远端 2.0 服务端再生成自定义全身人台";
        errEl.hidden = false;
      }
      return;
    }
    if (submitBtn) submitBtn.disabled = true;
    if (errEl) errEl.hidden = true;
    try {
      const num = (id: string) => Number((document.getElementById(id) as HTMLInputElement).value);
      const res = await generateCustomBody(cat, {
        height_cm: num("v2BodyHeight"),
        weight_kg: num("v2BodyWeight"),
        chest_cm: num("v2BodyChest"),
        waist_cm: num("v2BodyWaist"),
        hip_cm: num("v2BodyHip"),
        engine: "auto",
        register_preset: true,
      });
      dialog?.close();
      const nextUrl = resolveRemoteAssetUrl(cat.baseUrl, res.asset_url);
      presets = await fetchBodyPresets(cat.baseUrl, cat.token).catch(() => presets);
      await scheduleAdaptation("body-switch", undefined, {
        presetId: res.person_id,
        bodyUrlOverride: nextUrl,
      });
      deps.onToast(`已生成并切换专属人台 ${res.person_id}（${res.generation_engine}）`);
    } catch (err) {
      if (errEl) {
        errEl.textContent = err instanceof Error ? err.message : "生成失败";
        errEl.hidden = false;
      }
    } finally {
      if (submitBtn) submitBtn.disabled = false;
    }
  });

  shareBtn?.addEventListener("click", async () => {
    const cat = deps.getCatalog();
    const sel = deps.getSelection();
    const gids = (["inner_top", "bottom", "outerwear"] as SlotName[])
      .map((s) => sel[s])
      .filter((id): id is string => Boolean(id));
    if (!cat || cat.source !== "remote") {
      deps.onToast("请先连接远端服务端后再生成分享链接");
      return;
    }
    if (!gids.length) {
      deps.onToast("请先至少选择一件试穿成衣");
      return;
    }
    try {
      const garmentSizes: Record<string, string> = {};
      (["inner_top", "bottom", "outerwear"] as SlotName[]).forEach((s) => {
        const gid = sel[s];
        if (gid && sizeBySlot[s]) {
          garmentSizes[gid] = sizeBySlot[s];
        }
      });
      const created = await createOutfitShare(cat, {
        person_id: cat.personId,
        catalog_version: cat.catalogVersion,
        garment_ids: gids,
        garment_sizes: garmentSizes,
        title: `衣序搭配（${gids.length} 件）`,
      });
      lastShareId = created.share_id;
      if (cancelShareBtn) cancelShareBtn.hidden = false;
      if (shareHintEl) shareHintEl.textContent = `分享码：${created.share_id}`;
      const shareLink = `${window.location.origin}${window.location.pathname}?share=${encodeURIComponent(created.share_id)}`;
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(shareLink).catch(() => {});
      }
      deps.onToast(`已生成只读分享链接（${created.share_id}）`);
    } catch (err) {
      deps.onToast(err instanceof Error ? err.message : "生成分享链接失败");
    }
  });

  cancelShareBtn?.addEventListener("click", async () => {
    const cat = deps.getCatalog();
    if (!cat || !lastShareId) return;
    try {
      await deleteOutfitShare(cat, lastShareId);
      deps.onToast(`已取消分享 ${lastShareId}`);
      lastShareId = null;
      cancelShareBtn.hidden = true;
      if (shareHintEl) shareHintEl.textContent = "已取消分享";
    } catch (err) {
      deps.onToast(err instanceof Error ? err.message : "取消分享失败");
    }
  });

  renderPresets();
  renderSlotControls();
  return {
    syncCatalog,
    refreshFitForSelection,
    scheduleAdaptation,
    inspectShareFromUrl,
    getActiveAdaptedUrls,
    getActiveBodyOverride,
    getEventStats: () => {
      const vals = [...eventLedger.values()];
      return {
        reported: vals.filter((v) => v.state === "REPORTED").length,
        blocked: vals.filter((v) => v.state === "BLOCKED_CONFLICT").length,
        failed: vals.filter((v) => v.state === "FAILED").length,
        stale: vals.filter((v) => v.state === "STALE").length,
      };
    },
    getState: () => ({
      activePresetId,
      activeSlot,
      sizeBySlot: { ...sizeBySlot },
      adaptStateBySlot: cloneStates(adaptStateBySlot),
      adaptedUrlBySlot: { ...adaptedUrlBySlot },
      conflict: activeConflict ? { level: activeConflict.level, reasons: [...activeConflict.reasons] } : null,
      committedPresetId: lastCommitted?.presetId ?? null,
      committedSizes: lastCommitted ? { ...lastCommitted.sizeBySlot } : null,
    }),
  };
}
