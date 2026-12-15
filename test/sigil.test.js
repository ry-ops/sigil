// Tests for site/sigil.js, the renderer the page runs: node --test test/
const test = require("node:test");
const assert = require("node:assert/strict");
const sigil = require("../site/sigil.js");

const LOGO = "data:image/png;base64,iVBORw0KGgo=";
const URL_ = "https://ry-ops.dev";

test("renders an SVG that says nothing about the link it encodes", () => {
  const { svg } = sigil.render("https://secret.example/path?token=abc");
  assert.match(svg, /^<svg xmlns="http:\/\/www.w3.org\/2000\/svg"/);
  assert.ok(!svg.includes("secret.example"));
  assert.ok(svg.includes("<title>QR code</title>"));
});

test("every dot style and eye style renders, and unknown ones fall back to square", () => {
  for (const dots of Object.keys(sigil.DOTS)) {
    for (const eyes of Object.keys(sigil.EYES)) {
      const r = sigil.render(URL_, { dots, eyes });
      assert.ok(r.svg.length > 500, `${dots}/${eyes}`);
    }
  }
  assert.equal(sigil.render(URL_, { dots: "nope", eyes: "nope" }).svg, sigil.render(URL_, { dots: "square", eyes: "square" }).svg);
});

test("each preset names a real dot style and eye style, with valid colours", () => {
  assert.equal(new Set(sigil.PRESETS.map(p => p.id)).size, sigil.PRESETS.length);
  for (const p of sigil.PRESETS) {
    assert.ok(sigil.DOTS[p.dots], p.id);
    assert.ok(sigil.EYES[p.eyes], p.id);
    for (const c of [p.fg, p.eye, p.bg]) assert.match(c, /^#[0-9a-f]{6}$/);
    assert.ok(sigil.contrast(p.fg, p.bg) >= 7, `${p.id} contrast`);
    assert.deepEqual(sigil.render(URL_, p).warnings, [], `${p.id} warns`);
  }
});

test("a logo forces error correction H and at least the minimum version", () => {
  assert.ok(["L", "M", "Q", "H"].includes(sigil.render(URL_, { ecl: "L" }).ecl));
  const r = sigil.render(URL_, { ecl: "L", logo: { href: LOGO } });
  assert.equal(r.ecl, "H");
  assert.ok(r.version >= sigil.LOGO_MIN_VERSION);
  assert.ok(r.svg.includes(`href="${LOGO}"`));
});

test("the logo is centred on whole squares, inside its limits, and never covers a corner eye", () => {
  for (const text of [URL_, "x".repeat(300)]) {
    for (const scale of [0, 0.05, sigil.LOGO_MIN, sigil.LOGO_DEFAULT, sigil.LOGO_MAX, 0.9]) {
      const r = sigil.render(text, { logo: { href: LOGO, scale } });
      const b = r.logoBox;
      assert.equal(b.x, b.y);
      assert.equal(b.x * 2 + b.side, r.size, "centred");
      assert.ok(Number.isInteger(b.x), "on whole squares");
      assert.ok(b.scale >= sigil.LOGO_MIN && b.scale <= sigil.LOGO_MAX);
      assert.ok(b.side <= Math.round(r.size * sigil.LOGO_MAX) + 1);
      assert.ok(b.x >= 8, "clear of the eyes and their separators");
    }
  }
});

test("omitLogoImage keeps the plate but leaves the image out, for the PNG layer", () => {
  const r = sigil.render(URL_, { logo: { href: LOGO }, omitLogoImage: true });
  assert.ok(!r.svg.includes("<image"));
  assert.ok(r.logoBox.image.side > 0);
});

test("colours are checked, so nothing from the inputs can break out of the SVG", () => {
  const r = sigil.render(URL_, { fg: '"/><script>alert(1)</script>', bg: "red", eye: "#ABC" });
  assert.ok(!r.svg.includes("<script"));
  assert.ok(r.svg.includes('fill="#111111"'));
  assert.ok(r.svg.includes('fill="#abc"'));
  const evil = sigil.render(URL_, { logo: { href: 'x" onload="alert(1)' } });
  assert.ok(!evil.svg.includes('" onload='));
});

test("warnings in plain words for low contrast, inverted colours, see-through backgrounds and thin margins", () => {
  assert.match(sigil.render(URL_, { fg: "#777777", eye: "#777777", bg: "#888888" }).warnings.join(" "), /close together/);
  assert.match(sigil.render(URL_, { fg: "#ffffff", eye: "#ffffff", bg: "#000000" }).warnings.join(" "), /inverted/);
  assert.match(sigil.render(URL_, { bg: "transparent" }).warnings.join(" "), /see-through/);
  assert.match(sigil.render(URL_, { margin: 1 }).warnings.join(" "), /margin/);
});

test("text that won't fit says so, and empty text is refused", () => {
  assert.throws(() => sigil.render("x".repeat(5000)), sigil.TooLong);
  assert.throws(() => sigil.render(""), TypeError);
});

test("bare links are spotted so the page can offer https://", () => {
  assert.equal(sigil.looksLikeBareLink("example.com"), true);
  assert.equal(sigil.looksLikeBareLink("www.example.co.uk/menu"), true);
  assert.equal(sigil.looksLikeBareLink("https://example.com"), false);
  assert.equal(sigil.looksLikeBareLink("mailto:me@example.com"), false);
  assert.equal(sigil.looksLikeBareLink("hello there"), false);
});

test("the same input always draws the same picture", () => {
  const o = { dots: "rounded", eyes: "leaf", logo: { href: LOGO } };
  assert.equal(sigil.render(URL_, o).svg, sigil.render(URL_, o).svg);
});
