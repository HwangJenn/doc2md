#!/usr/bin/env python3
"""Probe a PDF before converting: page count, text/image/vector load, block boxes, links.

Usage:
  python pdf_probe.py <pdf> [--pages 1-5] [--blocks] [--links] [--size 8.5]

--pages   page range to detail, e.g. 1-5 or 3,7,12 (default: first 3 pages)
--blocks  print text blocks with bbox and font size (use for figure/table rects)
--links   print link annotations (URI + internal anchors)
--size    min font size of a block to mark it as body text
"""
import argparse
import re
import sys

import pymupdf


def parse_pages(spec, total):
    out = []
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), min(int(b), total) + 1))
        else:
            out.append(int(part))
    return [p for p in out if 1 <= p <= total]


def block_size(block):
    sizes = []
    for line in block.get("lines", []) or []:
        for span in line.get("spans", []) or []:
            sizes.append(round(span.get("size", 0), 1))
    return round(sum(sizes) / len(sizes), 1) if sizes else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--pages", default="1-3")
    ap.add_argument("--blocks", action="store_true")
    ap.add_argument("--links", action="store_true")
    ap.add_argument("--size", type=float, default=8.5)
    a = ap.parse_args()

    doc = pymupdf.open(a.pdf)
    meta = doc.metadata or {}
    print(f"pages: {doc.page_count}")
    print(f"meta: producer={meta.get('producer')!r} creator={meta.get('creator')!r} "
          f"encrypted={meta.get('encryption')}")
    print(f"page size: {doc[0].rect.width:.0f} x {doc[0].rect.height:.0f} pt")

    for i, page in enumerate(doc):
        imgs = page.get_images(full=True)
        draw = page.get_drawings()
        raw = page.get_text()
        print(f"  p{i + 1}: chars={len(raw):5d} images={len(imgs):2d} "
              f"vector_drawings={len(draw):4d} links={len(page.get_links()):2d}")

    for pno in parse_pages(a.pages, doc.page_count):
        page = doc[pno - 1]
        print(f"\n=== page {pno} blocks (size>={a.size} => body) ===")
        for b in page.get_text("dict")["blocks"]:
            if b.get("type") != 0:
                print(f"  IMAGE bbox=({b['bbox'][0]:.0f},{b['bbox'][1]:.0f},"
                      f"{b['bbox'][2]:.0f},{b['bbox'][3]:.0f})")
                continue
            txt = " ".join(s["text"] for l in b["lines"] for s in l["spans"]).strip()
            sz = block_size(b)
            tag = "BODY" if sz >= a.size else "small"
            print(f"  {tag} sz={sz:<4} bbox=({b['bbox'][0]:.0f},{b['bbox'][1]:.0f},"
                  f"{b['bbox'][2]:.0f},{b['bbox'][3]:.0f}) {txt[:110]}")
        cap = [b for b in page.get_text("dict")["blocks"] if b.get("type") == 0
               and re.match(r"^(Figure|Fig\.|Table)\s*[\dA-Z]", " ".join(
                   s["text"] for l in b["lines"] for s in l["spans"]).strip())]
        for b in cap:
            t = " ".join(s["text"] for l in b["lines"] for s in l["spans"]).strip()
            print(f"  CAPTION bbox=({b['bbox'][0]:.0f},{b['bbox'][1]:.0f},"
                  f"{b['bbox'][2]:.0f},{b['bbox'][3]:.0f}) {t[:80]}")

        if a.links:
            print(f"  -- links page {pno}")
            for l in page.get_links():
                if l.get("uri"):
                    print(f"     URI {l['uri']} @({l['from'].x0:.0f},{l['from'].y0:.0f})")
                elif l.get("page") is not None:
                    print(f"     internal->p{l['page'] + 1} {l.get('nameddest', '')}")

    print("\nIf a page shows images=0 but vector_drawings>0, the figures are vector art "
          "and must be rendered from a clip rect, not extracted as bitmaps.")


if __name__ == "__main__":
    sys.exit(main())
