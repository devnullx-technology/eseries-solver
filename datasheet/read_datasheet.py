#!/usr/bin/env python3
"""
read_datasheet.py — Phase 1 of the datasheet-to-PartRecord pipeline.

DETERMINISTIC HARVEST ONLY. No LLM, no network. Slices a datasheet PDF into the
sections that carry the L5 payload (abs-max, pins, recommended operating, typical
application / application information), and rasterizes the application-circuit pages
so a later vision pass can read the reference schematic.

Output (under records/<MPN>/):
  <MPN>.sections.txt   - the harvested section text, labelled, for the LLM extract phase
  <MPN>.record.json    - skeleton PartRecord (source + open_questions filled), rest TODO
  pages/app-*.png      - rasterized candidate application-circuit pages (for vision)

Pipeline:
  Phase 1 (this)   : PDF -> sections + page images        [deterministic]
  Phase 2 (LLM)    : sections -> filled PartRecord JSON    [LLM, schema-validated]
  Phase 3 (vision) : app pages -> required_support values  [vision, the F2/value layer]

Usage:
  python3 read_datasheet.py <datasheet.pdf> --mpn TPS62840DLCR [--out records]
"""
import argparse, json, os, re, subprocess, sys
from datetime import date

EXTRACTOR_VERSION = "0.1"

# Section headings we care about. Order ~ matters for slicing. Regex, case-insensitive.
SECTION_PATTERNS = {
    "abs_max":               r"absolute\s+maximum\s+ratings?",
    "recommended_operating": r"recommended\s+operating\s+conditions?",
    "electrical":            r"electrical\s+characteristics?",
    "pins":                  r"(pin\s+configuration|pin\s+functions?|terminal\s+functions?|pin\s+descriptions?|pinout)",
    "typical_application":   r"(typical\s+application|application\s+information|application\s+circuit|detailed\s+design\s+procedure)",
}
# pages whose text mentions these get rasterized for the vision/value pass
APP_PAGE_HINTS = re.compile(r"(typical\s+application|application\s+circuit|application\s+information)", re.I)


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def pdf_info(pdf):
    out = run(["pdfinfo", pdf]).stdout
    pages = re.search(r"Pages:\s+(\d+)", out)
    title = re.search(r"Title:\s+(.+)", out)
    return {
        "pages": int(pages.group(1)) if pages else None,
        "title": title.group(1).strip() if title else None,
    }


def extract_text(pdf):
    """Layout-preserving text (keeps tables aligned) — critical for abs-max/pin tables."""
    r = run(["pdftotext", "-layout", pdf, "-"])
    if r.returncode != 0:
        sys.exit(f"pdftotext failed: {r.stderr}")
    return r.stdout


def per_page_text(pdf, npages):
    """Text per page, to locate which pages hold the application circuit."""
    pages = []
    for p in range(1, (npages or 0) + 1):
        r = run(["pdftotext", "-layout", "-f", str(p), "-l", str(p), pdf, "-"])
        pages.append(r.stdout)
    return pages


TOC_LINE = re.compile(r'\.{4,}\s*\d+\s*$')  # dotted leader + page number = table-of-contents entry


def _line_of(text, pos):
    start = text.rfind("\n", 0, pos) + 1
    end = text.find("\n", pos)
    return text[start:(end if end != -1 else len(text))]


def find_sections(full_text):
    """Locate each section heading, slice from this heading to the next.
    Skips table-of-contents matches (dotted-leader + page-number lines) so we land on the
    real section, not its TOC entry."""
    hits = []  # (char_index, key)
    for key, pat in SECTION_PATTERNS.items():
        chosen = None
        for m in re.finditer(pat, full_text, re.I):
            if TOC_LINE.search(_line_of(full_text, m.start())):
                continue  # TOC entry, not the real heading
            chosen = m.start()
            break
        if chosen is None:  # all matches looked like TOC; fall back to first match
            m = re.search(pat, full_text, re.I)
            chosen = m.start() if m else None
        if chosen is not None:
            hits.append((chosen, key))
    hits.sort()
    sections = {}
    for i, (start, key) in enumerate(hits):
        end = hits[i + 1][0] if i + 1 < len(hits) else min(start + 6000, len(full_text))
        sections[key] = full_text[start:end].strip()
    found = {k for _, k in hits}
    missing = [k for k in SECTION_PATTERNS if k not in found]
    return sections, missing


def rasterize_app_pages(pdf, page_texts, outdir, max_pages=4):
    """Render pages that look like the application circuit to PNG for the vision pass."""
    os.makedirs(outdir, exist_ok=True)
    candidates = [i + 1 for i, t in enumerate(page_texts) if APP_PAGE_HINTS.search(t or "")]
    rendered = []
    for p in candidates[:max_pages]:
        base = os.path.join(outdir, f"app-{p:03d}")
        r = run(["pdftoppm", "-png", "-r", "150", "-f", str(p), "-l", str(p), pdf, base])
        if r.returncode == 0:
            rendered.append(p)
    return candidates, rendered


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--mpn", required=True)
    ap.add_argument("--manufacturer", default="")
    ap.add_argument("--url", default="", help="datasheet source URL (Mouser/manufacturer)")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "records"))
    args = ap.parse_args()

    pdf = os.path.abspath(args.pdf)
    if not os.path.isfile(pdf):
        sys.exit(f"no such file: {pdf}")

    rec_dir = os.path.abspath(os.path.join(args.out, args.mpn))
    os.makedirs(rec_dir, exist_ok=True)

    info = pdf_info(pdf)
    full = extract_text(pdf)
    sections, missing = find_sections(full)
    page_texts = per_page_text(pdf, info["pages"])
    app_candidates, app_rendered = rasterize_app_pages(pdf, page_texts, os.path.join(rec_dir, "pages"))

    # write harvested sections for the LLM phase
    sec_path = os.path.join(rec_dir, f"{args.mpn}.sections.txt")
    with open(sec_path, "w") as f:
        f.write(f"# Harvested sections for {args.mpn}\n# source: {pdf}\n\n")
        for key in SECTION_PATTERNS:
            f.write(f"\n{'='*70}\n## SECTION: {key}\n{'='*70}\n")
            f.write(sections.get(key, "[NOT FOUND — needs vision pass or manual]") + "\n")

    # open questions = what deterministic harvest could not resolve
    oq = []
    for k in missing:
        oq.append(f"section '{k}' heading not found by text harvest — check vision pass / manual")
    if not app_rendered:
        oq.append("no application-circuit page auto-detected — required_support values need manual/vision")
    oq.append("values in typical_application are for the datasheet's operating point, NOT necessarily the target design — recompute design-point-dependent values (F2)")

    # skeleton record — Phase 2 (LLM) fills abs_max/pins/required_support from sections.txt
    record = {
        "mpn": args.mpn,
        "manufacturer": args.manufacturer,
        "category": "",
        "description": info.get("title") or "",
        "package": "",
        "source": {
            "datasheet_url": args.url,
            "datasheet_rev": "",
            "extracted_on": date.today().isoformat(),
            "extractor_version": EXTRACTOR_VERSION,
            "confidence": "low",
        },
        "abs_max": [],
        "recommended_operating": [],
        "pins": [],
        "required_support": [],
        "typical_application": {"operating_point": "", "bom": [], "figure_ref": ""},
        "open_questions": oq,
        "_phase1": {
            "pages": info["pages"],
            "sections_found": [k for k in SECTION_PATTERNS if k in sections],
            "sections_missing": missing,
            "app_pages_detected": app_candidates,
            "app_pages_rendered": app_rendered,
            "sections_file": sec_path,
        },
    }
    rec_path = os.path.join(rec_dir, f"{args.mpn}.record.json")
    with open(rec_path, "w") as f:
        json.dump(record, f, indent=2)

    # console summary
    print(f"=== {args.mpn} — Phase 1 harvest ===")
    print(f"pages: {info['pages']}   title: {info.get('title')}")
    print(f"sections found  : {record['_phase1']['sections_found']}")
    print(f"sections missing: {missing}")
    print(f"app pages detected: {app_candidates}  rendered: {app_rendered}")
    print(f"-> {sec_path}")
    print(f"-> {rec_path}")
    print(f"open questions: {len(oq)}")
    print("\nNEXT: Phase 2 (LLM) reads the .sections.txt -> fills abs_max/pins/required_support, validate vs schema.")


if __name__ == "__main__":
    main()
