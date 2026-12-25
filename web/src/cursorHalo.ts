/**
 * Silky 60fps White Glowing Cursor Halo Trail (`光标的白色光晕拖尾效果`).
 *
 * Renders an understated, editorial luminous white comet/halo ribbon following
 * the desktop pointer smoothly via a fixed zero-pointer-events `<canvas>`.
 * - Automatically adapts subtle inner highlight + soft glow so it reads cleanly
 *   on BOTH dark studio grounds (#0A0C0E) AND light gallery walls (#EFEFEC).
 * - Zero overhead on touch devices and automatically disabled under `prefers-reduced-motion`.
 */

export function initWhiteHaloCursorTrail(options?: { theme?: "dark" | "light" }): () => void {
  if (typeof window === "undefined" || typeof document === "undefined") return () => {};

  const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  const coarsePointer = window.matchMedia?.("(pointer: coarse)").matches;
  if (reduced || coarsePointer) return () => {};

  const canvas = document.createElement("canvas");
  canvas.id = "ootdCursorHaloCanvas";
  canvas.setAttribute("aria-hidden", "true");
  Object.assign(canvas.style, {
    position: "fixed",
    inset: "0",
    width: "100vw",
    height: "100vh",
    pointerEvents: "none",
    zIndex: "9999",
    mixBlendMode: options?.theme === "dark" ? "screen" : "normal",
  });
  document.body.appendChild(canvas);

  const ctx = canvas.getContext("2d");
  if (!ctx) {
    canvas.remove();
    return () => {};
  }

  let dpr = Math.min(window.devicePixelRatio || 1, 2);
  let w = window.innerWidth;
  let h = window.innerHeight;

  function resize(): void {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    w = window.innerWidth;
    h = window.innerHeight;
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    ctx!.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  resize();

  interface TrailNode {
    x: number;
    y: number;
    age: number;
  }

  const MAX_NODES = 24;
  const MAX_AGE = 26;
  const nodes: TrailNode[] = [];
  let pointerX = -999;
  let pointerY = -999;
  let smoothX = -999;
  let smoothY = -999;
  let active = false;
  let rafId = 0;

  function onPointerMove(e: PointerEvent): void {
    if (e.pointerType === "touch") return;
    pointerX = e.clientX;
    pointerY = e.clientY;
    if (!active) {
      smoothX = pointerX;
      smoothY = pointerY;
      active = true;
    }
  }

  function onPointerLeave(): void {
    active = false;
  }

  window.addEventListener("resize", resize, { passive: true });
  window.addEventListener("pointermove", onPointerMove, { passive: true });
  window.addEventListener("pointerleave", onPointerLeave, { passive: true });

  const isDarkDefault = options?.theme === "dark";

  function frame(): void {
    rafId = window.requestAnimationFrame(frame);
    ctx!.clearRect(0, 0, w, h);

    if (active) {
      // Silky spring follow
      smoothX += (pointerX - smoothX) * 0.34;
      smoothY += (pointerY - smoothY) * 0.34;
      const last = nodes[nodes.length - 1];
      const dist = last ? Math.hypot(smoothX - last.x, smoothY - last.y) : 99;
      if (dist > 1.2 || nodes.length === 0) {
        nodes.push({ x: smoothX, y: smoothY, age: 0 });
        if (nodes.length > MAX_NODES) nodes.shift();
      }
    }

    for (let i = nodes.length - 1; i >= 0; i--) {
      nodes[i].age += 1;
      if (nodes[i].age > MAX_AGE) {
        nodes.splice(i, 1);
      }
    }

    if (nodes.length === 0) return;

    // 1. Soft tapered luminous white ribbon connecting recent trail nodes
    if (nodes.length >= 2) {
      for (let i = 1; i < nodes.length; i++) {
        const p0 = nodes[i - 1];
        const p1 = nodes[i];
        const life = (1 - p1.age / MAX_AGE) * (i / nodes.length);
        if (life <= 0.01) continue;

        ctx!.beginPath();
        ctx!.moveTo(p0.x, p0.y);
        ctx!.lineTo(p1.x, p1.y);
        ctx!.lineCap = "round";

        // Outer whisper halo (gentle glacier tint on light studio wall so white glow stays super legible!)
        ctx!.lineWidth = 14 * life + 2;
        ctx!.strokeStyle = isDarkDefault
          ? `rgba(255, 255, 255, ${(life * 0.16).toFixed(3)})`
          : `rgba(170, 212, 245, ${(life * 0.22).toFixed(3)})`;
        ctx!.stroke();

        // Crisp pure-white inner luminous core
        ctx!.lineWidth = 4.2 * life + 0.8;
        ctx!.strokeStyle = `rgba(255, 255, 255, ${(life * (isDarkDefault ? 0.62 : 0.88)).toFixed(3)})`;
        ctx!.stroke();
      }
    }

    // 2. Soft radiant white halo orb at the live cursor tip
    const head = nodes[nodes.length - 1];
    const headLife = 1 - head.age / MAX_AGE;
    if (headLife > 0.02) {
      const r = 24;
      const grad = ctx!.createRadialGradient(head.x, head.y, 0.5, head.x, head.y, r);
      if (isDarkDefault) {
        grad.addColorStop(0, `rgba(255, 255, 255, ${(0.72 * headLife).toFixed(3)})`);
        grad.addColorStop(0.32, `rgba(255, 255, 255, ${(0.24 * headLife).toFixed(3)})`);
        grad.addColorStop(1, "rgba(255, 255, 255, 0)");
      } else {
        grad.addColorStop(0, `rgba(255, 255, 255, ${(0.95 * headLife).toFixed(3)})`);
        grad.addColorStop(0.28, `rgba(255, 255, 255, ${(0.48 * headLife).toFixed(3)})`);
        grad.addColorStop(0.62, `rgba(140, 204, 244, ${(0.18 * headLife).toFixed(3)})`);
        grad.addColorStop(1, "rgba(255, 255, 255, 0)");
      }
      ctx!.fillStyle = grad;
      ctx!.beginPath();
      ctx!.arc(head.x, head.y, r, 0, Math.PI * 2);
      ctx!.fill();
    }
  }

  rafId = window.requestAnimationFrame(frame);

  return () => {
    window.cancelAnimationFrame(rafId);
    window.removeEventListener("resize", resize);
    window.removeEventListener("pointermove", onPointerMove);
    window.removeEventListener("pointerleave", onPointerLeave);
    canvas.remove();
  };
}
