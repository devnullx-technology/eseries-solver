#!/usr/bin/env python3
"""
validate_record.py — deterministic check of a PartRecord JSON.

Two layers:
  1. JSON-Schema validity against schema/part-record.schema.json
  2. Domain sanity checks (catch plausible-but-wrong extraction the schema can't):
     - abs_max: max >= min, units present, max not absurd
     - every required_support entry has at least one 'between' pin
     - value must be present (fixed OR formula) for mandatory support
     - if confidence != low, there should be at least some abs_max or pins extracted
     - open_questions must list anything that was skipped

Exit 0 = pass, 1 = fail. Prints a report. The reader-agent runs this and must reach
pass (or explicitly justify a remaining failure) before the record is considered done.

Usage: python3 validate_record.py <record.json>
"""
import json, sys, os

HERE = os.path.dirname(__file__)
SCHEMA = os.path.abspath(os.path.join(HERE, "schema", "part-record.schema.json"))


def load(p):
    with open(p) as f:
        return json.load(f)


def schema_check(rec):
    import jsonschema
    errs = []
    try:
        jsonschema.validate(rec, load(SCHEMA))
    except jsonschema.ValidationError as e:
        errs.append(f"schema: {e.message} at {'/'.join(str(x) for x in e.path)}")
    return errs


def domain_check(rec):
    errs, warns = [], []

    for i, a in enumerate(rec.get("abs_max", [])):
        lo, hi = a.get("min"), a.get("max")
        if hi is not None and lo is not None and hi < lo:
            errs.append(f"abs_max[{i}] {a.get('param')}: max {hi} < min {lo}")
        if not a.get("unit"):
            warns.append(f"abs_max[{i}] {a.get('param')}: missing unit")
        if hi is not None and a.get("unit") == "V" and hi > 100:
            warns.append(f"abs_max[{i}] {a.get('param')}: {hi}V looks high — verify")

    for i, s in enumerate(rec.get("required_support", [])):
        if not s.get("between"):
            errs.append(f"required_support[{i}] {s.get('role')}: no 'between' pins")
        if s.get("necessity") == "mandatory":
            v = s.get("value") or {}
            if not (v.get("fixed") or v.get("formula") or v.get("min") or v.get("max")):
                errs.append(f"required_support[{i}] {s.get('role')}: mandatory but no value/formula")
        if not s.get("source_section"):
            warns.append(f"required_support[{i}] {s.get('role')}: no source_section (audit trail)")

    conf = rec.get("source", {}).get("confidence")
    if conf and conf != "low" and not rec.get("abs_max") and not rec.get("pins"):
        errs.append(f"confidence={conf} but no abs_max and no pins extracted — downgrade or extract more")

    if not rec.get("open_questions"):
        warns.append("open_questions empty — extraction is rarely perfect; confirm nothing was skipped")

    return errs, warns


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: validate_record.py <record.json>")
    rec = load(sys.argv[1])
    serrs = schema_check(rec)
    derrs, warns = domain_check(rec)
    errs = serrs + derrs

    print(f"=== validate {rec.get('mpn','?')} ===")
    for e in errs:
        print(f"  ERROR: {e}")
    for w in warns:
        print(f"  warn : {w}")
    if not errs and not warns:
        print("  clean")
    print(f"result: {'FAIL' if errs else 'PASS'}  ({len(errs)} errors, {len(warns)} warnings)")
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
