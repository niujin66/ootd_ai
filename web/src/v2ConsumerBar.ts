/**
 * 衣序 2.0 Web 消费者试衣增量控制器：
 * 真实接入体型预设、自定义五围生成、尺码推荐评估、幂等试穿埋点与公开只读分享闭环。
 */

import type { ActiveCatalog } from "./catalog";
import {
  createOutfitShare,
  deleteOutfitShare,
  evaluateProductFit,
  fetchBodyPresets,
  fetchPublicOutfitShare,
  fetchStoreProducts,
  generateCustomBody,
  recordProductTryOn,
  type BodyPreset,
  type MerchantProduct,
} from "./merchantApi";

export interface V2ConsumerBarDeps {
  getCatalog: () => ActiveCatalog | null;
  getSelectedGarmentIds: () => string[];
  onSwitchPerson: (personId: string) => Promise<void>;
  onToast: (msg: string) => void;
}

export function createV2ConsumerBar(deps: V2ConsumerBarDeps) {
  const bar = document.getElementById("v2ConsumerBar") as HTMLElement | null;
  const chipsEl = document.getElementById("v2PresetChips") as HTMLElement | null;
  const fitStatusEl = document.getElementById("v2FitStatus") as HTMLElement | null;
  const openBodyBtn = document.getElementById("v2OpenBodyGenBtn") as HTMLButtonElement | null;
  const shareBtn = document.getElementById("v2ShareOutfitBtn") as HTMLButtonElement | null;
  const cancelShareBtn = document.getElementById("v2CancelShareBtn") as HTMLButtonElement | null;
  const shareHintEl = document.getElementById("v2ShareHint") as HTMLElement | null;

  const dialog = document.getElementById("v2BodyGenDialog") as HTMLDialogElement | null;
  const closeX = document.getElementById("v2CloseBodyGenX") as HTMLButtonElement | null;
  const form = document.getElementById("v2BodyGenForm") as HTMLFormElement | null;
  const errEl = document.getElementById("v2BodyGenErr") as HTMLElement | null;
  const submitBtn = document.getElementById("v2BodyGenSubmit") as HTMLButtonElement | null;

  let presets: BodyPreset[] = [];
  let products: MerchantProduct[] = [];
  let activePresetId = "person-001";
  let lastShareId: string | null = null;
  const reportedEvents = new Set<string>();

  function renderPresets(): void {
    if (!chipsEl) return;
    chipsEl.innerHTML = "";
    const list: Array<{ id: string; label: string }> = presets.length
      ? presets.map((p) => ({ id: p.preset_id, label: p.display_name }))
      : [
          { id: "preset-s", label: "偏瘦 S" },
          { id: "preset-m", label: "标准 M" },
          { id: "preset-l", label: "微胖 L" },
          { id: "person-001", label: "我的形象" },
        ];
    for (const item of list) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `chip-btn${activePresetId === item.id ? " is-active" : ""}`;
      btn.textContent = item.label;
      btn.addEventListener("click", () => {
        activePresetId = item.id;
        renderPresets();
        void refreshFitForSelection();
      });
      chipsEl.appendChild(btn);
    }
  }

  async function refreshFitForSelection(): Promise<void> {
    if (!fitStatusEl) return;
    const cat = deps.getCatalog();
    if (!cat || cat.source !== "remote") {
      fitStatusEl.hidden = true;
      return;
    }
    const gids = deps.getSelectedGarmentIds();
    const matched = products.find((p) => gids.includes(p.asset_id));
    if (!matched) {
      fitStatusEl.hidden = true;
      return;
    }
    try {
      const fit = await evaluateProductFit(cat, {
        product_id: matched.product_id,
        preset_id: activePresetId,
      });
      fitStatusEl.hidden = false;
      fitStatusEl.textContent = `尺码参考（${matched.display_name || matched.product_id}）：推荐 ${fit.recommended_size} 码 · ${fit.explanation || fit.fit_summary}`;
    } catch {
      fitStatusEl.hidden = true;
    }
  }

  async function recordTryOnOnce(assetId: string): Promise<void> {
    const cat = deps.getCatalog();
    if (!cat || cat.source !== "remote") return;
    const prod = products.find((p) => p.asset_id === assetId);
    if (!prod) return;
    const eventId = `web-${prod.product_id}-${activePresetId}-${Date.now().toString(36)}`;
    const dedupKey = `${prod.product_id}|${activePresetId}`;
    if (reportedEvents.has(dedupKey)) return;
    reportedEvents.add(dedupKey);
    try {
      await recordProductTryOn(cat, prod.product_id, eventId);
    } catch {
      reportedEvents.delete(dedupKey);
    }
  }

  async function syncCatalog(cat: ActiveCatalog): Promise<void> {
    if (!bar) return;
    activePresetId = cat.personId || "person-001";
    renderPresets();
    if (cat.source !== "remote") {
      products = [];
      if (fitStatusEl) fitStatusEl.hidden = true;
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
      await refreshFitForSelection();
    } catch {
      // Keep UI functional without blocking main viewer
    }
  }

  async function inspectShareFromUrl(): Promise<void> {
    const params = new URLSearchParams(window.location.search);
    const shareId = params.get("share");
    if (!shareId || !shareHintEl) return;
    const cat = deps.getCatalog();
    const baseUrl = cat?.baseUrl || "/api";
    try {
      const rec = await fetchPublicOutfitShare(baseUrl, shareId);
      const count = rec.garments?.length ?? rec.garment_ids?.length ?? 0;
      shareHintEl.textContent = `只读分享「${rec.title || shareId}」（${count} 件成衣）`;
      deps.onToast(`已打开公开分享搭配：${rec.title || shareId}`);
    } catch (err) {
      shareHintEl.textContent = err instanceof Error ? err.message : "分享链接已失效或已取消";
    }
  }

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
      deps.onToast(`已生成专属人台 ${res.person_id}（${res.generation_engine}）`);
      activePresetId = res.person_id;
      await deps.onSwitchPerson(res.person_id);
      await syncCatalog(deps.getCatalog() || cat);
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
    const gids = deps.getSelectedGarmentIds();
    if (!cat || cat.source !== "remote") {
      deps.onToast("请先连接远端服务端后再生成分享链接");
      return;
    }
    if (!gids.length) {
      deps.onToast("请先至少选择一件试穿成衣");
      return;
    }
    try {
      const created = await createOutfitShare(cat, {
        person_id: cat.personId,
        catalog_version: cat.catalogVersion,
        garment_ids: gids,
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
  return { syncCatalog, refreshFitForSelection, recordTryOnOnce, inspectShareFromUrl };
}
