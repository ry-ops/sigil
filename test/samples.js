// Writes every style combination, with and without a logo, as JSON on stdout, for test/scan_check.py.
// node test/samples.js [logo-file]
const fs = require("fs");
const path = require("path");
const sigil = require("../site/sigil.js");

const logoFile = process.argv[2] || path.join(__dirname, "..", "site", "ry-ops.png");
const logo = "data:image/png;base64," + fs.readFileSync(logoFile).toString("base64");
const texts = [
  "https://ry-ops.dev",
  "https://github.com/ry-ops/sigil?utm_source=print&utm_medium=flyer&utm_campaign=winter-2027",
  "WIFI:T:WPA;S:Shop Floor;P:correct horse battery staple;;",
];
const out = [];
for (const text of texts) {
  for (const dots of Object.keys(sigil.DOTS)) {
    for (const eyes of Object.keys(sigil.EYES)) {
      out.push({ name: `${dots}/${eyes}`, text, svg: sigil.render(text, { dots, eyes, px: 600 }).svg });
      for (const scale of [sigil.LOGO_DEFAULT, sigil.LOGO_MAX]) {
        for (const plate of [true, false]) {
          const r = sigil.render(text, { dots, eyes, px: 600, logo: { href: logo, scale, plate } });
          out.push({ name: `${dots}/${eyes}/logo ${scale}${plate ? "" : " no plate"}`, text, svg: r.svg, version: r.version });
        }
      }
    }
  }
}
for (const p of sigil.PRESETS) {
  out.push({ name: `preset ${p.id}`, text: texts[0], svg: sigil.render(texts[0], Object.assign({ px: 600 }, p)).svg });
  out.push({ name: `preset ${p.id}/logo`, text: texts[0], svg: sigil.render(texts[0], Object.assign({ px: 600, logo: { href: logo } }, p)).svg });
}
process.stdout.write(JSON.stringify(out));
