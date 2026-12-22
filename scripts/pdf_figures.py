#!/usr/bin/env python3
"""Render figures of a PDF to PNG, either from an explicit rect spec or by auto-proposing
rects from "Figure N:" captions.

Usage:
  # 1) propose rects only (writes/prints a spec you can edit by hand)
  python pdf_figures.py <pdf> --auto --write-spec figures.json [--pages 1-18]

  # 2) crop with a (possibly hand-edited) spec
  python pdf_figures.py <pdf> --spec figures.json --out images --dpi 300 [--contact]

  # 3) crop the auto-proposal directly
  python pdf_figures.py <pdf> --auto --out images --dpi 300 --contact

Spec format (JSON list; rect is [x0, y0, x1, y1] in PDF points, origin top-left):
  [{"page": 2, "rect": [105, 72, 512, 306], "name": "fig-001"}, ...]

Auto-proposal rule (single-column layouts): a figure region runs from the bottom of the
last body-text block above the caption to the caption top, spanning the text column
width. Legal-size figure internals (labels, axes) are short/narrow text, so they are
excluded from the "body" test by font size + width. ALWAYS verify the PNGs visually and
correct rects in the spec when a boundary looks wrong.
"""
import argparse
import json
import re
import sys

import pymupdf

CAPTION = re.compile(r"^(?:Figure|FIG\.)\s*(\d+)\s*[:.]", re.I)


def blocks(page):
    out = []
    for b in page.get_text("dict")["blocks"]:
        if b.get("type") != 0:
            continue
        spans = [s for l in b["lines"] for s in l["spans"]]
        txt = " ".join(s["text"] for s in spans).strip()
        size = sum(s["size"] for s in spans) / len(spans) if spans else 0.0
        out.append({"bbox": b["bbox"], "text": txt, "size": size})
    return out


def margins(doc):
    lefts, rights = [], []
    for page in doc:
        for b in blocks(page):
            lefts.append(b["bbox"][0])
            rights.append(b["bbox"][2])
    left = sorted(lefts)[len(lefts) // 20] if lefts else 72
    right = sorted(rights)[-len(rights) // 20 - 1] if rights else 540
    return left, right


def is_body(b, width, min_size):
    """Running text or a section heading, as opposed to figure-internal labels."""
    txt = b["text"]
    if b["size"] < min_size:
        return False
    if (b["bbox"][2] - b["bbox"][0]) < 0.2 * width:
        return False
    if b["bbox"][3] <= 50 or b["bbox"][1] >= b["page_h"] - 42:
        return False
    words = txt.split()
    if len(words) >= 4:
        return True
    # short headings such as "A.1 SUMMARY OF RESULTS" or "4.2.1 RESULTS"
    return bool(re.match(r"^(?:[A-Z]?\d+(?:\.\d+)*)\s+[A-Z]", txt)) or \
        sum(1 for w in words if w.isupper()) >= max(1, len(words) - 1)


def ink_rects(page):
    out = [d["rect"] for d in page.get_drawings() if d["rect"].width > 2 and d["rect"].height > 2]
    for b in page.get_text("dict")["blocks"]:
        if b.get("type") == 1:
            out.append(pymupdf.Rect(b["bbox"]))
    return out


def propose(doc, min_size=8.2, caption_above=False, pages=None):
    left, right = margins(doc)
    width = right - left
    items = []
    for pno, page in enumerate(doc, 1):
        if pages and pno not in pages:
            continue
        bl = blocks(page)
        for b in bl:
            b["page_h"] = page.rect.height
        caps = [b for b in bl if CAPTION.match(b["text"])]
        for cap in caps:
            num = int(CAPTION.match(cap["text"]).group(1))
            body = [b for b in bl if b is not cap and is_body(b, width, min_size)]
            if caption_above:
                top = cap["bbox"][3] + 2
                below = [b["bbox"][1] for b in body if b["bbox"][1] > top]
                bot = min(below) - 2 if below else page.rect.height - 60
            else:
                bot = cap["bbox"][1] - 2
                above = [b["bbox"][3] for b in body if b["bbox"][3] < bot]
                if above:
                    top = max(above) + 2
                else:  # figure at the top of the page: hug its first ink
                    tops = [b["bbox"][1] for b in bl if b is not cap and b["bbox"][1] < bot]
                    tops += [d["rect"].y0 for d in page.get_drawings()
                             if d["rect"].y0 < bot and d["rect"].height > 1]
                    top = max(52.0, min(tops) - 4) if tops else 58
            # trim a large band of blank space left above the figure
            tops = [b["bbox"][1] for b in bl if b is not cap and top < b["bbox"][1] < bot]
            tops += [d["rect"].y0 for d in page.get_drawings() if top < d["rect"].y0 < bot]
            if tops and min(tops) - top > 40:
                top = min(tops) - 4
            if bot - top < 25:
                print(f"  ! p{pno} Figure {num}: proposed region too thin "
                      f"({top:.0f}..{bot:.0f}); fix the rect manually", file=sys.stderr)
                continue
            items.append({"page": pno, "rect": [round(left, 1), round(top, 1),
                                                round(right, 1), round(bot, 1)],
                          "name": f"fig-{num:03d}", "caption": cap["text"][:70]})
    return items


def crop(doc, items, out, dpi=300, pad=2.0):
    import os
    os.makedirs(out, exist_ok=True)
    zoom = dpi / 72.0
    mat = pymupdf.Matrix(zoom, zoom)
    written = []
    for it in items:
        page = doc[it["page"] - 1]
        r = pymupdf.Rect(it["rect"])
        r = pymupdf.Rect(r.x0 - pad, r.y0 - pad, r.x1 + pad, r.y1 + pad) & page.rect
        fn = os.path.join(out, it["name"] + ".png")
        pix = page.get_pixmap(matrix=mat, clip=r)
        pix.save(fn)
        written.append(fn)
        print(f"  {it['name']}.png  p{it['page']} {r.width:.0f}x{r.height:.0f}pt "
              f"-> {pix.width}x{pix.height}px  {os.path.getsize(fn) // 1024}KB")
    return written


def contact(out, files):
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        print("  (PIL not installed; skipping contact sheet)", file=sys.stderr)
        return
    w = 560
    tiles, rows = [], []
    for f in files:
        im = Image.open(f).convert("RGB")
        h = max(1, int(im.height * w / im.width))
        im = im.resize((w, h))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, w - 1, h - 1], outline=(255, 0, 0), width=2)
        d.text((6, 6), f.split("/")[-1].split("\\")[-1], fill=(255, 0, 0))
        tiles.append(im)
    cols = 4
    for i in range(0, len(tiles), cols):
        rows.append(max(t.height for t in tiles[i:i + cols]))
    sheet = Image.new("RGB", (cols * w, sum(rows) + 8 * len(rows)), "white")
    y = 0
    for r, row in enumerate(range(0, len(tiles), cols)):
        for c, t in enumerate(tiles[row:row + cols]):
            sheet.paste(t, (c * w, y))
        y += rows[r] + 8
    path = out.rstrip("/\\") + "/_contact.png"
    sheet.save(path)
    print(f"  contact sheet: {path}  ({sheet.width}x{sheet.height})  -- inspect, then delete")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--spec")
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--caption-above", action="store_true",
                    help="caption sits above the figure instead of below")
    ap.add_argument("--pages", default="")
    ap.add_argument("--out")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--write-spec")
    ap.add_argument("--contact", action="store_true")
    ap.add_argument("--min-size", type=float, default=8.2)
    a = ap.parse_args()

    doc = pymupdf.open(a.pdf)
    pages = None
    if a.pages:
        pages = set()
        for part in a.pages.split(","):
            if "-" in part:
                x, y = part.split("-")
                pages |= set(range(int(x), int(y) + 1))
            else:
                pages.add(int(part))

    items = []
    if a.spec:
        items = json.load(open(a.spec, encoding="utf-8"))
    elif a.auto:
        items = propose(doc, a.min_size, a.caption_above, pages)
        print(json.dumps(items, ensure_ascii=False, indent=1))
        if a.write_spec:
            with open(a.write_spec, "w", encoding="utf-8") as f:
                json.dump(items, f, ensure_ascii=False, indent=1)
            print(f"  spec written: {a.write_spec}  (edit rects by hand if needed)")

    if a.out and items:
        files = crop(doc, items, a.out, a.dpi)
        if a.contact:
            contact(a.out, files)


if __name__ == "__main__":
    sys.exit(main())

