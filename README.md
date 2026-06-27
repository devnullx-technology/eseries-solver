# eseries-solver

**A small tool that does one thing: stop LLMs (and humans) from *guessing* component values.**

Give it a formula, the knowns, and which symbol to solve for. It solves the maths, snaps the
answer to a real manufacturable [E-series](https://en.wikipedia.org/wiki/E_series_of_preferred_numbers)
value, recomputes your target with that real value, and checks it against tolerance and
datasheet limits. **The number comes from a solver — never from a guess.**

## Why

When an LLM generates a schematic, it picks *topology* reasonably well but **guesses component
values** — the wrong feedback-divider ratio, the wrong current-limit resistor. Connectivity is
checkable (a netlist rule catches a floating pin); a *value* is not — `10k` vs `9.7k` both look
plausible in text, and nothing catches the wrong one until the board is built.

A value is **maths, plus one discrete step**: real parts only come in E-series, so the ideal
answer must snap to a preferred value and then be re-verified. This tool does exactly that, and
nothing more. It is the deterministic calculator you put *behind* an LLM so the LLM never types
a number.

## Install

```bash
pip install -e .
# or just: pip install sympy   (the only runtime dependency)
```

## Use — CLI

```bash
# feedback divider for a 5V regulator (Vref 0.6V), fix R2=12.1k, solve R1
eseries-solve solve --spec examples/feedback-divider.json

# snap any value to the nearest E-series part
eseries-solve snap 88733 --series E96
```

Example output for the divider:

```json
{
  "status": "OK",
  "solve_for": "R1",
  "ideal": 88733.33,
  "snapped": 88700.0,
  "series": "E96",
  "snap_error_pct": -0.0376,
  "verify": { "target": "Vout", "ideal": 5.0, "achieved": 5.0, "error_pct": 0.0, "within_tol": true },
  "limits": [ { "expr": "Vout", "value": 5.0, "max": 5.5, "ok": true } ]
}
```

Ideal R1 = 88,733 Ω → snapped to the real E96 part **88.7 kΩ** → achieved Vout **5.0 V**,
within 2 %, under the 5.5 V abs-max. Done, verified, not guessed.

## Use — Python

```python
from eseries_solver import solve, snap

solve({
    "formula": "Vout = Vref*(1 + R1/R2)",
    "solve_for": "R1",
    "knowns": {"Vout": 5.0, "Vref": 0.6, "R2": 12100},
    "series": "E96",
    "verify": {"target": "Vout", "ideal": 5.0, "tol_pct": 2.0},
})

snap(9700, "E24")   # -> (10000.0, 0.0309)  nearest part + the +3.09% error it costs
```

## The spec

```jsonc
{
  "formula": "Vout = Vref*(1 + R1/R2)",  // any algebraic equation with '='
  "solve_for": "R1",                      // exactly one unknown
  "knowns": { "Vout": 5.0, "Vref": 0.6, "R2": 12100 },
  "series": "E96",                        // E6 | E12 | E24 | E48 | E96  (default E96)
  "domain": [0.1, 1e7],                   // optional snap search range
  "verify": { "target": "Vout", "ideal": 5.0, "tol_pct": 2.0 },   // recompute with snapped value
  "limits": [ { "expr": "Vout", "min": 0.0, "max": 5.5 } ]        // datasheet abs-max checks
}
```

`status`: `OK` · `OUT_OF_TOL` (snapped value misses tolerance) · `LIMIT_VIOLATION` (exceeds a
limit) · `FAIL` (under-determined or no real positive solution).

## Design principle — it never invents a number

- Solves for **exactly one** unknown. An under-determined problem (e.g. a 2-resistor divider
  with neither leg fixed) **fails loudly** — it does not pick a value to make the maths close.
  You fix one leg (a judgment call), it solves the other (arithmetic).
- Always **snaps to a real E-series value** and reports the error that snapping introduced.
- Always **re-verifies** the target with the snapped value, not the ideal one.
- Checks **datasheet limits** when you supply them.

That division — *judgment is yours, arithmetic is the tool's* — is the whole point. It is built
to sit behind an LLM or an automated schematic generator, but works fine as a plain engineer's
calculator too.

## Scope

This solves the **closed-form** value case: feedback dividers, current-limit resistors, RC
cutoffs, pull-ups from a target current — anything expressible as one algebraic equation. It
does **not** do constraint solving over both legs at once (interval/SMT), nor optimization
problems with no closed form (loop compensation, inductor sizing, analog op-amp sizing) — those
need a different engine. Out of scope, on purpose.

## Test

```bash
pip install pytest && pytest
```

## License

MIT.
