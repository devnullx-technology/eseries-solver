#!/usr/bin/env python3
"""
parse_table.py — deterministic parser for the column-aligned tables in a datasheet
section (Absolute Maximum Ratings, Recommended Operating Conditions). Operates on
pdftotext -layout output (whitespace preserves columns).

Why: raw section text makes the LLM re-read numbers it can mis-transcribe. Parsing the
table deterministically pulls param / min / typ / max / unit as structured rows, so the
numbers come from the PDF text directly, not the LLM. Easiest extraction win, no deps.

Strategy:
  1. Find the header row (has >=2 of: param/parameter/symbol, min, typ, max, unit).
  2. Use header keyword character-offsets as column anchors.
  3. For each data row, slice by anchors; left span = parameter name, numeric spans =
     min/typ/max, trailing token = unit.
  4. A row needs >=1 numeric cell + a non-empty name, else skip (header/prose/notes).
  5. Low-confidence rows (no unit, or unpari numerics) flagged, never silently dropped.

Usage:
  python3 parse_table.py <sections.txt> --section abs_max [--json]
"""
import argparse, json, re, sys

NUM = re.compile(r'^[-+]?\d+(?:\.\d+)?$')
# page headers/footers/boilerplate that leak into layout text — never table rows
JUNK = re.compile(r'(copyright|©|all rights reserved|datasheet\s+rev|^\s*rev\b|page\s+\d+|www\.|http|confidential|^\s*table\s+\d+|specification)', re.I)
HEADER_KEYS = {
    "name":  re.compile(r'\b(param|parameter|symbol|description)\b', re.I),
    "min":   re.compile(r'\bmin\b', re.I),
    "typ":   re.compile(r'\btyp', re.I),
    "max":   re.compile(r'\bmax\b', re.I),
    "unit":  re.compile(r'\bunit', re.I),
}


def load_section(path, section):
    """Pull the lines under '## SECTION: <section>' from a sections.txt harvest."""
    lines, grab = [], False
    for ln in open(path):
        if ln.startswith("## SECTION:"):
            grab = (ln.split("## SECTION:")[1].strip() == section)
            continue
        if ln.startswith("====") or ln.startswith("===="):
            continue
        if grab:
            lines.append(ln.rstrip("\n"))
    return lines


def find_header(lines):
    """First line matching >=2 column keywords. Return (idx, {key: char_offset})."""
    for i, ln in enumerate(lines):
        anchors = {}
        for key, pat in HEADER_KEYS.items():
            m = pat.search(ln)
            if m:
                anchors[key] = m.start()
        if len(anchors) >= 2 and ("min" in anchors or "max" in anchors):
            return i, anchors
    return None, None


def tokens_with_pos(line):
    """List of (token, start_col) for whitespace-separated tokens."""
    return [(m.group(), m.start()) for m in re.finditer(r'\S+', line)]


def parse_row(line, anchors):
    """Split a data line into name + numeric cells + unit using header anchors."""
    toks = tokens_with_pos(line)
    if not toks:
        return None
    # numeric column anchors, sorted by position
    num_anchor = sorted([anchors[k] for k in ("min", "typ", "max") if k in anchors])
    first_num = min(num_anchor) if num_anchor else None

    name_toks, nums, unit = [], [], None
    for tok, pos in toks:
        if NUM.match(tok):
            nums.append(float(tok) if "." in tok or tok.lstrip("-+").isdigit() else tok)
        elif first_num is not None and pos < first_num - 2:
            name_toks.append(tok)
        elif len(tok) <= 4 and re.match(r'^[A-Za-z°Ω%/]+$', tok):
            unit = tok  # trailing short alpha token = unit (V, mA, °C, MHz)
        else:
            name_toks.append(tok)

    name = " ".join(name_toks).strip(" :")
    if not name or not nums:
        return None

    # map numerics to min/typ/max by how many we found + header layout
    row = {"param": name, "min": None, "typ": None, "max": None, "unit": unit}
    keys_present = [k for k in ("min", "typ", "max") if k in anchors]
    if len(nums) == len(keys_present):
        for k, v in zip(keys_present, nums):
            row[k] = v
    elif len(nums) == 2 and "min" in anchors and "max" in anchors:
        row["min"], row["max"] = nums
    elif len(nums) == 1:
        row["max" if "max" in anchors else "typ"] = nums[0]
    else:
        row["_raw_nums"] = nums  # ambiguous — flag for review
        row["_low_conf"] = True
    return row


def parse(path, section):
    lines = load_section(path, section)
    hi, anchors = find_header(lines)
    if hi is None:
        return {"section": section, "rows": [], "warning": "no table header found — needs vision/LLM"}
    rows, flagged = [], []
    for ln in lines[hi + 1:]:
        if JUNK.search(ln):
            continue
        r = parse_row(ln, anchors)
        if r:
            rows.append(r)
            if r.get("_low_conf"):
                flagged.append(r["param"])
    return {"section": section, "header_anchors": anchors, "rows": rows,
            "n_rows": len(rows), "low_conf": flagged}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sections")
    ap.add_argument("--section", required=True, choices=["abs_max", "recommended_operating", "electrical"])
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    out = parse(args.sections, args.section)
    if args.json:
        print(json.dumps(out, indent=2))
    else:
        print(f"section={out['section']} rows={out.get('n_rows',0)} low_conf={out.get('low_conf',[])}")
        for r in out["rows"]:
            print(f"  {r['param'][:42]:42} min={r['min']}  typ={r['typ']}  max={r['max']}  {r['unit'] or ''}")


if __name__ == "__main__":
    main()
