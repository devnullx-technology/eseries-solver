# CLAUDE.md

Guidance for Claude Code (and any agent) working in this repository.

## What this project is

Automating **datasheet → schematic → PCB**. The aim is to take a board from a parts list to a
fab-ready design with minimal human last-mile, by making every step that *can* be deterministic
and checkable exactly that — and using the LLM only for judgment, never for arithmetic or
connectivity a tool could compute and verify.

## The core discipline (do not violate)

1. **Never let the model produce a number a tool could compute.** Component values come from
   `eseries_solver`, not from token prediction. If you catch yourself about to write a resistor
   value in prose, stop and call the solver.
2. **Deterministic where possible, LLM only for judgment.** Table numbers come from
   `parse_table.py`. Connectivity comes from a netlist. The LLM picks topology, picks parts, and
   decides which formula / which degree of freedom to fix — and *states its assumptions*.
3. **Always verify, then snap, then re-verify.** A solved value is snapped to a real E-series
   part and the target is recomputed with that real value. An extraction is validated against the
   schema and domain rules.
4. **Flag, never fabricate.** Anything unresolved (a figure not read, an under-determined solve,
   a missing engine) is surfaced explicitly. A flagged gap is correct; a confident wrong answer
   is a defect. This is the whole point of the project — close the gap honestly, don't paper it.
5. **Scope honesty.** Closed-form value solving is done. Constraint (interval/SMT) and
   optimization (loop comp, magnetics, analog sizing) engines do **not** exist yet. PCB layout is
   roadmap. Do not present roadmap as shipped.

## Layout

```
eseries_solver/          # value solver (working)
  eseries.py             #   IEC 60063 E-series tables + nearest-snap
  solver.py              #   one-unknown closed-form solve + verify + limits
  cli.py                 #   `eseries-solve solve|snap`
datasheet/               # datasheet -> PartRecord pipeline (WIP)
  read_datasheet.py      #   deterministic section harvest + page rasterize
  parse_table.py         #   abs-max / recommended-operating table parser
  validate_record.py     #   JSON-Schema + domain-sanity gate
  schema/part-record.schema.json   # the record contract; required_support is the payload
  records/               #   per-MPN outputs (gitignored)
.claude/agents/          # datasheet-reader, value-solver (drive the tools; optional)
examples/                # solver specs
tests/                   # pytest (11)
```

## How the pieces compose

```
datasheet PDF
  -> datasheet/read_datasheet.py   -> sections.txt + app-circuit page images
  -> datasheet/parse_table.py      -> structured abs_max / recommended_operating rows
  -> (LLM extract + vision)        -> PartRecord JSON  (required_support carries FORMULAS)
  -> datasheet/validate_record.py  -> schema + domain gate
       │  required_support[*].formula + design intent
  -> eseries_solver (solve)        -> verified, E-series-snapped, limit-checked value
```

The `required_support` field in a PartRecord is the link: the datasheet pipeline records *what
support a part needs and the formula for its value*; the value solver computes the actual number.

## Conventions

- Python ≥ 3.9. Runtime deps: `sympy` (solver), `jsonschema` (validator). Keep deps minimal.
- Every tool runs standalone from the CLI; the agents are convenience, not a requirement.
- Prefer pure functions returning verdict dicts (see `solver.solve`) so results are testable and
  machine-consumable.
- Add a test when you add a behavior. Run `pytest` before committing.
- Paths inside the repo are relative to the repo root — run tools from there.

## Running

```bash
pip install -e ".[test]"
pytest
eseries-solve solve --spec examples/feedback-divider.json
python3 datasheet/read_datasheet.py <pdf> --mpn <MPN>
python3 datasheet/parse_table.py datasheet/records/<MPN>/<MPN>.sections.txt --section abs_max
```

## Known gaps / next

- `parse_table.py`: over-captures on some multi-page tables; a few odd-layout rows land
  `low_conf` (handled, flagged, not silently wrong). Tighten across more datasheets.
- Validate the datasheet pipeline across a diverse part set (regulators/LDOs first — crisp
  `required_support`), not just large SoCs.
- Build the netlist-assembly + rule-check (power-tree, decoupling-present) stages.
- Constraint and optimization solver engines for the value cases closed-form can't cover.
