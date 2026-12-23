/**
 * Web 端 2DGS 环拍视频上传与重建轮询控制器（B-1 模块拆分）。
 *
 * 从 `main.ts` 抽离，严格复用 `dom.ts` 的 `setFileSummary` 防 XSS。
 * 为 B-2「商家 3D 上新工作台」提供可复用的上传 / 轮询 / 取消状态机。
 */

import {
  cancelReconstructJob,
  fetchReconstructJob,
  submitReconstructJob,
  type ActiveCatalog,
  type ReconstructJobStatus,
  type SlotName,
} from "./catalog";
import { setFileSummary } from "./dom";

export const MAX_MERCHANT_VIDEO_BYTES = 512 * 1024 * 1024;

export interface MerchantUploadControllerDeps {
  getBaseCatalog: () => ActiveCatalog | null;
  getActiveCatalog: () => ActiveCatalog | null;
  maxVideoBytes?: number;
  elements: {
    openServerBtn: HTMLElement;
    modeGroup: NodeListOf<HTMLButtonElement>;
    slotGroup: NodeListOf<HTMLButtonElement>;
    slotRow: HTMLElement;
    remoteNotice: HTMLElement;
    videoInput: HTMLInputElement;
    fileSummary: HTMLElement;
    nameInput: HTMLInputElement;
    fastChk: HTMLInputElement;
    progressCard: HTMLElement;
    stageText: HTMLElement;
    progressPct: HTMLElement;
    progressFill: HTMLElement;
    messageText: HTMLElement;
    errorBox: HTMLElement;
    submitBtn: HTMLButtonElement;
    cancelBtn: HTMLButtonElement;
  };
  onOpenServerSettings: () => void;
  onJobSucceeded: (
    targetCatalog: ActiveCatalog,
    latest: ReconstructJobStatus,
    slot: SlotName,
    cleanName: string,
  ) => Promise<void>;
  onToast: (message: string) => void;
}

export interface MerchantUploadController {
  stopPollingAndReset: () => void;
  renderProgress: (job: ReconstructJobStatus) => void;
  dispose: () => void;
}

export function createMerchantUploadController(
  deps: MerchantUploadControllerDeps,
): MerchantUploadController {
  const { elements } = deps;
  const maxBytes = deps.maxVideoBytes ?? MAX_MERCHANT_VIDEO_BYTES;

  let selectedFile: File | null = null;
  let selectedMode: "garment" | "head" = "garment";
  let selectedSlot: SlotName = "outerwear";
  let activePollTimer: number | null = null;
  let activeJobId: string | null = null;

  function showError(message: string): void {
    elements.errorBox.textContent = message;
    elements.errorBox.hidden = false;
  }

  function clearError(): void {
    elements.errorBox.hidden = true;
    elements.errorBox.textContent = "";
  }

  function stopPollingAndReset(): void {
    if (activePollTimer !== null) {
      window.clearInterval(activePollTimer);
      activePollTimer = null;
    }
    activeJobId = null;
    elements.cancelBtn.hidden = true;
    elements.cancelBtn.disabled = false;
    elements.cancelBtn.textContent = "取消重建任务";
    elements.submitBtn.disabled = false;
    elements.submitBtn.textContent = "上传视频并启动 2DGS 重建";
  }

  function renderProgress(job: ReconstructJobStatus): void {
    elements.progressCard.hidden = false;
    elements.stageText.textContent = `阶段：${job.stage}`;
    elements.progressPct.textContent = `${job.progress}%`;
    elements.progressFill.style.width = `${Math.max(2, Math.min(100, job.progress))}%`;
    elements.messageText.textContent = job.message || "正在处理…";
    elements.cancelBtn.hidden = !(job.status === "queued" || job.status === "running");
  }

  const onOpenServerClick = () => {
    deps.onOpenServerSettings();
  };
  elements.openServerBtn.addEventListener("click", onOpenServerClick);

  const modeHandlers: Array<{ el: HTMLButtonElement; fn: () => void }> = [];
  elements.modeGroup.forEach((btn) => {
    const fn = () => {
      selectedMode = (btn.dataset.scanMode || "garment") as "garment" | "head";
      elements.modeGroup.forEach((b) => b.classList.toggle("is-active", b === btn));
      elements.slotRow.hidden = selectedMode === "head";
    };
    btn.addEventListener("click", fn);
    modeHandlers.push({ el: btn, fn });
  });

  const slotHandlers: Array<{ el: HTMLButtonElement; fn: () => void }> = [];
  elements.slotGroup.forEach((btn) => {
    const fn = () => {
      if (btn.disabled) return;
      const nextSlot = (btn.dataset.scanSlot || "outerwear") as SlotName;
      if (nextSlot === "bottom") {
        showError("下装暂不支持视频自动重建，请选择内搭或外套");
        return;
      }
      selectedSlot = nextSlot;
      elements.slotGroup.forEach((b) => b.classList.toggle("is-active", b === btn));
      clearError();
    };
    btn.addEventListener("click", fn);
    slotHandlers.push({ el: btn, fn });
  });

  const onVideoChange = () => {
    const file = elements.videoInput.files?.[0];
    if (!file) return;
    if (file.size > maxBytes) {
      selectedFile = null;
      elements.videoInput.value = "";
      showError(
        `环拍视频过大（${(file.size / (1024 * 1024)).toFixed(1)} MiB），最大允许 ${maxBytes / (1024 * 1024)} MiB`,
      );
      return;
    }
    selectedFile = file;
    const mb = (file.size / (1024 * 1024)).toFixed(1);
    setFileSummary(elements.fileSummary, file.name, `视频大小：${mb} MiB · 已就绪`);
    if (!elements.nameInput.value.trim()) {
      elements.nameInput.value = file.name.replace(/\.[^.]+$/, "").slice(0, 14) || "2DGS 实拍单品";
    }
    clearError();
  };
  elements.videoInput.addEventListener("change", onVideoChange);

  const onCancelClick = async () => {
    const baseCatalog = deps.getBaseCatalog();
    if (!baseCatalog || !activeJobId) return;
    elements.cancelBtn.disabled = true;
    elements.cancelBtn.textContent = "正在取消任务…";
    try {
      const cancelled = await cancelReconstructJob(baseCatalog, activeJobId);
      renderProgress(cancelled);
      if (cancelled.status === "cancelled") {
        stopPollingAndReset();
        deps.onToast("已取消 2DGS 重建任务");
      }
    } catch (err) {
      elements.cancelBtn.disabled = false;
      elements.cancelBtn.textContent = "取消重建任务";
      showError(err instanceof Error ? err.message : "取消任务失败");
    }
  };
  elements.cancelBtn.addEventListener("click", onCancelClick);

  const onSubmitClick = async () => {
    const activeCatalog = deps.getActiveCatalog();
    const baseCatalog = deps.getBaseCatalog();
    if (!activeCatalog || !baseCatalog) return;
    if (activeCatalog.source !== "remote") {
      elements.remoteNotice.hidden = false;
      showError("请先在「工作室设置」连接后端 GPU 服务后再启动 3DGS 视频重建");
      return;
    }
    if (!selectedFile) {
      showError("请先选择一段环拍视频（.mp4 / .mov / .webm）");
      return;
    }
    if (selectedMode === "garment" && selectedSlot === "bottom") {
      showError("下装暂不支持视频自动重建，请选择内搭或外套");
      return;
    }

    const cleanName =
      elements.nameInput.value.trim() ||
      (selectedMode === "head" ? "我的 2DGS 真人头" : "2DGS 实拍衣物");
    clearError();
    elements.submitBtn.disabled = true;
    elements.submitBtn.textContent = "正在上传视频并排队 GPU 重建…";

    if (activePollTimer !== null) {
      window.clearInterval(activePollTimer);
      activePollTimer = null;
    }

    try {
      const submitted = await submitReconstructJob(
        baseCatalog,
        {
          mode: selectedMode,
          displayName: cleanName,
          slot: selectedSlot,
          fast: elements.fastChk.checked,
        },
        selectedFile,
      );
      activeJobId = submitted.job_id;
      elements.cancelBtn.hidden = false;
      elements.cancelBtn.disabled = false;
      elements.cancelBtn.textContent = "取消重建任务";
      renderProgress(submitted);
      elements.submitBtn.textContent = "GPU 2DGS 重建进行中…";

      const targetCatalog = baseCatalog;
      const slotSnapshot = selectedSlot;
      activePollTimer = window.setInterval(async () => {
        try {
          const latest = await fetchReconstructJob(targetCatalog, submitted.job_id);
          renderProgress(latest);
          if (latest.status === "succeeded") {
            stopPollingAndReset();
            await deps.onJobSucceeded(targetCatalog, latest, slotSnapshot, cleanName);
          } else if (latest.status === "cancelled") {
            stopPollingAndReset();
            deps.onToast("重建任务已取消，未发布新资产");
          } else if (latest.status === "failed") {
            stopPollingAndReset();
            showError(latest.error || latest.message || "2DGS 重建失败");
          }
        } catch (pollErr) {
          stopPollingAndReset();
          showError(pollErr instanceof Error ? pollErr.message : "轮询任务状态失败");
        }
      }, 2500);
    } catch (err) {
      stopPollingAndReset();
      showError(err instanceof Error ? err.message : "提交重建任务失败");
    }
  };
  elements.submitBtn.addEventListener("click", onSubmitClick);

  return {
    stopPollingAndReset,
    renderProgress,
    dispose: () => {
      stopPollingAndReset();
      elements.openServerBtn.removeEventListener("click", onOpenServerClick);
      modeHandlers.forEach(({ el, fn }) => el.removeEventListener("click", fn));
      slotHandlers.forEach(({ el, fn }) => el.removeEventListener("click", fn));
      elements.videoInput.removeEventListener("change", onVideoChange);
      elements.cancelBtn.removeEventListener("click", onCancelClick);
      elements.submitBtn.removeEventListener("click", onSubmitClick);
    },
  };
}
