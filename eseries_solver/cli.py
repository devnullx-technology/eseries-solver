"""Command-line interface for eseries-solver.

  eseries-solve solve --spec problem.json      # solve one unknown from a spec file
  echo '<json>' | eseries-solve solve          # or read spec from stdin
  eseries-solve snap 88700 --series E96         # just snap a value to E-series
"""
import argparse
import json
import sys

from .eseries import snap
from .solver import solve


def _cmd_solve(args):
    raw = open(args.spec).read() if args.spec else sys.stdin.read()
    spec = json.loads(raw)
    verdict = solve(spec)
    print(json.dumps(verdict, indent=2))
    return 0 if verdict.get("status") == "OK" else 1


def _cmd_snap(args):
    value, err = snap(args.value, args.series)
    print(json.dumps({"input": args.value, "series": args.series,
                      "snapped": value, "error_pct": round(err * 100, 4)}, indent=2))
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="eseries-solve",
                                description="Deterministic component-value solver — the LLM never types a number.")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("solve", help="solve one unknown from a formula spec")
    s.add_argument("--spec", help="problem JSON file (omit to read stdin)")
    s.set_defaults(func=_cmd_solve)

    n = sub.add_parser("snap", help="snap a value to the nearest E-series preferred value")
    n.add_argument("value", type=float)
    n.add_argument("--series", default="E96")
    n.set_defaults(func=_cmd_snap)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
