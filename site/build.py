"""Build sigil's GitHub Pages site: python3 site/build.py [OUTDIR] (default: _site).

Standard library only, so the Pages workflow needs nothing but Python 3.11 or newer. The page is
the generator itself, followed by bands that answer the questions in README.md, one band per README
section, with each answer taken word for word from the README. The style names, preset names, logo
limits and minimum version come from site/sigil.js, the same file the generator runs, so the page
can't describe a style the generator doesn't have. site/test_site.py checks all of that.

ry-ops copy is first person singular. The README says "you" and "sigil", never "we".

python3 site/build.py --og redraws site/og.png from the SVG in og_svg() (needs cairosvg, which is
only for this step) and stamps site/og.json; the tests fail when the stamp is stale.
"""

from __future__ import annotations

import base64
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

NAME = "sigil"
SLUG = "ry-ops/sigil"
SITE = "https://ry-ops.github.io/sigil/"
REPO = "https://github.com/ry-ops/sigil"
BLOB = REPO + "/blob/main/"
BRAND = "ry-ops"
BRAND_URL = "https://ry-ops.dev"
TITLE = "sigil: a QR code generator that never keeps your link"
DESC = ("Make a QR code with your company's logo, in six styles, right in your browser. "
        "No server, no account, no tracking. Download PNG or SVG.")
LICENSE_URL = "https://opensource.org/license/mit"

# --- The README --------------------------------------------------------------------------------

README = (ROOT / "README.md").read_text()


def sections() -> dict[str, str]:
    """Every '## ' section of the README, by heading, in order."""
    out: dict[str, str] = {}
    for part in re.split(r"^## ", README, flags=re.M)[1:]:
        head, _, body = part.partition("\n")
        out[head.strip()] = body.strip()
    return out


SECTIONS = sections()

# Each README section becomes a band (id, run label), or goes in the footer. An unmapped section
# stops the build, so a new README section can't silently miss the page.
BANDS = {
    "Does sigil save my link?": ("private", "Private by design"),
    "How do I add my company's logo?": ("logo", "Your logo"),
    "Why won't my logo load from its address?": ("cors", "Logo troubles"),
    "Will a QR code with a logo still scan?": ("scan", "Scanning"),
    "Which styles can I choose?": ("styles", "Styles"),
    "What can I download?": ("download", "Downloads"),
    "What does a link need to work as a link?": ("https", "Links"),
    "How do I run it on my own computer?": ("run", "Run it yourself"),
    "How is it built?": ("built", "How it's built"),
    "How is it tested?": ("tested", "Tests"),
}
FOOTER_ONLY = {"Credits", "License"}


def check_sections() -> None:
    missing = [h for h in SECTIONS if h not in BANDS and h not in FOOTER_ONLY]
    gone = [h for h in BANDS if h not in SECTIONS]
    if missing or gone:
        sys.exit(f"README and site/build.py disagree. Unmapped: {missing}. Missing from README: {gone}")


def intro() -> list[str]:
    """The README's paragraphs before the first section, without the title and the 'Use it' line."""
    head = README.split("\n## ", 1)[0]
    paras = [p.strip() for p in head.split("\n\n") if p.strip()]
    return [p for p in paras if not p.startswith("#") and not p.startswith("**Use it:**")]


def paragraphs(body: str) -> list[str]:
    return [p.strip() for p in body.split("\n\n") if p.strip()]


def first_paragraph(heading: str) -> str:
    return paragraphs(SECTIONS[heading])[0]


# --- The generator's own facts, read from site/sigil.js ---------------------------------------

SIGIL_JS = (HERE / "sigil.js").read_text()


def _js_map(name: str) -> dict[str, str]:
    m = re.search(rf"const {name} = \{{(.*?)\}};", SIGIL_JS, re.S)
    if not m:
        sys.exit(f"site/sigil.js no longer defines {name}")
    return dict(re.findall(r'(\w+): "([^"]+)"', m.group(1)))


def _js_num(name: str) -> float:
    m = re.search(rf"const {name} = ([0-9.]+);", SIGIL_JS)
    if not m:
        sys.exit(f"site/sigil.js no longer defines {name}")
    return float(m.group(1))


def presets() -> list[dict[str, str]]:
    block = re.search(r"const PRESETS = \[(.*?)\];", SIGIL_JS, re.S)
    if not block:
        sys.exit("site/sigil.js no longer defines PRESETS")
    return [dict(re.findall(r'(\w+): "([^"]*)"', line)) for line in block.group(1).strip().splitlines()]


DOTS = _js_map("DOTS")
EYES = _js_map("EYES")
PRESETS = presets()
ECC_RECOVERS = _js_map("ECC_RECOVERS")
LOGO_MIN = round(_js_num("LOGO_MIN") * 100)
LOGO_MAX = round(_js_num("LOGO_MAX") * 100)
LOGO_DEFAULT = round(_js_num("LOGO_DEFAULT") * 100)
LOGO_MIN_VERSION = int(_js_num("LOGO_MIN_VERSION"))


def git_date() -> str:
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--format=%cs"],
                             capture_output=True, text=True, check=True).stdout.strip()
        return out or "2026-12-15"
    except (OSError, subprocess.CalledProcessError):
        return "2026-12-15"


MODIFIED = git_date()

# --- Markdown, just enough for the README ------------------------------------------------------


def _link(url: str) -> str:
    return html.escape(url, quote=True)


def inline(md: str) -> str:
    out = html.escape(md, quote=False)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    out = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", out)
    out = re.sub(r"\[([^\]]+)\]\(([^)]+)\)",
                 lambda m: f'<a href="{_link(m.group(2) if "://" in m.group(2) else BLOB + m.group(2))}">{m.group(1)}</a>', out)
    out = re.sub(r"(?<![\"=>])(https?://[^\s<)]+[^\s<).,])", lambda m: f'<a href="{m.group(1)}">{m.group(1)}</a>', out)
    return out


def plain(md: str) -> str:
    out = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", md)
    return re.sub(r"[*`]", "", out)


def block(md: str, *, lead: bool = False) -> str:
    """A paragraph, a '- ' list or a fenced code block."""
    if md.startswith("```"):
        code = "\n".join(md.splitlines()[1:-1])
        return f"<pre><code>{html.escape(code)}</code></pre>"
    if md.startswith("- "):
        items = [inline(li.strip()) for li in md[2:].split("\n- ")]
        return '<ul class="list">' + "".join(f"<li>{i}</li>" for i in items) + "</ul>"
    cls = ' class="answer"' if lead else ""
    return f"<p{cls}>{inline(md)}</p>"


def body_html(heading: str) -> str:
    ps = paragraphs(SECTIONS[heading])
    return "".join(block(p, lead=i == 0) for i, p in enumerate(ps))


# --- Icons and marks ---------------------------------------------------------------------------

RYOPS_PATH = re.search(r' d="([^"]+)"', (HERE / "ry-ops.svg").read_text()).group(1)
RYOPS_BOX = "0 0 163.493 180.469"


def ryops(cls: str = "mark", title: str = "") -> str:
    label = f'role="img" aria-label="{html.escape(title)}"' if title else 'aria-hidden="true"'
    return f'<svg class="{cls}" viewBox="{RYOPS_BOX}" {label} focusable="false"><path fill="currentColor" d="{RYOPS_PATH}"/></svg>'


# sigil's own mark: three corner eyes and a seal where the logo goes.
LOGO_PATHS = ('<path d="M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3z" fill="none" stroke="currentColor" stroke-width="2"/>'
              '<path d="M5.5 5.5h2v2h-2zM16.5 5.5h2v2h-2zM5.5 16.5h2v2h-2z" fill="currentColor"/>'
              '<circle cx="17.5" cy="17.5" r="3.6" fill="currentColor"/>')
STAR = ('<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
        '<path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8L3.5 9.7l5.9-.9z"/></svg>')
SUN = ('<svg class="sun ico" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.5"/>'
       '<path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8"/></svg>')
MOON = '<svg class="moon ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/></svg>'
DOWN = ('<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
        '<path d="M12 4v11M7 10.5l5 5 5-5M5 20h14"/></svg>')


def logo(cls: str = "logo") -> str:
    return f'<svg class="{cls}" viewBox="0 0 24 24" aria-hidden="true" focusable="false">{LOGO_PATHS}</svg>'


# --- Head ---------------------------------------------------------------------------------------

CSS = (HERE / "style.css").read_text() + (HERE / "sigil.css").read_text()
FONT = "fonts/schibsted-grotesk-latin-wght-normal.woff2"
ORG_ID = SITE + "#ry-ops"
APP_ID = SITE + "#app"
ORG = {
    "@type": "Organization", "@id": ORG_ID, "name": BRAND, "url": BRAND_URL,
    "logo": {"@type": "ImageObject", "url": SITE + "ry-ops.png", "width": 512, "height": 512},
    "sameAs": ["https://github.com/ry-ops"],
}  # fmt: skip
THEME_JS = (
    'try{var t=localStorage.getItem("theme");if(t)document.documentElement.dataset.theme=t;'
    'if(localStorage.getItem("motion")==="off")document.documentElement.classList.add("still")}catch(e){}'
    'document.documentElement.classList.add("js")'
)


def csp() -> str:
    """Scripts only from the site. connect-src allows https: because the logo is fetched from
    whatever https address the reader gives, straight from their browser; the reader's link is
    never sent anywhere."""
    digest = base64.b64encode(hashlib.sha256(THEME_JS.encode()).digest()).decode()
    return (
        f"default-src 'self'; script-src 'self' 'sha256-{digest}'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; font-src 'self'; connect-src https:; object-src 'none'; "
        "frame-src 'none'; base-uri 'self'; form-action 'none'"
    )


def ld_script(graph: list[dict]) -> str:
    blob = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False)
    return '<script type="application/ld+json">' + blob.replace("</", "<\\/") + "</script>"


OG_ALT = ("sigil by ry-ops: a QR code with rounded dots and a seal in the middle where a logo goes, beside "
          "the words: a QR code generator that never keeps your link.")


def head(*, title: str, desc: str, url: str, depth: int, graph: list[dict], robots: str = "", app: bool = False,
         root: str = "") -> str:
    # The 404 page is served at whatever address was missing, so it passes root=SITE.
    up = root or "../" * depth
    css = CSS.replace("url(fonts/", f"url({up}fonts/")
    robots = robots or "index, follow, max-image-preview:large, max-snippet:-1"
    app_js = (f'\n<script src="{up}qrcodegen.js" defer></script>\n<script src="{up}sigil.js" defer></script>'
              f'\n<script src="{up}app.js" defer></script>') if app else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta http-equiv="Content-Security-Policy" content="{csp()}">
<meta name="referrer" content="strict-origin-when-cross-origin">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(desc)}">
<link rel="canonical" href="{url}">
<meta name="robots" content="{robots}">
<meta name="author" content="{BRAND}">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" media="(prefers-color-scheme: light)" content="#f2f0e9">
<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#181715">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{NAME} by {BRAND}">
<meta property="og:locale" content="en_US">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}og.png">
<meta property="og:image:type" content="image/png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{html.escape(OG_ALT)}">
<meta property="og:logo" content="{SITE}ry-ops.png">
<meta property="article:author" content="{BRAND_URL}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{html.escape(title)}">
<meta name="twitter:description" content="{html.escape(desc)}">
<meta name="twitter:image" content="{SITE}og.png">
<meta name="twitter:image:alt" content="{html.escape(OG_ALT)}">
<link rel="icon" href="{up}favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="{up}ry-ops.png">
<link rel="manifest" href="{up}site.webmanifest">
<link rel="author" href="{BRAND_URL}">
<link rel="alternate" type="text/plain" title="llms.txt" href="{up}llms.txt">
<link rel="alternate" type="application/json" title="sigil, as JSON" href="{up}sigil.json">
<link rel="preload" href="{up}{FONT}" as="font" type="font/woff2" crossorigin>
<script>{THEME_JS}</script>
{ld_script(graph)}
<style>{css}</style>
<script src="{up}site.js" defer></script>{app_js}
</head>"""


NAV = [
    ("#make", "Make one", False),
    ("#private", "Private", True),
    ("#logo", "Logos", True),
    ("#styles", "Styles", False),
    ("#run", "Run it", True),
]


def header(depth: int = 0) -> str:
    up = "../" * depth
    out = [f'<li{" class=opt" if opt else ""}><a href="{up}{href}">{label}</a></li>' for href, label, opt in NAV]
    return f"""<body>
<a class="skip" href="#main">Skip to content</a>
<header class="top">
<div class="wrap">
<a class="by" href="{BRAND_URL}" title="ry-ops.dev">{ryops("mark", "ry-ops")}</a>
<span class="sep" aria-hidden="true">/</span>
<a class="brand" href="{up or './'}">{logo()}<span>{NAME}</span></a>
<nav aria-label="Main"><ul>
{chr(10).join(out)}
</ul></nav>
<a class="star" href="{REPO}" title="Star {NAME} on GitHub">{STAR}<span class="w">Star</span><span class="n" data-stars="{SLUG}"></span></a>
<button class="toggle" type="button" aria-label="Dark theme" aria-pressed="false">{SUN}{MOON}</button>
</div>
</header>"""


def share(url: str, text: str) -> str:
    u, t = quote(url, safe=""), quote(text, safe="")
    links = [
        ("X", f"https://x.com/intent/tweet?text={t}&url={u}"),
        ("LinkedIn", f"https://www.linkedin.com/sharing/share-offsite/?url={u}"),
        ("Bluesky", f"https://bsky.app/intent/compose?text={t}%20{u}"),
        ("Hacker News", f"https://news.ycombinator.com/submitlink?u={u}&t={t}"),
        ("Reddit", f"https://www.reddit.com/submit?url={u}&title={t}"),
    ]
    a = "".join(
        f'<a href="{html.escape(h)}" target="_blank" rel="noopener noreferrer">{n}<span class="sr"> (opens in a new tab)</span></a>'
        for n, h in links)
    return (
        f'<aside class="share" aria-label="Share this page"><span class="lbl">Share</span>{a}'
        f'<button class="copylink" type="button" data-url="{url}">Copy link</button>'
        f'<button class="native" type="button" data-url="{url}">Share…</button>'
        f'<a class="star" href="{REPO}">{STAR}Star on GitHub<span class="n" data-stars="{SLUG}"></span></a></aside>'
    )


SPONSORS = [("GitHub Sponsors", "https://github.com/sponsors/ry-ops"), ("Ko-fi", "https://ko-fi.com/ryops")]


def footer(depth: int = 0) -> str:
    up = "../" * depth
    project = [
        ("Source on GitHub", REPO),
        ("README", BLOB + "README.md"),
        ("The renderer, sigil.js", BLOB + "site/sigil.js"),
        ("License (MIT)", BLOB + "LICENSE"),
    ]
    machine = [
        ("llms.txt", up + "llms.txt"),
        ("llms-full.txt", up + "llms-full.txt"),
        ("sigil.json", up + "sigil.json"),
        ("sitemap.xml", up + "sitemap.xml"),
    ]
    upstream = [
        ("QR Code generator library", "https://www.nayuki.io/page/qr-code-generator-library"),
        ("ZXing (used in tests)", "https://github.com/zxing-cpp/zxing-cpp"),
    ] + SPONSORS

    def col(title: str, links: list[tuple[str, str]]) -> str:
        lis = "".join(f'<li><a href="{h}">{t}</a></li>' for t, h in links)
        return f"<div><h2>{title}</h2><ul>{lis}</ul></div>"

    return f"""<footer class="foot">
<div class="wrap">
{share(SITE, TITLE)}
<div class="cols">
<div class="me">
<a class="by big" href="{BRAND_URL}">{ryops("mark")}<span>ry-ops</span></a>
<p>Hi, I'm Ryan, and ry-ops is the name I make things under. I build small tools I want to use myself and share them openly, so anyone can see how they work. sigil is one of them: a QR code maker that puts your logo in the middle and forgets your link as soon as you close the page. You'll find more of my work at <a href="{BRAND_URL}">ry-ops.dev</a>.</p>
<p>This page rebuilds itself from sigil's own instructions every time I make a change, so it always matches the latest version.</p>
</div>
{col("Project", project)}
{col("Built on, and support", upstream)}
{col("For machines", machine)}
</div>
<p class="legal">sigil by <a href="{BRAND_URL}">ry-ops</a>, under the MIT License. QR encoding by Project Nayuki's QR Code generator library (MIT). QR Code is a registered trademark of DENSO WAVE INCORPORATED; sigil isn't affiliated with DENSO WAVE. Fonts: Schibsted Grotesk, Source Serif 4 and JetBrains Mono (SIL Open Font License).</p>
</div>
</footer>
</body>
</html>
"""


# --- The generator ------------------------------------------------------------------------------


def _options(d: dict[str, str], pick: str) -> str:
    return "".join(f'<option value="{k}"{" selected" if k == pick else ""}>{html.escape(v)}</option>' for k, v in d.items())


def generator() -> str:
    first = PRESETS[0]
    presets_html = "".join(
        f'<button type="button" role="radio" data-preset="{p["id"]}" aria-checked="{"true" if i == 0 else "false"}" '
        f'tabindex="{0 if i == 0 else -1}"><img alt="" width="80" height="80"><span>{html.escape(p["name"])}</span></button>'
        for i, p in enumerate(PRESETS))
    ecc = _options({k: f"{k}: survives {v} damage" for k, v in ECC_RECOVERS.items()}, "M")
    return f"""<form class="maker" id="make" autocomplete="off" aria-label="QR code generator">
<div class="q-controls">
<div class="q-field">
<label for="q-text">Link or text</label>
<textarea id="q-text" rows="2" spellcheck="false" autocapitalize="off" autocorrect="off" placeholder="https://yourcompany.com" aria-describedby="q-privacy"></textarea>
<p class="q-hint" id="q-bare" hidden>Phones may read this as plain text. <button type="button" class="q-link" id="q-https">Add https://</button></p>
</div>

<fieldset class="q-field">
<legend>Style</legend>
<div class="q-presets" id="q-presets" role="radiogroup" aria-label="Ready-made styles">{presets_html}</div>
</fieldset>

<details class="q-more" open>
<summary>Fine-tune</summary>
<div class="q-grid">
<label>Dots<select id="q-dots">{_options(DOTS, first["dots"])}</select></label>
<label>Corner eyes<select id="q-eyes">{_options(EYES, first["eyes"])}</select></label>
<label class="q-colour">Dots colour<input type="color" id="q-fg" value="{first["fg"]}"></label>
<label class="q-colour">Eyes colour<input type="color" id="q-eye" value="{first["eye"]}"></label>
<label class="q-colour">Background<input type="color" id="q-bg" value="{first["bg"]}"></label>
<label class="q-check"><input type="checkbox" id="q-clear-bg"> See-through background</label>
<label>Error correction<select id="q-ecl">{ecc}</select></label>
<label>Margin <output id="q-margin-out" for="q-margin">4</output><input type="range" id="q-margin" min="0" max="8" step="1" value="4"></label>
</div>
<p class="q-hint" id="q-ecl-note" hidden>With a logo, error correction stays at H.</p>
</details>

<fieldset class="q-field q-logo">
<legend>Logo <span class="opt">optional</span></legend>
<div class="q-row">
<label class="sr" for="q-logo-url">Logo URL</label>
<input type="url" id="q-logo-url" inputmode="url" spellcheck="false" placeholder="Logo URL: https://yourcompany.com/logo.svg">
<button type="button" class="btn small" id="q-logo-add">Add logo</button>
</div>
<p class="q-or">or <label class="q-file">Pick a file<input type="file" id="q-logo-file" accept="image/png,image/jpeg,image/webp,image/gif,image/svg+xml"></label> from this device. It isn't uploaded.</p>
<p class="q-msg" id="q-logo-msg" role="status" aria-live="polite"></p>
<div id="q-logo-on" class="q-grid" hidden>
<label>Logo size <output id="q-logo-size-out" for="q-logo-size">{LOGO_DEFAULT}%</output><input type="range" id="q-logo-size" min="{LOGO_MIN}" max="{LOGO_MAX}" step="1" value="{LOGO_DEFAULT}"></label>
<label class="q-check"><input type="checkbox" id="q-plate" checked> Plate behind the logo</label>
<button type="button" class="q-link" id="q-logo-remove">Remove logo</button>
</div>
</fieldset>
</div>

<div class="q-out">
<div class="q-stage empty">
<img id="q-preview" alt="Your QR code" width="320" height="320">
<p class="q-empty" aria-hidden="true">Your code appears here</p>
</div>
<p class="q-facts" id="q-facts" role="status" aria-live="polite">Type a link to see its code.</p>
<ul class="q-warn" id="q-warn" hidden></ul>
<div class="q-dl">
<label class="sr" for="q-px">PNG size</label>
<select id="q-px"><option value="512">512 px</option><option value="1024" selected>1024 px</option><option value="2048">2048 px</option></select>
<button type="button" class="btn on" id="q-png" disabled>{DOWN}PNG</button>
<button type="button" class="btn" id="q-svg" disabled>{DOWN}SVG</button>
<button type="button" class="btn ghost" id="q-copy" hidden disabled>Copy image</button>
</div>
<p class="q-privacy" id="q-privacy">Your link stays on this page. Nothing is saved or sent, and it's gone when you close the tab. <button type="button" class="q-link" id="q-reset">Clear everything</button></p>
<noscript><p class="q-noscript">The generator needs JavaScript. It runs only on your device and sends nothing anywhere.</p></noscript>
</div>
</form>"""


# --- The one scene: where the link goes (nowhere) --------------------------------------------

DUR = "4.8s"


def _fade(begin: float, end: float = 1.0) -> str:
    """Opacity 0 until `begin` (a fraction of the timeline), 1 from `end`. Base value is the final frame."""
    return (f'<animate attributeName="opacity" dur="{DUR}" begin="indefinite" fill="freeze" '
            f'values="0;0;1;1" keyTimes="0;{begin:.3f};{min(end, 1):.3f};1"/>')


def _mini_qr(x: float, y: float, s: float, cls: str = "qrm") -> str:
    """A small, made-up QR-like drawing: three eyes and a scatter of dots that build in rows."""
    k = s / 21
    eyes = "".join(
        f'<path class="{cls}" fill-rule="evenodd" d="M{x+ex*k} {y+ey*k}h{7*k}v{7*k}h{-7*k}zM{x+(ex+1)*k} {y+(ey+1)*k}v{5*k}h{5*k}v{-5*k}z'
        f'M{x+(ex+2)*k} {y+(ey+2)*k}h{3*k}v{3*k}h{-3*k}z"/>'
        for ex, ey in ((0, 0), (14, 0), (0, 14)))
    seed = 0x5EED
    rows = []
    for r in range(21):
        dots = []
        for c in range(21):
            seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
            inside_eye = (c < 8 and r < 8) or (c > 12 and r < 8) or (c < 8 and r > 12)
            inside_logo = 7 <= c <= 13 and 7 <= r <= 13
            if not inside_eye and not inside_logo and (seed >> 16) % 2:
                dots.append(f"M{x+c*k:.1f} {y+r*k:.1f}h{k:.2f}v{k:.2f}h{-k:.2f}z")
        if dots:
            rows.append(f'<path class="{cls}" d="{"".join(dots)}">{_fade(0.30 + r * 0.012, 0.33 + r * 0.012)}</path>')
    return f"<g>{eyes}{''.join(rows)}</g>"


def private_scene(narrow: bool = False) -> str:
    title = "Where your link goes when you make a code"
    desc = ("Your link is typed into sigil in your browser and becomes a QR code on your own device. A logo can be "
            "fetched from its own address. Nothing goes to a server, and closing the tab clears it all.")
    if narrow:
        W, H = 360, 540
        browser = (24, 20, 312, 330)
        field = (44, 70, 272, 36)
        qr = (110, 128, 140)
        cloud = (110, 470)
        logo_from = (250, 384)
    else:
        W, H = 960, 380
        browser = (24, 24, 560, 330)
        field = (48, 78, 300, 38)
        qr = (380, 80, 180)
        cloud = (800, 120)
        logo_from = (800, 284)
    bx, by, bw, bh = browser
    fx, fy, fw, fh = field
    qx, qy, qs = qr
    cx, cy = cloud
    lx, ly = logo_from
    typed = "https://yourcompany.com"
    seal = (qx + qs * 10.5 / 21, qy + qs * 10.5 / 21)
    parts = [
        f'<svg class="art {"narrow" if narrow else "wide"}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="ps-t{int(narrow)} ps-d{int(narrow)}">',
        f'<title id="ps-t{int(narrow)}">{title}</title><desc id="ps-d{int(narrow)}">{desc}</desc>',
        f'<rect class="win-f" x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="14"/>',
        f'<path class="win-b" d="M{bx} {by+14}a14 14 0 0 1 14-14h{bw-28}a14 14 0 0 1 14 14v18h{-bw}z"/>',
        f'<circle class="dot1" cx="{bx+18}" cy="{by+16}" r="4.5"/><circle class="dot2" cx="{bx+32}" cy="{by+16}" r="4.5"/>'
        f'<circle class="dot3" cx="{bx+46}" cy="{by+16}" r="4.5"/>',
        f'<text class="mono small dim" x="{bx+64}" y="{by+20}">ry-ops.github.io/sigil{"" if narrow else " · on your device"}</text>',
        f'<rect class="fld" x="{fx}" y="{fy}" width="{fw}" height="{fh}" rx="8"/>',
        f'<clipPath id="ps-clip{int(narrow)}"><rect x="{fx+10}" y="{fy}" width="{fw-20}" height="{fh}">'
        f'<animate attributeName="width" dur="{DUR}" begin="indefinite" fill="freeze" values="0;0;{fw-20};{fw-20}" keyTimes="0;0.04;0.26;1"/></rect></clipPath>',
        f'<text class="mono typed" x="{fx+12}" y="{fy+fh/2+5}" clip-path="url(#ps-clip{int(narrow)})">{typed}</text>',
        f'<text class="small dim" x="{fx}" y="{fy-10}">Link or text</text>',
        f'<rect class="paper" x="{qx-10}" y="{qy-10}" width="{qs+20}" height="{qs+20}" rx="10"/>',
        _mini_qr(qx, qy, qs),
        f'<g>{_fade(0.62, 0.68)}<rect class="plate" x="{seal[0]-qs*0.15}" y="{seal[1]-qs*0.15}" width="{qs*0.3}" height="{qs*0.3}" rx="{qs*0.05}"/>'
        f'<circle class="seal" cx="{seal[0]}" cy="{seal[1]}" r="{qs*0.1}"/></g>',
    ]
    if narrow:
        parts.append(f'<text class="small acc" x="{bx+bw/2}" y="{by+bh-14}" text-anchor="middle">Made here, in memory only{_fade(0.5, 0.55)}</text>')
    else:
        parts.append(f'<text class="small acc" x="{qx+qs/2}" y="{qy+qs+40}" text-anchor="middle">Made here, in memory only{_fade(0.5, 0.55)}</text>')
    # The server that isn't there: a dashed line out, crossed off.
    if narrow:
        sx1, sy1, sx2, sy2 = cx, by + bh, cx, cy - 34
    else:
        sx1, sy1, sx2, sy2 = bx + bw, by + 110, cx - 76, cy
    mx, my = (sx1 + sx2) / 2, (sy1 + sy2) / 2
    parts += [
        f'<g>{_fade(0.72, 0.78)}<path class="nope" d="M{sx1} {sy1}L{sx2} {sy2}"/>'
        f'<path class="x" d="M{mx-9} {my-9}l18 18M{mx+9} {my-9}l-18 18"/></g>',
        f'<g>{_fade(0.74, 0.8)}<rect class="srv" x="{cx-76}" y="{cy-34}" width="152" height="68" rx="12"/>'
        f'<text class="small" x="{cx}" y="{cy-6}" text-anchor="middle">No server</text>'
        f'<text class="small dim" x="{cx}" y="{cy+16}" text-anchor="middle">nothing sent, nothing kept</text></g>',
    ]
    # The logo arrives from its own address.
    if narrow:
        lpath = f"M{lx+40} {ly}C{lx+40} {ly-60} {seal[0]+70} {seal[1]+40} {seal[0]+qs*0.18} {seal[1]+6}"
        ltext = (lx, ly + 26)
    else:
        lpath = f"M{lx-76} {ly}C{lx-160} {ly} {seal[0]+120} {seal[1]+60} {seal[0]+qs*0.17} {seal[1]+8}"
        ltext = (lx, ly + 6)
    parts += [
        f'<g>{_fade(0.56, 0.62)}<path class="flow" d="{lpath}" marker-end="url(#ps-arrow)"/></g>',
        f'<g>{_fade(0.52, 0.58)}<rect class="srv soft" x="{ltext[0]-86}" y="{ltext[1]-24}" width="172" height="40" rx="10"/>'
        f'<text class="small" x="{ltext[0]}" y="{ltext[1]+1}" text-anchor="middle">your logo’s own address</text></g>',
        "</svg>",
    ]
    return "".join(parts)


ARROW_DEFS = ('<svg class="defs" width="0" height="0" aria-hidden="true" focusable="false"><defs>'
              '<marker id="ps-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
              '<path d="M1 1.5L8.5 5L1 8.5" fill="none" stroke="context-stroke" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></marker>'
              "</defs></svg>")

# --- Bands -------------------------------------------------------------------------------------


def band(heading: str, n: int, body: str, *, alt: bool = False) -> str:
    aid, run = BANDS[heading]
    return (
        f'<section class="band{" alt" if alt else ""}" id="{aid}" aria-labelledby="{aid}-h">'
        f'<div class="wrap"><span class="run"><b>{n:03d}</b> / {html.escape(run)}</span>'
        f'<h2 id="{aid}-h">{html.escape(heading)}</h2>{body}</div></section>'
    )


def facts() -> list[tuple[str, str]]:
    return [
        ("0", "links saved or sent"),
        (str(len(PRESETS)), "ready-made styles"),
        (str(len(DOTS)), "dot shapes"),
        (str(len(EYES)), "corner eyes"),
        (ECC_RECOVERS["H"], "of the code can be lost with a logo on"),
        (f"{LOGO_MIN}–{LOGO_MAX}%", "logo size, of the code's width"),
    ]


def hero() -> str:
    lede = " ".join(inline(p) for p in intro()[:1])
    stats = "".join(f"<li><b>{html.escape(v)}</b><span>{html.escape(label)}</span></li>" for v, label in facts())
    return f"""<section class="hero" aria-labelledby="top-h">
<div class="wrap">
<span class="run"><b>000</b> / sigil · QR codes · runs in your browser</span>
<h1 id="top-h">QR codes that forget your link<em>.</em></h1>
<p class="lede">{lede}</p>
{generator()}
<ul class="facts">{stats}</ul>
<p class="lab">{ryops("mark")}<span>Made by <a href="{BRAND_URL}">ry-ops</a>. Free and open, under the MIT License.</span></p>
</div>
</section>"""


def styles_gallery() -> str:
    """The presets, as the generator names them, with what each one sets."""
    rows = "".join(
        f'<li><b>{html.escape(p["name"])}</b><span>{html.escape(DOTS[p["dots"]])} dots, '
        f'{html.escape(EYES[p["eyes"]].lower())} eyes</span><i style="--c:{p["fg"]};--e:{p["eye"]};--b:{p["bg"]}" aria-hidden="true"></i></li>'
        for p in PRESETS)
    return f'<ul class="swatches">{rows}</ul><p class="aside">Try each one at the top of the page, on your own link.</p>'


def landing() -> str:
    order = list(BANDS)
    out = [hero()]
    for i, heading in enumerate(order, 1):
        body = body_html(heading)
        if heading == "Does sigil save my link?":
            body = (f'<div class="split"><div>{body}</div>'
                    f'<figure class="psart scene" data-scene>{private_scene()}{private_scene(narrow=True)}'
                    f'<button class="motion" type="button" aria-pressed="false">Pause motion</button></figure></div>')
        if heading == "Which styles can I choose?":
            body += styles_gallery()
        out.append(band(heading, i, body, alt=i % 2 == 1))
    return "\n".join(out)


# --- Structured data -----------------------------------------------------------------------------


def faq() -> list[tuple[str, str]]:
    """Every band's question, answered with its first README paragraph, word for word."""
    return [(h, plain(first_paragraph(h))) for h in BANDS if h not in ("How is it built?", "How is it tested?")]


def howto() -> dict:
    code = re.search(r"```sh\n(.*?)```", SECTIONS["How do I run it on my own computer?"], re.S).group(1).strip().splitlines()
    return {
        "@type": "HowTo", "@id": SITE + "#run-howto", "name": "Run sigil on your own computer",
        "url": SITE + "#run",
        "step": [
            {"@type": "HowToStep", "position": i + 1, "text": line, "url": SITE + "#run"}
            for i, line in enumerate(code)
        ] + [{"@type": "HowToStep", "position": len(code) + 1, "text": "Then open http://localhost:8000.", "url": SITE + "#run"}],
    }  # fmt: skip


def graph() -> list[dict]:
    page = SITE
    return [
        {"@type": "WebSite", "@id": SITE + "#site", "url": SITE, "name": NAME, "publisher": {"@id": ORG_ID},
         "inLanguage": "en"},
        ORG,
        {"@type": "WebPage", "@id": page + "#page", "url": page, "name": TITLE, "description": DESC,
         "isPartOf": {"@id": SITE + "#site"}, "about": {"@id": APP_ID}, "author": {"@id": ORG_ID},
         "publisher": {"@id": ORG_ID}, "dateModified": MODIFIED, "inLanguage": "en",
         "mentions": [{"@type": "Thing", "name": "QR code"}, {"@type": "Thing", "name": "Error correction"},
                      {"@type": "Thing", "name": "Cross-origin resource sharing"}],
         "speakable": {"@type": "SpeakableSpecification", "cssSelector": [".hero .lede", ".band .answer"]},
         "breadcrumb": {"@id": page + "#crumbs"}},
        {"@type": "BreadcrumbList", "@id": page + "#crumbs", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "ry-ops", "item": BRAND_URL},
            {"@type": "ListItem", "position": 2, "name": NAME, "item": SITE}]},
        {"@type": "SoftwareApplication", "@id": APP_ID, "name": NAME, "url": SITE,
         "applicationCategory": "UtilitiesApplication", "operatingSystem": "Any (runs in a web browser)",
         "description": plain(intro()[0]), "isAccessibleForFree": True,
         "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
         "featureList": [f"{v} {k}" for k, v in (("dot shapes", len(DOTS)), ("corner eyes", len(EYES)),
                                                   ("ready-made styles", len(PRESETS)))] +
                        ["Company logo in the middle", "PNG and SVG download", "Nothing saved or sent"],
         "author": {"@id": ORG_ID}, "publisher": {"@id": ORG_ID}, "license": LICENSE_URL},
        {"@type": "SoftwareSourceCode", "@id": SITE + "#source", "name": NAME, "codeRepository": REPO,
         "programmingLanguage": ["JavaScript", "Python"], "license": LICENSE_URL, "author": {"@id": ORG_ID},
         "publisher": {"@id": ORG_ID}, "targetProduct": {"@id": APP_ID}},
        {"@type": "FAQPage", "@id": page + "#faq", "url": page,
         "mainEntity": [{"@type": "Question", "name": q, "url": page + "#" + BANDS[q][0],
                         "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq()]},
        howto(),
    ]  # fmt: skip


# --- Other files ---------------------------------------------------------------------------------


def page_404() -> str:
    return (head(title="Not found · sigil", desc="That page isn't here. sigil, the QR code generator, is one page.",
                 url=SITE + "404.html", depth=0, graph=[ORG], robots="noindex", root=SITE)
            + header().replace('href="#', f'href="{SITE}#').replace('href="./"', f'href="{SITE}"')
            + f"""<main id="main"><section class="hero slim"><div class="wrap">
<span class="run"><b>404</b> / Not found</span>
<h1>That page isn't here<em>.</em></h1>
<p class="lede">sigil is a single page. <a href="{SITE}">Make a QR code</a>, or read the <a href="{BLOB}README.md">README</a>.</p>
</div></section></main>""" + footer().replace('href="llms', f'href="{SITE}llms').replace('href="sigil.json', f'href="{SITE}sigil.json').replace('href="sitemap', f'href="{SITE}sitemap'))


def llms_txt() -> str:
    qs = "\n".join(f"- [{q}]({SITE}#{BANDS[q][0]}): {a.split('. ')[0].rstrip('.')}." for q, a in faq())
    return f"""# sigil

> {plain(intro()[0])}

sigil is made by ry-ops ({BRAND_URL}), a one-person workshop. It runs at {SITE} and its source is at {REPO}.

## Questions

{qs}

## More

- [Everything in one file]({SITE}llms-full.txt)
- [sigil.json, the styles and limits]({SITE}sigil.json)
- [README]({BLOB}README.md)
- [ry-ops]({BRAND_URL})
"""


def llms_full() -> str:
    return f"# sigil, by ry-ops ({BRAND_URL})\n\nSource: {REPO}\nSite: {SITE}\n\n" + README


def sigil_json() -> str:
    data = {
        "name": NAME, "url": SITE, "source": REPO, "author": {"name": BRAND, "url": BRAND_URL},
        "license": "MIT", "dateModified": MODIFIED,
        "dots": DOTS, "eyes": EYES, "presets": PRESETS,
        "errorCorrection": ECC_RECOVERS,
        "logo": {"minWidthPercent": LOGO_MIN, "maxWidthPercent": LOGO_MAX, "defaultWidthPercent": LOGO_DEFAULT,
                 "errorCorrection": "H", "minVersion": LOGO_MIN_VERSION},
        "downloads": ["PNG 512", "PNG 1024", "PNG 2048", "SVG"],
        "stores": ["light or dark theme choice", "GitHub star count"],
        "neverStores": ["the link or text you encode", "your logo"],
    }  # fmt: skip
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def manifest() -> str:
    return json.dumps({
        "name": "sigil by ry-ops", "short_name": "sigil", "start_url": "./", "display": "standalone",
        "background_color": "#f2f0e9", "theme_color": "#f2f0e9", "description": DESC,
        "icons": [{"src": "ry-ops.png", "sizes": "512x512", "type": "image/png"},
                  {"src": "favicon.svg", "sizes": "any", "type": "image/svg+xml"}],
    }, indent=2) + "\n"  # fmt: skip


def sitemap() -> str:
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"<url><loc>{SITE}</loc><lastmod>{MODIFIED}</lastmod></url>\n</urlset>\n")


def favicon() -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><style>svg{color:#7d1a2a}'
            "@media (prefers-color-scheme:dark){svg{color:#f09aa3}}</style>" + LOGO_PATHS + "</svg>\n")


# --- The social card ------------------------------------------------------------------------------


OG_LABELS = ("links kept", "ready-made styles", "dot shapes", "corner eyes")


def og_stamp() -> dict:
    return {"title": "QR codes that forget your link.",
            "facts": [[v, label] for (v, _), label in zip(facts()[:4], OG_LABELS)]}


def og_qr() -> str:
    """A real code for this page, in the Soft style, drawn by sigil.js itself (needs Node)."""
    js = ("const s=require(process.argv[1]);const p=s.PRESETS.find(x=>x.id==='soft');"
          "process.stdout.write(s.render(process.argv[2],Object.assign({},p,{px:380,margin:0,"
          "logo:{href:'data:image/gif;base64,R0lGODlhAQABAAAAACw=',scale:0.24}})).svg)")
    svg = subprocess.run(["node", "-e", js, str(HERE / "sigil.js"), SITE], capture_output=True, text=True, check=True).stdout
    svg = re.sub(r"<image[^>]*/>", "", svg).replace("<title>QR code</title>", "")
    return svg.replace("<svg ", '<svg x="760" y="125" ', 1)


def og_svg() -> str:
    stamp = og_stamp()
    facts_svg = "".join(
        f'<text x="{80 + i * 150}" y="520" font-family="Schibsted Grotesk" font-weight="650" font-size="40" fill="#161514">{html.escape(v)}</text>'
        f'<text x="{80 + i * 150}" y="548" font-family="Schibsted Grotesk" font-size="16" fill="#5f5d57">{html.escape(label)}</text>'
        for i, (v, label) in enumerate(stamp["facts"]))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630">
<rect width="1200" height="630" fill="#f2f0e9"/>
<rect x="730" y="95" width="440" height="440" rx="28" fill="#ffffff" stroke="#d8d4c9"/>
{og_qr()}
<circle cx="950" cy="315" r="36" fill="#9b2335"/>
<g transform="translate(80 70) scale(.28)" fill="#161514"><path d="{RYOPS_PATH}"/></g>
<text x="138" y="108" font-family="Schibsted Grotesk" font-weight="650" font-size="30" fill="#161514">ry-ops.dev</text>
<text x="80" y="210" font-family="JetBrains Mono" font-size="20" letter-spacing="2" fill="#7d1a2a">SIGIL · QR CODE GENERATOR</text>
<text x="80" y="290" font-family="Schibsted Grotesk" font-weight="650" font-size="64" letter-spacing="-2" fill="#161514">QR codes that</text>
<text x="80" y="362" font-family="Schibsted Grotesk" font-weight="650" font-size="64" letter-spacing="-2" fill="#161514">forget your link<tspan fill="#9b2335">.</tspan></text>
<text x="80" y="420" font-family="Source Serif 4" font-size="24" fill="#3d3c39">Your logo, six styles, PNG or SVG. Nothing saved.</text>
{facts_svg}
</svg>"""


def make_og() -> None:
    import cairosvg  # only for redrawing the card

    (HERE / "og.png").write_bytes(cairosvg.svg2png(bytestring=og_svg().encode(), output_width=1200, output_height=630))
    (HERE / "og.json").write_text(json.dumps(og_stamp(), ensure_ascii=False) + "\n")


# --- Build -----------------------------------------------------------------------------------------

STATIC = ["site.js", "app.js", "sigil.js", "qrcodegen.js", "ry-ops.png", "ry-ops.svg", "og.png"]


def build(out: Path) -> None:
    check_sections()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    page = (head(title=TITLE, desc=DESC, url=SITE, depth=0, graph=graph(), app=True)
            + header() + ARROW_DEFS + f'\n<main id="main">\n{landing()}\n</main>\n' + footer())
    (out / "index.html").write_text(page)
    (out / "404.html").write_text(page_404())
    (out / "llms.txt").write_text(llms_txt())
    (out / "llms-full.txt").write_text(llms_full())
    (out / "sigil.json").write_text(sigil_json())
    (out / "site.webmanifest").write_text(manifest())
    (out / "sitemap.xml").write_text(sitemap())
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE}sitemap.xml\n")
    (out / "favicon.svg").write_text(favicon())
    (out / ".nojekyll").write_text("")
    for name in STATIC:
        shutil.copy2(HERE / name, out / name)
    shutil.copytree(HERE / "fonts", out / "fonts")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["--og"]:
        make_og()
        print("wrote site/og.png and site/og.json")
    else:
        target = Path(args[0]) if args else ROOT / "_site"
        build(target)
        print(f"built {target}")
