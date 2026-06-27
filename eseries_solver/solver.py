"""Closed-form component-value solver.

The deterministic calculator. Give it a formula, the knowns, and which single symbol to
solve for; it solves symbolically (SymPy), snaps the result to a manufacturable E-series
value, recomputes the design target with the snapped value, and checks tolerance + limits.

Design principle: it solves for EXACTLY ONE unknown and fails loudly on an
under-determined / unsolvable problem. It never invents a number. (Under-determined
problems — e.g. a 2-resistor divider — are resolved by the caller fixing one value, then
solving the other. Judgment is the caller's; arithmetic is this module's.)
"""
import sympy as sp

from .eseries import snap


def _parse_eq(formula):
    if "=" not in formula:
        raise ValueError("formula must contain '=' (e.g. 'Vout = Vref*(1 + R1/R2)')")
    lhs, rhs = formula.split("=", 1)
    return sp.Eq(sp.sympify(lhs), sp.sympify(rhs))


def _evaluate(expr_str, subs):
    return float(sp.sympify(expr_str).subs(subs))


def solve(spec):
    """Solve one unknown from a spec dict. Returns a verdict dict.

    spec = {
      "formula": "Vout = Vref*(1 + R1/R2)",
      "solve_for": "R1",
      "knowns": {"Vout": 5.0, "Vref": 0.6, "R2": 12100},
      "series": "E96",                                  # optional, default E96
      "domain": [0.1, 1e7],                             # optional snap range
      "verify": {"target": "Vout", "ideal": 5.0, "tol_pct": 2.0},   # optional
      "limits": [{"expr": "Vout", "min": 0.0, "max": 5.5}]          # optional
    }

    status: OK | OUT_OF_TOL | LIMIT_VIOLATION | FAIL
    """
    eq = _parse_eq(spec["formula"])
    solve_for = sp.Symbol(spec["solve_for"])
    knowns = {sp.Symbol(k): v for k, v in spec.get("knowns", {}).items()}

    # determinacy guard: every free symbol except solve_for must be known
    unknown = eq.free_symbols - set(knowns) - {solve_for}
    if unknown:
        return {"status": "FAIL",
                "reason": f"under-determined: unknown symbols {sorted(str(s) for s in unknown)} "
                          f"— fix them in 'knowns' first"}

    sols = sp.solve(eq.subs(knowns), solve_for)
    real_pos = [float(s) for s in sols if s.is_real and float(s) > 0]
    if not real_pos:
        return {"status": "FAIL",
                "reason": f"no real positive solution for {spec['solve_for']} (got {sols})"}
    ideal = real_pos[0]

    series = spec.get("series", "E96")
    lo, hi = spec.get("domain", [0.1, 1e7])
    snapped, snap_err = snap(ideal, series, lo, hi)

    out = {
        "status": "OK",
        "solve_for": spec["solve_for"],
        "ideal": ideal,
        "snapped": snapped,
        "series": series,
        "snap_error_pct": round(snap_err * 100, 4),
    }

    if "verify" in spec:
        v = spec["verify"]
        subs = {**spec.get("knowns", {}), spec["solve_for"]: snapped}
        achieved = _evaluate(v["target"], subs)
        err = (achieved - v["ideal"]) / v["ideal"] * 100
        within = abs(err) <= v["tol_pct"]
        out["verify"] = {"target": v["target"], "ideal": v["ideal"],
                         "achieved": round(achieved, 6), "error_pct": round(err, 4),
                         "tol_pct": v["tol_pct"], "within_tol": within}
        if not within:
            out["status"] = "OUT_OF_TOL"

    checks, limit_ok = [], True
    for lim in spec.get("limits", []):
        subs = {**spec.get("knowns", {}), spec["solve_for"]: snapped}
        val = _evaluate(lim["expr"], subs)
        ok = (("max" not in lim or val <= lim["max"]) and
              ("min" not in lim or val >= lim["min"]))
        limit_ok = limit_ok and ok
        checks.append({"expr": lim["expr"], "value": round(val, 6),
                       "min": lim.get("min"), "max": lim.get("max"), "ok": ok})
    if checks:
        out["limits"] = checks
        out["limit_ok"] = limit_ok
        if not limit_ok:
            out["status"] = "LIMIT_VIOLATION"

    return out
