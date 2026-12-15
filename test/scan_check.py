"""Scan every style the page offers and fail if any doesn't read back exactly.

    node test/samples.js > /tmp/samples.json && python3 test/scan_check.py /tmp/samples.json

Needs cairosvg (draws the SVG), zxing-cpp and opencv-python-headless (read it). They're for the tests
only; the page itself loads nothing.

Each sample is drawn twice: sharp at 600 px, and rough (small, blurred and noisy, roughly what a phone
camera sees from arm's length). ZXing has to read both. OpenCV's reader is a second, independent check
on the encoding itself, but it only finds square corner eyes, so it has to read every square-eye sample.
"""
import json
import sys

import cairosvg
import cv2
import numpy as np
import zxingcpp


def draw(svg: str, px: int) -> np.ndarray:
    png = cairosvg.svg2png(bytestring=svg.encode(), output_width=px, output_height=px, background_color="white")
    return cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)


def rough(img: np.ndarray) -> np.ndarray:
    small = cv2.resize(img, (220, 220), interpolation=cv2.INTER_AREA)
    blurred = cv2.GaussianBlur(small, (3, 3), 0.9)
    noise = np.random.default_rng(7).normal(0, 10, blurred.shape)
    return np.clip(blurred + noise, 0, 255).astype(np.uint8)


def zx(img: np.ndarray) -> str | None:
    found = zxingcpp.read_barcodes(img, formats=zxingcpp.BarcodeFormat.QRCode)
    return found[0].text if found else None


def main(path: str) -> int:
    samples = json.load(open(path))
    bad = []
    for s in samples:
        img = draw(s["svg"], 600)
        if zx(img) != s["text"]:
            bad.append(("ZXing, sharp", s))
        if zx(rough(img)) != s["text"]:
            bad.append(("ZXing, rough", s))
        if "/square" in s["name"] or s["name"].startswith(("preset classic", "preset gem")):
            if cv2.QRCodeDetector().detectAndDecode(img)[0] != s["text"]:
                bad.append(("OpenCV", s))
    print(f"{len(samples)} samples, {len(bad)} failed reads")
    for how, s in bad:
        print(f'  {how}: {s["name"]} ({s["text"][:40]})')
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
