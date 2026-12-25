/**
 * Pixel-aligned studio-grade SVG artwork generator for the On-the-Rack Digital Showroom.
 *
 * Coordinate lock guarantee:
 * - Every Front & Back garment uses an IDENTICAL `viewBox="0 0 420 560"` canvas
 *   with hanger hook apex pinned at `(210, 26)` so:
 *   1. Every hanger rests accurately on the horizontal metallic rail.
 *   2. Bottom-to-top feathered color wipes align 100.00% pixel-for-pixel across colorways.
 *   3. 3D Y-axis FRONT/BACK flips rotate cleanly around the exact vertical spine (`x = 210`).
 * - Every Side-profile garment uses `viewBox="0 0 150 560"` with hook apex pinned at `(75, 26)`,
 *   rendering a realistic narrow side-on hanging cutout (curved hook, shoulder thickness, hem drape).
 * - When a colorway provides `assets.frontUrl` (user 2D PNG), the renderer seamlessly mounts
 *   that transparent image inside the exact aligned frame with a matching brushed-metal hanger!
 */

import type { GarmentSilhouette, RackColorway, RackItem } from "./data/rackCatalog";

function escAttr(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

/** Realistic brushed-silver coat hanger pinned so the hook rests cleanly at y=26 */
function renderCoatHanger(uid: string): string {
  return `
    <defs>
      <linearGradient id="hMetal-${uid}" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0%" stop-color="#8A8E93"/>
        <stop offset="45%" stop-color="#E7EAEF"/>
        <stop offset="70%" stop-color="#A7ACB3"/>
        <stop offset="100%" stop-color="#767A80"/>
      </linearGradient>
      <linearGradient id="hWood-${uid}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#2D2F33"/>
        <stop offset="50%" stop-color="#191B1E"/>
        <stop offset="100%" stop-color="#0F1012"/>
      </linearGradient>
    </defs>
    <!-- Hook resting right on the metallic bar at y=26 -->
    <path d="M210 74 L210 56 C210 47 224 44 224 31 C224 22 217 17 210 17 C202 17 197 23 197 30"
          fill="none" stroke="url(#hMetal-${uid})" stroke-width="5" stroke-linecap="round"/>
    <path d="M210 74 L210 56 C210 47 224 44 224 31 C224 22 217 17 210 17"
          fill="none" stroke="rgba(255,255,255,0.55)" stroke-width="1.3" stroke-linecap="round"/>
    <!-- Sculpted matte-black architectural hanger shoulders -->
    <path d="M210 71 C215 71 217 75 219 78 L314 115 C321 118 320 128 311 128 L109 128 C100 128 99 118 106 115 L201 78 C203 75 205 71 210 71 Z"
          fill="url(#hWood-${uid})"/>
    <path d="M114 118 L206 82 L214 82 L306 118" fill="none" stroke="rgba(255,255,255,0.16)" stroke-width="1.4" stroke-linecap="round"/>
  `;
}

/** Realistic brushed-chrome clip trouser hanger pinned at (210, 26) */
function renderClipHanger(uid: string): string {
  return `
    <defs>
      <linearGradient id="cMetal-${uid}" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0%" stop-color="#878B90"/>
        <stop offset="48%" stop-color="#ECEFF2"/>
        <stop offset="100%" stop-color="#767A80"/>
      </linearGradient>
    </defs>
    <path d="M210 78 L210 56 C210 47 224 44 224 31 C224 22 217 17 210 17 C202 17 197 23 197 30"
          fill="none" stroke="url(#cMetal-${uid})" stroke-width="5" stroke-linecap="round"/>
    <rect x="112" y="76" width="196" height="10" rx="5" fill="#1B1D20"/>
    <rect x="116" y="78" width="188" height="2" rx="1" fill="rgba(255,255,255,0.22)"/>
    <!-- Left & Right metallic clips clamping trouser waistband -->
    <rect x="134" y="74" width="16" height="30" rx="3" fill="url(#cMetal-${uid})" stroke="#4D5258" stroke-width="1"/>
    <rect x="270" y="74" width="16" height="30" rx="3" fill="url(#cMetal-${uid})" stroke="#4D5258" stroke-width="1"/>
    <rect x="137" y="94" width="10" height="7" rx="1.5" fill="#23262A"/>
    <rect x="273" y="94" width="10" height="7" rx="1.5" fill="#23262A"/>
  `;
}

/** Common fabric lighting & crease gradients parameterized per colorway */
function fabricDefs(uid: string, cw: RackColorway): string {
  return `
    <defs>
      <linearGradient id="fabMain-${uid}" x1="0.12" y1="0.02" x2="0.88" y2="0.98">
        <stop offset="0%" stop-color="${cw.swatchHex}"/>
        <stop offset="58%" stop-color="${cw.swatchHex}"/>
        <stop offset="100%" stop-color="${cw.secondaryHex}"/>
      </linearGradient>
      <linearGradient id="fabShade-${uid}" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0%" stop-color="rgba(0,0,0,0.20)"/>
        <stop offset="22%" stop-color="rgba(255,255,255,0.06)"/>
        <stop offset="50%" stop-color="rgba(255,255,255,0.09)"/>
        <stop offset="78%" stop-color="rgba(0,0,0,0.04)"/>
        <stop offset="100%" stop-color="rgba(0,0,0,0.24)"/>
      </linearGradient>
      <linearGradient id="fabTopLight-${uid}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="rgba(255,255,255,0.13)"/>
        <stop offset="28%" stop-color="rgba(255,255,255,0.0)"/>
        <stop offset="82%" stop-color="rgba(0,0,0,0.04)"/>
        <stop offset="100%" stop-color="rgba(0,0,0,0.20)"/>
      </linearGradient>
      <linearGradient id="sideHanger-${uid}" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0%" stop-color="#7B7F84"/>
        <stop offset="50%" stop-color="#E5E8EC"/>
        <stop offset="100%" stop-color="#696D72"/>
      </linearGradient>
    </defs>
  `;
}

function renderTee(uid: string, cw: RackColorway, face: "front" | "back", sku: string): string {
  const body = `M158 106 Q210 124 262 106 L316 124 L378 214 L334 246 L306 206 L308 486 Q210 494 112 486 L114 206 L86 246 L42 214 L104 124 Z`;
  const innerNeck = face === "front"
    ? `<path d="M164 106 Q210 144 256 106 Q210 116 164 106 Z" fill="${cw.secondaryHex}"/>
       <path d="M158 106 Q210 150 262 106" fill="none" stroke="rgba(255,255,255,0.18)" stroke-width="6.5" stroke-linecap="round"/>
       <path d="M158 106 Q210 150 262 106" fill="none" stroke="rgba(0,0,0,0.22)" stroke-width="1.5"/>`
    : `<path d="M162 106 Q210 124 258 106" fill="none" stroke="rgba(255,255,255,0.16)" stroke-width="6" stroke-linecap="round"/>
       <path d="M162 106 Q210 124 258 106" fill="none" stroke="rgba(0,0,0,0.22)" stroke-width="1.4"/>`;

  const artwork = face === "front"
    ? `
      <!-- Subtle vertical fabric drape shadows -->
      <path d="M148 168 Q144 320 140 478" fill="none" stroke="rgba(0,0,0,0.11)" stroke-width="9" stroke-linecap="round"/>
      <path d="M276 172 Q281 320 282 478" fill="none" stroke="rgba(0,0,0,0.12)" stroke-width="8" stroke-linecap="round"/>
      <path d="M192 186 Q190 330 194 480" fill="none" stroke="rgba(255,255,255,0.05)" stroke-width="12" stroke-linecap="round"/>
      <!-- Minimalist avant-garde chest graphic -->
      <g transform="translate(154, 198)" fill="${cw.inkHex}" opacity="0.90">
        <rect x="0" y="0" width="112" height="1.6"/>
        <text x="0" y="21" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="11" letter-spacing="3.5" font-weight="700">OOTD ATELIER</text>
        <text x="0" y="38" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="8.5" letter-spacing="2" opacity="0.65">${escAttr(sku)} / 240G STUDIO</text>
        <rect x="0" y="48" width="26" height="4" fill="${cw.accentHex || cw.inkHex}"/>
        <circle cx="106" cy="50" r="3" fill="${cw.accentHex || cw.inkHex}"/>
      </g>
    `
    : `
      <!-- Back center spine seam & archive spec print -->
      <line x1="210" y1="126" x2="210" y2="486" stroke="rgba(0,0,0,0.18)" stroke-width="1.3" stroke-dasharray="3 2"/>
      <line x1="211.5" y1="126" x2="211.5" y2="486" stroke="rgba(255,255,255,0.08)" stroke-width="1"/>
      <g transform="translate(160, 146)" fill="${cw.inkHex}" opacity="0.82">
        <rect x="34" y="0" width="32" height="10" fill="none" stroke="${cw.inkHex}" stroke-width="1"/>
        <text x="50" y="7.5" text-anchor="middle" font-family="ui-monospace,monospace" font-size="6.2" letter-spacing="1.4">${escAttr(sku)}</text>
      </g>
      <g transform="translate(148, 250)" fill="${cw.inkHex}" opacity="0.72">
        <text x="62" y="0" text-anchor="middle" font-family="ui-monospace,monospace" font-size="9" letter-spacing="4">ARCHIVE EDITION</text>
        <rect x="18" y="14" width="88" height="1"/>
        <text x="62" y="34" text-anchor="middle" font-family="ui-monospace,monospace" font-size="7.5" letter-spacing="2.2" opacity="0.75">V2.2 • LAYERED 3D FIT</text>
        <rect x="48" y="46" width="28" height="3.2" fill="${cw.accentHex || cw.inkHex}"/>
      </g>
    `;

  return `
    ${renderCoatHanger(uid)}
    <path d="${body}" fill="url(#fabMain-${uid})"/>
    <path d="${body}" fill="url(#fabShade-${uid})"/>
    <path d="${body}" fill="url(#fabTopLight-${uid})"/>
    <path d="${body}" fill="none" stroke="rgba(0,0,0,0.16)" stroke-width="1.2"/>
    <!-- Hem & sleeve double-needle stitch -->
    <path d="M114 476 Q210 484 306 476" fill="none" stroke="rgba(255,255,255,0.12)" stroke-width="1" stroke-dasharray="3 2"/>
    <path d="M48 208 L90 238 M372 208 L330 238" fill="none" stroke="rgba(255,255,255,0.12)" stroke-width="1" stroke-dasharray="3 2"/>
    ${innerNeck}
    ${artwork}
  `;
}

function renderHoodie(uid: string, cw: RackColorway, face: "front" | "back", sku: string): string {
  const body = `M148 112 Q210 120 272 112 L322 132 L366 410 L328 418 L302 224 L306 488 Q210 498 114 488 L118 224 L92 418 L54 410 L98 132 Z`;
  const hood = face === "front"
    ? `<path d="M148 114 C146 66 174 52 210 52 C246 52 274 66 272 114 C252 136 168 136 148 114 Z" fill="${cw.secondaryHex}" stroke="rgba(0,0,0,0.22)" stroke-width="1.2"/>
       <path d="M164 112 C168 78 186 70 210 70 C234 70 252 78 256 112 C238 128 182 128 164 112 Z" fill="rgba(0,0,0,0.34)"/>`
    : `<path d="M144 114 C140 60 174 48 210 48 C246 48 280 60 276 114 C264 166 244 196 210 198 C176 196 156 166 144 114 Z" fill="url(#fabMain-${uid})" stroke="rgba(0,0,0,0.22)" stroke-width="1.3"/>
       <path d="M210 50 L210 196" fill="none" stroke="rgba(0,0,0,0.18)" stroke-width="1.6"/>`;

  const details = face === "front"
    ? `
      <!-- Drawstrings with metallic aglets -->
      <path d="M192 126 Q188 186 191 236" fill="none" stroke="${cw.inkHex}" stroke-width="2.4" opacity="0.72" stroke-linecap="round"/>
      <path d="M228 126 Q232 186 229 236" fill="none" stroke="${cw.inkHex}" stroke-width="2.4" opacity="0.72" stroke-linecap="round"/>
      <rect x="189" y="232" width="4" height="12" rx="1.5" fill="#BFC4CA"/>
      <rect x="227" y="232" width="4" height="12" rx="1.5" fill="#BFC4CA"/>
      <!-- Kangaroo pocket -->
      <path d="M148 336 L272 336 L286 440 L134 440 Z" fill="rgba(0,0,0,0.09)" stroke="rgba(0,0,0,0.24)" stroke-width="1.4"/>
      <path d="M150 338 L138 438 M270 338 L282 438" fill="none" stroke="rgba(255,255,255,0.10)" stroke-width="1.2"/>
      <!-- Heavy rib hem & cuffs -->
      <path d="M114 456 Q210 465 306 456 L306 488 Q210 498 114 488 Z" fill="rgba(0,0,0,0.15)"/>
      <path d="M54 392 L95 400 L92 418 L54 410 Z M366 392 L325 400 L328 418 L366 410 Z" fill="rgba(0,0,0,0.18)"/>
      <!-- Subtle woven 2DGS chest badge -->
      <rect x="242" y="182" width="38" height="14" rx="2" fill="none" stroke="${cw.inkHex}" stroke-width="1" opacity="0.65"/>
      <text x="261" y="191.5" text-anchor="middle" font-family="ui-monospace,monospace" font-size="7" letter-spacing="1.4" fill="${cw.inkHex}" opacity="0.8">${escAttr(sku)}</text>
    `
    : `
      <path d="M114 456 Q210 465 306 456 L306 488 Q210 498 114 488 Z" fill="rgba(0,0,0,0.15)"/>
      <path d="M54 392 L95 400 L92 418 L54 410 Z M366 392 L325 400 L328 418 L366 410 Z" fill="rgba(0,0,0,0.18)"/>
      <g transform="translate(210, 294)" fill="${cw.inkHex}" opacity="0.72">
        <text x="0" y="0" text-anchor="middle" font-family="ui-monospace,monospace" font-size="10.5" letter-spacing="4.5" font-weight="700">2DGS RECON</text>
        <text x="0" y="18" text-anchor="middle" font-family="ui-monospace,monospace" font-size="8" letter-spacing="2.2" opacity="0.7">460G LOOPBACK COTTON</text>
        <rect x="-18" y="28" width="36" height="3" fill="${cw.accentHex || cw.inkHex}"/>
      </g>
    `;

  return `
    ${renderCoatHanger(uid)}
    <path d="${body}" fill="url(#fabMain-${uid})"/>
    <path d="${body}" fill="url(#fabShade-${uid})"/>
    <path d="${body}" fill="url(#fabTopLight-${uid})"/>
    <path d="${body}" fill="none" stroke="rgba(0,0,0,0.18)" stroke-width="1.2"/>
    ${hood}
    ${details}
  `;
}

function renderJacket(uid: string, cw: RackColorway, face: "front" | "back", sku: string): string {
  const body = `M162 94 L258 94 L268 118 L328 134 L366 420 L330 426 L306 226 L308 486 L112 486 L114 226 L90 426 L54 420 L92 134 L152 118 Z`;
  const collar = `<path d="M162 90 L258 90 L264 126 Q210 138 156 126 Z" fill="${cw.secondaryHex}" stroke="rgba(0,0,0,0.28)" stroke-width="1.2"/>`;
  const details = face === "front"
    ? `
      <!-- Center concealed placket & metallic zip pull -->
      <line x1="210" y1="92" x2="210" y2="486" stroke="rgba(0,0,0,0.42)" stroke-width="2.4"/>
      <line x1="212.5" y1="92" x2="212.5" y2="486" stroke="rgba(255,255,255,0.15)" stroke-width="1.1"/>
      <rect x="206" y="128" width="8" height="16" rx="2" fill="#C4C9CE"/>
      <!-- Raglan seam lines -->
      <path d="M158 124 L114 226 M262 124 L306 226" fill="none" stroke="rgba(0,0,0,0.22)" stroke-width="1.4"/>
      <!-- Slanted welt zip pockets -->
      <path d="M140 318 L168 386 M280 318 L252 386" fill="none" stroke="rgba(0,0,0,0.34)" stroke-width="3" stroke-linecap="round"/>
      <path d="M142 318 L170 386 M278 318 L250 386" fill="none" stroke="rgba(255,255,255,0.12)" stroke-width="1"/>
      <circle cx="152" cy="184" r="3" fill="${cw.accentHex || cw.inkHex}"/>
      <text x="161" y="187" font-family="ui-monospace,monospace" font-size="7.5" letter-spacing="1.8" fill="${cw.inkHex}" opacity="0.75">${escAttr(sku)} SHELL</text>
    `
    : `
      <!-- Back architectural storm yoke flap -->
      <path d="M112 214 Q210 232 308 214" fill="none" stroke="rgba(0,0,0,0.32)" stroke-width="2.4"/>
      <path d="M112 216 Q210 234 308 216" fill="none" stroke="rgba(255,255,255,0.11)" stroke-width="1.2"/>
      <line x1="210" y1="224" x2="210" y2="486" stroke="rgba(0,0,0,0.20)" stroke-width="1.4"/>
      <rect x="194" y="152" width="32" height="3" fill="${cw.accentHex || cw.inkHex}" opacity="0.88"/>
      <text x="210" y="176" text-anchor="middle" font-family="ui-monospace,monospace" font-size="8" letter-spacing="2.6" fill="${cw.inkHex}" opacity="0.72">WEATHERGUARD V2.2</text>
    `;

  return `
    ${renderCoatHanger(uid)}
    <path d="${body}" fill="url(#fabMain-${uid})"/>
    <path d="${body}" fill="url(#fabShade-${uid})"/>
    <path d="${body}" fill="url(#fabTopLight-${uid})"/>
    <path d="${body}" fill="none" stroke="rgba(0,0,0,0.18)" stroke-width="1.2"/>
    ${collar}
    ${details}
  `;
}

function renderShirt(uid: string, cw: RackColorway, face: "front" | "back", sku: string): string {
  const body = `M164 102 L256 102 L318 128 L360 420 L328 426 L302 222 L302 478 Q210 502 118 478 L118 222 L92 426 L60 420 L102 128 Z`;
  const details = face === "front"
    ? `
      <!-- Crisp pointed oxford collar -->
      <path d="M164 102 L210 130 L176 164 L152 126 Z" fill="url(#fabMain-${uid})" stroke="rgba(0,0,0,0.24)" stroke-width="1.2"/>
      <path d="M256 102 L210 130 L244 164 L268 126 Z" fill="url(#fabMain-${uid})" stroke="rgba(0,0,0,0.24)" stroke-width="1.2"/>
      <!-- Button placket -->
      <rect x="203" y="130" width="14" height="358" fill="rgba(0,0,0,0.05)" stroke="rgba(0,0,0,0.15)" stroke-width="1"/>
      ${[162, 212, 262, 312, 362, 412, 456]
        .map((y) => `<circle cx="210" cy="${y}" r="3.2" fill="${cw.inkHex}" opacity="0.48"/>`)
        .join("")}
      <!-- Chest patch pocket -->
      <path d="M236 206 L282 206 L282 258 L259 268 L236 258 Z" fill="rgba(0,0,0,0.05)" stroke="rgba(0,0,0,0.20)" stroke-width="1.2"/>
      <rect x="242" y="213" width="14" height="2.4" fill="${cw.accentHex || cw.inkHex}"/>
      <!-- Barrel cuffs -->
      <path d="M62 396 L94 402 M358 396 L326 402" fill="none" stroke="rgba(0,0,0,0.24)" stroke-width="1.4"/>
    `
    : `
      <!-- Shoulder yoke + center box pleat & locker loop -->
      <path d="M104 170 L316 170" fill="none" stroke="rgba(0,0,0,0.22)" stroke-width="1.4"/>
      <rect x="206" y="164" width="8" height="14" rx="4" fill="none" stroke="rgba(0,0,0,0.34)" stroke-width="1.5"/>
      <path d="M200 170 L200 486 M220 170 L220 486" fill="none" stroke="rgba(0,0,0,0.12)" stroke-width="1.2"/>
      <text x="210" y="152" text-anchor="middle" font-family="ui-monospace,monospace" font-size="7.5" letter-spacing="2" fill="${cw.inkHex}" opacity="0.58">${escAttr(sku)} OXFORD</text>
    `;

  return `
    ${renderCoatHanger(uid)}
    <path d="${body}" fill="url(#fabMain-${uid})"/>
    <path d="${body}" fill="url(#fabShade-${uid})"/>
    <path d="${body}" fill="url(#fabTopLight-${uid})"/>
    <path d="${body}" fill="none" stroke="rgba(0,0,0,0.16)" stroke-width="1.2"/>
    ${details}
  `;
}

function renderCargo(uid: string, cw: RackColorway, face: "front" | "back", sku: string): string {
  const body = `M126 98 L294 98 L314 510 L226 510 L210 264 L194 510 L106 510 Z`;
  const details = face === "front"
    ? `
      <!-- Waistband + belt loops -->
      <rect x="126" y="98" width="168" height="24" fill="rgba(0,0,0,0.08)" stroke="rgba(0,0,0,0.22)" stroke-width="1.2"/>
      <circle cx="210" cy="110" r="3.6" fill="${cw.inkHex}" opacity="0.65"/>
      <path d="M210 122 L210 218 Q210 226 200 228" fill="none" stroke="rgba(0,0,0,0.24)" stroke-width="1.4"/>
      <!-- Twin tailoring pleats -->
      <path d="M164 122 L152 496 M256 122 L268 496" fill="none" stroke="rgba(0,0,0,0.14)" stroke-width="2"/>
      <!-- Bellows side cargo pockets -->
      <path d="M116 248 L152 248 L149 348 L112 348 Z" fill="rgba(0,0,0,0.08)" stroke="rgba(0,0,0,0.24)" stroke-width="1.3"/>
      <path d="M115 266 L151 266" fill="none" stroke="rgba(0,0,0,0.24)" stroke-width="1.4"/>
      <path d="M268 248 L304 248 L308 348 L271 348 Z" fill="rgba(0,0,0,0.08)" stroke="rgba(0,0,0,0.24)" stroke-width="1.3"/>
      <path d="M269 266 L305 266" fill="none" stroke="rgba(0,0,0,0.24)" stroke-width="1.4"/>
      <rect x="276" y="253" width="14" height="2.6" fill="${cw.accentHex || cw.inkHex}"/>
    `
    : `
      <rect x="126" y="98" width="168" height="24" fill="rgba(0,0,0,0.08)" stroke="rgba(0,0,0,0.22)" stroke-width="1.2"/>
      <line x1="210" y1="122" x2="210" y2="264" stroke="rgba(0,0,0,0.28)" stroke-width="1.6"/>
      <!-- Back welt pockets -->
      <rect x="142" y="160" width="50" height="8" rx="1.5" fill="rgba(0,0,0,0.22)"/>
      <rect x="228" y="160" width="50" height="8" rx="1.5" fill="rgba(0,0,0,0.22)"/>
      <text x="253" y="148" text-anchor="middle" font-family="ui-monospace,monospace" font-size="7" letter-spacing="1.6" fill="${cw.inkHex}" opacity="0.65">${escAttr(sku)}</text>
    `;

  return `
    ${renderClipHanger(uid)}
    <path d="${body}" fill="url(#fabMain-${uid})"/>
    <path d="${body}" fill="url(#fabShade-${uid})"/>
    <path d="${body}" fill="url(#fabTopLight-${uid})"/>
    <path d="${body}" fill="none" stroke="rgba(0,0,0,0.18)" stroke-width="1.2"/>
    ${details}
  `;
}

function renderDenim(uid: string, cw: RackColorway, face: "front" | "back", sku: string): string {
  const body = `M130 98 L290 98 L302 512 L224 512 L210 256 L196 512 L118 512 Z`;
  const stitch = cw.accentHex || "#D49B54";
  const details = face === "front"
    ? `
      <rect x="130" y="98" width="160" height="24" fill="rgba(0,0,0,0.12)" stroke="${stitch}" stroke-width="1.1" stroke-dasharray="3 2"/>
      <circle cx="210" cy="110" r="4.2" fill="#C49A64" stroke="#6E5230" stroke-width="1"/>
      <path d="M210 122 L210 210 Q210 222 198 225" fill="none" stroke="${stitch}" stroke-width="1.4" stroke-dasharray="3 2"/>
      <!-- Curved front pockets + coin pocket + rivets -->
      <path d="M130 166 Q162 162 174 122" fill="none" stroke="${stitch}" stroke-width="1.3"/>
      <path d="M290 166 Q258 162 246 122" fill="none" stroke="${stitch}" stroke-width="1.3"/>
      <rect x="254" y="129" width="22" height="22" rx="2" fill="none" stroke="${stitch}" stroke-width="1.1"/>
      <circle cx="172" cy="126" r="2.2" fill="#D29F63"/>
      <circle cx="248" cy="126" r="2.2" fill="#D29F63"/>
      <!-- Subtle vertical denim fade -->
      <path d="M158 180 L152 465 M262 180 L268 465" fill="none" stroke="rgba(255,255,255,0.07)" stroke-width="16" stroke-linecap="round"/>
      <path d="M119 500 L195 500 M225 500 L301 500" fill="none" stroke="${stitch}" stroke-width="1.3" stroke-dasharray="3 2"/>
    `
    : `
      <rect x="130" y="98" width="160" height="24" fill="rgba(0,0,0,0.12)" stroke="${stitch}" stroke-width="1.1"/>
      <!-- Back yoke V-seam -->
      <path d="M128 144 L210 160 L292 144" fill="none" stroke="${stitch}" stroke-width="1.3" stroke-dasharray="3 2"/>
      <!-- Leather jacron patch -->
      <rect x="242" y="102" width="34" height="16" rx="1.5" fill="#7D5836" stroke="#4D331B" stroke-width="0.9"/>
      <text x="259" y="112.5" text-anchor="middle" font-family="ui-monospace,monospace" font-size="6.2" fill="#F2DEC1" letter-spacing="1">${escAttr(sku)}</text>
      <!-- Twin spade back pockets -->
      <path d="M138 172 L196 172 L192 238 L167 252 L142 238 Z" fill="rgba(0,0,0,0.10)" stroke="${stitch}" stroke-width="1.3"/>
      <path d="M224 172 L282 172 L278 238 L253 252 L228 238 Z" fill="rgba(0,0,0,0.10)" stroke="${stitch}" stroke-width="1.3"/>
    `;

  return `
    ${renderClipHanger(uid)}
    <path d="${body}" fill="url(#fabMain-${uid})"/>
    <path d="${body}" fill="url(#fabShade-${uid})"/>
    <path d="${body}" fill="url(#fabTopLight-${uid})"/>
    <path d="${body}" fill="none" stroke="rgba(0,0,0,0.22)" stroke-width="1.2"/>
    ${details}
  `;
}

function renderCoat(uid: string, cw: RackColorway, face: "front" | "back", sku: string): string {
  const body = `M154 98 L266 98 L332 132 L370 434 L330 440 L306 236 L314 508 L106 508 L114 236 L90 440 L50 434 L88 132 Z`;
  const details = face === "front"
    ? `
      <!-- Architectural notch lapels -->
      <path d="M156 98 L210 198 L174 226 L136 144 Z" fill="${cw.secondaryHex}" stroke="rgba(0,0,0,0.26)" stroke-width="1.3"/>
      <path d="M264 98 L210 198 L246 226 L284 144 Z" fill="${cw.secondaryHex}" stroke="rgba(0,0,0,0.26)" stroke-width="1.3"/>
      <line x1="210" y1="198" x2="210" y2="508" stroke="rgba(0,0,0,0.34)" stroke-width="1.8"/>
      <!-- Horn buttons -->
      ${[246, 314, 382]
        .map((y) => `<circle cx="198" cy="${y}" r="6.2" fill="#171412" stroke="rgba(255,255,255,0.22)" stroke-width="1"/>`)
        .join("")}
      <!-- Structured hip patch pockets -->
      <rect x="126" y="346" width="60" height="72" rx="2" fill="rgba(0,0,0,0.08)" stroke="rgba(0,0,0,0.24)" stroke-width="1.3"/>
      <rect x="234" y="346" width="60" height="72" rx="2" fill="rgba(0,0,0,0.08)" stroke="rgba(0,0,0,0.24)" stroke-width="1.3"/>
      <rect x="242" y="354" width="16" height="2.8" fill="${cw.accentHex || cw.inkHex}"/>
    `
    : `
      <line x1="210" y1="100" x2="210" y2="508" stroke="rgba(0,0,0,0.24)" stroke-width="1.6"/>
      <path d="M204 420 L216 420 L216 508 L204 508 Z" fill="rgba(0,0,0,0.16)"/>
      <path d="M114 204 Q210 218 306 204" fill="none" stroke="rgba(0,0,0,0.16)" stroke-width="1.3"/>
      <text x="210" y="160" text-anchor="middle" font-family="ui-monospace,monospace" font-size="7.5" letter-spacing="2.4" fill="${cw.inkHex}" opacity="0.62">${escAttr(sku)} WOOL ATELIER</text>
    `;

  return `
    ${renderCoatHanger(uid)}
    <path d="${body}" fill="url(#fabMain-${uid})"/>
    <path d="${body}" fill="url(#fabShade-${uid})"/>
    <path d="${body}" fill="url(#fabTopLight-${uid})"/>
    <path d="${body}" fill="none" stroke="rgba(0,0,0,0.20)" stroke-width="1.2"/>
    ${details}
  `;
}

/**
 * Renders the pixel-aligned FRONT or BACK hanging garment view (420x560).
 * Automatically supports custom 2D PNG drop-in via `cw.assets.frontUrl` / `backUrl`.
 */
export function renderGarmentFaceSvg(
  item: RackItem,
  cw: RackColorway,
  face: "front" | "back",
  uidSeed: string
): string {
  const uid = `${uidSeed}-${item.id}-${cw.id}-${face}`.replace(/[^a-zA-Z0-9_-]/g, "");

  // Seamless 2D PNG drop-in mode:
  // 1) If the PNG already includes its own real photographed hanger (`includesHanger: true`), render it directly at 100% photographic fidelity!
  // 2) If a user uploads a raw flat garment-only 2D photo (`includesHanger` falsy), pair it automatically with our brushed-metal hanger!
  if (cw.assets?.frontUrl) {
    const imgUrl = face === "back" && cw.assets.backUrl ? cw.assets.backUrl : cw.assets.frontUrl;
    if (cw.assets.includesHanger) {
      return `<img class="rack-photo rack-photo--face" src="${escAttr(imgUrl)}" alt="${escAttr(item.title)} ${escAttr(cw.name)}" draggable="false" />`;
    }
    const isBottom = item.silhouette === "cargo" || item.silhouette === "denim";
    const backOverlay =
      face === "back" && !cw.assets.backUrl
        ? `<rect x="48" y="106" width="324" height="416" fill="rgba(18,20,24,0.12)" pointer-events="none"/>
           <text x="210" y="492" text-anchor="middle" font-family="ui-monospace,monospace" font-size="9" letter-spacing="2.4" fill="rgba(255,255,255,0.72)">2D BACK SLOT READY</text>`
        : "";
    return `
      <svg class="rack-svg rack-svg--face" viewBox="0 0 420 560" preserveAspectRatio="xMidYMin meet" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
        ${isBottom ? renderClipHanger(uid) : renderCoatHanger(uid)}
        <image href="${escAttr(imgUrl)}" x="36" y="96" width="348" height="428" preserveAspectRatio="xMidYMid meet"/>
        ${backOverlay}
      </svg>
    `;
  }

  let inner = "";
  switch (item.silhouette) {
    case "tee":
      inner = renderTee(uid, cw, face, item.skuCode);
      break;
    case "hoodie":
      inner = renderHoodie(uid, cw, face, item.skuCode);
      break;
    case "jacket":
      inner = renderJacket(uid, cw, face, item.skuCode);
      break;
    case "shirt":
      inner = renderShirt(uid, cw, face, item.skuCode);
      break;
    case "cargo":
      inner = renderCargo(uid, cw, face, item.skuCode);
      break;
    case "denim":
      inner = renderDenim(uid, cw, face, item.skuCode);
      break;
    case "coat":
      inner = renderCoat(uid, cw, face, item.skuCode);
      break;
  }

  return `
    <svg class="rack-svg rack-svg--face" viewBox="0 0 420 560" preserveAspectRatio="xMidYMin meet" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      ${fabricDefs(uid, cw)}
      ${inner}
    </svg>
  `;
}

/**
 * Renders the realistic compact NARROW SIDE-PROFILE hanging cutout (150x560)
 * with curved hook apex locked at (75, 26) so every piece hangs naturally along the rail.
 */
export function renderGarmentSideSvg(
  item: RackItem,
  cw: RackColorway,
  uidSeed: string
): string {
  const uid = `side-${uidSeed}-${item.id}-${cw.id}`.replace(/[^a-zA-Z0-9_-]/g, "");

  if (cw.assets?.sideUrl || cw.assets?.frontUrl) {
    if (cw.assets.includesHanger && cw.assets.sideUrl) {
      return `<img class="rack-photo rack-photo--side" src="${escAttr(cw.assets.sideUrl)}" alt="${escAttr(item.title)}" draggable="false" />`;
    }
    const src = cw.assets.sideUrl || cw.assets.frontUrl!;
    return `
      <svg class="rack-svg rack-svg--side" viewBox="0 0 150 560" preserveAspectRatio="xMidYMin meet" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
        <defs>
          <clipPath id="sideClip-${uid}">
            <rect x="44" y="96" width="62" height="418" rx="18"/>
          </clipPath>
        </defs>
        <path d="M75 84 L75 56 C75 45 87 40 87 30 C87 22 81 17 75 17 C69 17 65 22 65 29"
              fill="none" stroke="#9EA3A8" stroke-width="4.5" stroke-linecap="round"/>
        <ellipse cx="75" cy="96" rx="18" ry="10" fill="#181A1E"/>
        <image href="${escAttr(src)}" x="20" y="96" width="110" height="420" preserveAspectRatio="xMidYMid slice" clip-path="url(#sideClip-${uid})"/>
        <rect x="44" y="96" width="62" height="418" rx="18" fill="rgba(0,0,0,0.08)"/>
      </svg>
    `;
  }

  // Distinct physical side silhouettes per garment category (realistic draped thickness & length!)
  const isBottom = item.silhouette === "cargo" || item.silhouette === "denim";
  const isHeavyOuter = item.silhouette === "hoodie" || item.silhouette === "coat" || item.silhouette === "jacket";
  const bottomY =
    item.silhouette === "coat" || isBottom
      ? 510
      : item.silhouette === "hoodie" || item.silhouette === "jacket"
        ? 488
        : 478;
  const halfW = isHeavyOuter ? 34 : isBottom ? 26 : 24;
  const xL = 75 - halfW;
  const xR = 75 + halfW;

  const sideBody = isBottom
    ? `M${xL + 4} 98 L${xR - 4} 98 L${xR + 2} ${bottomY} Q75 ${bottomY + 8} ${xL - 2} ${bottomY} Z`
    : item.silhouette === "hoodie"
      ? `M${xL + 8} 102 C${xL - 8} 66 75 54 ${xR - 6} 96 C${xR + 8} 164 ${xR + 5} 340 ${xR} ${bottomY} Q75 ${bottomY + 10} ${xL} ${bottomY} C${xL - 6} 340 ${xL - 5} 186 ${xL + 8} 102 Z`
      : `M${xL + 6} 102 Q75 88 ${xR - 6} 102 C${xR + 6} 190 ${xR + 4} 348 ${xR - 1} ${bottomY} Q75 ${bottomY + 8} ${xL + 1} ${bottomY} C${xL - 5} 348 ${xL - 6} 190 ${xL + 6} 102 Z`;

  return `
    <svg class="rack-svg rack-svg--side" viewBox="0 0 150 560" preserveAspectRatio="xMidYMin meet" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      ${fabricDefs(uid, cw)}
      <!-- Curved metal hook resting precisely on the rail at y=26 -->
      <path d="M75 82 L75 55 C75 45 87 40 87 30 C87 22 81 17 75 17 C69 17 65 22 65 29"
            fill="none" stroke="url(#sideHanger-${uid})" stroke-width="4.6" stroke-linecap="round"/>
      <path d="M75 82 L75 55 C75 45 87 40 87 30" fill="none" stroke="rgba(255,255,255,0.55)" stroke-width="1.2" stroke-linecap="round"/>
      <!-- Side edge of hanger shoulder/clip -->
      <rect x="${isBottom ? 63 : 66}" y="${isBottom ? 76 : 74}" width="${isBottom ? 24 : 18}" height="${isBottom ? 26 : 18}" rx="4" fill="#181A1E"/>
      <!-- Hanging side-profile garment volume -->
      <path d="${sideBody}" fill="url(#fabMain-${uid})"/>
      <path d="${sideBody}" fill="url(#fabShade-${uid})"/>
      <path d="${sideBody}" fill="url(#fabTopLight-${uid})"/>
      <path d="${sideBody}" fill="none" stroke="rgba(0,0,0,0.22)" stroke-width="1.2"/>
      <!-- Vertical hanging fold highlight + sleeve edge line -->
      <path d="M${75 - halfW * 0.25} 126 C${75 - halfW * 0.35} 260 ${75 - halfW * 0.15} 380 ${75 - halfW * 0.22} ${bottomY - 12}"
            fill="none" stroke="rgba(255,255,255,0.14)" stroke-width="5" stroke-linecap="round"/>
      <path d="M${75 + halfW * 0.28} 134 C${75 + halfW * 0.42} 260 ${75 + halfW * 0.30} 380 ${75 + halfW * 0.34} ${bottomY - 14}"
            fill="none" stroke="rgba(0,0,0,0.22)" stroke-width="3.5" stroke-linecap="round"/>
      ${
        cw.accentHex
          ? `<rect x="${75 - 4}" y="${bottomY - 44}" width="8" height="2.6" fill="${cw.accentHex}" opacity="0.85"/>`
          : ""
      }
    </svg>
  `;
}
