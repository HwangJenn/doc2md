#!/usr/bin/env python3
"""Rebuild a table from a PDF region as a Markdown pipe table.

Words are clustered into rows (by y) and cells (by x gaps), which is what you need when
Markdown has no merged-cell model and the PDF has no table grid.

Usage:
  python pdf_regions.py <pdf> <page> <y0> <y1> [--x0 100 --x1 510]
                        [--gap 6] [--tol 3.5] [--header] [--raw]

  --gap    horizontal gap (pt) that starts a new cell
  --tol    vertical tolerance (pt) for grouping words into one row
  --header treat the first clustered row as the table header
  --raw    also print word coordinates (debugging)

Run once with --raw to learn the geometry, then again without it for the pipe table.
"""
import argparse
import sys

import pymupdf


def cluster(words, tol):
    rows = []
    for w in sorted(words, key=lambda w: (w[1] + w[3]) / 2):
        cy = (w[1] + w[3]) / 2
        if rows and abs(cy - rows[-1]["cy"]) <= tol:
            rows[-1]["words"].append(w)
            rows[-1]["cy"] = sum((x[1] + x[3]) / 2 for x in rows[-1]["words"]) / len(rows[-1]["words"])
        else:
            rows.append({"cy": cy, "words": [w]})
    return rows


def cells(row, gap):
    ws = sorted(row["words"], key=lambda w: w[0])
    out = []
    for w in ws:
        if out and w[0] - out[-1]["x1"] <= gap:
            out[-1]["text"] += " " + w[4]
            out[-1]["x1"] = max(out[-1]["x1"], w[2])
        else:
            out.append({"text": w[4], "x0": w[0], "x1": w[2]})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("page", type=int)
    ap.add_argument("y0", type=float)
    ap.add_argument("y1", type=float)
    ap.add_argument("--x0", type=float, default=0)
    ap.add_argument("--x1", type=float, default=1e9)
    ap.add_argument("--gap", type=float, default=6)
    ap.add_argument("--tol", type=float, default=3.5)
    ap.add_argument("--header", action="store_true")
    ap.add_argument("--raw", action="store_true")
    a = ap.parse_args()

    page = pymupdf.open(a.pdf)[a.page - 1]
    words = [w for w in page.get_text("words")
             if a.y0 <= w[1] <= a.y1 and a.x0 <= w[0] <= a.x1]
    if not words:
        print("no words in that region", file=sys.stderr)
        return 1

    if a.raw:
        for w in words:
            print(f"  {w[0]:7.1f},{w[1]:7.1f} -> {w[2]:7.1f},{w[3]:7.1f}  {w[4]}")

    rows = cluster(words, a.tol)
    ncols = 0
    for i, row in enumerate(rows):
        cs = cells(row, a.gap)
        ncols = max(ncols, len(cs))
        print("| " + " | ".join(c["text"] for c in cs) + " |")
        if a.header and i == 0:
            print("|" + "---|" * len(cs))
    print(f"\nrows={len(rows)}  max_cells={ncols}")
    print("Check cell counts against the rendered table; pad short rows with empty cells, "
          "and prefer splitting a table with merged cells into several tables.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
