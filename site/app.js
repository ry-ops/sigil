// sigil's generator: wires the form to sigil.js. Everything happens on this device. The link is
// held in this script's memory only: never stored, never put in the address bar, never sent.
// The only request it can make is for a logo, and only when you press Add logo.
(() => {
  "use strict";
  const d = document;
  const form = d.getElementById("make");
  if (!form || !window.sigil) return;
  const S = window.sigil;
  const $ = id => d.getElementById(id);

  const els = {
    text: $("q-text"), bare: $("q-bare"), addScheme: $("q-https"),
    presets: $("q-presets"), dots: $("q-dots"), eyes: $("q-eyes"),
    fg: $("q-fg"), eye: $("q-eye"), bg: $("q-bg"), clear: $("q-clear-bg"),
    ecl: $("q-ecl"), eclNote: $("q-ecl-note"), margin: $("q-margin"), marginOut: $("q-margin-out"),
    logoUrl: $("q-logo-url"), logoAdd: $("q-logo-add"), logoFile: $("q-logo-file"),
    logoSize: $("q-logo-size"), logoSizeOut: $("q-logo-size-out"), plate: $("q-plate"),
    logoRemove: $("q-logo-remove"), logoMsg: $("q-logo-msg"), logoOn: $("q-logo-on"),
    preview: $("q-preview"), facts: $("q-facts"), warn: $("q-warn"),
    px: $("q-px"), png: $("q-png"), svg: $("q-svg"), copy: $("q-copy"), reset: $("q-reset"),
  };

  // The logo, as a data: URL, once it's on this device. Never stored anywhere else.
  let logo = null;
  let last = null; // the last good render
  let previewUrl = null;

  const opts = (extra) => Object.assign({
    dots: els.dots.value,
    eyes: els.eyes.value,
    fg: els.fg.value,
    eye: els.eye.value,
    bg: els.clear.checked ? "transparent" : els.bg.value,
    ecl: els.ecl.value,
    margin: +els.margin.value,
    logo: logo ? { href: logo, scale: +els.logoSize.value / 100, plate: els.plate.checked } : null,
  }, extra || {});

  const svgUrl = svg => URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));

  function setWarnings(list) {
    els.warn.replaceChildren(...list.map(t => { const li = d.createElement("li"); li.textContent = t; return li; }));
    els.warn.hidden = !list.length;
  }

  function draw() {
    const text = els.text.value;
    els.bare.hidden = !S.looksLikeBareLink(text);
    els.eclNote.hidden = !logo;
    els.ecl.disabled = !!logo;
    els.marginOut.textContent = els.margin.value;
    els.logoSizeOut.textContent = els.logoSize.value + "%";
    const ready = text.length > 0;
    [els.png, els.svg, els.copy].forEach(b => { b.disabled = !ready; });
    if (!ready) {
      last = null;
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      previewUrl = null;
      els.preview.removeAttribute("src");
      els.preview.closest(".q-stage").classList.add("empty");
      els.facts.textContent = "Type a link to see its code.";
      setWarnings([]);
      thumbs("");
      return;
    }
    try {
      last = S.render(text, opts({ px: 640 }));
    } catch (e) {
      last = null;
      [els.png, els.svg, els.copy].forEach(b => { b.disabled = true; });
      els.facts.textContent = e instanceof S.TooLong ? e.message : "That couldn't be turned into a code.";
      setWarnings([]);
      return;
    }
    const url = svgUrl(last.svg);
    els.preview.onload = () => { if (previewUrl && previewUrl !== url) URL.revokeObjectURL(previewUrl); previewUrl = url; };
    els.preview.src = url;
    els.preview.closest(".q-stage").classList.remove("empty");
    els.facts.textContent =
      `Version ${last.version} · ${last.size} × ${last.size} squares · error correction ${last.ecl}, survives ${last.recovers} damage`;
    setWarnings(last.warnings);
    thumbs(text);
  }

  // Each preset's button shows your own link in that look.
  let thumbTimer = 0;
  function thumbs(text) {
    clearTimeout(thumbTimer);
    thumbTimer = setTimeout(() => {
      els.presets.querySelectorAll("button[data-preset]").forEach(b => {
        const p = S.PRESETS.find(x => x.id === b.dataset.preset);
        const img = b.querySelector("img");
        if (img.dataset.url) URL.revokeObjectURL(img.dataset.url);
        const r = S.render(text || "https://ry-ops.github.io/sigil/", Object.assign({}, p, { px: 160, margin: 2 }));
        img.dataset.url = svgUrl(r.svg);
        img.src = img.dataset.url;
      });
    }, 120);
  }

  function applyPreset(p) {
    els.dots.value = p.dots; els.eyes.value = p.eyes;
    els.fg.value = p.fg; els.eye.value = p.eye; els.bg.value = p.bg; els.clear.checked = false;
    pickPreset(p.id);
    draw();
  }
  function pickPreset(id) {
    els.presets.querySelectorAll("button[data-preset]").forEach(b => {
      const on = b.dataset.preset === id;
      b.setAttribute("aria-checked", String(on));
      b.tabIndex = on ? 0 : -1;
    });
  }
  function presetMatches() {
    const p = S.PRESETS.find(x => x.dots === els.dots.value && x.eyes === els.eyes.value &&
      x.fg === els.fg.value && x.eye === els.eye.value && x.bg === els.bg.value && !els.clear.checked);
    pickPreset(p ? p.id : "");
    if (!p) { const first = els.presets.querySelector("button[data-preset]"); if (first) first.tabIndex = 0; }
  }

  // Presets are a radio group: arrows move between them, Enter or Space picks one.
  els.presets.addEventListener("click", e => {
    const b = e.target.closest("button[data-preset]");
    if (b) applyPreset(S.PRESETS.find(x => x.id === b.dataset.preset));
  });
  els.presets.addEventListener("keydown", e => {
    const list = [...els.presets.querySelectorAll("button[data-preset]")];
    const i = list.indexOf(d.activeElement);
    if (i < 0) return;
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const next = list[(i + step + list.length) % list.length];
    next.focus();
    next.click();
  });

  // --- Logo -------------------------------------------------------------------------------------
  const MAX_LOGO = 5 * 1024 * 1024;
  const IMAGE = /^image\/(png|jpeg|gif|webp|svg\+xml|avif)$/;

  function logoMessage(text, bad) {
    els.logoMsg.textContent = text;
    els.logoMsg.classList.toggle("bad", !!bad);
  }
  const asDataUrl = blob => new Promise((ok, no) => {
    const r = new FileReader();
    r.onload = () => ok(r.result);
    r.onerror = () => no(r.error);
    r.readAsDataURL(blob);
  });
  // Make sure the browser can actually draw it before we put it in the code.
  const decodes = src => new Promise(ok => {
    const img = new Image();
    img.onload = () => ok(img.naturalWidth > 0 || /^data:image\/svg/.test(src));
    img.onerror = () => ok(false);
    img.src = src;
  });

  async function useLogo(blob, from) {
    if (!IMAGE.test(blob.type)) throw new Error("That isn't an image I can use. Try a PNG, JPEG, WebP, GIF or SVG.");
    if (blob.size > MAX_LOGO) throw new Error("That image is over 5 MB. A smaller logo works just as well.");
    const url = await asDataUrl(blob);
    if (!(await decodes(url))) throw new Error("Your browser couldn't draw that image.");
    logo = url;
    els.logoOn.hidden = false;
    logoMessage(`Logo added from ${from}. Error correction is now H, so the code still reads with the logo on it.`);
    draw();
  }

  els.logoAdd.addEventListener("click", async () => {
    const raw = els.logoUrl.value.trim();
    let url;
    try { url = new URL(raw); } catch (e) { logoMessage("That doesn't look like a web address. It should start with https://", true); return; }
    if (url.protocol !== "https:") {
      logoMessage(url.protocol === "http:" ? "Use the https:// address of the logo. Browsers block http:// images on secure pages." : "That doesn't look like a web address. It should start with https://", true);
      return;
    }
    els.logoAdd.disabled = true;
    logoMessage("Fetching the logo…");
    let res;
    try {
      res = await fetch(url.href, { mode: "cors", credentials: "omit", referrerPolicy: "no-referrer", cache: "no-store" });
    } catch (e) {
      els.logoAdd.disabled = false;
      logoMessage("That site doesn't let other pages use its images, so I can't read the logo from here. Save the logo to your device and choose it with Pick a file instead.", true);
      return;
    }
    try {
      if (!res.ok) throw new Error(`The logo's site answered with an error (${res.status}). Check the address, or save the logo and pick the file.`);
      await useLogo(await res.blob(), url.hostname);
    } catch (e) {
      logoMessage(e.message, true);
    } finally {
      els.logoAdd.disabled = false;
    }
  });
  els.logoUrl.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); els.logoAdd.click(); } });

  els.logoFile.addEventListener("change", async () => {
    const f = els.logoFile.files && els.logoFile.files[0];
    if (!f) return;
    try { await useLogo(f, "your file"); } catch (e) { logoMessage(e.message, true); }
    els.logoFile.value = "";
  });

  function removeLogo() {
    logo = null;
    els.logoOn.hidden = true;
    els.logoUrl.value = "";
    logoMessage("");
    draw();
  }
  els.logoRemove.addEventListener("click", removeLogo);

  // --- Downloads ----------------------------------------------------------------------------------
  function save(blob, name) {
    const a = d.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    d.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  }

  // The PNG is drawn in two layers: the code (with the logo's plate) from its SVG, then the logo
  // itself, fitted into the same square the SVG would put it in.
  const loadImg = src => new Promise((ok, no) => {
    const img = new Image();
    img.onload = () => ok(img);
    img.onerror = () => no(new Error("image failed"));
    img.src = src;
  });

  async function pngBlob() {
    const px = +els.px.value;
    const r = S.render(els.text.value, opts({ px, omitLogoImage: true }));
    const c = d.createElement("canvas");
    c.width = c.height = px;
    const g = c.getContext("2d");
    const url = svgUrl(r.svg);
    try { g.drawImage(await loadImg(url), 0, 0, px, px); } finally { URL.revokeObjectURL(url); }
    if (r.logoBox && logo) {
      const img = await loadImg(logo);
      const k = px / (r.size + 2 * r.margin);
      const box = r.logoBox.image, side = box.side * k;
      const w0 = img.naturalWidth || 1, h0 = img.naturalHeight || 1;
      const fit = Math.min(side / w0, side / h0);
      const w = w0 * fit, h = h0 * fit;
      g.drawImage(img, (box.x + r.margin) * k + (side - w) / 2, (box.y + r.margin) * k + (side - h) / 2, w, h);
    }
    return new Promise((ok, no) => c.toBlob(b => (b ? ok(b) : no(new Error("PNG failed"))), "image/png"));
  }

  const flash = (b, text) => { const was = b.textContent; b.textContent = text; setTimeout(() => { b.textContent = was; }, 1600); };

  els.png.addEventListener("click", () => pngBlob().then(b => save(b, "sigil-qr.png")).catch(() => flash(els.png, "Couldn't make it")));
  els.svg.addEventListener("click", () => {
    const { svg } = S.render(els.text.value, opts({ px: 1024 }));
    save(new Blob([svg], { type: "image/svg+xml" }), "sigil-qr.svg");
  });
  if (navigator.clipboard && window.ClipboardItem) {
    els.copy.hidden = false;
    els.copy.addEventListener("click", () => {
      navigator.clipboard.write([new ClipboardItem({ "image/png": pngBlob() })])
        .then(() => flash(els.copy, "Copied"), () => flash(els.copy, "Couldn't copy"));
    });
  }

  // --- Clearing -----------------------------------------------------------------------------------
  function resetAll() {
    form.reset();
    removeLogo();
    applyPreset(S.PRESETS[0]);
    els.text.focus();
  }
  els.reset.addEventListener("click", resetAll);
  // A page brought back from the back/forward cache starts empty too.
  addEventListener("pageshow", e => { if (e.persisted) { els.text.value = ""; removeLogo(); } });

  els.addScheme.addEventListener("click", () => { els.text.value = "https://" + els.text.value.trim(); draw(); els.text.focus(); });
  form.addEventListener("submit", e => e.preventDefault());
  form.addEventListener("input", e => {
    if (e.target === els.logoUrl || e.target === els.logoFile) return;
    if ([els.dots, els.eyes, els.fg, els.eye, els.bg, els.clear].includes(e.target)) presetMatches();
    draw();
  });
  form.addEventListener("change", e => { if (e.target === els.clear) { presetMatches(); draw(); } });

  form.classList.add("live");
  applyPreset(S.PRESETS[0]);
})();
