#!/usr/bin/env python3
"""Quality gate for a converted Markdown file before delivering it.

Usage:
  python verify_md.py <md-file> [--pdf <source.pdf>] [--images-dir images]

Checks
  1 headings: level jumps > 1
  2 anchors: <a id="..."></a> unique and non-empty
  3 cross references: every ](#anchor) resolves to an anchor in the file
  4 images: every relative image path exists; alt text present
  5 math: unmatched $ per line (escaped \\$ ignored)
  6 pipe tables: cell counts consistent inside each table block
  7 stats: figures / tables / refs / anchors / links counts
  8 (with --pdf) text coverage: source words missing from the Markdown

Exit code 0 = all hard checks pass. Lines that only need a human look are marked WARN.
"""
import argparse
import collections
import os
import re
import sys


def check_headings(lines):
    prev, bad = 0, []
    for i, l in enumerate(lines, 1):
        if re.match(r"^#{1,6}\s+\S", l):
            lv = len(l.split(" ")[0])
            if prev and lv > prev + 1:
                bad.append((i, prev, lv))
            prev = lv
    return bad


def check_tables(lines):
    bad, block = [], []
    for i, l in enumerate(lines + [""], 1):
        if l.strip().startswith("|"):
            block.append((i, l.count("|")))
        else:
            if len(block) >= 2:
                counts = {c for _, c in block}
                if len(counts) > 1:
                    bad.append((block[0][0], sorted(counts)))
            block = []
    return bad


def tokens(text):
    out = collections.Counter()
    for w in re.split(r"\s+", text):
        for part in re.split(r"[^0-9A-Za-z]+|-", w):
            if len(part) > 2:
                out[part.lower()] += 1
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("md")
    ap.add_argument("--pdf")
    ap.add_argument("--images-dir")
    a = ap.parse_args()

    s = open(a.md, encoding="utf-8").read()
    lines = s.split("\n")
    fails, warns = [], []

    bad = check_headings(lines)
    (fails if bad else warns).append(
        f"heading level jumps: {bad}" if bad else "headings: ok (no level jumps)")

    anchors = re.findall(r'<a id="([^"]*)"></a>', s)
    dup = [k for k, v in collections.Counter(anchors).items() if v > 1]
    empty = [k for k in anchors if not k.strip()]
    if dup or empty:
        fails.append(f"anchors duplicated/empty: dup={dup} empty={empty}")
    else:
        warns.append(f"anchors: {len(anchors)} unique")

    links = re.findall(r"\]\(#([^)]*)\)", s)
    broken = sorted({l for l in links if l not in anchors})
    if broken:
        fails.append(f"broken cross references -> {broken}")
    else:
        warns.append(f"cross references: {len(links)} links, 0 broken")

    imgs = re.findall(r"!\[([^\]]*)\]\(([^)]+)\)", s)
    base = os.path.dirname(os.path.abspath(a.md))
    imgs_dir = a.images_dir or os.path.join(base, "images")
    missing, noalt, outside = [], [], []
    for alt, path in imgs:
        if path.startswith("http"):
            continue
        full = path if os.path.isabs(path) else os.path.join(base, path)
        if not os.path.exists(full):
            missing.append(path)
        elif os.path.normpath(full).startswith(os.path.normpath(imgs_dir)) is False:
            outside.append(path)
        if not alt.strip():
            noalt.append(path)
    if missing:
        fails.append(f"missing image files: {missing}")
    if noalt:
        warns.append(f"images without alt/caption: {noalt}")
    if outside:
        warns.append(f"images outside images dir: {outside}")
    if not missing:
        warns.append(f"images: {len(imgs)} references, all files present")

    odd = []
    for i, l in enumerate(lines, 1):
        stripped = re.sub(r"\\\$", "", l)
        if stripped.count("$") % 2:
            odd.append(i)
    if odd:
        fails.append(f"lines with unmatched $ (escape currency with \\$): {odd}")
    else:
        warns.append("math: every line has balanced $ delimiters")

    tbad = check_tables(lines)
    if tbad:
        fails.append(f"pipe tables with inconsistent cell counts: {tbad}")
    else:
        warns.append("tables: cell counts consistent")

    stats = {
        "figures": len(re.findall(r'<a id="fig-', s)),
        "tables": len(re.findall(r'<a id="tab-', s)),
        "refs": len(re.findall(r'<a id="ref-', s)),
        "anchors": len(anchors),
        "links": len(links),
        "images": len(imgs),
    }
    warns.append(f"stats: {stats}")

    if a.pdf:
        import pymupdf
        src = collections.Counter()
        for page in pymupdf.open(a.pdf):
            src.update(tokens(page.get_text()))
        got = tokens(s)
        miss = sorted((k for k in src if k not in got), key=lambda k: -src[k])
        warns.append(f"coverage: {len(miss)} source tokens absent from Markdown "
                     f"(figure-internal words and removed headers are expected here): "
                     f"{miss[:40]}")

    for w in warns:
        print(f"  ok/warn  {w}")
    for f in fails:
        print(f"  FAIL     {f}")
    print("\nRESULT:", "PASS" if not fails else f"{len(fails)} FAIL")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
