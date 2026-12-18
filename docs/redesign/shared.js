// Shared by the three direction mockups: theme and platform switches, the
// token tables (contrast computed here, from the same values the page uses),
// and drawn stand-ins for label photos and product pictures. No real photos.

(function () {
  "use strict";

  // ---------- contrast (WCAG 2.x) ----------
  function channel(c) {
    c /= 255;
    return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  }
  function luminance(hex) {
    const v = parseInt(hex.replace("#", ""), 16);
    return 0.2126 * channel((v >> 16) & 255) + 0.7152 * channel((v >> 8) & 255) + 0.0722 * channel(v & 255);
  }
  function contrast(a, b) {
    const [l1, l2] = [luminance(a), luminance(b)].sort((x, y) => y - x);
    return (l1 + 0.05) / (l2 + 0.05);
  }

  // ---------- theme and platform ----------
  const media = window.matchMedia("(prefers-color-scheme: dark)");
  let choice = localStorage.getItem("lm-theme") || "system";
  let platform = localStorage.getItem("lm-platform") || (navigator.platform.startsWith("Mac") ? "mac" : "win");

  function mode() {
    return choice === "system" ? (media.matches ? "dark" : "light") : choice;
  }

  function apply() {
    const d = window.DIRECTION;
    const m = mode();
    const root = document.documentElement;
    root.dataset.mode = m;
    root.dataset.platform = platform;
    if (d) for (const t of d.colors) root.style.setProperty("--" + t.name, t[m]);
    document.querySelectorAll("[data-theme-choice]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.themeChoice === choice));
    document.querySelectorAll("[data-platform-choice]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.platformChoice === platform));
  }

  // ---------- token tables ----------
  function swatch(hex) {
    return `<span class="sw" style="background:${hex}"></span><code>${hex}</code>`;
  }
  function verdict(ratio, min) {
    const ok = ratio >= min;
    return `<span class="${ok ? "pass" : "fail"}">${ratio.toFixed(1)}:1 ${ok ? "✓" : "✗"}</span>`;
  }

  function renderTokens() {
    const d = window.DIRECTION;
    if (!d) return;
    const byName = Object.fromEntries(d.colors.map((t) => [t.name, t]));
    const colorRows = d.colors
      .map((t) => `<tr><td><code>--${t.name}</code></td><td>${t.role}</td><td>${swatch(t.light)}</td><td>${swatch(t.dark)}</td></tr>`)
      .join("");
    const pairRows = d.pairs
      .map((p) => {
        const fg = byName[p.fg], bg = byName[p.bg];
        return `<tr><td>${p.what}</td><td><code>${p.fg}</code> on <code>${p.bg}</code></td><td>${p.min}:1</td>
          <td>${verdict(contrast(fg.light, bg.light), p.min)}</td><td>${verdict(contrast(fg.dark, bg.dark), p.min)}</td></tr>`;
      })
      .join("");
    const typeRows = d.type
      .map((t) => `<tr><td>${t.name}</td><td>${t.size}/${t.line} px · ${t.weight}${t.font ? " · " + t.font : ""}</td>
        <td><span class="type-sample" style="font-size:${t.size}px;line-height:${t.line}px;font-weight:${t.weight};${t.family ? "font-family:" + t.family : ""}">${t.sample}</span></td></tr>`)
      .join("");
    const space = d.spacing.map((s) => `<span class="space"><span style="width:${s}px"></span>${s}</span>`).join("");
    const pairs = d.pairs.map((p) => contrast(byName[p.fg].light, byName[p.bg].light) >= p.min && contrast(byName[p.fg].dark, byName[p.bg].dark) >= p.min);
    const passed = pairs.filter(Boolean).length;

    document.getElementById("tokens").innerHTML = `
      <h2>Tokens</h2>
      <p class="lede">${d.tokenNote}</p>
      <div class="token-grid">
        <section><h3>Colour</h3>
          <table><thead><tr><th>Token</th><th>Role</th><th>Light</th><th>Dark</th></tr></thead><tbody>${colorRows}</tbody></table>
        </section>
        <section><h3>Contrast <span class="count">${passed} of ${pairs.length} pairs pass in both modes</span></h3>
          <table><thead><tr><th>Use</th><th>Pair</th><th>Needs</th><th>Light</th><th>Dark</th></tr></thead><tbody>${pairRows}</tbody></table>
          <p class="note">4.5:1 for text, 3:1 for large text (24 px, or 18.66 px bold) and for the edge that identifies a control (WCAG 1.4.11). Computed in the page from the values above.</p>
        </section>
        <section><h3>Type</h3>
          <table><tbody>${typeRows}</tbody></table>
        </section>
        <section><h3>Spacing, radius, targets</h3>
          <div class="spaces">${space}</div>
          <p class="note">${d.spacingNote}</p>
        </section>
      </div>`;
  }

  // ---------- drawn label photos ----------
  let uid = 0;
  const OLD = ["106258,", "Manhattan chaiselong sofa,", "venstrevendt", "Sneak Grå/Beige", "OUTLET", "149022", "STAND: A"];

  // A photo of a label taped on plastic-wrapped furniture.
  // opts: lines (old design, centred) or fresh (new design: {nr, name, order, antal, stand}),
  // zoom (show the label area only), spot (dim everything but the label), tilt (degrees), tone
  function photo(opts = {}) {
    const id = "p" + uid++;
    const tilt = opts.tilt ?? -2;
    const tone = opts.tone ?? 0;
    const view = opts.zoom ? "300 170 600 540" : "0 0 1200 900";
    const lines = opts.lines || OLD;
    let text;
    if (opts.fresh) {
      const f = opts.fresh;
      text = `<g font-family="Arial, Helvetica, sans-serif" fill="#1b1b1b" text-anchor="start">
        <text x="395" y="300" font-size="26" letter-spacing="2">OUTLET · VARENR.</text>
        <text x="395" y="362" font-size="58" font-weight="700">${f.nr}</text>
        <text x="395" y="414" font-size="32">${f.name}</text>
        <text x="395" y="470" font-size="24" letter-spacing="2">ORDRE NR.</text>
        <text x="395" y="512" font-size="38">${f.order}</text>
        <line x1="395" y1="548" x2="805" y2="548" stroke="#1b1b1b" stroke-width="3" stroke-dasharray="10 8"/>
        <text x="395" y="598" font-size="32">Antal: ${f.antal}</text>
        <text x="640" y="598" font-size="32">Stand: ${f.stand}</text></g>`;
    } else {
      const step = 330 / (lines.length - 1);
      text = `<g font-family="Arial, Helvetica, sans-serif" fill="#1b1b1b" text-anchor="middle">${lines
        .map((l, i) => `<text x="600" y="${292 + i * step}" font-size="${i === 0 || i === 5 ? 44 : 38}">${l}</text>`)
        .join("")}</g>`;
    }
    const wrap = ["#2a2d30", "#34302b", "#2b3033"][tone % 3];
    return `<svg class="photo" viewBox="${view}" preserveAspectRatio="xMidYMid ${opts.zoom ? "meet" : "slice"}" role="img" aria-label="Foto af en label">
      <defs>
        <linearGradient id="${id}g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${wrap}"/><stop offset=".55" stop-color="#4b5056"/><stop offset="1" stop-color="${wrap}"/></linearGradient>
        <filter id="${id}s" x="-10%" y="-10%" width="120%" height="120%"><feDropShadow dx="0" dy="8" stdDeviation="10" flood-opacity=".45"/></filter>
        <filter id="${id}b"><feGaussianBlur stdDeviation="22"/></filter>
        <mask id="${id}m"><rect width="1200" height="900" fill="#fff"/><rect x="335" y="215" width="530" height="450" rx="40" fill="#000" filter="url(#${id}b)" transform="rotate(${tilt} 600 450)"/></mask>
      </defs>
      <rect width="1200" height="900" fill="url(#${id}g)"/>
      <path d="M-50 160 C 300 90 600 260 1250 120" stroke="#fff" stroke-opacity=".09" stroke-width="60" fill="none"/>
      <path d="M-50 760 C 400 700 700 860 1250 690" stroke="#fff" stroke-opacity=".07" stroke-width="80" fill="none"/>
      <path d="M150 -20 C 220 300 120 600 210 920" stroke="#000" stroke-opacity=".18" stroke-width="30" fill="none"/>
      <g transform="rotate(${tilt} 600 450)" filter="url(#${id}s)">
        <rect x="350" y="230" width="500" height="420" rx="26" fill="#f3f3f0"/>
        <rect x="350" y="230" width="500" height="420" rx="26" fill="url(#${id}g)" opacity=".05"/>
        ${text}
      </g>
      ${opts.spot ? `<rect width="1200" height="900" fill="#000" opacity=".62" mask="url(#${id}m)"/>` : ""}
    </svg>`;
  }

  // Product pictures for the cards, drawn
  function product(kind) {
    const k = {
      sofa: `<rect x="8" y="30" width="48" height="16" rx="5" fill="#cfc6b8"/><rect x="8" y="22" width="34" height="12" rx="5" fill="#bdb3a3"/><rect x="40" y="26" width="16" height="22" rx="5" fill="#d8d0c3"/><rect x="11" y="46" width="3" height="5" fill="#6f665b"/><rect x="51" y="46" width="3" height="5" fill="#6f665b"/>`,
      glass: `<path d="M10 30 L44 24 L56 32 L22 38 Z" fill="#cfe6ee" stroke="#8fb7c4" stroke-width="1.5"/><path d="M14 33 V46 M52 32 V44 M24 38 V50" stroke="#8fb7c4" stroke-width="2"/>`,
      brown: `<path d="M10 30 L44 24 L56 32 L22 38 Z" fill="#9a5a34" stroke="#6e3c1f" stroke-width="1.5"/><path d="M14 33 V46 M52 32 V44 M24 38 V50" stroke="#6e3c1f" stroke-width="2.5"/>`,
      table: `<rect x="8" y="24" width="48" height="6" rx="2" fill="#a88a6a"/><path d="M14 30 V50 M50 30 V50" stroke="#7d634a" stroke-width="3"/>`,
      chair: `<rect x="22" y="12" width="20" height="18" rx="3" fill="#b99b78"/><rect x="20" y="30" width="24" height="5" rx="2" fill="#a2845f"/><path d="M23 35 V52 M41 35 V52" stroke="#7d634a" stroke-width="2.5"/>`,
    }[kind];
    return `<svg class="product" viewBox="0 0 64 64" role="img" aria-hidden="true"><rect width="64" height="64" fill="#fff"/>${k}</svg>`;
  }

  // ---------- demo data, shared by all three directions ----------
  const DATA = {
    batch: "24-9",
    photos: 14,
    question: {
      title: "Nummer og navn passer ikke sammen",
      detail:
        "Nummeret 106258 hører til »Vetro sofabord, glas | 120x60 Klar« på hjemmesiden, men labelen siger »Manhattan chaiselong sofa, venstrevendt Sneak Grå/Beige«. Nummeret er nok tastet forkert og skal være 101362.",
    },
    cards: [
      { kind: "sofa", name: "Manhattan chaiselong sofa, venstrevendt Sneak Grå/Beige", price: "17.999 kr", was: "24.999 kr", how: "fundet via navn · nr. 101362", picked: true },
      { kind: "glass", name: "Vetro sofabord, glas | 120x60 Klar", price: "1.849 kr", how: "fundet via nummer" },
      { kind: "brown", name: "Vetro sofabord, glas | 120x60 Brun", price: "1.849 kr", how: "fundet via nummer" },
    ],
    fields: { nr: "101362", order: "149022", name: "Manhattan chaiselong sofa, venstrevendt Sneak Grå/Beige", stand: "A", price: "17.999 kr (24.999 kr)" },
    queue: [
      { name: "Manhattan chaiselong sofa", q: "Nummer og navn passer ikke", state: "now" },
      { name: "1/2 Vega rundt marmor sofabord", q: "Delvis vare (1/2)", state: "wait" },
      { name: "Ground TV-stander Natur egetræ", q: "Er det den rigtige vare?", state: "wait" },
      { name: "Bali chaiselong sofa, højrevendt", q: "Vælg den rigtige vare", state: "wait" },
      { name: "Carno spisebord, Ø120", q: "Varen findes ikke på hjemmesiden", state: "skipped" },
      { name: "Venice 3 personers sovesofa", q: "Skriv STAND (A, B eller C)", state: "wait" },
      { name: "Vega sofabord, latte marmor", q: "Tjek STAND", state: "wait" },
    ],
    rows: [
      { name: "Manhattan chaiselong sofa, venstrevendt Sneak Grå/Beige", nr: "101362", order: "149022", stand: "A", stk: 1, note: "17.999 kr (24.999 kr)" },
      { name: "Sevilla U-sofa, venstrevendt Loop Mørk Beige", nr: "106466", order: "142415", stand: "B", stk: 2, note: "15.999 kr (21.999 kr)" },
      { name: "1/2 Vega rundt marmor sofabord, latte, Ø90", nr: "101338_1/2", order: "150871", stand: "B", stk: 1, note: "OBS: delvis vare (1/2)" },
      { name: "Lissabon XL 2 personers sofa Danubio Beige", nr: "100038", order: "148230", stand: "C", stk: 1, note: "8.999 kr (11.999 kr)" },
      { name: "Ground TV-stander Natur egetræ", nr: "106839", order: "151002", stand: "B", stk: 1, note: "3.499 kr (4.999 kr)" },
      { name: "Marmoris spisebord, keramik | 200x100 Pandora/Hvid", nr: "101388", order: "149877", stand: "B", stk: 1, note: "4.999 kr (6.999 kr)" },
      { name: "Carno spisebord, Ø120", nr: "UE 45990201", order: "150113", stand: "A", stk: 1, note: "Varen findes ikke på hjemmesiden", skipped: true },
      { name: "Argilla sofabord, keramik | Ø80 Grå/Sort", nr: "101385", order: "151340", stand: "A", stk: 3, note: "1.499 kr (2.299 kr)" },
      { name: "Vika spisebordsstol, egetræ | stof", nr: "106753", order: "149655", stand: "B", stk: 4, note: "699 kr (999 kr)" },
    ],
    thumbs: [
      { s: "ok" }, { s: "ok" }, { s: "check" }, { s: "ok" }, { s: "check" }, { s: "ok" }, { s: "ok" },
      { s: "check" }, { s: "ok" }, { s: "reading" }, { s: "queued" }, { s: "queued" }, { s: "queued" }, { s: "queued" },
    ],
  };
  const FRESH = [
    { nr: "103469", name: "Roots sofabord, Ø80", order: "156146", antal: 1, stand: "B" },
    { nr: "106753", name: "Vika spisebordsstol", order: "149655", antal: 4, stand: "B" },
    { nr: "101385", name: "Argilla sofabord, Ø80", order: "151340", antal: 1, stand: "A" },
  ];
  // A varied thumbnail for photo i
  function thumb(i, extra = {}) {
    return i % 3 === 1 ? photo({ fresh: FRESH[i % FRESH.length], tilt: (i % 5) - 2, tone: i, ...extra }) : photo({ tilt: (i % 5) - 2, tone: i, ...extra });
  }

  // ---------- window chrome ----------
  // The title bar differs by platform; the page switches it with the platform toggle.
  function titlebar(title, extra = "") {
    return `<div class="titlebar">
      <span class="tb-mac" aria-hidden="true"><i></i><i></i><i></i></span>
      <span class="tb-title">${title}</span>${extra}
      <span class="tb-win" aria-hidden="true"><i>–</i><i>□</i><i>×</i></span>
    </div>`;
  }

  // ---------- icons: 20 px line icons in currentColor ----------
  const PATHS = {
    check: '<path d="M4.5 10.5l3.5 3.5 7.5-8"/>',
    checkCircle: '<circle cx="10" cy="10" r="7.5"/><path d="M6.5 10.3l2.4 2.4 4.6-5"/>',
    warn: '<path d="M10 3.2L17.6 16.5H2.4Z"/><path d="M10 8.2v3.8M10 14.2v.1"/>',
    skip: '<circle cx="10" cy="10" r="7.5"/><path d="M7 10h6M11 7.5L13.5 10 11 12.5"/>',
    gear: '<circle cx="10" cy="10" r="4.8"/><circle cx="10" cy="10" r="1.8"/><path stroke-width="2.6" stroke-linecap="butt" d="M10 2.6v2.6M10 14.8v2.6M2.6 10h2.6M14.8 10h2.6M4.8 4.8l1.8 1.8M13.4 13.4l1.8 1.8M4.8 15.2l1.8-1.8M13.4 6.6l1.8-1.8"/>',
    photos: '<rect x="3" y="5" width="11" height="10" rx="1.5"/><path d="M6 3h9.5A1.5 1.5 0 0117 4.5V13"/><path d="M3.5 13l3-3 2.5 2.5 1.5-1.5 3 3"/>',
    rotL: '<path d="M5 8a6 6 0 11-.5 5"/><path d="M4.5 3.5V8H9"/>',
    rotR: '<path d="M15 8a6 6 0 10.5 5"/><path d="M15.5 3.5V8H11"/>',
    expand: '<path d="M3.5 8V3.5H8M12 3.5h4.5V8M16.5 12v4.5H12M8 16.5H3.5V12"/>',
    search: '<circle cx="8.5" cy="8.5" r="5"/><path d="M12.3 12.3l4.2 4.2"/>',
    ext: '<path d="M11 3.5h5.5V9M16.5 3.5L9 11M14 12v3.5a1 1 0 01-1 1H4.5a1 1 0 01-1-1V7a1 1 0 011-1H8"/>',
    more: '<circle cx="5" cy="10" r=".9"/><circle cx="10" cy="10" r=".9"/><circle cx="15" cy="10" r=".9"/>',
    folder: '<path d="M2.5 5.5a1 1 0 011-1h4l1.5 2h7.5a1 1 0 011 1v7.5a1 1 0 01-1 1h-13a1 1 0 01-1-1z"/>',
    copy: '<rect x="7" y="7" width="9.5" height="9.5" rx="1.5"/><path d="M13 7V4.5A1 1 0 0012 3.5H4.5a1 1 0 00-1 1V12a1 1 0 001 1H7"/>',
    resume: '<path d="M3.5 10a6.5 6.5 0 106.5-6.5c-2 0-3.6.8-4.8 2.2"/><path d="M4.5 2.5v3.6h3.6"/><path d="M10 7v3.3l2.3 1.4"/>',
    table: '<rect x="3" y="4" width="14" height="12" rx="1.5"/><path d="M3 8h14M3 12h14M8 4v12"/>',
    left: '<path d="M12.5 4.5L7 10l5.5 5.5"/>',
    right: '<path d="M7.5 4.5L13 10l-5.5 5.5"/>',
    crop: '<path d="M5.5 2.5v11a1 1 0 001 1h11M2.5 5.5h11a1 1 0 011 1v11"/>',
    drop: '<path d="M10 3v9M6 8.5l4 4 4-4"/><path d="M3.5 13v2.5a1 1 0 001 1h11a1 1 0 001-1V13"/>',
    pen: '<path d="M13.5 3.5l3 3L7 16H4v-3z"/>',
  };
  function icon(name, size = 20) {
    return `<svg class="ic" width="${size}" height="${size}" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${PATHS[name]}</svg>`;
  }

  window.LM = { contrast, photo, product, thumb, titlebar, icon, DATA, FRESH };

  document.addEventListener("click", (e) => {
    const t = e.target.closest("[data-theme-choice]");
    if (t) {
      choice = t.dataset.themeChoice;
      localStorage.setItem("lm-theme", choice);
      apply();
    }
    const p = e.target.closest("[data-platform-choice]");
    if (p) {
      platform = p.dataset.platformChoice;
      localStorage.setItem("lm-platform", platform);
      apply();
    }
  });
  media.addEventListener("change", apply);
  // ?mode=dark&platform=mac&shot=s-review shows one screen alone, for screenshots
  const params = new URLSearchParams(location.search);
  if (params.get("mode")) choice = params.get("mode");
  if (params.get("platform")) platform = params.get("platform");

  document.addEventListener("DOMContentLoaded", () => {
    if (typeof window.render === "function") window.render();
    renderTokens();
    apply();
    const shot = params.get("shot");
    if (shot) {
      const stage = document.getElementById(shot);
      document.body.replaceChildren(stage);
      stage.style.padding = "24px";
      document.body.style.margin = "0";
    }
  });
})();
