/**
 * OOTD ATELIER — "On-the-Rack" Digital Showroom Controller
 *
 * Implements 100% fidelity across all 3 interactive states:
 *   1. RACK_OVERVIEW  — metallic rail + fluid 340ms hover accordion parting + front unfold
 *   2. ITEM_FOCUS     — 600ms shared-canvas depth-of-field bokeh (blur 15px, scale 0.92),
 *                       420ms true 3D Y-axis FRONT/BACK flip, 500ms carousel with synced
 *                       bokeh rack pan, staggered hanging swatch tags + 400ms bottom-to-top
 *                       feathered alpha-mask color wipe (zero flicker under rapid clicks)
 *   3. PDP_VIEW       — 55/45 high-contrast split-screen (#0A0A0A / #F4F4F2) with synced
 *                       colour wipe, size grid, quantity stepper, cart micro-feedback &
 *                       direct "TRY ON IN 3D STUDIO" link into our live Three.js + backend stage
 *
 * Also supports live user 2D garment upload (PNG/JPG front + optional back) right onto the rack!
 */

import "./rackShowroom.css";
import {
  INITIAL_RACK_CATALOG,
  RACK_MARQUEE_PHRASES,
  type GarmentSilhouette,
  type RackColorway,
  type RackItem,
} from "./data/rackCatalog";
import { renderGarmentFaceSvg, renderGarmentSideSvg } from "./rackArtwork";
import { escapeHtml } from "./dom";

export type ShowroomMode = "RACK_OVERVIEW" | "ITEM_FOCUS" | "PDP_VIEW";

export interface RackShowroomCallbacks {
  onEnter3DStudio: (linkedAssetId?: string) => void;
  onOpenAccount: () => void;
  getBackendStatus: () => { online: boolean; label: string; baseUrl: string };
  onToast: (msg: string) => void;
}

export interface RackShowroomHandle {
  openShowroom: () => void;
  closeShowroom: () => void;
  isVisible: () => boolean;
  setBackendStatus: (online: boolean, label: string) => void;
}

export function createRackShowroom(
  mountEl: HTMLElement,
  callbacks: RackShowroomCallbacks
): RackShowroomHandle {
  const items: RackItem[] = INITIAL_RACK_CATALOG.map((it) => ({
    ...it,
    colorways: it.colorways.map((c) => ({ ...c })),
  }));

  let mode: ShowroomMode = "RACK_OVERVIEW";
  let hoveredIndex: number | null = null;
  let lastActiveIndex = 1; // Default highlight: 2DGS Sculpted Hoodie
  let focusedIndex = 1;
  let focusFace: "front" | "back" = "front";
  let pdpFace: "front" | "back" = "front";
  let selectedSize = "M";
  let selectedQty = 1;
  let cartCount = 0;
  let isCarouselAnimating = false;
  let wipeTimer: number | null = null;
  let pdpWipeTimer: number | null = null;

  // Per-item active colorway index
  const activeColorByItem = new Map<string, number>();
  items.forEach((it) => activeColorByItem.set(it.id, 0));

  function getActiveColorIndex(item: RackItem): number {
    return activeColorByItem.get(item.id) ?? 0;
  }

  function getActiveColor(item: RackItem): RackColorway {
    return item.colorways[getActiveColorIndex(item)] || item.colorways[0];
  }

  // Build initial persistent DOM shell (Persistent Bottom Marquee stays mounted forever!)
  const tickerItemsHtml = RACK_MARQUEE_PHRASES.map(
    (p) => `<span class="rack-ticker-item">${escapeHtml(p)}</span><span class="rack-ticker-sep" aria-hidden="true">•</span>`
  ).join("");

  mountEl.dataset.mode = mode;
  mountEl.innerHTML = `
    <!-- Top Gallery Header -->
    <header class="rack-header" aria-label="衣架展厅导航">
      <div class="rack-header-left">
        <button type="button" class="rack-nav-link" id="rackAboutBtn">ABOUT</button>
        <button type="button" class="rack-nav-link rack-nav-link--studio" id="rackGo3dBtn">
          <span class="rack-backend-dot" id="rackBackendDot" aria-hidden="true"></span>
          <span>3D STUDIO ↗</span>
        </button>
      </div>

      <div class="rack-brand-emblem" aria-label="衣序 OOTD ATELIER">
        <img class="rack-emblem-mascot" src="/rack-assets/mascot-bunny.png" alt="衣序吉祥物小蓝兔" width="28" height="28" />
        <span class="rack-emblem-mark"><span>OOTD</span></span>
        <span class="rack-emblem-sub">ATELIER</span>
      </div>

      <div class="rack-header-right">
        <button type="button" class="rack-nav-link rack-nav-link--hide-sm" id="rackUpload2dBtn">+ 2D 挂衣</button>
        <button type="button" class="rack-nav-link" id="rackContactBtn">CONTACT</button>
      </div>
    </header>

    <!-- Focus Mode CLOSE × -->
    <button type="button" class="rack-focus-close" id="rackFocusCloseBtn" aria-label="关闭单品聚焦返回衣架">
      CLOSE ×
    </button>

    <!-- Shared Spatial Gallery Stage (Overview + Depth-of-Field Focus) -->
    <div class="rack-stage" id="rackStage">
      <!-- Metallic Brushed-Silver Cylindrical Rail -->
      <div class="rack-rail-assembly" aria-hidden="true">
        <span class="rack-rail-flange rack-rail-flange--left"></span>
        <span class="rack-rail-bar"></span>
        <span class="rack-rail-flange rack-rail-flange--right"></span>
      </div>

      <!-- Persistent Rack Track (transforms into heavily blurred bokeh layer in Focus mode) -->
      <div class="rack-track-wrap" id="rackTrackWrap">
        <div class="rack-track" id="rackTrack" role="list" aria-label="挂衣展架"></div>
      </div>

      <!-- Overview bottom CTA -->
      <div class="rack-overview-cta">
        <button type="button" class="rack-pill-btn" id="rackOverviewPdpBtn">SEE AVAILABILITY</button>
        <button type="button" class="rack-pill-btn" id="rackOverview3dBtn">3D 试衣间 ↗</button>
      </div>
      <div class="rack-overview-hint">HOVER RACK TO PART • CLICK GARMENT TO INSPECT • 悬停拨开衣架，点击进入单品聚焦</div>

      <!-- Focus Mode Foreground Hero Layer -->
      <div class="rack-focus-layer" id="rackFocusLayer" aria-hidden="true">
        <button type="button" class="rack-carousel-arrow rack-carousel-arrow--prev" id="rackPrevBtn" aria-label="上一件衣物">←</button>
        <button type="button" class="rack-carousel-arrow rack-carousel-arrow--next" id="rackNextBtn" aria-label="下一件衣物">→</button>

        <div class="rack-focus-stage-wrap" id="rackFocusStageWrap">
          <div class="rack-flip-perspective" id="rackFlipPerspective">
            <div class="rack-flip-card" id="rackFlipCard">
              <!-- FRONT FACE with 2-layer bottom-to-top feathered wipe stack -->
              <div class="rack-flip-face rack-flip-face--front">
                <div class="rack-wipe-stack">
                  <div class="rack-wipe-layer rack-wipe-layer--base" id="focusFrontBase"></div>
                  <div class="rack-wipe-layer rack-wipe-layer--incoming" id="focusFrontIncoming"></div>
                </div>
              </div>
              <!-- BACK FACE with synced 2-layer bottom-to-top feathered wipe stack -->
              <div class="rack-flip-face rack-flip-face--back">
                <div class="rack-wipe-stack">
                  <div class="rack-wipe-layer rack-wipe-layer--base" id="focusBackBase"></div>
                  <div class="rack-wipe-layer rack-wipe-layer--incoming" id="focusBackIncoming"></div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- Staggered Controls below Hero Garment -->
        <div class="rack-focus-controls">
          <h2 class="rack-focus-title" id="rackFocusTitle"></h2>
          <div class="rack-face-toggle" id="rackFaceToggle" role="group" aria-label="正反面切换">
            <span class="rack-face-thumb" aria-hidden="true"></span>
            <button type="button" class="rack-face-btn is-active" data-face="front">FRONT</button>
            <button type="button" class="rack-face-btn" data-face="back">BACK</button>
          </div>
          <div class="rack-focus-links">
            <button type="button" class="rack-text-action" id="rackOpenPdpBtn">SEE AVAILABILITY ↗</button>
            <button type="button" class="rack-text-action rack-text-action--tryon" id="rackFocusTryOnBtn">3D TRY-ON ↗</button>
          </div>
        </div>
      </div>

      <!-- Physical Hanging Swatch Tags anchored straight to top edge of viewport -->
      <div class="rack-hangtags" id="rackHangtags" aria-label="配色吊牌切换"></div>
    </div>

    <!-- State 3: 50/50 High-Contrast Split-Screen Product Page (PDP_VIEW) -->
    <section class="rack-pdp" id="rackPdp" aria-label="单品详情页" aria-hidden="true">
      <div class="pdp-topbar">
        <button type="button" class="pdp-back-btn" id="pdpBackBtn">← BACK TO RACK</button>
        <div class="rack-brand-emblem">
          <img class="rack-emblem-mascot" src="/rack-assets/mascot-bunny.png" alt="" width="24" height="24" />
          <span class="rack-emblem-mark"><span>OOTD</span></span>
        </div>
        <div class="pdp-topbar-right">
          <button type="button" class="pdp-util-btn" id="pdpGo3dBtn">3D STUDIO ↗</button>
          <span class="pdp-util-btn" id="pdpCartLabel">BAG (0)</span>
        </div>
      </div>

      <div class="pdp-split">
        <!-- Left Pane (~55%, Deep Matte Black #0A0A0A) -->
        <div class="pdp-left">
          <div class="pdp-visual-stage">
            <div class="rack-wipe-stack">
              <div class="rack-wipe-layer rack-wipe-layer--base" id="pdpVisualBase"></div>
              <div class="rack-wipe-layer rack-wipe-layer--incoming" id="pdpVisualIncoming"></div>
            </div>
          </div>
          <div class="pdp-face-switch" id="pdpFaceSwitch" role="group" aria-label="详情图正反面">
            <button type="button" class="is-active" data-pdp-face="front">FRONT</button>
            <button type="button" data-pdp-face="back">BACK</button>
          </div>
        </div>

        <!-- Right Pane (~45%, Clean Light #F4F4F2) -->
        <div class="pdp-right">
          <div>
            <span class="pdp-sku" id="pdpSku"></span>
            <div class="pdp-title-row">
              <h2 class="pdp-title" id="pdpTitle"></h2>
              <span class="pdp-price" id="pdpPrice"></span>
            </div>
          </div>

          <div>
            <span class="pdp-field-label">COLOUR — <strong id="pdpColorName"></strong></span>
            <div class="pdp-color-grid" id="pdpColorGrid"></div>
          </div>

          <div>
            <span class="pdp-field-label">SIZE</span>
            <div class="pdp-size-grid" id="pdpSizeGrid"></div>
          </div>

          <div>
            <span class="pdp-field-label">QUANTITY</span>
            <div class="pdp-qty-row">
              <div class="pdp-stepper">
                <button type="button" id="pdpQtyMinus" aria-label="减少数量">−</button>
                <span id="pdpQtyVal">1</span>
                <button type="button" id="pdpQtyPlus" aria-label="增加数量">+</button>
              </div>
              <span class="pdp-sku" id="pdpBackendHint">LIVE BACKEND SYNCED</span>
            </div>
          </div>

          <div class="pdp-cta-stack">
            <button type="button" class="pdp-add-btn" id="pdpAddBtn">ADD TO CART</button>
            <button type="button" class="pdp-tryon-btn" id="pdpTryOnBtn">TRY ON IN 3D STUDIO ↗</button>
          </div>

          <div>
            <span class="pdp-field-label">MATERIAL &amp; STUDIO NOTES</span>
            <ul class="pdp-bullets" id="pdpBullets"></ul>
          </div>
        </div>
      </div>
    </section>

    <!-- Persistent Bottom Marquee Ticker (NEVER resets across mode changes) -->
    <aside class="rack-ticker" aria-label="展厅滚动公告条">
      <div class="rack-ticker-track">
        <div class="rack-ticker-group">${tickerItemsHtml}${tickerItemsHtml}</div>
        <div class="rack-ticker-group" aria-hidden="true">${tickerItemsHtml}${tickerItemsHtml}</div>
      </div>
    </aside>

    <!-- Info / 2D Upload Modal -->
    <div class="rack-modal-backdrop" id="rackModal" hidden aria-hidden="true">
      <div class="rack-modal" role="dialog" aria-modal="true" aria-labelledby="rackModalTitle">
        <div class="rack-modal-head">
          <h3 id="rackModalTitle">ABOUT OOTD ATELIER</h3>
          <button type="button" class="rack-nav-link" id="rackModalCloseBtn">CLOSE ×</button>
        </div>
        <div class="rack-modal-body" id="rackModalBody"></div>
      </div>
    </div>
  `;

  // DOM refs
  const rackTrack = mountEl.querySelector("#rackTrack") as HTMLElement;
  const rackTrackWrap = mountEl.querySelector("#rackTrackWrap") as HTMLElement;
  const rackFocusLayer = mountEl.querySelector("#rackFocusLayer") as HTMLElement;
  const rackFlipPerspective = mountEl.querySelector("#rackFlipPerspective") as HTMLElement;
  const rackFlipCard = mountEl.querySelector("#rackFlipCard") as HTMLElement;
  const focusFrontBase = mountEl.querySelector("#focusFrontBase") as HTMLElement;
  const focusFrontIncoming = mountEl.querySelector("#focusFrontIncoming") as HTMLElement;
  const focusBackBase = mountEl.querySelector("#focusBackBase") as HTMLElement;
  const focusBackIncoming = mountEl.querySelector("#focusBackIncoming") as HTMLElement;
  const rackFocusTitle = mountEl.querySelector("#rackFocusTitle") as HTMLElement;
  const rackFaceToggle = mountEl.querySelector("#rackFaceToggle") as HTMLElement;
  const rackHangtags = mountEl.querySelector("#rackHangtags") as HTMLElement;
  const rackPdp = mountEl.querySelector("#rackPdp") as HTMLElement;
  const pdpVisualBase = mountEl.querySelector("#pdpVisualBase") as HTMLElement;
  const pdpVisualIncoming = mountEl.querySelector("#pdpVisualIncoming") as HTMLElement;
  const pdpFaceSwitch = mountEl.querySelector("#pdpFaceSwitch") as HTMLElement;
  const pdpSku = mountEl.querySelector("#pdpSku") as HTMLElement;
  const pdpTitle = mountEl.querySelector("#pdpTitle") as HTMLElement;
  const pdpPrice = mountEl.querySelector("#pdpPrice") as HTMLElement;
  const pdpColorName = mountEl.querySelector("#pdpColorName") as HTMLElement;
  const pdpColorGrid = mountEl.querySelector("#pdpColorGrid") as HTMLElement;
  const pdpSizeGrid = mountEl.querySelector("#pdpSizeGrid") as HTMLElement;
  const pdpQtyVal = mountEl.querySelector("#pdpQtyVal") as HTMLElement;
  const pdpAddBtn = mountEl.querySelector("#pdpAddBtn") as HTMLButtonElement;
  const pdpCartLabel = mountEl.querySelector("#pdpCartLabel") as HTMLElement;
  const pdpBullets = mountEl.querySelector("#pdpBullets") as HTMLElement;
  const pdpBackendHint = mountEl.querySelector("#pdpBackendHint") as HTMLElement;
  const rackBackendDot = mountEl.querySelector("#rackBackendDot") as HTMLElement;
  const rackModal = mountEl.querySelector("#rackModal") as HTMLElement;
  const rackModalTitle = mountEl.querySelector("#rackModalTitle") as HTMLElement;
  const rackModalBody = mountEl.querySelector("#rackModalBody") as HTMLElement;

  /* ========================================================================
     RACK TRACK RENDERING & HOVER ACCORDION PARTING
     ======================================================================== */
  function renderRackTrack(): void {
    rackTrack.innerHTML = items
      .map((item, idx) => {
        const cw = getActiveColor(item);
        const expanded = mode === "RACK_OVERVIEW" && hoveredIndex === idx;
        const focusedSlot = mode === "ITEM_FOCUS" && focusedIndex === idx;
        return `
          <button
            type="button"
            class="rack-slot ${expanded ? "is-expanded" : ""} ${focusedSlot ? "is-focused-slot" : ""}"
            role="listitem"
            data-rack-idx="${idx}"
            aria-label="${escapeHtml(item.title)} — ${escapeHtml(cw.name)}"
          >
            <span class="rack-slot-visual">
              <span class="rack-slot-side">${renderGarmentSideSvg(item, cw, `r${idx}`)}</span>
              <span class="rack-slot-front">${renderGarmentFaceSvg(item, cw, "front", `r${idx}`)}</span>
            </span>
            <span class="rack-slot-caption">
              <span class="rack-slot-title">${escapeHtml(item.title)}</span>
              <span class="rack-slot-color">${escapeHtml(cw.name)} · ${escapeHtml(item.price)}</span>
            </span>
          </button>
        `;
      })
      .join("");

    rackTrack.querySelectorAll<HTMLButtonElement>(".rack-slot").forEach((slotEl) => {
      const idx = Number(slotEl.dataset.rackIdx);

      slotEl.addEventListener("pointerenter", (e) => {
        if (mode !== "RACK_OVERVIEW" || e.pointerType === "touch") return;
        setHoveredSlot(idx);
      });

      slotEl.addEventListener("focus", () => {
        if (mode !== "RACK_OVERVIEW") return;
        setHoveredSlot(idx);
      });

      slotEl.addEventListener("click", (e) => {
        if (mode !== "RACK_OVERVIEW") return;
        // Touch devices: first tap expands the slot cleanly; second tap enters Focus Mode!
        const isTouchLike = (e as PointerEvent).pointerType === "touch" || window.matchMedia("(hover: none)").matches;
        if (isTouchLike && hoveredIndex !== idx) {
          setHoveredSlot(idx);
          return;
        }
        enterFocusMode(idx);
      });
    });

    updateBokehRackPan();
  }

  function setHoveredSlot(idx: number | null): void {
    if (hoveredIndex === idx) return;
    hoveredIndex = idx;
    if (idx !== null) lastActiveIndex = idx;
    rackTrack.querySelectorAll<HTMLElement>(".rack-slot").forEach((el) => {
      const i = Number(el.dataset.rackIdx);
      el.classList.toggle("is-expanded", mode === "RACK_OVERVIEW" && hoveredIndex === i);
    });
  }

  rackTrack.addEventListener("pointerleave", (e) => {
    if (mode !== "RACK_OVERVIEW" || e.pointerType === "touch") return;
    setHoveredSlot(null);
  });

  function updateBokehRackPan(): void {
    if (mode === "ITEM_FOCUS") {
      const mid = (items.length - 1) / 2;
      const stepPx = 76;
      const panX = (mid - focusedIndex) * stepPx;
      rackTrackWrap.style.transform = `scale(0.92)`;
      rackTrack.style.transform = `translate3d(${panX.toFixed(1)}px, 0, 0)`;
    } else {
      rackTrackWrap.style.transform = `scale(1)`;
      rackTrack.style.transform = `translate3d(0, 0, 0)`;
    }

    rackTrack.querySelectorAll<HTMLElement>(".rack-slot").forEach((el) => {
      const i = Number(el.dataset.rackIdx);
      el.classList.toggle("is-focused-slot", mode === "ITEM_FOCUS" && focusedIndex === i);
      if (mode !== "RACK_OVERVIEW") el.classList.remove("is-expanded");
    });
  }

  /* ========================================================================
     STATE TRANSITIONS: RACK_OVERVIEW <-> ITEM_FOCUS <-> PDP_VIEW
     ======================================================================== */
  function setMode(next: ShowroomMode): void {
    mode = next;
    mountEl.dataset.mode = next;
    rackFocusLayer.setAttribute("aria-hidden", next === "ITEM_FOCUS" ? "false" : "true");
    rackPdp.setAttribute("aria-hidden", next === "PDP_VIEW" ? "false" : "true");
    updateBokehRackPan();
  }

  function enterFocusMode(idx: number): void {
    focusedIndex = ((idx % items.length) + items.length) % items.length;
    lastActiveIndex = focusedIndex;
    hoveredIndex = null;
    focusFace = "front";
    renderFocusContent(false);
    setMode("ITEM_FOCUS");
  }

  function exitFocusMode(): void {
    // Re-sync rack slot colors in case user switched colorways while focused
    renderRackTrack();
    setMode("RACK_OVERVIEW");
  }

  function renderFocusContent(preserveFace: boolean): void {
    const item = items[focusedIndex];
    const cw = getActiveColor(item);
    if (!preserveFace) focusFace = "front";

    if (wipeTimer !== null) {
      window.clearTimeout(wipeTimer);
      wipeTimer = null;
    }

    focusFrontBase.innerHTML = renderGarmentFaceSvg(item, cw, "front", `fbase-${focusedIndex}`);
    focusBackBase.innerHTML = renderGarmentFaceSvg(item, cw, "back", `bbase-${focusedIndex}`);
    focusFrontIncoming.classList.remove("is-wiping");
    focusFrontIncoming.innerHTML = "";
    focusBackIncoming.classList.remove("is-wiping");
    focusBackIncoming.innerHTML = "";

    rackFocusTitle.textContent = `${item.title} — ${cw.name}`;
    syncFocusFaceToggle();
    renderHangtags(item);
  }

  function syncFocusFaceToggle(): void {
    const isBack = focusFace === "back";
    rackFlipCard.classList.toggle("is-flipped", isBack);
    rackFaceToggle.classList.toggle("is-back", isBack);
    rackFaceToggle.querySelectorAll<HTMLButtonElement>(".rack-face-btn").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.face === focusFace);
    });
  }

  /* ========================================================================
     FOCUS INTERACTION C: STAGGERED HANGING SWATCH TAGS + FEATHERED COLOR WIPE
     ======================================================================== */
  function renderHangtags(item: RackItem): void {
    if (item.colorways.length <= 1) {
      rackHangtags.classList.remove("has-tags");
      rackHangtags.innerHTML = "";
      return;
    }

    const activeIdx = getActiveColorIndex(item);
    // Staggered physical drop heights (e.g., base 84px + 0px / +18px / +34px)
    const drops = [84, 102, 118, 134];

    rackHangtags.innerHTML = item.colorways
      .map((cw, idx) => {
        const stringH = drops[idx % drops.length];
        const selected = idx === activeIdx;
        return `
          <div class="rack-tag-unit ${selected ? "is-selected" : ""}" data-cw-idx="${idx}">
            <span class="rack-tag-string" style="height:${stringH}px" aria-hidden="true"></span>
            <button
              type="button"
              class="rack-tag-card"
              style="background:${cw.swatchHex}; color:${cw.inkHex};"
              aria-label="切换配色：${escapeHtml(cw.name)}"
              aria-pressed="${selected ? "true" : "false"}"
            >
              <span class="rack-tag-hole" aria-hidden="true"></span>
              <span class="rack-tag-label">${escapeHtml(cw.shortLabel)}</span>
            </button>
          </div>
        `;
      })
      .join("");

    rackHangtags.classList.add("has-tags");

    rackHangtags.querySelectorAll<HTMLElement>(".rack-tag-unit").forEach((unit) => {
      const cwIdx = Number(unit.dataset.cwIdx);
      unit.querySelector("button")?.addEventListener("click", () => {
        triggerFocusColorWipe(cwIdx);
      });
    });
  }

  /**
   * Bottom-to-Top Feathered Curtain Wipe (400ms cubic-bezier(0.22, 1, 0.36, 1)).
   * Handles rapid consecutive clicks cleanly by promoting any in-flight colorway
   * immediately to base before launching the next bottom-to-top wipe!
   */
  function triggerFocusColorWipe(targetCwIdx: number): void {
    const item = items[focusedIndex];
    const prevIdx = getActiveColorIndex(item);
    if (targetCwIdx === prevIdx || !item.colorways[targetCwIdx]) return;

    // If a wipe is already mid-flight, promote previous target to base immediately (zero flicker!)
    if (wipeTimer !== null) {
      window.clearTimeout(wipeTimer);
      wipeTimer = null;
      const curCw = getActiveColor(item);
      focusFrontBase.innerHTML = renderGarmentFaceSvg(item, curCw, "front", `fbase-${focusedIndex}-${Date.now()}`);
      focusBackBase.innerHTML = renderGarmentFaceSvg(item, curCw, "back", `bbase-${focusedIndex}-${Date.now()}`);
      focusFrontIncoming.classList.remove("is-wiping");
      focusBackIncoming.classList.remove("is-wiping");
    }

    activeColorByItem.set(item.id, targetCwIdx);
    const nextCw = item.colorways[targetCwIdx];
    const stamp = `${focusedIndex}-${targetCwIdx}-${Date.now()}`;

    // Update title & hangtag selected state right away
    rackFocusTitle.textContent = `${item.title} — ${nextCw.name}`;
    rackHangtags.querySelectorAll<HTMLElement>(".rack-tag-unit").forEach((u) => {
      const isSel = Number(u.dataset.cwIdx) === targetCwIdx;
      u.classList.toggle("is-selected", isSel);
      u.querySelector("button")?.setAttribute("aria-pressed", isSel ? "true" : "false");
    });

    // Mount incoming colorway on BOTH front and back faces, reset mask-position to 0% 0%
    focusFrontIncoming.classList.remove("is-wiping");
    focusBackIncoming.classList.remove("is-wiping");
    focusFrontIncoming.innerHTML = renderGarmentFaceSvg(item, nextCw, "front", `finc-${stamp}`);
    focusBackIncoming.innerHTML = renderGarmentFaceSvg(item, nextCw, "back", `binc-${stamp}`);

    // Force layout flush so the transition from 0% 0% -> 0% 100% triggers deterministically
    void focusFrontIncoming.offsetWidth;
    focusFrontIncoming.classList.add("is-wiping");
    focusBackIncoming.classList.add("is-wiping");

    wipeTimer = window.setTimeout(() => {
      wipeTimer = null;
      focusFrontBase.innerHTML = renderGarmentFaceSvg(item, nextCw, "front", `fprom-${stamp}`);
      focusBackBase.innerHTML = renderGarmentFaceSvg(item, nextCw, "back", `bprom-${stamp}`);
      focusFrontIncoming.classList.remove("is-wiping");
      focusBackIncoming.classList.remove("is-wiping");
      focusFrontIncoming.innerHTML = "";
      focusBackIncoming.innerHTML = "";
    }, 420);
  }

  /* ========================================================================
     FOCUS INTERACTION B: CAROUSEL WITH SYNCED BOKEH RACK PAN (~500ms)
     ======================================================================== */
  function stepFocusCarousel(dir: 1 | -1): void {
    if (mode !== "ITEM_FOCUS" || isCarouselAnimating) return;
    isCarouselAnimating = true;

    const exitClass = dir === 1 ? "is-exit-left" : "is-exit-right";
    const enterFromClass = dir === 1 ? "is-enter-from-right" : "is-enter-from-left";

    // 1. Outgoing hero twists partway toward side-profile (rotateY ±65deg) + blur(5px) + slides out
    rackFlipPerspective.classList.add(exitClass);

    // 2. Update focusedIndex & pan heavily blurred background rack silhouettes in sync!
    focusedIndex = (focusedIndex + dir + items.length) % items.length;
    lastActiveIndex = focusedIndex;
    updateBokehRackPan();

    window.setTimeout(() => {
      // 3. Swap to incoming item starting angled/blurred on the opposite side
      rackFlipPerspective.classList.remove(exitClass);
      rackFlipPerspective.classList.add(enterFromClass);
      renderFocusContent(false);

      // Force style flush then untwist smoothly into sharp center focus
      void rackFlipPerspective.offsetWidth;
      rackFlipPerspective.classList.remove(enterFromClass);

      window.setTimeout(() => {
        isCarouselAnimating = false;
      }, 360);
    }, 210);
  }

  /* ========================================================================
     STATE 3: 50/50 SPLIT-SCREEN PDP VIEW
     ======================================================================== */
  function openPdpFor(idx: number): void {
    focusedIndex = ((idx % items.length) + items.length) % items.length;
    lastActiveIndex = focusedIndex;
    pdpFace = focusFace;
    selectedQty = 1;
    renderPdpContent();
    setMode("PDP_VIEW");
  }

  function renderPdpContent(): void {
    const item = items[focusedIndex];
    const cw = getActiveColor(item);
    const activeCwIdx = getActiveColorIndex(item);

    pdpSku.textContent = `${item.skuCode} · ${item.category}`;
    pdpTitle.textContent = item.title;
    pdpPrice.textContent = item.price;
    pdpColorName.textContent = cw.name;
    pdpQtyVal.textContent = String(selectedQty);
    pdpAddBtn.classList.remove("is-added");
    pdpAddBtn.textContent = "ADD TO CART";

    const st = callbacks.getBackendStatus();
    pdpBackendHint.textContent = st.online ? `LIVE BACKEND · ${st.label}` : "STUDIO LOCAL ARCHIVE";

    pdpVisualBase.innerHTML = renderGarmentFaceSvg(item, cw, pdpFace, `pdpbase-${focusedIndex}`);
    pdpVisualIncoming.classList.remove("is-wiping");
    pdpVisualIncoming.innerHTML = "";

    pdpFaceSwitch.querySelectorAll<HTMLButtonElement>("button").forEach((b) => {
      b.classList.toggle("is-active", b.dataset.pdpFace === pdpFace);
    });

    pdpColorGrid.innerHTML = item.colorways
      .map(
        (c, i) => `
        <button type="button" class="pdp-rect-btn ${i === activeCwIdx ? "is-active" : ""}" data-pdp-cw="${i}">
          <span class="pdp-swatch-chip" style="background:${c.swatchHex}"></span>
          <span>${escapeHtml(c.name)}</span>
        </button>
      `
      )
      .join("");

    pdpColorGrid.querySelectorAll<HTMLButtonElement>("button").forEach((btn) => {
      btn.addEventListener("click", () => {
        const nextIdx = Number(btn.dataset.pdpCw);
        triggerPdpColorWipe(nextIdx);
      });
    });

    pdpSizeGrid.innerHTML = item.sizes
      .map(
        (sz) =>
          `<button type="button" class="pdp-rect-btn ${sz === selectedSize ? "is-active" : ""}" data-pdp-size="${escapeHtml(sz)}">${escapeHtml(sz)}</button>`
      )
      .join("");

    pdpSizeGrid.querySelectorAll<HTMLButtonElement>("button").forEach((btn) => {
      btn.addEventListener("click", () => {
        selectedSize = btn.dataset.pdpSize || "M";
        pdpSizeGrid.querySelectorAll<HTMLButtonElement>("button").forEach((b) => {
          b.classList.toggle("is-active", b.dataset.pdpSize === selectedSize);
        });
      });
    });

    pdpBullets.innerHTML = item.details.map((d) => `<li>${escapeHtml(d)}</li>`).join("");
  }

  function triggerPdpColorWipe(nextIdx: number): void {
    const item = items[focusedIndex];
    const prevIdx = getActiveColorIndex(item);
    if (nextIdx === prevIdx || !item.colorways[nextIdx]) return;

    if (pdpWipeTimer !== null) {
      window.clearTimeout(pdpWipeTimer);
      pdpWipeTimer = null;
      const curCw = getActiveColor(item);
      pdpVisualBase.innerHTML = renderGarmentFaceSvg(item, curCw, pdpFace, `pdpb-${Date.now()}`);
      pdpVisualIncoming.classList.remove("is-wiping");
    }

    activeColorByItem.set(item.id, nextIdx);
    const nextCw = item.colorways[nextIdx];
    const stamp = `pdp-${focusedIndex}-${nextIdx}-${Date.now()}`;

    pdpColorName.textContent = nextCw.name;
    pdpColorGrid.querySelectorAll<HTMLButtonElement>("button").forEach((b) => {
      b.classList.toggle("is-active", Number(b.dataset.pdpCw) === nextIdx);
    });

    pdpVisualIncoming.classList.remove("is-wiping");
    pdpVisualIncoming.innerHTML = renderGarmentFaceSvg(item, nextCw, pdpFace, `pdpi-${stamp}`);
    void pdpVisualIncoming.offsetWidth;
    pdpVisualIncoming.classList.add("is-wiping");

    pdpWipeTimer = window.setTimeout(() => {
      pdpWipeTimer = null;
      pdpVisualBase.innerHTML = renderGarmentFaceSvg(item, nextCw, pdpFace, `pdpp-${stamp}`);
      pdpVisualIncoming.classList.remove("is-wiping");
      pdpVisualIncoming.innerHTML = "";
    }, 420);
  }

  /* ========================================================================
     MODALS: ABOUT (+ 2D PNG DROP-IN SPEC), + 2D UPLOAD, CONTACT
     ======================================================================== */
  function openModal(title: string, bodyHtml: string): void {
    rackModalTitle.textContent = title;
    rackModalBody.innerHTML = bodyHtml;
    rackModal.hidden = false;
    rackModal.setAttribute("aria-hidden", "false");
  }

  function closeModal(): void {
    rackModal.hidden = true;
    rackModal.setAttribute("aria-hidden", "true");
  }

  function openAboutModal(): void {
    const st = callbacks.getBackendStatus();
    openModal(
      "ABOUT · 2D 衣服图无缝接入说明",
      `
        <p><strong>衣序（OOTD ATELIER）On-the-Rack 数字衣架展厅</strong> 与 3D 实时试衣间完全打通。当前后端状态：<strong>${escapeHtml(st.label)}</strong>（<code>${escapeHtml(st.baseUrl)}</code>）。</p>
        <p><strong>后续由用户提供 2D 衣服图实现本展厅全套交互的接入方式：</strong></p>
        <div class="rack-spec-box">
1. 配置文件：web/src/data/rackCatalog.ts<br/>
2. 单品每配色预留 assets: { frontUrl, backUrl?, sideUrl? }<br/>
3. 推荐 2D 图片规格：透明背景 PNG（420×560 竖版 3:4），衣领肩线约在顶部 14%，下摆约在 92%，居中对齐即可 100% 锁定自下而上渐变换色与 3D 翻面。<br/>
4. 仅提供 1 张正面图也能直接挂架，展厅会自动生成侧面窄挂与背面卡槽。
        </div>
        <p style="margin-top:12px;">你也可以现在点击顶栏 <strong>「+ 2D 挂衣」</strong>，直接上传本地衣服图片挂上金属衣架体验！</p>
      `
    );
  }

  function openUpload2dModal(): void {
    openModal(
      "+ 上传 2D 衣服图挂上衣架",
      `
        <p>选择一张衣服正面图片（推荐透明底 PNG 或干净纯色背景图），可选附带背面图，上传后会<strong>立即挂到当前金属衣架最右侧</strong>，支持悬停推开、3D 翻面和详情页。</p>
        <form id="rack2dUploadForm" class="rack-form-grid">
          <label class="rack-form-field">
            <span>衣服名称（必填）</span>
            <input id="rack2dTitle" type="text" placeholder="例如 MY CUSTOM JACKET" required maxlength="40" />
          </label>
          <label class="rack-form-field">
            <span>版型与 3D 联动类别</span>
            <select id="rack2dSlot">
              <option value="outerwear">外套（联动 3D 外套层）</option>
              <option value="inner_top">上装内搭（联动 3D 内搭层）</option>
              <option value="bottom">下装长裤（自动换夹裤衣架）</option>
            </select>
          </label>
          <label class="rack-form-field">
            <span>正面 2D 图片（PNG / JPG / WebP，必填）</span>
            <input id="rack2dFrontFile" type="file" accept="image/png,image/jpeg,image/webp" required />
          </label>
          <label class="rack-form-field">
            <span>背面 2D 图片（可选，上传后支持真实 3D 翻面看后背）</span>
            <input id="rack2dBackFile" type="file" accept="image/png,image/jpeg,image/webp" />
          </label>
          <button type="submit" class="pdp-add-btn">立即挂上金属衣架</button>
        </form>
      `
    );

    const form = rackModalBody.querySelector("#rack2dUploadForm") as HTMLFormElement | null;
    form?.addEventListener("submit", (e) => {
      e.preventDefault();
      const titleInput = rackModalBody.querySelector("#rack2dTitle") as HTMLInputElement;
      const slotSelect = rackModalBody.querySelector("#rack2dSlot") as HTMLSelectElement;
      const frontInput = rackModalBody.querySelector("#rack2dFrontFile") as HTMLInputElement;
      const backInput = rackModalBody.querySelector("#rack2dBackFile") as HTMLInputElement;
      const frontFile = frontInput.files?.[0];
      if (!frontFile) return;

      const frontUrl = URL.createObjectURL(frontFile);
      const backFile = backInput.files?.[0];
      const backUrl = backFile ? URL.createObjectURL(backFile) : undefined;
      const slot = (slotSelect.value || "outerwear") as "inner_top" | "outerwear" | "bottom";
      const silhouette: GarmentSilhouette = slot === "bottom" ? "cargo" : slot === "inner_top" ? "tee" : "jacket";
      const linkedAssetId = slot === "bottom" ? "bottom-001" : slot === "inner_top" ? "top-002" : "outer-001";
      const newIdx = items.length;
      const newItem: RackItem = {
        id: `custom-2d-${Date.now()}`,
        skuCode: `2D-0${newIdx + 1}`,
        title: (titleInput.value.trim() || "CUSTOM 2D PIECE").toUpperCase(),
        subtitle: "用户上传 2D 透明/平面衣图",
        category: slot === "bottom" ? "BOTTOM" : slot === "inner_top" ? "INNER TOP" : "OUTERWEAR",
        price: "CUSTOM",
        silhouette,
        linkedAssetId,
        linkedSlot: slot,
        sizes: ["S", "M", "L", "XL"],
        details: [
          "由用户现场上传的 2D 衣服图实时挂架呈现",
          backUrl ? "已绑定正反双面 2D 图片，支持真实 3D Y 轴翻面" : "单面 2D 图模式，可随时补充背面图实现完整翻面",
          "支持一键跳转至 3D 试衣工作室进行全身试穿",
        ],
        colorways: [
          {
            id: "custom-default",
            name: "ORIGINAL 2D",
            shortLabel: "ORIG",
            swatchHex: "#20242A",
            secondaryHex: "#14161A",
            inkHex: "#FFFFFF",
            assets: { frontUrl, backUrl },
          },
        ],
        isUserUploaded: true,
      };
      items.push(newItem);
      activeColorByItem.set(newItem.id, 0);
      closeModal();
      renderRackTrack();
      enterFocusMode(newIdx);
      callbacks.onToast(`已将「${newItem.title}」挂上金属衣架`);
    });
  }

  function openContactModal(): void {
    const st = callbacks.getBackendStatus();
    openModal(
      "CONTACT · 团队联调与账号入口",
      `
        <p><strong>衣序 OOTD ATELIER 项目小队内部预览</strong></p>
        <p>当前连接后端：<code>${escapeHtml(st.baseUrl)}</code>（状态：${escapeHtml(st.label)}）</p>
        <p>仓库地址：<a href="https://github.com/niujin66/ootd_ai" target="_blank" rel="noopener noreferrer" style="text-decoration:underline;">github.com/niujin66/ootd_ai</a></p>
        <p>软件下载官网：<a href="/download/" target="_blank" rel="noopener noreferrer" style="text-decoration:underline;">打开衣序暗调推门下载页 (/download/)</a></p>
        <div style="display:flex;gap:10px;margin-top:16px;flex-wrap:wrap;">
          <button type="button" class="pdp-add-btn" style="flex:1;min-width:160px;" id="modalOpenLoginBtn">登录衣序 ID（解锁全云端）</button>
          <button type="button" class="pdp-tryon-btn" style="flex:1;min-width:160px;" id="modalEnter3dBtn">进入 3D 试衣工作室</button>
        </div>
      `
    );
    rackModalBody.querySelector("#modalOpenLoginBtn")?.addEventListener("click", () => {
      closeModal();
      handle.closeShowroom();
      callbacks.onOpenAccount();
    });
    rackModalBody.querySelector("#modalEnter3dBtn")?.addEventListener("click", () => {
      closeModal();
      handle.closeShowroom();
      callbacks.onEnter3DStudio();
    });
  }

  /* ========================================================================
     EVENT WIRING & KEYBOARD NAVIGATION
     ======================================================================== */
  mountEl.querySelector("#rackAboutBtn")?.addEventListener("click", openAboutModal);
  mountEl.querySelector("#rackUpload2dBtn")?.addEventListener("click", openUpload2dModal);
  mountEl.querySelector("#rackContactBtn")?.addEventListener("click", openContactModal);
  mountEl.querySelector("#rackModalCloseBtn")?.addEventListener("click", closeModal);
  rackModal.addEventListener("click", (e) => {
    if (e.target === rackModal) closeModal();
  });

  mountEl.querySelector("#rackGo3dBtn")?.addEventListener("click", () => {
    handle.closeShowroom();
    callbacks.onEnter3DStudio();
  });

  mountEl.querySelector("#rackOverview3dBtn")?.addEventListener("click", () => {
    const it = items[hoveredIndex ?? lastActiveIndex];
    handle.closeShowroom();
    callbacks.onEnter3DStudio(it?.linkedAssetId);
  });

  mountEl.querySelector("#rackOverviewPdpBtn")?.addEventListener("click", () => {
    openPdpFor(hoveredIndex ?? lastActiveIndex);
  });

  mountEl.querySelector("#rackFocusCloseBtn")?.addEventListener("click", exitFocusMode);
  mountEl.querySelector("#rackPrevBtn")?.addEventListener("click", () => stepFocusCarousel(-1));
  mountEl.querySelector("#rackNextBtn")?.addEventListener("click", () => stepFocusCarousel(1));

  rackFaceToggle.querySelectorAll<HTMLButtonElement>(".rack-face-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const nextFace = btn.dataset.face === "back" ? "back" : "front";
      if (nextFace === focusFace) return;
      focusFace = nextFace;
      syncFocusFaceToggle();
    });
  });

  mountEl.querySelector("#rackOpenPdpBtn")?.addEventListener("click", () => openPdpFor(focusedIndex));
  mountEl.querySelector("#rackFocusTryOnBtn")?.addEventListener("click", () => {
    const it = items[focusedIndex];
    handle.closeShowroom();
    callbacks.onEnter3DStudio(it.linkedAssetId);
  });

  mountEl.querySelector("#pdpBackBtn")?.addEventListener("click", () => {
    renderRackTrack();
    setMode("RACK_OVERVIEW");
  });

  mountEl.querySelector("#pdpGo3dBtn")?.addEventListener("click", () => {
    const it = items[focusedIndex];
    handle.closeShowroom();
    callbacks.onEnter3DStudio(it.linkedAssetId);
  });

  mountEl.querySelector("#pdpTryOnBtn")?.addEventListener("click", () => {
    const it = items[focusedIndex];
    handle.closeShowroom();
    callbacks.onEnter3DStudio(it.linkedAssetId);
  });

  pdpFaceSwitch.querySelectorAll<HTMLButtonElement>("button").forEach((btn) => {
    btn.addEventListener("click", () => {
      const nextFace = btn.dataset.pdpFace === "back" ? "back" : "front";
      if (nextFace === pdpFace) return;
      pdpFace = nextFace;
      const item = items[focusedIndex];
      const cw = getActiveColor(item);
      pdpVisualBase.innerHTML = renderGarmentFaceSvg(item, cw, pdpFace, `pdpface-${Date.now()}`);
      pdpFaceSwitch.querySelectorAll<HTMLButtonElement>("button").forEach((b) => {
        b.classList.toggle("is-active", b.dataset.pdpFace === pdpFace);
      });
    });
  });

  mountEl.querySelector("#pdpQtyMinus")?.addEventListener("click", () => {
    selectedQty = Math.max(1, selectedQty - 1);
    pdpQtyVal.textContent = String(selectedQty);
  });

  mountEl.querySelector("#pdpQtyPlus")?.addEventListener("click", () => {
    selectedQty = Math.min(9, selectedQty + 1);
    pdpQtyVal.textContent = String(selectedQty);
  });

  pdpAddBtn.addEventListener("click", () => {
    cartCount += selectedQty;
    pdpCartLabel.textContent = `BAG (${cartCount})`;
    pdpAddBtn.classList.add("is-added");
    pdpAddBtn.textContent = `ADDED TO BAG (${selectedQty}) ✓`;
    const item = items[focusedIndex];
    const cw = getActiveColor(item);
    callbacks.onToast(`已加入清单：${item.title} · ${cw.name} · ${selectedSize} × ${selectedQty}`);
    window.setTimeout(() => {
      pdpAddBtn.classList.remove("is-added");
      pdpAddBtn.textContent = "ADD TO CART";
    }, 1500);
  });

  // Keyboard shortcuts: ←/→ switch item, F/Space flip front/back, Esc exit Focus/PDP/Modal
  window.addEventListener("keydown", (e) => {
    if (mountEl.classList.contains("is-hidden")) return;
    const tag = (e.target as HTMLElement | null)?.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") {
      if (e.key === "Escape" && !rackModal.hidden) closeModal();
      return;
    }

    if (!rackModal.hidden) {
      if (e.key === "Escape") {
        e.preventDefault();
        closeModal();
      }
      return;
    }

    if (mode === "ITEM_FOCUS") {
      if (e.key === "ArrowLeft") {
        e.preventDefault();
        stepFocusCarousel(-1);
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        stepFocusCarousel(1);
      } else if (e.key === "f" || e.key === "F" || e.key === " ") {
        e.preventDefault();
        focusFace = focusFace === "front" ? "back" : "front";
        syncFocusFaceToggle();
      } else if (e.key === "Escape") {
        e.preventDefault();
        exitFocusMode();
      }
    } else if (mode === "PDP_VIEW") {
      if (e.key === "Escape") {
        e.preventDefault();
        renderRackTrack();
        setMode("RACK_OVERVIEW");
      }
    }
  });

  const handle: RackShowroomHandle = {
    openShowroom: () => {
      mountEl.classList.remove("is-hidden");
      renderRackTrack();
    },
    closeShowroom: () => {
      mountEl.classList.add("is-hidden");
    },
    isVisible: () => !mountEl.classList.contains("is-hidden"),
    setBackendStatus: (online: boolean, label: string) => {
      rackBackendDot.classList.toggle("is-online", online);
      pdpBackendHint.textContent = online ? `LIVE BACKEND · ${label}` : "STUDIO LOCAL ARCHIVE";
    },
  };

  renderRackTrack();
  return handle;
}
