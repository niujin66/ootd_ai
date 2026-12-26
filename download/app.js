/**
 * 衣序 OOTD ATELIER — Interactive Wardrobe Portal, Throwable Deck & Build Sheet
 *
 * Motion contract:
 * 1. Only adds `html.has-motion` when `prefers-reduced-motion: reduce` is NOT set,
 *    ensuring no-JS and reduced-motion views immediately show the finished page.
 * 2. Wardrobe portal (doors, photo settle, duotone overlay, accent dots, split
 *    wordmark scale + tracking tightening + outward travel) is 100% bound to
 *    scroll position so it plays cleanly in both directions.
 * 3. Statement floating orb drifts and rotates reversibly with scroll position.
 * 4. Entry reveals outside the portal fire ONCE and never un-reveal.
 * 5. Throwable card deck supports mouse, touch (pan-y preserved), and keyboard.
 */

(() => {
  'use strict';

  const prefersReduced =
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  if (!prefersReduced) {
    document.documentElement.classList.add('has-motion');
  }

  const clamp = (v, min, max) => Math.min(max, Math.max(min, v));
  const lerp = (a, b, t) => a + (b - a) * t;
  const smoothstep = (t) => t * t * (3 - 2 * t);

  /* ========================================================================
     1. WARDROBE OPENING PORTAL & STATEMENT ORB (Scroll-bound, reversible)
     ======================================================================== */
  const portalSection = document.getElementById('portal');
  const portalPhotoWrap = document.getElementById('portalPhotoWrap');
  const portalDuotone = document.getElementById('portalDuotone');
  const doorLeft = document.getElementById('doorLeft');
  const doorRight = document.getElementById('doorRight');
  const dotAmber = document.getElementById('portalDotAmber');
  const dotTeal = document.getElementById('portalDotTeal');
  const portalTitle = document.getElementById('portalTitle');
  const wordLeft = document.getElementById('portalWordLeft');
  const wordRight = document.getElementById('portalWordRight');
  const subcaption = document.getElementById('portalSubcaption');
  const openPctEl = document.getElementById('portalOpenPct');
  const scrollPromptEl = document.getElementById('portalScrollPrompt');

  const statementSection = document.getElementById('statement');
  const statementOrb = document.getElementById('statementOrb');

  let leftWordBaseWidth = 260;
  let rightWordBaseWidth = 340;

  function measureWordmarkHalves() {
    if (wordLeft) leftWordBaseWidth = wordLeft.offsetWidth || 260;
    if (wordRight) rightWordBaseWidth = wordRight.offsetWidth || 340;
  }

  function updateScrollDrivenStages() {
    const vh = window.innerHeight || 900;
    const vw = window.innerWidth || 1440;

    if (portalSection && !prefersReduced) {
      const rect = portalSection.getBoundingClientRect();
      const maxTravel = Math.max(1, portalSection.offsetHeight - vh);
      const rawProgress = clamp(-rect.top / maxTravel, 0, 1);
      const p = smoothstep(rawProgress);

      // 1) Wardrobe double doors part outward past their own width (0% -> ±106%)
      const doorShift = p * 106;
      if (doorLeft) doorLeft.style.transform = `translate3d(${-doorShift.toFixed(3)}%, 0, 0)`;
      if (doorRight) doorRight.style.transform = `translate3d(${doorShift.toFixed(3)}%, 0, 0)`;

      // 2) Full-bleed wardrobe photo settles from overscale (1.16 -> 1.0)
      const imgScale = lerp(1.16, 1.0, p);
      if (portalPhotoWrap) {
        portalPhotoWrap.style.transform = `scale(${imgScale.toFixed(4)})`;
      }

      // 3) Duotone overlay rises from 0 to subtle 0.24
      if (portalDuotone) {
        portalDuotone.style.opacity = lerp(0, 0.24, p).toFixed(4);
      }

      // 4) Two centre accent dots travel toward opposite corners
      const dotX = lerp(12, vw * 0.41, p);
      const dotY = lerp(0, vh * 0.34, p);
      if (dotAmber) {
        dotAmber.style.transform = `translate3d(${-dotX.toFixed(2)}px, ${-dotY.toFixed(2)}px, 0)`;
      }
      if (dotTeal) {
        dotTeal.style.transform = `translate3d(${dotX.toFixed(2)}px, ${dotY.toFixed(2)}px, 0)`;
      }

      // 5) Signature Portal Title: scales UP while SIMULTANEOUSLY tightening
      //    letter-spacing and pushing its two spans outward toward opposite edges.
      const isNarrow = vw <= 680;
      const titleScale = lerp(1.0, isNarrow ? 1.14 : 1.22, p);
      const trackingEm = lerp(isNarrow ? 0.035 : 0.075, -0.025, p);
      const edgeSpread = vw * (isNarrow ? 0.05 : 0.085);
      const leftTravel = -(leftWordBaseWidth * 0.52 + edgeSpread) * p;
      const rightTravel = (rightWordBaseWidth * 0.52 + edgeSpread) * p;

      if (portalTitle) {
        portalTitle.style.transform = `scale(${titleScale.toFixed(4)})`;
        portalTitle.style.letterSpacing = `${trackingEm.toFixed(4)}em`;
      }
      if (wordLeft) {
        wordLeft.style.transform = `translate3d(${leftTravel.toFixed(2)}px, 0, 0)`;
      }
      if (wordRight) {
        wordRight.style.transform = `translate3d(${rightTravel.toFixed(2)}px, 0, 0)`;
      }

      // Subcaption softly clears out as the wardrobe opens wide
      if (subcaption) {
        const capOpacity = clamp(1 - rawProgress * 2.1, 0, 1);
        subcaption.style.opacity = capOpacity.toFixed(3);
        subcaption.style.transform = `translate3d(0, ${(rawProgress * 18).toFixed(2)}px, 0)`;
      }

      // Live opening readout in corner metadata
      if (openPctEl) {
        const pct = Math.round(rawProgress * 100);
        openPctEl.textContent = `${String(pct).padStart(2, '0')}%`;
      }
      if (scrollPromptEl) {
        scrollPromptEl.textContent =
          rawProgress > 0.85
            ? 'WARDROBE OPEN · 继续向下探索衣序'
            : 'SCROLL TO OPEN WARDROBE · 向下滚动推开衣柜';
      }
    } else if (openPctEl && prefersReduced) {
      openPctEl.textContent = '100%';
    }

    // Statement fold floating circular image: drifts vertically & rotates with scroll
    if (statementSection && statementOrb && !prefersReduced) {
      const sRect = statementSection.getBoundingClientRect();
      const progress = clamp((vh - sRect.top) / (vh + sRect.height), 0, 1);
      const driftY = lerp(-44, 48, progress);
      const rotateDeg = lerp(-14, 22, progress);
      statementOrb.style.transform = `translate3d(0, calc(-50% + ${driftY.toFixed(2)}px), 0) rotate(${rotateDeg.toFixed(2)}deg)`;
    }

    // Also flush one-shot reveals for any element entered OR scrolled past on fast jumps
    flushPendingReveals(vh);
  }

  /* ========================================================================
     2. ONE-SHOT ENTRY REVEALS (Never un-reveal, immune to fast-jump skipping)
     ======================================================================== */
  const pendingReveals = new Set(document.querySelectorAll('.reveal'));
  let revealObserver = null;

  function revealElement(el) {
    if (!pendingReveals.has(el)) return;
    el.classList.add('is-revealed');
    pendingReveals.delete(el);
    if (revealObserver) revealObserver.unobserve(el);
  }

  function flushPendingReveals(vh) {
    if (pendingReveals.size === 0) return;
    const cutoff = (vh || window.innerHeight || 900) * 0.96;
    pendingReveals.forEach((el) => {
      if (el.getBoundingClientRect().top <= cutoff) {
        revealElement(el);
      }
    });
  }

  if (!prefersReduced && 'IntersectionObserver' in window) {
    revealObserver = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting || entry.boundingClientRect.top <= window.innerHeight * 0.96) {
            revealElement(entry.target);
          }
        });
      },
      { threshold: 0.02, rootMargin: '0px 0px -2% 0px' }
    );
    pendingReveals.forEach((el) => revealObserver.observe(el));
  } else {
    pendingReveals.forEach((el) => el.classList.add('is-revealed'));
    pendingReveals.clear();
  }

  let rafPending = false;
  function scheduleScrollUpdate() {
    if (rafPending) return;
    rafPending = true;
    window.requestAnimationFrame(() => {
      rafPending = false;
      updateScrollDrivenStages();
    });
  }

  if (!prefersReduced) {
    measureWordmarkHalves();
    updateScrollDrivenStages();
    window.addEventListener('scroll', scheduleScrollUpdate, { passive: true });
    window.addEventListener(
      'resize',
      () => {
        measureWordmarkHalves();
        scheduleScrollUpdate();
      },
      { passive: true }
    );
    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(() => {
        measureWordmarkHalves();
        updateScrollDrivenStages();
      });
    }
  } else if (openPctEl) {
    openPctEl.textContent = '100%';
  }

  /* ========================================================================
     3. THROWABLE PHYSICAL CARD DECK (Pointer Capture + Touch + Keyboard)
     ======================================================================== */
  const deckStage = document.getElementById('cardDeck');
  const deckDots = Array.from(document.querySelectorAll('#deckDots .deck-dot'));
  const deckThrowBtn = document.getElementById('deckThrowBtn');
  const activeCodeEl = document.getElementById('deckActiveCode');
  const activeCounterEl = document.getElementById('deckActiveCounter');
  const activeTitleEl = document.getElementById('deckActiveTitle');
  const activeDescEl = document.getElementById('deckActiveDesc');

  if (deckStage) {
    const allCards = Array.from(deckStage.querySelectorAll('.deck-card'));
    let order = allCards.map((_, i) => i); // order[0] is current top card
    let isThrowing = false;
    let activePointerId = null;
    let startX = 0;
    let startY = 0;
    let currentDx = 0;
    let currentDy = 0;

    // Physical sleeve stack offsets for depths 0..4
    const STACK_POSE = [
      { x: 0, y: 0, scale: 1.0, rot: 0, opacity: 1 },
      { x: 12, y: -10, scale: 0.962, rot: 2.2, opacity: 0.92 },
      { x: -11, y: -20, scale: 0.924, rot: -2.4, opacity: 0.8 },
      { x: 9, y: -29, scale: 0.888, rot: 1.6, opacity: 0.65 },
      { x: -7, y: -37, scale: 0.855, rot: -1.4, opacity: 0.48 },
    ];

    function syncReadout() {
      const topIdx = order[0];
      const topCard = allCards[topIdx];
      if (!topCard) return;

      if (activeCodeEl) activeCodeEl.textContent = topCard.dataset.code || '';
      if (activeCounterEl) {
        activeCounterEl.textContent = `${String(topIdx + 1).padStart(2, '0')} OF ${String(allCards.length).padStart(2, '0')}`;
      }
      if (activeTitleEl) activeTitleEl.textContent = topCard.dataset.title || '';
      if (activeDescEl) activeDescEl.textContent = topCard.dataset.desc || '';

      deckDots.forEach((dot) => {
        const idx = Number(dot.dataset.index);
        const isCurrent = idx === topIdx;
        dot.classList.toggle('is-active', isCurrent);
        dot.setAttribute('aria-selected', isCurrent ? 'true' : 'false');
      });
    }

    function layoutStack() {
      order.forEach((cardIdx, depth) => {
        const card = allCards[cardIdx];
        const pose = STACK_POSE[Math.min(depth, STACK_POSE.length - 1)];
        card.style.zIndex = String(allCards.length - depth);
        card.style.opacity = String(pose.opacity);
        card.style.transform = `translate3d(${pose.x}px, ${pose.y}px, 0) scale(${pose.scale}) rotate(${pose.rot}deg)`;
        card.setAttribute('aria-hidden', depth === 0 ? 'false' : 'true');
      });
      syncReadout();
    }

    function throwTopCard(direction = 1) {
      if (isThrowing) return;
      isThrowing = true;
      const topCard = allCards[order[0]];
      const deckW = deckStage.clientWidth || 420;
      const travelX = direction * deckW * 1.16;
      const liftY = -28;
      const rollDeg = direction * 18;

      topCard.classList.remove('is-dragging');
      if (!prefersReduced) {
        topCard.style.transform = `translate3d(${travelX.toFixed(1)}px, ${liftY}px, 0) scale(1.03) rotate(${rollDeg}deg)`;
        topCard.style.opacity = '0';
      }

      const finishDelay = prefersReduced ? 0 : 280;
      window.setTimeout(() => {
        // Rotate order: move thrown card to bottom of stack
        order.push(order.shift());
        // Snap thrown card cleanly behind stack without flying back across front
        topCard.classList.add('is-dragging');
        layoutStack();
        // Force style flush then restore smooth transition
        void topCard.offsetWidth;
        topCard.classList.remove('is-dragging');
        isThrowing = false;
      }, finishDelay);
    }

    function bringCardToFront(targetIndex) {
      if (isThrowing) return;
      const pos = order.indexOf(targetIndex);
      if (pos <= 0) return;
      order = order.slice(pos).concat(order.slice(0, pos));
      layoutStack();
    }

    deckStage.addEventListener('pointerdown', (e) => {
      if (isThrowing || (e.pointerType === 'mouse' && e.button !== 0)) return;
      activePointerId = e.pointerId;
      startX = e.clientX;
      startY = e.clientY;
      currentDx = 0;
      currentDy = 0;
      try {
        deckStage.setPointerCapture(e.pointerId);
      } catch (_) {
        // Ignore if capture is unavailable in synthetic events
      }
      const topCard = allCards[order[0]];
      topCard.classList.add('is-dragging');
    });

    deckStage.addEventListener('pointermove', (e) => {
      if (activePointerId === null || e.pointerId !== activePointerId) return;
      currentDx = e.clientX - startX;
      currentDy = e.clientY - startY;
      const topCard = allCards[order[0]];
      const rot = clamp(currentDx * 0.055, -22, 22);
      const lift = currentDy * 0.24;
      topCard.style.transform = `translate3d(${currentDx.toFixed(1)}px, ${lift.toFixed(1)}px, 0) scale(1.024) rotate(${rot.toFixed(2)}deg)`;
    });

    function releasePointer(e) {
      if (activePointerId === null || (e && e.pointerId !== activePointerId)) return;
      const topCard = allCards[order[0]];
      topCard.classList.remove('is-dragging');
      try {
        if (deckStage.hasPointerCapture(activePointerId)) {
          deckStage.releasePointerCapture(activePointerId);
        }
      } catch (_) {
        // Safe cleanup
      }
      activePointerId = null;

      const deckW = deckStage.clientWidth || 420;
      const threshold = deckW * 0.1;
      if (Math.abs(currentDx) >= threshold) {
        throwTopCard(currentDx >= 0 ? 1 : -1);
      } else {
        // Spring back cleanly to resting top-of-stack pose
        layoutStack();
      }
      currentDx = 0;
      currentDy = 0;
    }

    deckStage.addEventListener('pointerup', releasePointer);
    deckStage.addEventListener('pointercancel', releasePointer);

    // Keyboard accessibility: Left / Right arrows throw the top sleeve
    deckStage.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowRight') {
        e.preventDefault();
        throwTopCard(1);
      } else if (e.key === 'ArrowLeft') {
        e.preventDefault();
        throwTopCard(-1);
      }
    });

    if (deckThrowBtn) {
      deckThrowBtn.addEventListener('click', () => throwTopCard(1));
    }

    deckDots.forEach((dot) => {
      dot.addEventListener('click', () => {
        bringCardToFront(Number(dot.dataset.index));
      });
    });

    layoutStack();
  }

  /* ========================================================================
     4. DOWNLOAD & LOCAL BUILD VERIFICATION SHEET
     ======================================================================== */
  const BUILD_TARGETS = {
    'android-arm64': {
      kicker: 'ANDROID ARM64 · V2.2',
      title: '衣序 Android 真机客户端 (arm64-v8a)',
      desc: '面向 Android 7.0+（API 24）真机的 arm64-v8a 独立分包。正式签名包待签发 release.jks 后同步至 GitHub Releases；现可直接从仓库用 Android Studio 或 Gradle 一键构建安装。',
      ver: 'V2.2 · 2026-12-25',
      target: 'arm64-v8a / minSdk 24',
      privacy: 'Keystore AES-256 · 零追踪',
      command:
        'git clone https://github.com/niujin66/ootd_ai.git\ncd ootd_ai/android\n.\\gradlew.bat :app:assembleDebug\nadb install -r app/build/outputs/apk/debug/app-arm64-v8a-debug.apk',
      linkText: '前往 GITHUB RELEASES',
      linkHref: 'https://github.com/niujin66/ootd_ai/releases',
    },
    'android-x86': {
      kicker: 'ANDROID X86_64 · V2.2',
      title: '衣序 Android 模拟器验证包 (x86_64)',
      desc: '专用于 Android Studio AVD 虚拟机的 x86_64 架构分包，与真机 arm64 包分离打包，避免重复携带原生渲染与人脸检测库。',
      ver: 'V2.2 · 2026-12-25',
      target: 'x86_64 / Android AVD',
      privacy: '离线本机保险箱自动启用',
      command:
        'cd ootd_ai/android\n.\\gradlew.bat :app:assembleDebug :app:testDebugUnitTest\nadb install -r app/build/outputs/apk/debug/app-x86_64-debug.apk',
      linkText: '查看 ANDROID 构建文档',
      linkHref: 'https://github.com/niujin66/ootd_ai/blob/main/android/README.md',
    },
    'web-studio': {
      kicker: 'WEB STUDIO · V2.2',
      title: '衣序 Web 3D 试衣与商家工作台',
      desc: '基于 Three.js 0.174 与 Vite 6 构建的桌面/移动端网页工作台，支持跨店对比、16 模型 LRU 显存回收、?share= 只读分享页以及语音与高对比无障碍切换。',
      ver: 'V2.2 · 2026-12-25',
      target: 'Chrome / Edge / Safari',
      privacy: '只读分享自动剥离私有人台',
      command: 'cd ootd_ai/web\nnpm install\nnpm run dev',
      linkText: '查看 WEB 工作台源码',
      linkHref: 'https://github.com/niujin66/ootd_ai/tree/main/web',
    },
    'server-core': {
      kicker: 'SERVER & 2DGS · V2.2',
      title: 'FastAPI 服务端与三维重建引擎',
      desc: '承载商品目录、20 个账号与隐私中心接口、V2.2 分层叠穿适配与 2DGS 重建队列；199 项后端测试与 12 组冷热缓存双 SHA 验收全量通过。',
      ver: 'V2.2 · 2026-12-25',
      target: 'Python 3.11+ · FastAPI',
      privacy: 'scrypt + RFC 9700 令牌轮换',
      command:
        'cd ootd_ai\n.\\server\\.venv\\Scripts\\python.exe -m uvicorn server.app:app --host 0.0.0.0 --port 8000',
      linkText: '查看服务端与验收文档',
      linkHref: 'https://github.com/niujin66/ootd_ai/blob/main/README.md',
    },
  };

  const sheet = document.getElementById('downloadSheet');
  const sheetKicker = document.getElementById('sheetKicker');
  const sheetTitle = document.getElementById('sheetTitle');
  const sheetDesc = document.getElementById('sheetDesc');
  const sheetMetaVer = document.getElementById('sheetMetaVer');
  const sheetMetaTarget = document.getElementById('sheetMetaTarget');
  const sheetMetaPrivacy = document.getElementById('sheetMetaPrivacy');
  const sheetCommand = document.getElementById('sheetCommand');
  const sheetPrimaryLink = document.getElementById('sheetPrimaryLink');
  const sheetCloseBtn = document.getElementById('sheetCloseBtn');
  const sheetCopyBtn = document.getElementById('sheetCopyBtn');

  let lastTriggerEl = null;

  function openSheet(key, triggerEl) {
    const info = BUILD_TARGETS[key] || BUILD_TARGETS['android-arm64'];
    lastTriggerEl = triggerEl || null;
    if (sheetKicker) sheetKicker.textContent = info.kicker;
    if (sheetTitle) sheetTitle.textContent = info.title;
    if (sheetDesc) sheetDesc.textContent = info.desc;
    if (sheetMetaVer) sheetMetaVer.textContent = info.ver;
    if (sheetMetaTarget) sheetMetaTarget.textContent = info.target;
    if (sheetMetaPrivacy) sheetMetaPrivacy.textContent = info.privacy;
    if (sheetCommand) sheetCommand.textContent = info.command;
    if (sheetPrimaryLink) {
      sheetPrimaryLink.textContent = info.linkText;
      sheetPrimaryLink.href = info.linkHref;
    }
    if (sheetCopyBtn) sheetCopyBtn.textContent = '复制命令';
    if (sheet) {
      sheet.hidden = false;
      sheet.setAttribute('aria-hidden', 'false');
      document.body.style.overflow = 'hidden';
      sheetCloseBtn && sheetCloseBtn.focus();
    }
  }

  function closeSheet() {
    if (!sheet || sheet.hidden) return;
    sheet.hidden = true;
    sheet.setAttribute('aria-hidden', 'true');
    document.body.style.overflow = '';
    if (lastTriggerEl && typeof lastTriggerEl.focus === 'function') {
      lastTriggerEl.focus();
    }
  }

  document.querySelectorAll('[data-open-download]').forEach((btn) => {
    btn.addEventListener('click', () => {
      openSheet(btn.getAttribute('data-open-download'), btn);
    });
  });

  if (sheetCloseBtn) {
    sheetCloseBtn.addEventListener('click', closeSheet);
  }

  if (sheet) {
    sheet.addEventListener('click', (e) => {
      if (e.target === sheet) closeSheet();
    });
  }

  window.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeSheet();
  });

  if (sheetCopyBtn && sheetCommand) {
    sheetCopyBtn.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(sheetCommand.textContent || '');
        sheetCopyBtn.textContent = '已复制 ✓';
        window.setTimeout(() => {
          sheetCopyBtn.textContent = '复制命令';
        }, 1800);
      } catch (_) {
        sheetCopyBtn.textContent = '请手动选中复制';
      }
    });
  }

  /* ========================================================================
     5. ZERO-FLICKER SILKY WHITE HALO CURSOR TRAIL (根治静止闪烁)
     Architecture:
     - Steady live orb at (sx, sy) stays serenely constant when the pointer
       rests (never expires, never respawns, zero blinking!).
     - Motion ribbon trail[] ONLY appends points while moving (dist > 1.6px)
       and decays cleanly via wall-clock dt to zero once stationary.
     ======================================================================== */
  const coarsePointer =
    typeof window.matchMedia === 'function' && window.matchMedia('(pointer: coarse)').matches;
  if (!prefersReduced && !coarsePointer) {
    const haloCanvas = document.createElement('canvas');
    haloCanvas.id = 'downloadCursorHaloCanvas';
    haloCanvas.setAttribute('aria-hidden', 'true');
    Object.assign(haloCanvas.style, {
      position: 'fixed',
      inset: '0',
      width: '100vw',
      height: '100vh',
      pointerEvents: 'none',
      zIndex: '9999',
      mixBlendMode: 'screen',
    });
    document.body.appendChild(haloCanvas);

    const ctx = haloCanvas.getContext('2d');
    if (ctx) {
      let dpr = Math.min(window.devicePixelRatio || 1, 2);
      let cw = window.innerWidth;
      let ch = window.innerHeight;
      const resizeHalo = () => {
        dpr = Math.min(window.devicePixelRatio || 1, 2);
        cw = window.innerWidth;
        ch = window.innerHeight;
        haloCanvas.width = Math.round(cw * dpr);
        haloCanvas.height = Math.round(ch * dpr);
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      };
      resizeHalo();
      window.addEventListener('resize', resizeHalo, { passive: true });

      const trail = [];
      const MAX_TRAIL = 26;
      let px = -999;
      let py = -999;
      let sx = -999;
      let sy = -999;
      let pointerInside = false;
      let orbAlpha = 0;
      let moveBoost = 0;
      let lastTs = performance.now();

      window.addEventListener(
        'pointermove',
        (e) => {
          if (e.pointerType === 'touch') return;
          px = e.clientX;
          py = e.clientY;
          if (!pointerInside) {
            sx = px;
            sy = py;
            pointerInside = true;
          }
        },
        { passive: true }
      );
      window.addEventListener('pointerleave', () => {
        pointerInside = false;
      });
      document.addEventListener('mouseleave', () => {
        pointerInside = false;
      });
      window.addEventListener('blur', () => {
        pointerInside = false;
      });

      const tickHalo = (now) => {
        window.requestAnimationFrame(tickHalo);
        const dt = Math.min(Math.max((now - lastTs) / 1000, 0.001), 0.05);
        lastTs = now;

        ctx.clearRect(0, 0, cw, ch);

        const followK = 1 - Math.exp(-dt * 22);
        const prevSx = sx;
        const prevSy = sy;
        if (pointerInside) {
          sx += (px - sx) * followK;
          sy += (py - sy) * followK;
          const stepDist = Math.hypot(sx - prevSx, sy - prevSy);

          // ONLY append trail ribbon points when cursor is genuinely moving (NEVER when still!)
          const lastNode = trail[trail.length - 1];
          const fromLast = lastNode ? Math.hypot(sx - lastNode.x, sy - lastNode.y) : stepDist;
          if (stepDist > 1.2 && fromLast > 1.6) {
            trail.push({ x: sx, y: sy, life: 1.0 });
            if (trail.length > MAX_TRAIL) trail.shift();
          }

          // Smooth speed boost for gentle bloom while gliding; smoothly settles to 0 when parked
          const targetBoost = Math.min(1, stepDist / 16);
          moveBoost += (targetBoost - moveBoost) * (1 - Math.exp(-dt * 10));
        } else {
          moveBoost += (0 - moveBoost) * (1 - Math.exp(-dt * 10));
        }

        // Steady calm orb alpha (0 when outside viewport, steady 0.42 when still, up to 0.78 when gliding)
        const targetOrbAlpha = pointerInside ? 0.42 + moveBoost * 0.36 : 0;
        orbAlpha += (targetOrbAlpha - orbAlpha) * (1 - Math.exp(-dt * 10));

        // Decay existing motion trail nodes monotonically to 0 (no respawn!)
        for (let i = trail.length - 1; i >= 0; i--) {
          trail[i].life -= dt * 3.1;
          if (trail[i].life <= 0) trail.splice(i, 1);
        }

        // 1. Draw tapered luminous white motion tail (only visible during/right after movement)
        if (trail.length >= 2) {
          for (let i = 1; i < trail.length; i++) {
            const a = trail[i - 1];
            const b = trail[i];
            const segLife = Math.max(0, b.life) * (i / trail.length);
            if (segLife <= 0.01) continue;
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
            ctx.lineCap = 'round';
            // Soft outer halo ribbon
            ctx.lineWidth = 15 * segLife + 2;
            ctx.strokeStyle = `rgba(255, 255, 255, ${(segLife * 0.14).toFixed(3)})`;
            ctx.stroke();
            // Crisp white inner light core
            ctx.lineWidth = 3.4 * segLife + 0.6;
            ctx.strokeStyle = `rgba(255, 255, 255, ${(segLife * 0.56).toFixed(3)})`;
            ctx.stroke();
          }
        }

        // 2. Draw serene, 100% flicker-free steady white halo orb at live cursor tip
        if (orbAlpha > 0.01) {
          const radius = 20 + moveBoost * 8;
          const grad = ctx.createRadialGradient(sx, sy, 0.5, sx, sy, radius);
          grad.addColorStop(0, `rgba(255, 255, 255, ${(orbAlpha * 0.85).toFixed(3)})`);
          grad.addColorStop(0.32, `rgba(255, 255, 255, ${(orbAlpha * 0.28).toFixed(3)})`);
          grad.addColorStop(0.68, `rgba(124, 194, 236, ${(orbAlpha * 0.09).toFixed(3)})`);
          grad.addColorStop(1, 'rgba(255, 255, 255, 0)');
          ctx.fillStyle = grad;
          ctx.beginPath();
          ctx.arc(sx, sy, radius, 0, Math.PI * 2);
          ctx.fill();
        }
      };
      window.requestAnimationFrame(tickHalo);
    }
  }
})();
