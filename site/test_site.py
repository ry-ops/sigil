"""Checks sigil's site against the repository: python3 -m unittest discover -s site -p "test_*.py"

Standard library only. It builds the site twice and checks the page, the files beside it and the
scripts the page runs, above all that nothing keeps or sends the link a reader types.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import build  # noqa: E402


class Tags(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict[str, str]]] = []
        self.text: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, {k: v or "" for k, v in attrs}))
        if tag in ("script", "style", "svg"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "svg"):
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.text.append(data)


class InlineScripts(HTMLParser):
    """The text of each script that runs from the page itself: no src, no type. HTMLParser reads
    tags in any case and with any attributes, so a <SCRIPT> or <script defer> is found too."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.scripts: list[str] = []
        self._in = False

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            names = {k for k, _ in attrs}
            self._in = "src" not in names and "type" not in names
            if self._in:
                self.scripts.append("")

    def handle_endtag(self, tag):
        if tag == "script":
            self._in = False

    def handle_data(self, data):
        if self._in:
            self.scripts[-1] += data


def inline_scripts(page: str) -> list[str]:
    s = InlineScripts()
    s.feed(page)
    s.close()
    return s.scripts


def parse(page: str) -> Tags:
    t = Tags()
    t.feed(page)
    return t


def luminance(hex_: str) -> float:
    h = hex_.lstrip("#")
    ch = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    ch = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in ch]
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]


def contrast(a: str, b: str) -> float:
    x, y = sorted((luminance(a), luminance(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


class Site(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "a"
        build.build(cls.out)
        cls.page = (cls.out / "index.html").read_text()
        cls.tags = parse(cls.page)
        cls.text = " ".join(" ".join(cls.tags.text).split())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    # --- privacy: the point of the whole thing ---------------------------------------------------

    def test_scripts_never_store_or_send_the_link(self):
        app = (HERE / "app.js").read_text()
        core = (HERE / "sigil.js").read_text()
        for name, src in (("app.js", app), ("sigil.js", core)):
            for bad in ("localStorage", "sessionStorage", "indexedDB", "document.cookie", "history.pushState",
                        "history.replaceState", "location.hash", "location.search", "sendBeacon", "XMLHttpRequest",
                        "WebSocket", "caches."):
                self.assertNotIn(bad, src, f"{name} uses {bad}")
        self.assertNotIn("fetch(", core, "the renderer must never touch the network")
        # The one request app.js makes is for the logo, from the address the reader gives, with no referrer.
        self.assertEqual(app.count("fetch("), 1)
        self.assertIn('referrerPolicy: "no-referrer"', app)
        self.assertIn('credentials: "omit"', app)
        # Downloads are named for sigil, never for the link.
        self.assertEqual(set(re.findall(r'"(sigil-qr\.\w+)"', app)), {"sigil-qr.png", "sigil-qr.svg"})

    def test_form_asks_the_browser_not_to_remember(self):
        form = next(a for t, a in self.tags.tags if t == "form")
        self.assertEqual(form.get("autocomplete"), "off")
        for tag, a in self.tags.tags:
            if tag in ("input", "textarea", "select"):
                self.assertNotIn("name", a, "no field has a name, so nothing can be submitted or remembered by name")

    def test_site_js_stores_only_theme_motion_and_stars(self):
        js = (HERE / "site.js").read_text()
        keys = set(re.findall(r'localStorage\.setItem\(([^,]+),', js))
        self.assertEqual(keys, {'"theme"', '"motion"', "key"})
        self.assertIn('key = "stars:" + repo', js)

    # --- the README is the source -----------------------------------------------------------------

    def test_every_readme_section_is_on_the_page(self):
        for heading in build.SECTIONS:
            if heading in build.FOOTER_ONLY:
                continue
            aid = build.BANDS[heading][0]
            self.assertIn(f'id="{aid}"', self.page)
            self.assertIn(f">{heading.replace(chr(39), '&#x27;')}</h2>", self.page.replace("&#39;", "&#x27;"))

    def test_every_band_opens_with_its_answer(self):
        for heading, (aid, _) in build.BANDS.items():
            section = self.page.split(f'id="{aid}"', 1)[1]
            self.assertRegex(section[:6000], r'</h2>(<div class="split"><div>)?<p class="answer">', aid)

    def test_faq_answers_are_the_readme_word_for_word(self):
        ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', self.page, re.S).group(1))
        faq = next(n for n in ld["@graph"] if n["@type"] == "FAQPage")
        readme = build.plain(build.README)
        self.assertGreaterEqual(len(faq["mainEntity"]), 6)
        for q in faq["mainEntity"]:
            a = q["acceptedAnswer"]["text"]
            self.assertIn(a, readme)
            self.assertRegex(a, r"^[A-Z]", "answers are whole sentences")
            # Inline tags split text into pieces, so close up the space they leave before punctuation.
            flat = re.sub(r"\s+([.,:;!?)])", r"\1", self.text)
            self.assertIn(" ".join(a.split()[:8]), flat, "every FAQ answer is visible on the page")

    def test_styles_on_the_page_are_the_generators(self):
        core = (HERE / "sigil.js").read_text()
        for name in ("DOTS", "EYES"):
            block = re.search(rf"const {name} = \{{(.*?)\}};", core, re.S).group(1)
            keys = re.findall(r"(\w+): \"", block)
            sel = {"DOTS": "q-dots", "EYES": "q-eyes"}[name]
            options = re.search(rf'<select id="{sel}">(.*?)</select>', self.page).group(1)
            self.assertEqual(re.findall(r'value="(\w+)"', options), keys)
        ids = re.findall(r'id: "(\w+)"', core)
        self.assertEqual(re.findall(r'data-preset="(\w+)"', self.page), ids)
        names = [p["name"] for p in build.PRESETS]
        readme_list = re.search(r"Pick one of six ready-made looks \((.*?)\)", build.README).group(1)
        self.assertEqual(re.split(r", | and ", readme_list), names, "the README names the presets the code has")
        self.assertEqual(len(names), 6)
        for k, v in build.DOTS.items():
            self.assertIn(v.lower(), build.SECTIONS["Which styles can I choose?"].lower(), k)
        for k, v in build.EYES.items():
            self.assertIn(v.lower(), build.SECTIONS["Which styles can I choose?"].lower(), k)

    def test_readme_numbers_match_the_code(self):
        s = build.SECTIONS["Will a QR code with a logo still scan?"]
        self.assertIn(f"between {build.LOGO_MIN}% and {build.LOGO_MAX}%", s)
        self.assertIn(f"at least version {build.LOGO_MIN_VERSION}", s)
        self.assertIn(f"up to {build.ECC_RECOVERS['H']}", s)

    # --- head, structured data, files -------------------------------------------------------------

    def test_head(self):
        desc = re.search(r'<meta name="description" content="([^"]+)"', self.page).group(1)
        self.assertLessEqual(len(desc), 160)
        for needle in ('<link rel="canonical" href="https://ry-ops.github.io/sigil/">', 'property="og:image:width" content="1200"',
                       'name="twitter:card" content="summary_large_image"', 'name="theme-color" media="(prefers-color-scheme: dark)"',
                       'viewport-fit=cover', 'rel="manifest"', 'rel="icon" href="favicon.svg"'):
            self.assertIn(needle, self.page)

    def test_csp_hash_matches_the_one_inline_script(self):
        scripts = inline_scripts(self.page)
        self.assertEqual(scripts, [build.THEME_JS])
        digest = base64.b64encode(hashlib.sha256(build.THEME_JS.encode()).digest()).decode()
        csp = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', self.page).group(1)
        self.assertIn(f"'sha256-{digest}'", csp)
        self.assertIn("object-src 'none'", csp)
        self.assertIn("frame-src 'none'", csp)
        self.assertIn("form-action 'none'", csp)
        self.assertIn("script-src 'self' 'sha256-", csp)

    def test_no_third_party_scripts_styles_or_frames(self):
        for tag, a in self.tags.tags:
            self.assertNotEqual(tag, "iframe")
            if tag == "script" and "src" in a:
                self.assertNotRegex(a["src"], r"^(https?:)?//")
            if tag == "link" and a.get("rel") in ("stylesheet", "preload"):
                self.assertNotRegex(a["href"], r"^(https?:)?//")
            if tag == "img" and a.get("src"):
                self.assertNotRegex(a["src"], r"^(https?:)?//")

    def test_json_ld_joins_up(self):
        ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', self.page, re.S).group(1))
        types = {n["@type"] for n in ld["@graph"]}
        for t in ("WebSite", "Organization", "WebPage", "BreadcrumbList", "SoftwareApplication", "SoftwareSourceCode",
                  "FAQPage", "HowTo"):
            self.assertIn(t, types)
        ids = {n.get("@id") for n in ld["@graph"]}
        for ref in re.findall(r'"@id": "([^"]+)"', json.dumps(ld)):
            self.assertIn(ref, ids)
        for url in re.findall(r'"url": "https://ry-ops\.github\.io/sigil/#([\w-]+)"', json.dumps(ld)):
            self.assertIn(f'id="{url}"', self.page)
        app = next(n for n in ld["@graph"] if n["@type"] == "SoftwareApplication")
        self.assertNotIn("softwareVersion", app, "sigil has no releases, so it claims no version")

    def test_files(self):
        for name in ("404.html", "llms.txt", "llms-full.txt", "sigil.json", "site.webmanifest", "sitemap.xml",
                     "robots.txt", "favicon.svg", ".nojekyll", "og.png", "ry-ops.png", "app.js", "sigil.js",
                     "qrcodegen.js", "site.js"):
            self.assertTrue((self.out / name).exists(), name)
        self.assertIn('name="robots" content="noindex"', (self.out / "404.html").read_text())
        self.assertIn("https://ry-ops.dev", (self.out / "llms.txt").read_text())
        self.assertIn("ry-ops", (self.out / "llms-full.txt").read_text())
        self.assertIn("Sitemap: https://ry-ops.github.io/sigil/sitemap.xml", (self.out / "robots.txt").read_text())
        data = json.loads((self.out / "sigil.json").read_text())
        self.assertEqual(data["logo"]["errorCorrection"], "H")
        self.assertIn("the link or text you encode", data["neverStores"])

    def test_404_links_work_from_any_path(self):
        page = (self.out / "404.html").read_text()
        for href in re.findall(r'href="([^"]+)"', page):
            self.assertTrue(href.startswith(("https://", "http://", "#")) or href == "", href)
        for src in re.findall(r'(?:src="|url\()([^")]+)', page):
            self.assertTrue(src.startswith(("https://", "data:")), src)

    def test_social_card_stamp(self):
        self.assertEqual(json.loads((HERE / "og.json").read_text()), build.og_stamp(),
                         "site/og.png is stale: run python3 site/build.py --og")
        png = (HERE / "og.png").read_bytes()
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(int.from_bytes(png[16:20], "big"), 1200)
        self.assertEqual(int.from_bytes(png[20:24], "big"), 630)

    def test_reproducible(self):
        other = Path(self.tmp.name) / "b"
        build.build(other)
        for f in self.out.rglob("*"):
            if f.is_file():
                self.assertEqual(f.read_bytes(), (other / f.relative_to(self.out)).read_bytes(), f.name)

    # --- brand ---------------------------------------------------------------------------------

    def test_brand(self):
        self.assertIn('href="https://ry-ops.dev" title="ry-ops.dev"', self.page)
        self.assertIn(build.RYOPS_PATH, self.page)
        self.assertIn('data-stars="ry-ops/sigil"', self.page)
        self.assertGreaterEqual(self.page.count("Star on GitHub"), 1)
        for share in ("x.com/intent", "linkedin.com/sharing", "bsky.app/intent", "news.ycombinator.com", "reddit.com/submit"):
            self.assertIn(share, self.page)
        for sponsor in ("https://github.com/sponsors/ry-ops", "https://ko-fi.com/ryops"):
            self.assertIn(sponsor, self.page)

    def test_footer_about_text(self):
        me = re.search(r'<div class="me">(.*?)</div>', self.page, re.S).group(1)
        self.assertIn("Hi, I'm Ryan, and ry-ops is the name I make things under", me.replace("&#x27;", "'"))
        for word in ("push to main", "drift", "repository", "README", "firmware", "in the open"):
            self.assertNotIn(word, me)

    def test_copy_says_i(self):
        prose = re.sub(r"<pre>.*?</pre>", "", self.text)
        self.assertIsNone(re.search(r"\b(we|our|ours|us|We|Our|Us)\b", prose), "ry-ops copy is first person singular")

    # --- quality -----------------------------------------------------------------------------------

    def test_accessibility_basics(self):
        self.assertEqual(self.page.count("<h1"), 1)
        self.assertIn('class="skip" href="#main"', self.page)
        self.assertIn('<main id="main">', self.page)
        for tag, a in self.tags.tags:
            if tag == "svg":
                self.assertTrue(a.get("aria-hidden") == "true" or a.get("role") == "img", a)
            if tag == "img":
                self.assertIn("alt", a)
        for svg in re.findall(r'<svg class="art[^"]*"[^>]*>', self.page):
            self.assertIn('role="img"', svg)
            self.assertIn("aria-labelledby", svg)
        # every form control has a label
        labelled = set(re.findall(r'<label[^>]*for="([^"]+)"', self.page))
        wrapped = re.findall(r"<label[^>]*>[^<]*(?:<output[^>]*>[^<]*</output>)?\s*<(?:input|select)[^>]*id=\"([^\"]+)\"", self.page)
        wrapped += re.findall(r'<label class="q-check"><input type="checkbox" id="([^"]+)"', self.page)
        wrapped += re.findall(r'<label class="q-file">Pick a file<input type="file" id="([^"]+)"', self.page)
        for cid in re.findall(r'<(?:input|textarea|select)[^>]*id="([^"]+)"', self.page):
            self.assertTrue(cid in labelled or cid in wrapped, f"{cid} has no label")

    def test_no_duplicate_ids_and_anchors_resolve(self):
        ids = re.findall(r'\sid="([^"]+)"', self.page)
        dupes = {i for i in ids if ids.count(i) > 1}
        self.assertFalse(dupes, dupes)
        for frag in re.findall(r'href="#([^"]+)"', self.page):
            self.assertIn(frag, ids)

    def test_motion_plays_once(self):
        self.assertNotIn('repeatCount="indefinite"', self.page)
        self.assertNotRegex(self.page, r"animation:[^;}\"]*infinite")
        for anim in re.findall(r"<animate\b[^>]*>", self.page):
            self.assertIn('begin="indefinite"', anim)
            self.assertIn('fill="freeze"', anim)
        self.assertIn('class="motion"', self.page)

    def test_accent_text_contrast(self):
        css = (HERE / "sigil.css").read_text()
        light, dark = re.search(r"--accent-ink:light-dark\((#\w+),(#\w+)\)", css).groups()
        self.assertGreaterEqual(contrast(light, "#f2f0e9"), 4.5)
        self.assertGreaterEqual(contrast(light, "#faf9f5"), 4.5)
        self.assertGreaterEqual(contrast(dark, "#181715"), 4.5)
        self.assertGreaterEqual(contrast(dark, "#1f1e1b"), 4.5)

    def test_margins_and_safe_area(self):
        css = (HERE / "sigil.css").read_text()
        for needle in ("max(20px,env(safe-area-inset-left))", "max(28px,env(safe-area-inset-left))",
                       "max(32px,env(safe-area-inset-left))", "env(safe-area-inset-bottom)"):
            self.assertIn(needle, css)

    def test_page_weight_and_leftovers(self):
        self.assertLess(len(self.page.encode()), 160_000)
        for leftover in ("**", "](", "TODO", "lorem", "FIXME", "{{"):
            self.assertNotIn(leftover, self.text)

    def test_licence_and_credit(self):
        self.assertTrue((HERE.parent / "LICENSE").read_text().startswith("MIT License"))
        self.assertIn("Project Nayuki", (HERE / "qrcodegen.js").read_text())
        self.assertIn("Project Nayuki", self.page)
        self.assertIn("DENSO WAVE", self.page)


if __name__ == "__main__":
    unittest.main()
