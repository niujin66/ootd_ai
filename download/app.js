/**
 * 衣序 OOTD ATELIER V2.3 — Pale-Oak 3D Swinging Wardrobe Portal,
 * 3-Pillar Interactive Floating Retina Showcase, Door-Open Scatter Floating Garments,
 * Throwable Physical Deck & Native Build Modal.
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
     1. 3D SWINGING NORDIC PALE-OAK DOORS + PARABOLIC GARMENT SCATTER
     ======================================================================== */
  const portalSection = document.getElementById('portal');
  const portalPhotoWrap = document.getElementById('portalPhotoWrap');
  const portalRevealedHero = document.getElementById('portalRevealedHero');
  const heroLeftCol = document.getElementById('heroLeftCol');
  const pillarSwitcherWrap = document.getElementById('pillarSwitcherWrap');
  const zBadgeLeft = document.getElementById('zBadgeLeft');
  const zBadgeRight = document.getElementById('zBadgeRight');
  const doorLeft = document.getElementById('doorLeft');
  const doorRight = document.getElementById('doorRight');
  const doorSeamGlow = document.getElementById('doorSeamGlow');
  const dotAmber = document.getElementById('portalDotAmber');
  const dotTeal = document.getElementById('portalDotTeal');
  const portalTitleLayer = document.getElementById('portalTitleLayer');
  const portalTitle = document.getElementById('portalTitle');
  const wordLeft = document.getElementById('portalWordLeft');
  const wordRight = document.getElementById('portalWordRight');
  const subcaption = document.getElementById('portalSubcaption');
  const openPctEl = document.getElementById('portalOpenPct');
  const scrollPromptEl = document.getElementById('portalScrollPrompt');

  const heroStage = document.getElementById('heroShowcaseStage');
  const floatingWrap = document.getElementById('floatingShowcaseWrap');
  const floatingRig = document.getElementById('floatingPhoneRig');
  const pedestalShadow = document.getElementById('pedestalShadow');

  const floatGarments = Array.from(document.querySelectorAll('#floatGarmentsLayer .float-garment'));
  const statementSection = document.getElementById('statement');
  const statementOrb = document.getElementById('statementOrb');

  let leftWordBaseWidth = 240;
  let rightWordBaseWidth = 340;
  let phoneFlyProgress = prefersReduced ? 1 : 0;

  function measureWordmarkHalves() {
    if (wordLeft) leftWordBaseWidth = wordLeft.offsetWidth || 240;
    if (wordRight) rightWordBaseWidth = wordRight.offsetWidth || 340;
  }

  function layoutScatteredGarments(rawProgress, vw) {
    const isNarrow = vw <= 600;
    const isCompact = vw <= 1120 && vw > 600;
    const spreadScale = isNarrow ? 0.62 : isCompact ? 0.80 : 1.0;

    floatGarments.forEach((el, idx) => {
      // Stagger each garment's flight cleanly across scroll progress 0.14 -> 0.88
      const startP = 0.12 + idx * 0.045;
      const t = prefersReduced ? 1 : smoothstep(clamp((rawProgress - startP) / 0.52, 0, 1));

      let tx = Number(el.dataset.tx || 0) * spreadScale;
      let ty = Number(el.dataset.ty || 0) * spreadScale;
      if (isNarrow) {
        // On narrow <=600px viewports, flank the Retina phone cleanly left & right without overflow
        if (el.dataset.garment === 'cream') { tx = -124; ty = -62; }
        if (el.dataset.garment === 'navy')  { tx = 124;  ty = 26; }
      }
      const arc = Number(el.dataset.arc || 36) * spreadScale;
      const rotEnd = Number(el.dataset.rot || 0);

      // Parabolic outward flight from center behind pedestal (0, 26) -> target (tx, ty)
      const curX = lerp(0, tx, t);
      const curY = lerp(24, ty, t) - Math.sin(t * Math.PI) * arc;
      const curScale = lerp(0.46, 1.0, t);
      const curRot = lerp(rotEnd * -1.4, rotEnd, t);
      const curOpacity = clamp((t - 0.06) / 0.42, 0, 1);

      el.style.transform = `translate3d(calc(-50% + ${curX.toFixed(1)}px), calc(-50% + ${curY.toFixed(1)}px), 0) scale(${curScale.toFixed(3)}) rotate(${curRot.toFixed(2)}deg)`;
      el.style.opacity = curOpacity.toFixed(3);
      el.style.pointerEvents = curOpacity > 0.7 ? 'auto' : 'none';
    });
  }

  function updateScrollDrivenStages() {
    const vh = window.innerHeight || 900;
    const vw = window.innerWidth || 1440;

    if (portalSection && !prefersReduced) {
      const rect = portalSection.getBoundingClientRect();
      const maxTravel = Math.max(1, portalSection.offsetHeight - vh);
      const rawProgress = clamp(-rect.top / maxTravel, 0, 1);
      const p = smoothstep(rawProgress);

      // 1) Solid Pale-Oak double doors slide outward + subtle 3D rotateY outward swing (12.5 deg)
      const doorShift = p * 104;
      const swingDeg = p * 12.5;
      const shadowAlpha = lerp(0.24, 0.04, p).toFixed(3);

      if (doorLeft) {
        doorLeft.style.transform = `translate3d(${-doorShift.toFixed(3)}%, 0, 0) rotateY(${swingDeg.toFixed(2)}deg)`;
        doorLeft.style.setProperty('--door-shadow-a', shadowAlpha);
      }
      if (doorRight) {
        doorRight.style.transform = `translate3d(${doorShift.toFixed(3)}%, 0, 0) rotateY(${(-swingDeg).toFixed(2)}deg)`;
        doorRight.style.setProperty('--door-shadow-a', shadowAlpha);
      }
      // 1px warm-white center seam light leak fades smoothly as doors part
      if (doorSeamGlow) {
        doorSeamGlow.style.opacity = clamp(1 - rawProgress * 7.5, 0, 1).toFixed(3);
      }

      // 2) Empty sunlit Calacatta marble gallery settles from 1.08 -> 1.0
      const imgScale = lerp(1.08, 1.0, p);
      if (portalPhotoWrap) {
        portalPhotoWrap.style.transform = `scale(${imgScale.toFixed(4)})`;
      }

      // 3) Accent dots separate cleanly toward opposite corners
      const dotX = lerp(12, vw * 0.40, p);
      const dotY = lerp(0, vh * 0.34, p);
      if (dotAmber) {
        dotAmber.style.transform = `translate3d(${-dotX.toFixed(2)}px, ${-dotY.toFixed(2)}px, 0)`;
        dotAmber.style.opacity = clamp(1 - rawProgress * 1.4, 0, 0.95).toFixed(3);
      }
      if (dotTeal) {
        dotTeal.style.transform = `translate3d(${dotX.toFixed(2)}px, ${dotY.toFixed(2)}px, 0)`;
        dotTeal.style.opacity = clamp(1 - rawProgress * 1.4, 0, 0.95).toFixed(3);
      }

      // 4) Signature Portal Title grows + tightens tracking + parts outward, handing off cleanly to hero
      const isNarrow = vw <= 680;
      const titleScale = lerp(1.0, isNarrow ? 1.12 : 1.20, p);
      const trackingEm = lerp(isNarrow ? 0.04 : 0.08, -0.02, p);
      const edgeSpread = vw * (isNarrow ? 0.05 : 0.09);
      const leftTravel = -(leftWordBaseWidth * 0.50 + edgeSpread) * p;
      const rightTravel = (rightWordBaseWidth * 0.50 + edgeSpread) * p;

      if (portalTitle) {
        portalTitle.style.transform = `scale(${titleScale.toFixed(4)})`;
        portalTitle.style.letterSpacing = `${trackingEm.toFixed(4)}em`;
      }
      if (wordLeft) wordLeft.style.transform = `translate3d(${leftTravel.toFixed(2)}px, 0, 0)`;
      if (wordRight) wordRight.style.transform = `translate3d(${rightTravel.toFixed(2)}px, 0, 0)`;

      if (portalTitleLayer) {
        portalTitleLayer.style.opacity = clamp(1 - Math.max(0, rawProgress - 0.36) / 0.34, 0, 1).toFixed(3);
      }
      if (subcaption) {
        subcaption.style.opacity = clamp(1 - rawProgress * 2.5, 0, 1).toFixed(3);
        subcaption.style.transform = `translate3d(0, ${(rawProgress * 16).toFixed(2)}px, 0)`;
      }

      // 5) Open-wardrobe hero: left copy glides in + right Retina demo screen flies out along 3D arc
      if (portalRevealedHero) {
        portalRevealedHero.style.pointerEvents = rawProgress > 0.44 ? 'auto' : 'none';
      }

      if (heroLeftCol) {
        const leftT = smoothstep(clamp((rawProgress - 0.30) / 0.38, 0, 1));
        heroLeftCol.style.opacity = leftT.toFixed(3);
        heroLeftCol.style.transform = `translate3d(${lerp(-18, 0, leftT).toFixed(2)}px, ${lerp(16, 0, leftT).toFixed(2)}px, 0)`;
      }

      // Demo screen 3D fly-out emergence straight through the parting center wardrobe gap onto the right plinth
      const screenT = smoothstep(clamp((rawProgress - 0.14) / 0.58, 0, 1));
      phoneFlyProgress = screenT;
      if (floatingWrap) {
        const isMobile = vw <= 600;
        const isCompact = vw <= 1120 && vw > 600;
        const startShiftX = isMobile ? 0 : isCompact ? -120 : -200;
        const flyX = lerp(startShiftX, 0, screenT);
        const flyY = lerp(isMobile ? 76 : 86, 0, screenT) - Math.sin(screenT * Math.PI) * (isMobile ? 30 : 54);
        const flyZ = lerp(isMobile ? -160 : -240, 0, screenT);
        const flyScale = lerp(isMobile ? 0.60 : 0.48, 1.0, screenT);
        const flyOpacity = clamp((screenT - 0.04) / 0.34, 0, 1);
        floatingWrap.style.transform = `translate3d(${flyX.toFixed(2)}px, ${flyY.toFixed(2)}px, ${flyZ.toFixed(2)}px) scale(${flyScale.toFixed(4)})`;
        floatingWrap.style.opacity = flyOpacity.toFixed(3);
      }

      // Z-space floating liquid-glass badges pop forward cleanly ONLY after doors clear the right half
      const badgeT = smoothstep(clamp((rawProgress - 0.44) / 0.36, 0, 1));
      if (zBadgeLeft) {
        const bx = lerp(46, 0, badgeT);
        const by = lerp(22, 0, badgeT);
        const bz = lerp(-10, 44, badgeT);
        const bs = lerp(0.76, 1.0, badgeT);
        zBadgeLeft.style.transform = `translate3d(${bx.toFixed(1)}px, ${by.toFixed(1)}px, ${bz.toFixed(1)}px) scale(${bs.toFixed(3)})`;
        zBadgeLeft.style.opacity = clamp((badgeT - 0.05) / 0.45, 0, 1).toFixed(3);
      }
      if (zBadgeRight) {
        const bx = lerp(-56, 0, badgeT);
        const by = lerp(24, 0, badgeT);
        const bz = lerp(-10, 56, badgeT);
        const bs = lerp(0.76, 1.0, badgeT);
        zBadgeRight.style.transform = `translate3d(${bx.toFixed(1)}px, ${by.toFixed(1)}px, ${bz.toFixed(1)}px) scale(${bs.toFixed(3)})`;
        zBadgeRight.style.opacity = clamp((badgeT - 0.05) / 0.45, 0, 1).toFixed(3);
      }

      if (pillarSwitcherWrap) {
        const pillT = smoothstep(clamp((rawProgress - 0.44) / 0.34, 0, 1));
        pillarSwitcherWrap.style.opacity = pillT.toFixed(3);
        pillarSwitcherWrap.style.transform = `translate3d(0, ${lerp(20, 0, pillT).toFixed(2)}px, 0)`;
      }

      // 6) Parabolic scatter of the 5 Nordic low-saturation garments
      layoutScatteredGarments(rawProgress, vw);

      if (openPctEl) {
        openPctEl.textContent = `${String(Math.round(rawProgress * 100)).padStart(2, '0')}%`;
      }
      if (scrollPromptEl) {
        const isCompactBar = vw <= 600;
        scrollPromptEl.textContent =
          rawProgress > 0.80
            ? (isCompactBar ? '衣柜已推开 · 点右侧切换演示' : '衣柜已推开 · 点右侧切看功能或继续往下翻')
            : (isCompactBar ? '向下滑动推开衣柜' : '向下滚动，推开衣柜看看');
      }
    } else {
      layoutScatteredGarments(1, vw);
      if (openPctEl) openPctEl.textContent = '100%';
    }

    // Statement orb reversible scroll drift & rotation
    if (statementSection && statementOrb && !prefersReduced) {
      const sRect = statementSection.getBoundingClientRect();
      const progress = clamp((vh - sRect.top) / (vh + sRect.height), 0, 1);
      const driftY = lerp(-40, 44, progress);
      const rotateDeg = lerp(-12, 18, progress);
      statementOrb.style.transform = `translate3d(0, calc(-50% + ${driftY.toFixed(2)}px), 0) rotate(${rotateDeg.toFixed(2)}deg)`;
    }

    flushPendingReveals(vh);
  }

  /* ========================================================================
     2. FLOATING BREATHING PHONE (LEFT-FACING 3D TILT + FLY-OUT UNFURL)
        + SYNCED PEDESTAL SHADOW + DAMPED 3D MOUSE PARALLAX
     ======================================================================== */
  if (!prefersReduced && floatingWrap && floatingRig) {
    let targetTiltX = 0;
    let targetTiltY = 0;
    let curTiltX = 0;
    let curTiltY = 0;
    let lastTime = performance.now();

    if (heroStage) {
      heroStage.addEventListener(
        'pointermove',
        (e) => {
          if (e.pointerType === 'touch') return;
          const r = heroStage.getBoundingClientRect();
          if (r.width <= 0 || r.height <= 0) return;
          const nx = clamp(((e.clientX - r.left) / r.width) * 2 - 1, -1, 1);
          const ny = clamp(((e.clientY - r.top) / r.height) * 2 - 1, -1, 1);
          targetTiltY = nx * 5.5;
          targetTiltX = -ny * 4.2;
        },
        { passive: true }
      );
      heroStage.addEventListener('pointerleave', () => {
        targetTiltX = 0;
        targetTiltY = 0;
      });
    }

    const tickShowcase = (now) => {
      window.requestAnimationFrame(tickShowcase);
      const dt = Math.min(Math.max((now - lastTime) / 1000, 0.001), 0.05);
      lastTime = now;

      const t = now * 0.001;
      const isNarrow = (window.innerWidth || 1440) <= 600;
      const flyT = phoneFlyProgress;

      // Multi-frequency non-harmonic zero-gravity breathing (dampened until fly-out settles)
      const breathWeight = lerp(0.15, 1.0, flyT);
      const breathY = (Math.sin(t * 1.15) * 7.2 + Math.sin(t * 0.67 + 1.3) * 2.8) * breathWeight;
      const breathRotX = Math.sin(t * 0.83 + 0.5) * 1.55 * breathWeight;
      const breathRotY = Math.cos(t * 0.71 + 0.9) * 1.75 * breathWeight;

      // Damped mouse 3D tilt parallax layered smoothly over the resting left-facing angle
      const damp = 1 - Math.exp(-dt * 6.5);
      curTiltX += (targetTiltX - curTiltX) * damp;
      curTiltY += (targetTiltY - curTiltY) * damp;

      // Signature gentle angle facing toward the viewer's left (-18 deg desktop / -13 deg mobile)
      // with direct perspective(920px) so 3D depth never flattens, plus fly-out unfurl as doors part
      const baseRotY = isNarrow ? -13.0 : -18.0;
      const baseRotX = isNarrow ? 2.0 : 2.5;
      const flyRotY = lerp(isNarrow ? -14.0 : -18.0, 0, flyT);
      const flyRotX = lerp(10.0, 0, flyT);
      const flyRotZ = lerp(3.0, 0, flyT);

      const totalRotX = baseRotX + flyRotX + breathRotX + curTiltX;
      const totalRotY = baseRotY + flyRotY + breathRotY + curTiltY;
      const perspPx = isNarrow ? 860 : 920;

      floatingRig.style.transform =
        `perspective(${perspPx}px) ` +
        `translate3d(0, ${breathY.toFixed(2)}px, 0) ` +
        `rotateX(${totalRotX.toFixed(2)}deg) ` +
        `rotateY(${totalRotY.toFixed(2)}deg) ` +
        `rotateZ(${flyRotZ.toFixed(2)}deg)`;

      // Synced Pedestal Contact Shadow: grows into place during fly-out, then breathes inversely with hover height
      if (pedestalShadow) {
        const liftNorm = clamp(-breathY / 10, -1, 1);
        const shScaleX = lerp(1.06, 0.84, (liftNorm + 1) * 0.5) * lerp(0.32, 1.0, flyT);
        const shScaleY = lerp(1.05, 0.82, (liftNorm + 1) * 0.5) * lerp(0.32, 1.0, flyT);
        const shOpacity = lerp(0.46, 0.22, (liftNorm + 1) * 0.5) * clamp((flyT - 0.14) / 0.55, 0, 1);
        pedestalShadow.style.transform = `translate3d(-50%, 0, 0) scale(${shScaleX.toFixed(3)}, ${shScaleY.toFixed(3)})`;
        pedestalShadow.style.opacity = shOpacity.toFixed(3);
      }
    };
    window.requestAnimationFrame(tickShowcase);
  }

  /* ========================================================================
     3. THREE-PILLAR INTERACTIVE SHOWCASE (网购试衣 / AI 推荐 / 定制人台)
     Manual click + 6.5s calm auto-carousel (pauses on hover/focus & reduced motion)
     ======================================================================== */
  const PILLAR_DATA = {
    tryon: {
      announce: '已切到网购试衣：买前 360° 上身试穿并看清合身度',
      leftTitle: '合身',
      showBars: true,
      leftSub: '',
      rightKicker: '360° 试穿',
      rightNote: '网购新款混搭家里旧衣',
    },
    ai: {
      announce: '已切到 AI 推荐：按今天天气和场合直接配好整套',
      leftTitle: '21°C 晴 · 上班穿搭',
      showBars: false,
      leftSub: '按今天天气和出门场合配好整套，省得早上对着衣柜发愁',
      rightKicker: 'AI 帮你搭好',
      rightNote: '治好挑衣纠结症',
    },
    avatar: {
      announce: '已切到定制人台：按你的真实身高三围生成专属 3D 人台',
      leftTitle: '身高 174 · 我的身材',
      showBars: false,
      leftSub: '按你的真实身高三围定制 3D 人台，上身胖瘦一看便知',
      rightKicker: '专属 3D 人台',
      rightNote: '不再被精修模特图误导',
    },
  };

  const pillarTabs = Array.from(document.querySelectorAll('.pillar-tab'));
  const phoneSlides = Array.from(document.querySelectorAll('.phone-slide'));
  const zLeftTitle = document.getElementById('zBadgeLeftTitle');
  const zLeftBars = document.getElementById('zBadgeLeftBars');
  const zLeftSub = document.getElementById('zBadgeLeftSub');
  const zRightKicker = document.getElementById('zBadgeRightKicker');
  const zRightNote = document.getElementById('zBadgeRightNote');
  const pillarLiveStatus = document.getElementById('pillarLiveStatus');

  const PILLAR_KEYS = ['tryon', 'ai', 'avatar'];
  let activePillarIdx = 0;
  let autoTimer = null;
  let showcasePaused = false;

  function setPillar(key, announce = false) {
    const idx = PILLAR_KEYS.indexOf(key);
    if (idx < 0) return;
    activePillarIdx = idx;

    pillarTabs.forEach((btn) => {
      const on = btn.dataset.pillarTarget === key;
      btn.classList.toggle('is-active', on);
      btn.setAttribute('aria-selected', on ? 'true' : 'false');
    });

    phoneSlides.forEach((slide) => {
      const on = slide.dataset.slide === key;
      if (on) {
        slide.hidden = false;
        void slide.offsetWidth;
        slide.classList.add('is-active');
      } else {
        slide.classList.remove('is-active');
        slide.hidden = true;
      }
    });

    const info = PILLAR_DATA[key];
    if (info) {
      if (zLeftTitle) zLeftTitle.textContent = info.leftTitle;
      if (zLeftBars) zLeftBars.hidden = !info.showBars;
      if (zLeftSub) {
        zLeftSub.hidden = info.showBars;
        zLeftSub.textContent = info.leftSub;
      }
      if (zRightKicker) zRightKicker.textContent = info.rightKicker;
      if (zRightNote) zRightNote.textContent = info.rightNote;
      if (announce && pillarLiveStatus) pillarLiveStatus.textContent = info.announce;
    }

    // Subtle resonance highlight on floating garments matching active pillar
    floatGarments.forEach((g) => {
      g.classList.toggle('is-resonant', g.dataset.pillar === key);
    });
  }

  function startAutoPillar() {
    if (prefersReduced || autoTimer !== null) return;
    autoTimer = window.setInterval(() => {
      if (showcasePaused) return;
      const nextKey = PILLAR_KEYS[(activePillarIdx + 1) % PILLAR_KEYS.length];
      setPillar(nextKey, false);
    }, 6500);
  }

  function stopAutoPillar() {
    if (autoTimer !== null) {
      window.clearInterval(autoTimer);
      autoTimer = null;
    }
  }

  pillarTabs.forEach((btn) => {
    btn.addEventListener('click', () => {
      setPillar(btn.dataset.pillarTarget, true);
      stopAutoPillar();
      startAutoPillar();
    });
  });

  if (heroStage) {
    heroStage.addEventListener('pointerenter', () => { showcasePaused = true; });
    heroStage.addEventListener('pointerleave', () => { showcasePaused = false; });
    heroStage.addEventListener('focusin', () => { showcasePaused = true; });
    heroStage.addEventListener('focusout', () => { showcasePaused = false; });
  }

  setPillar('tryon', false);
  startAutoPillar();

  /* ========================================================================
     4. ONE-SHOT ENTRY REVEALS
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
      if (el.getBoundingClientRect().top <= cutoff) revealElement(el);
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

  measureWordmarkHalves();
  updateScrollDrivenStages();
  if (!prefersReduced) {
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
  } else {
    window.addEventListener('resize', () => layoutScatteredGarments(1, window.innerWidth || 1440), { passive: true });
  }

  /* ========================================================================
     5. THROWABLE PHYSICAL CARD DECK (Mouse + Touch pan-y + Keyboard)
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
    let order = allCards.map((_, i) => i);
    let isThrowing = false;
    let activePointerId = null;
    let startX = 0;
    let startY = 0;
    let currentDx = 0;
    let currentDy = 0;

    const STACK_POSE = [
      { x: 0, y: 0, scale: 1.0, rot: -1.4, opacity: 1 },
      { x: 26, y: -4, scale: 0.945, rot: 2.8, opacity: 0.95 },
      { x: 48, y: 4, scale: 0.89, rot: 6.4, opacity: 0.86 },
      { x: 18, y: -14, scale: 0.85, rot: -3.2, opacity: 0.68 },
      { x: -12, y: -22, scale: 0.82, rot: 1.8, opacity: 0.50 },
    ];

    function syncReadout() {
      const topIdx = order[0];
      const topCard = allCards[topIdx];
      if (!topCard) return;
      if (activeCodeEl) activeCodeEl.textContent = topCard.dataset.code || '';
      if (activeCounterEl) {
        activeCounterEl.textContent = `第 ${topIdx + 1} 张，共 ${allCards.length} 张`;
      }
      if (activeTitleEl) activeTitleEl.textContent = topCard.dataset.title || '';
      if (activeDescEl) activeDescEl.textContent = topCard.dataset.desc || '';

      deckDots.forEach((dot) => {
        const isCurrent = Number(dot.dataset.index) === topIdx;
        dot.classList.toggle('is-active', isCurrent);
        dot.setAttribute('aria-selected', isCurrent ? 'true' : 'false');
      });
    }

    function layoutStack() {
      const spreadMul = (window.innerWidth || 1440) <= 680 ? 0.45 : 1.0;
      order.forEach((cardIdx, depth) => {
        const card = allCards[cardIdx];
        const pose = STACK_POSE[Math.min(depth, STACK_POSE.length - 1)];
        card.style.zIndex = String(allCards.length - depth);
        card.style.opacity = String(pose.opacity);
        card.style.transform = `translate3d(${(pose.x * spreadMul).toFixed(1)}px, ${pose.y}px, 0) scale(${pose.scale}) rotate(${pose.rot}deg)`;
        card.setAttribute('aria-hidden', depth === 0 ? 'false' : 'true');
      });
      syncReadout();
    }

    function throwTopCard(direction = 1) {
      if (isThrowing) return;
      isThrowing = true;
      const topCard = allCards[order[0]];
      const deckW = deckStage.clientWidth || 420;
      topCard.classList.remove('is-dragging');
      if (!prefersReduced) {
        topCard.style.transform = `translate3d(${(direction * deckW * 1.15).toFixed(1)}px, -26px, 0) scale(1.03) rotate(${direction * 17}deg)`;
        topCard.style.opacity = '0';
      }
      window.setTimeout(() => {
        order.push(order.shift());
        topCard.classList.add('is-dragging');
        layoutStack();
        void topCard.offsetWidth;
        topCard.classList.remove('is-dragging');
        isThrowing = false;
      }, prefersReduced ? 0 : 760);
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
      try { deckStage.setPointerCapture(e.pointerId); } catch (_) {}
      allCards[order[0]].classList.add('is-dragging');
    });

    deckStage.addEventListener('pointermove', (e) => {
      if (activePointerId === null || e.pointerId !== activePointerId) return;
      currentDx = e.clientX - startX;
      currentDy = e.clientY - startY;
      const rot = clamp(currentDx * 0.055, -22, 22);
      allCards[order[0]].style.transform = `translate3d(${currentDx.toFixed(1)}px, ${(currentDy * 0.24).toFixed(1)}px, 0) scale(1.024) rotate(${rot.toFixed(2)}deg)`;
    });

    function releasePointer(e) {
      if (activePointerId === null || (e && e.pointerId !== activePointerId)) return;
      allCards[order[0]].classList.remove('is-dragging');
      try {
        if (deckStage.hasPointerCapture(activePointerId)) deckStage.releasePointerCapture(activePointerId);
      } catch (_) {}
      activePointerId = null;

      const deckW = deckStage.clientWidth || 420;
      if (Math.abs(currentDx) >= deckW * 0.1) {
        throwTopCard(currentDx >= 0 ? 1 : -1);
      } else {
        layoutStack();
      }
      currentDx = 0;
      currentDy = 0;
    }

    deckStage.addEventListener('pointerup', releasePointer);
    deckStage.addEventListener('pointercancel', releasePointer);
    deckStage.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowRight') { e.preventDefault(); throwTopCard(1); }
      else if (e.key === 'ArrowLeft') { e.preventDefault(); throwTopCard(-1); }
    });
    if (deckThrowBtn) deckThrowBtn.addEventListener('click', () => throwTopCard(1));
    deckDots.forEach((dot) => dot.addEventListener('click', () => bringCardToFront(Number(dot.dataset.index))));
    window.addEventListener('resize', layoutStack, { passive: true });
    layoutStack();
  }

  /* ========================================================================
     6. NATIVE MODAL DOWNLOAD SHEET (<dialog closedby="any"> + Safari Fallback)
     ======================================================================== */
  const BUILD_TARGETS = {
    'android-arm64': {
      kicker: '手机版 · 2.3',
      title: '下载衣序手机版（Android）',
      desc: '装到安卓手机就能用，随时按你的身材 360° 试穿网购新款和家里旧衣，还支持出门看天气搭衣服、离线语音选衣和手机本地加密。',
      ver: '2.3 版 · 2026-12-30',
      target: 'Android 7.0 及以上手机',
      privacy: '身材和照片仅锁在本机',
      command:
        'git clone https://github.com/niujin66/ootd_ai.git\ncd ootd_ai/android\n.\\gradlew.bat :app:assembleDebug\nadb install -r app/build/outputs/apk/debug/app-arm64-v8a-debug.apk',
      linkText: '前往下载安装包',
      linkHref: 'https://github.com/niujin66/ootd_ai/releases',
    },
    'android-x86': {
      kicker: '开发者 · 模拟器包',
      title: 'Android 模拟器调试包（x86_64）',
      desc: '给开发者在电脑 Android Studio 虚拟机里调试用的分包，与真机安装包分开打包。',
      ver: 'V2.3 · 2026-12-30',
      target: 'Android Studio AVD',
      privacy: '支持本机离线测试',
      command:
        'cd ootd_ai/android\n.\\gradlew.bat :app:assembleDebug :app:testDebugUnitTest\nadb install -r app/build/outputs/apk/debug/app-x86_64-debug.apk',
      linkText: '查看 Android 构建说明',
      linkHref: 'https://github.com/niujin66/ootd_ai/blob/main/android/README.md',
    },
    'web-studio': {
      kicker: '网页版 · 免安装',
      title: '直接用衣序网页版',
      desc: '打开电脑或手机浏览器就能直接 360° 试穿衣服、传照片生成 3D 衣服、用视频给店铺上新，还能一键生成链接分享给朋友看。',
      ver: '2.3 版 · 2026-12-30',
      target: 'Chrome / Edge / Safari',
      privacy: '分享穿搭时自动藏起个人模型',
      command: 'cd ootd_ai/web\nnpm install\nnpm run dev',
      linkText: '查看网页版源码',
      linkHref: 'https://github.com/niujin66/ootd_ai/tree/main/web',
    },
    'server-core': {
      kicker: '开发者 · 后端服务',
      title: '后端接口与 2DGS 建模服务',
      desc: '供开发者自建部署的后端服务，负责商品目录、尺码合身计算、AI 穿搭推荐和拍视频生成 3D 衣服的建模队列。',
      ver: 'V2.3 · 2026-12-30',
      target: 'Python 3.11+ · FastAPI',
      privacy: '支持账号登录与本地隐私管控',
      command:
        'cd ootd_ai\n.\\server\\.venv\\Scripts\\python.exe -m uvicorn server.app:app --host 0.0.0.0 --port 8000',
      linkText: '查看部署文档',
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
      if (typeof sheet.showModal === 'function') {
        if (!sheet.open) sheet.showModal();
      } else {
        sheet.setAttribute('open', '');
      }
      document.body.style.overflow = 'hidden';
      sheetCloseBtn && sheetCloseBtn.focus();
    }
  }

  function closeSheet() {
    if (!sheet) return;
    if (typeof sheet.close === 'function' && sheet.open) sheet.close();
    else {
      sheet.removeAttribute('open');
      document.body.style.overflow = '';
    }
  }

  if (sheet) {
    sheet.addEventListener('close', () => {
      document.body.style.overflow = '';
      if (lastTriggerEl && typeof lastTriggerEl.focus === 'function') lastTriggerEl.focus();
    });
    if (!('closedBy' in HTMLDialogElement.prototype)) {
      sheet.addEventListener('click', (event) => {
        if (event.target !== sheet) return;
        const rect = sheet.getBoundingClientRect();
        const inside =
          rect.top <= event.clientY &&
          event.clientY <= rect.top + rect.height &&
          rect.left <= event.clientX &&
          event.clientX <= rect.left + rect.width;
        if (!inside) sheet.close();
      });
    }
  }

  document.querySelectorAll('[data-open-download]').forEach((btn) => {
    btn.addEventListener('click', () => openSheet(btn.getAttribute('data-open-download'), btn));
  });
  if (sheetCloseBtn) sheetCloseBtn.addEventListener('click', closeSheet);
  if (sheetCopyBtn && sheetCommand) {
    sheetCopyBtn.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(sheetCommand.textContent || '');
        sheetCopyBtn.textContent = '已复制 ✓';
        window.setTimeout(() => { sheetCopyBtn.textContent = '复制命令'; }, 1800);
      } catch (_) {
        sheetCopyBtn.textContent = '请手动选中复制';
      }
    });
  }

  /* ========================================================================
     7. ZERO-FLICKER LUMINOUS CURSOR HALO & POINTER-REACTIVE GLASS HIGHLIGHT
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
      let px = -999, py = -999, sx = -999, sy = -999;
      let pointerInside = false, orbAlpha = 0, moveBoost = 0, lastTs = performance.now();

      window.addEventListener('pointermove', (e) => {
        if (e.pointerType === 'touch') return;
        px = e.clientX; py = e.clientY;
        if (!pointerInside) { sx = px; sy = py; pointerInside = true; }
      }, { passive: true });
      window.addEventListener('pointerleave', () => { pointerInside = false; });
      document.addEventListener('mouseleave', () => { pointerInside = false; });
      window.addEventListener('blur', () => { pointerInside = false; });

      const tickHalo = (now) => {
        window.requestAnimationFrame(tickHalo);
        const dt = Math.min(Math.max((now - lastTs) / 1000, 0.001), 0.05);
        lastTs = now;
        ctx.clearRect(0, 0, cw, ch);

        const followK = 1 - Math.exp(-dt * 22);
        const prevSx = sx, prevSy = sy;
        if (pointerInside) {
          sx += (px - sx) * followK;
          sy += (py - sy) * followK;
          const stepDist = Math.hypot(sx - prevSx, sy - prevSy);
          const lastNode = trail[trail.length - 1];
          const fromLast = lastNode ? Math.hypot(sx - lastNode.x, sy - lastNode.y) : stepDist;
          if (stepDist > 1.2 && fromLast > 1.6) {
            trail.push({ x: sx, y: sy, life: 1.0 });
            if (trail.length > 24) trail.shift();
          }
          moveBoost += (Math.min(1, stepDist / 16) - moveBoost) * (1 - Math.exp(-dt * 10));
        } else {
          moveBoost += (0 - moveBoost) * (1 - Math.exp(-dt * 10));
        }

        const targetOrbAlpha = pointerInside ? 0.34 + moveBoost * 0.30 : 0;
        orbAlpha += (targetOrbAlpha - orbAlpha) * (1 - Math.exp(-dt * 10));

        for (let i = trail.length - 1; i >= 0; i--) {
          trail[i].life -= dt * 3.2;
          if (trail[i].life <= 0) trail.splice(i, 1);
        }

        if (trail.length >= 2) {
          for (let i = 1; i < trail.length; i++) {
            const a = trail[i - 1], b = trail[i];
            const segLife = Math.max(0, b.life) * (i / trail.length);
            if (segLife <= 0.01) continue;
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
            ctx.lineCap = 'round';
            ctx.lineWidth = 14 * segLife + 2;
            ctx.strokeStyle = `rgba(127, 184, 217, ${(segLife * 0.14).toFixed(3)})`;
            ctx.stroke();
            ctx.lineWidth = 3.2 * segLife + 0.6;
            ctx.strokeStyle = `rgba(255, 255, 255, ${(segLife * 0.66).toFixed(3)})`;
            ctx.stroke();
          }
        }

        if (orbAlpha > 0.01) {
          const radius = 19 + moveBoost * 7;
          const grad = ctx.createRadialGradient(sx, sy, 0.5, sx, sy, radius);
          grad.addColorStop(0, `rgba(255, 255, 255, ${(orbAlpha * 0.88).toFixed(3)})`);
          grad.addColorStop(0.36, `rgba(127, 184, 217, ${(orbAlpha * 0.24).toFixed(3)})`);
          grad.addColorStop(0.75, `rgba(47, 93, 138, ${(orbAlpha * 0.06).toFixed(3)})`);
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

  if (!prefersReduced) {
    document.querySelectorAll('.site-nav, .btn-glass, .pillar-switcher').forEach((el) => {
      el.addEventListener('pointermove', (e) => {
        const rect = el.getBoundingClientRect();
        if (rect.width <= 0 || rect.height <= 0) return;
        const xPct = clamp(((e.clientX - rect.left) / rect.width) * 100, 0, 100);
        const yPct = clamp(((e.clientY - rect.top) / rect.height) * 100, 0, 100);
        el.style.setProperty('--lg-mx', `${xPct.toFixed(1)}%`);
        el.style.setProperty('--lg-my', `${yPct.toFixed(1)}%`);
      }, { passive: true });
    });
  }
})();
