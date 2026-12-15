/*
 * sigil.js: turns a link (or any text) into a styled QR code, as an SVG string.
 *
 * It touches no page, no network and no storage. Give it text and options, and it hands back the
 * picture and a few facts about it. The page (app.js) and the tests (test/sigil.test.js) both use
 * this one file, so what the tests check is what the page draws.
 *
 * The encoding itself is Project Nayuki's qrcodegen (qrcodegen.js, MIT). This file only decides
 * how each square looks, and clears room in the middle for a logo.
 */
(function (root, factory) {
  const node = typeof module === "object" && module.exports;
  const qrcodegen = node ? require("./qrcodegen.js") : root.qrcodegen;
  const api = factory(qrcodegen);
  if (node) module.exports = api;
  else root.sigil = api;
})(typeof self !== "undefined" ? self : this, function (qrcodegen) {
  "use strict";

  const { QrCode, QrSegment } = qrcodegen;
  const ECC = { L: QrCode.Ecc.LOW, M: QrCode.Ecc.MEDIUM, Q: QrCode.Ecc.QUARTILE, H: QrCode.Ecc.HIGH };
  const ECC_NAME = ["L", "M", "Q", "H"]; // qrcodegen's ordinal order
  const ECC_RECOVERS = { L: "7%", M: "15%", Q: "25%", H: "30%" };

  // The variations a reader can pick. Each name is what the page shows.
  const DOTS = {
    square: "Square",
    rounded: "Rounded",
    dots: "Dots",
    diamond: "Diamond",
    bars: "Bars",
  };
  const EYES = {
    square: "Square",
    rounded: "Rounded",
    circle: "Circle",
    leaf: "Leaf",
  };

  // Ready-made looks: one click sets the dots, the corner eyes and the colours together.
  const PRESETS = [
    { id: "classic", name: "Classic", dots: "square", eyes: "square", fg: "#111111", eye: "#111111", bg: "#ffffff" },
    { id: "soft", name: "Soft", dots: "rounded", eyes: "rounded", fg: "#1f2a44", eye: "#1f2a44", bg: "#ffffff" },
    { id: "dotted", name: "Dotted", dots: "dots", eyes: "circle", fg: "#222222", eye: "#b4532a", bg: "#ffffff" },
    { id: "leaf", name: "Leaf", dots: "rounded", eyes: "leaf", fg: "#1d4d3a", eye: "#1d4d3a", bg: "#f6f3ea" },
    { id: "gem", name: "Gem", dots: "diamond", eyes: "square", fg: "#3b2a6b", eye: "#3b2a6b", bg: "#ffffff" },
    { id: "bars", name: "Bars", dots: "bars", eyes: "rounded", fg: "#0f3d57", eye: "#0f3d57", bg: "#ffffff" },
  ];

  const DEFAULTS = {
    ecl: "M",
    dots: "square",
    eyes: "square",
    fg: "#111111",
    eye: "",
    bg: "#ffffff",
    margin: 4,
    px: 1024,
    logo: null, // { href: "data:image/...", scale: 0.22, plate: true }
    omitLogoImage: false,
  };

  const LOGO_MIN = 0.12;
  const LOGO_MAX = 0.3;
  const LOGO_DEFAULT = 0.22;
  const LOGO_MIN_VERSION = 4;

  class TooLong extends Error {}

  const HEX = /^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i;
  const colour = (c, fallback) => (typeof c === "string" && HEX.test(c.trim()) ? c.trim().toLowerCase() : fallback);
  const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  const n = v => String(Math.round(v * 1000) / 1000);
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

  /* Encode text into a grid of dark (true) and light (false) modules. */
  function encode(text, ecl, minVersion) {
    if (typeof text !== "string" || text.length === 0) throw new TypeError("Nothing to encode");
    const segs = QrSegment.makeSegments(text);
    let qr;
    try {
      qr = QrCode.encodeSegments(segs, ECC[ecl] || ECC.M, minVersion || 1, 40, -1, true);
    } catch (e) {
      throw new TooLong("That's too long to fit in a QR code. Try a shorter link.");
    }
    const grid = [];
    for (let y = 0; y < qr.size; y++) {
      const row = [];
      for (let x = 0; x < qr.size; x++) row.push(qr.getModule(x, y));
      grid.push(row);
    }
    return { grid, size: qr.size, version: qr.version, ecl: ECC_NAME[qr.errorCorrectionLevel.ordinal] };
  }

  /* A rectangle whose four corners each take their own radius: [topLeft, topRight, bottomRight, bottomLeft]. */
  function roundRect(x, y, w, h, r) {
    const [tl, tr, br, bl] = r;
    const arc = (rad, dx, dy) => (rad ? `a${n(rad)} ${n(rad)} 0 0 1 ${n(dx)} ${n(dy)}` : `l${n(dx)} ${n(dy)}`);
    return (
      `M${n(x + tl)} ${n(y)}h${n(w - tl - tr)}${arc(tr, tr, tr)}` +
      `v${n(h - tr - br)}${arc(br, -br, br)}` +
      `h${n(-(w - br - bl))}${arc(bl, -bl, -bl)}` +
      `v${n(-(h - bl - tl))}${arc(tl, tl, -tl)}z`
    );
  }

  const circle = (cx, cy, r) => `M${n(cx - r)} ${n(cy)}a${n(r)} ${n(r)} 0 1 0 ${n(2 * r)} 0a${n(r)} ${n(r)} 0 1 0 ${n(-2 * r)} 0z`;

  /* The three big squares in the corners: the "eyes" a camera finds first. */
  function eyePath(style, ox, oy, corner) {
    // corner: 0 top-left, 1 top-right, 2 bottom-left. Leaf eyes point away from the middle.
    switch (style) {
      case "rounded":
        return roundRect(ox, oy, 7, 7, [2, 2, 2, 2]) + roundRect(ox + 1, oy + 1, 5, 5, [1.3, 1.3, 1.3, 1.3]) +
          roundRect(ox + 2, oy + 2, 3, 3, [0.9, 0.9, 0.9, 0.9]);
      case "circle":
        return circle(ox + 3.5, oy + 3.5, 3.5) + circle(ox + 3.5, oy + 3.5, 2.5) + circle(ox + 3.5, oy + 3.5, 1.5);
      case "leaf": {
        const big = [[2.4, 0, 2.4, 0], [0, 2.4, 0, 2.4], [0, 2.4, 0, 2.4]][corner];
        const mid = big.map(v => (v ? 1.5 : 0));
        const small = big.map(v => (v ? 1 : 0));
        return roundRect(ox, oy, 7, 7, big) + roundRect(ox + 1, oy + 1, 5, 5, mid) + roundRect(ox + 2, oy + 2, 3, 3, small);
      }
      default:
        return `M${ox} ${oy}h7v7h-7z` + `M${ox + 1} ${oy + 1}h5v5h-5z` + `M${ox + 2} ${oy + 2}h3v3h-3z`;
    }
  }

  /* Every dark module that isn't part of an eye or under the logo, drawn in the chosen style. */
  function dotsPath(style, grid, skip) {
    const size = grid.length;
    const on = (x, y) => x >= 0 && y >= 0 && x < size && y < size && grid[y][x] && !skip(x, y);
    const out = [];
    if (style === "square") {
      // One rectangle per horizontal run keeps the file small.
      for (let y = 0; y < size; y++) {
        for (let x = 0; x < size; ) {
          if (!on(x, y)) { x++; continue; }
          let w = 1;
          while (on(x + w, y)) w++;
          out.push(`M${x} ${y}h${w}v1h-${w}z`);
          x += w;
        }
      }
    } else if (style === "bars") {
      // One rounded bar per vertical run, a little narrower than a module.
      for (let x = 0; x < size; x++) {
        for (let y = 0; y < size; ) {
          if (!on(x, y)) { y++; continue; }
          let h = 1;
          while (on(x, y + h)) h++;
          out.push(roundRect(x + 0.08, y + 0.04, 0.84, h - 0.08, [0.42, 0.42, 0.42, 0.42]));
          y += h;
        }
      }
    } else {
      for (let y = 0; y < size; y++) {
        for (let x = 0; x < size; x++) {
          if (!on(x, y)) continue;
          if (style === "dots") out.push(circle(x + 0.5, y + 0.5, 0.46));
          else if (style === "diamond") out.push(`M${x + 0.5} ${y}L${x + 1} ${y + 0.5}L${x + 0.5} ${y + 1}L${x} ${y + 0.5}z`);
          else {
            // Rounded: a corner rounds only where neither neighbour on that corner is dark, so runs join up.
            const u = on(x, y - 1), d = on(x, y + 1), l = on(x - 1, y), r = on(x + 1, y);
            const R = 0.5;
            out.push(roundRect(x, y, 1, 1, [!u && !l ? R : 0, !u && !r ? R : 0, !d && !r ? R : 0, !d && !l ? R : 0]));
          }
        }
      }
    }
    return out.join("");
  }

  /* Relative luminance and contrast, as WCAG defines them. */
  function luminance(hex) {
    let h = hex.slice(1);
    if (h.length === 3) h = h.split("").map(c => c + c).join("");
    const ch = [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16) / 255)
      .map(c => (c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4)));
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
  }
  function contrast(a, b) {
    const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p);
    return (x + 0.05) / (y + 0.05);
  }

  /* Plain-words warnings about choices that make a code harder to scan. */
  function warnings(o) {
    const out = [];
    const bg = o.bg === "transparent" ? null : o.bg;
    const marks = [o.fg, o.eye || o.fg];
    if (bg) {
      if (marks.some(c => contrast(c, bg) < 3)) out.push("The colours are close together. Phones read a QR code best when the dark parts are much darker than the background.");
      else if (marks.some(c => luminance(c) > luminance(bg))) out.push("Light marks on a dark background are inverted, and some phone cameras won't read them.");
    } else {
      out.push("With a see-through background, the code is only as readable as whatever it's printed on. Put it on something light.");
    }
    if (o.margin < 2) out.push("A margin under 2 squares can make the code hard to find. 4 is the standard.");
    return out;
  }

  /*
   * render(text, options) -> { svg, size, margin, version, ecl, recovers, logoBox, warnings }
 * logoBox, when there's a logo, is in module units: { x, y, side, scale, image: { x, y, side } }.
   * Throws TooLong when the text won't fit, and TypeError when there's nothing to encode.
   */
  function render(text, options) {
    const o = Object.assign({}, DEFAULTS, options || {});
    o.dots = DOTS[o.dots] ? o.dots : "square";
    o.eyes = EYES[o.eyes] ? o.eyes : "square";
    o.fg = colour(o.fg, DEFAULTS.fg);
    o.eye = colour(o.eye, o.fg);
    o.bg = o.bg === "transparent" ? "transparent" : colour(o.bg, DEFAULTS.bg);
    o.margin = clamp(Math.round(Number(o.margin) || 0), 0, 10);
    o.px = clamp(Math.round(Number(o.px) || DEFAULTS.px), 64, 4096);

    const logo = o.logo && o.logo.href ? o.logo : null;
    // A logo hides part of the code, so the code needs the highest error correction to make up for it.
    const ecl = logo ? "H" : ECC[o.ecl] ? o.ecl : "M";
    const qr = encode(text, ecl, logo ? LOGO_MIN_VERSION : 1);
    const size = qr.size;

    let box = null;
    if (logo) {
      const scale = clamp(Number(logo.scale) || LOGO_DEFAULT, LOGO_MIN, LOGO_MAX);
      let side = Math.round(size * scale);
      if (side % 2 !== size % 2) side += 1; // centre it on whole modules
      const at = (size - side) / 2;
      box = { x: at, y: at, side, scale };
    }

    const inEye = (x, y) => (x < 7 && y < 7) || (x >= size - 7 && y < 7) || (x < 7 && y >= size - 7);
    const inLogo = (x, y) => box && x >= box.x && x < box.x + box.side && y >= box.y && y < box.y + box.side;
    const skip = (x, y) => inEye(x, y) || inLogo(x, y);

    const m = o.margin;
    const full = size + 2 * m;
    const parts = [];
    parts.push(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="${-m} ${-m} ${full} ${full}" width="${o.px}" height="${o.px}">`);
    parts.push("<title>QR code</title>");
    if (o.bg !== "transparent") parts.push(`<rect x="${-m}" y="${-m}" width="${full}" height="${full}" fill="${o.bg}"/>`);
    const crisp = o.dots === "square" ? ' shape-rendering="crispEdges"' : "";
    parts.push(`<path fill="${o.fg}"${crisp} d="${dotsPath(o.dots, qr.grid, skip)}"/>`);
    const eyes = eyePath(o.eyes, 0, 0, 0) + eyePath(o.eyes, size - 7, 0, 1) + eyePath(o.eyes, 0, size - 7, 2);
    parts.push(`<path fill="${o.eye}" fill-rule="evenodd"${o.eyes === "square" ? ' shape-rendering="crispEdges"' : ""} d="${eyes}"/>`);
    if (box) {
      const plateFill = o.bg === "transparent" ? "#ffffff" : o.bg;
      if (logo.plate !== false) {
        parts.push(`<rect x="${box.x}" y="${box.y}" width="${box.side}" height="${box.side}" rx="${n(box.side * 0.18)}" fill="${plateFill}"/>`);
      }
      const pad = logo.plate !== false ? Math.max(0.5, box.side * 0.08) : 0;
      box.image = { x: box.x + pad, y: box.y + pad, side: box.side - 2 * pad };
      // A PNG export draws the logo onto the canvas itself (some browsers won't export a canvas
      // that drew an SVG with an image inside), so it asks for the code without the image.
      if (!o.omitLogoImage) {
        parts.push(
          `<image href="${esc(logo.href)}" x="${n(box.image.x)}" y="${n(box.image.y)}" width="${n(box.image.side)}" ` +
          `height="${n(box.image.side)}" preserveAspectRatio="xMidYMid meet"/>`
        );
      }
    }
    parts.push("</svg>");

    return {
      svg: parts.join(""),
      size,
      margin: m,
      version: qr.version,
      ecl: qr.ecl,
      recovers: ECC_RECOVERS[qr.ecl],
      logoBox: box,
      warnings: warnings(o),
    };
  }

  /* A link typed without https:// is read as plain text by many phone cameras. */
  function looksLikeBareLink(text) {
    const t = (text || "").trim();
    return !/^[a-z][a-z0-9+.-]*:/i.test(t) && /^(www\.)?[a-z0-9-]+(\.[a-z0-9-]+)+(\/\S*)?$/i.test(t);
  }

  return {
    render, encode, contrast, luminance, looksLikeBareLink, TooLong,
    DOTS, EYES, PRESETS, DEFAULTS, ECC_RECOVERS, LOGO_MIN, LOGO_MAX, LOGO_DEFAULT, LOGO_MIN_VERSION,
  };
});
