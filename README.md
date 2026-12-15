# sigil

A no-frills QR code generator that never keeps your link. Paste a link, add your company's logo if you like, pick a style, and download a PNG or SVG.

**Use it:** https://ry-ops.github.io/sigil/

sigil is one static page. There is no server behind it, no account, no tracking and nothing to install. The code is drawn on your device, and when you close the tab, your link is gone.

## Does sigil save my link?

No. sigil runs entirely in your browser. The link you type is turned into a QR code on your own device and held only in the page's memory while the tab is open. It isn't sent anywhere, it isn't put in the page's address, and it isn't written to cookies or local storage. The form also asks your browser not to remember what you typed.

The page keeps two small things in your browser's local storage, and neither is your link: whether you chose the light or dark theme, and the project's GitHub star count, so it doesn't ask GitHub on every visit.

## How do I add my company's logo?

Paste the logo's web address into **Logo URL** and press **Add logo**, or choose an image file from your device with **Pick a file**. The logo goes in the middle of the code, on a plate in the background colour, and you can make it bigger or smaller.

A file you pick is read on your device and never uploaded. A logo from a web address is fetched by your browser straight from that address, with no referrer, so the logo's site sees that something asked for its image but not which page asked or what link you're encoding.

## Why won't my logo load from its address?

Most likely the site that hosts the logo doesn't let other pages read its images. Browsers only let a page use an image from another site in a download if that site allows it (this is called CORS), and many company sites don't. When that happens, sigil says so. Save the logo to your device and choose it with **Pick a file** instead: it works the same way and never leaves your device.

SVG, PNG, JPEG, WebP and GIF logos all work. A logo with a transparent background looks best.

## Will a QR code with a logo still scan?

Yes, as long as the logo stays a reasonable size. A logo covers part of the code, so sigil switches to the highest level of error correction (H), which can lose up to 30% of the code and still read. It also keeps the logo between 12% and 30% of the code's width, makes the code at least version 4 so the logo hides only a small share of it, and never covers the three corner eyes a camera looks for first.

Every style, with and without a logo, is checked by the tests: each one is drawn, blurred and shrunk to roughly what a phone camera sees, and read back with ZXing. Still, scan your code with a phone or two before you print a thousand of them.

## Which styles can I choose?

Pick one of six ready-made looks (Classic, Soft, Dotted, Leaf, Gem and Bars), or set each part yourself:

- **Dots:** square, rounded, dots, diamond or bars.
- **Corner eyes:** square, rounded, circle or leaf.
- **Colours:** the dots, the eyes and the background each take their own colour, and the background can be see-through.
- **Error correction:** L, M, Q or H, when there's no logo. Higher levels survive more damage but make a denser code.
- **Margin:** the quiet border around the code, 4 squares by default.

sigil warns you when the colours are too close together, when light marks sit on a dark background, or when the margin is too thin, because those are the usual reasons a code won't scan.

## What can I download?

A PNG at 512, 1024 or 2048 pixels square, or an SVG that stays sharp at any size and is the better choice for print. **Copy image** puts the PNG on your clipboard where the browser allows it. The files are named `sigil-qr.png` and `sigil-qr.svg`, never after your link.

## What does a link need to work as a link?

Start it with `https://`. Many phone cameras read `example.com` as plain text rather than a link, so when you type an address without it, sigil offers to add it for you.

## How do I run it on my own computer?

You need Python 3.11 or newer and nothing else:

```sh
python3 site/build.py _site
python3 -m http.server -d _site
```

Then open http://localhost:8000. To use sigil without any network at all, open `_site/index.html` straight from the folder; only a logo from a web address needs the internet.

## How is it built?

sigil is one page of plain JavaScript, with no framework, no build step for the app and no server.

- `site/sigil.js` turns text into a styled QR code, as an SVG. It touches no page, network or storage, so the tests run the exact file the page uses.
- `site/qrcodegen.js` is [Project Nayuki's QR Code generator library](https://www.nayuki.io/page/qr-code-generator-library), vendored and unchanged apart from being compiled to JavaScript. It does the encoding.
- `site/app.js` connects the form to `sigil.js` and handles the logo and the downloads.
- `site/build.py` writes the whole site with the Python standard library: the page, `llms.txt`, the sitemap and the rest.
- `.github/workflows/pages.yml` runs the tests and publishes the site to GitHub Pages.

## How is it tested?

Three sets of tests run on every change, and the site is published only when all of them pass.

```sh
node --test test/sigil.test.js
python3 -m unittest discover -s site -p "test_*.py"
node test/samples.js > /tmp/samples.json && python3 test/scan_check.py /tmp/samples.json
```

The first checks the renderer, the second checks the site against this README, and the third draws every style and reads each one back with ZXing and OpenCV (it needs `cairosvg`, `zxing-cpp` and `opencv-python-headless`, for the tests only).

## Credits

QR encoding by [Project Nayuki's QR Code generator library](https://www.nayuki.io/page/qr-code-generator-library) (MIT). Fonts: Schibsted Grotesk, Source Serif 4 and JetBrains Mono (SIL Open Font License). QR Code is a registered trademark of DENSO WAVE INCORPORATED.

## License

MIT. See [LICENSE](LICENSE).
