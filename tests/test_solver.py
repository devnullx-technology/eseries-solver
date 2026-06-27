from eseries_solver.solver import solve


def test_feedback_divider_solves_and_verifies():
    spec = {
        "formula": "Vout = Vref*(1 + R1/R2)",
        "solve_for": "R1",
        "knowns": {"Vout": 5.0, "Vref": 0.6, "R2": 12100},
        "series": "E96",
        "verify": {"target": "Vout", "ideal": 5.0, "tol_pct": 2.0},
        "limits": [{"expr": "Vout", "min": 0.0, "max": 5.5}],
    }
    out = solve(spec)
    assert out["status"] == "OK"
    assert out["snapped"] == 88700.0
    assert out["verify"]["within_tol"] is True
    assert out["limit_ok"] is True


def test_under_determined_fails_loudly():
    spec = {
        "formula": "Vout = Vref*(1 + R1/R2)",
        "solve_for": "R1",
        "knowns": {"Vout": 5.0, "Vref": 0.6},  # R2 missing
    }
    out = solve(spec)
    assert out["status"] == "FAIL"
    assert "R2" in out["reason"]


def test_no_real_positive_solution_fails():
    # solving for a value that comes out negative
    spec = {
        "formula": "Vout = Vref*(1 + R1/R2)",
        "solve_for": "R1",
        "knowns": {"Vout": 0.3, "Vref": 0.6, "R2": 10000},  # Vout < Vref => R1 negative
    }
    out = solve(spec)
    assert out["status"] == "FAIL"


def test_limit_violation_flagged():
    spec = {
        "formula": "Vout = Vref*(1 + R1/R2)",
        "solve_for": "R1",
        "knowns": {"Vout": 5.0, "Vref": 0.6, "R2": 12100},
        "limits": [{"expr": "Vout", "max": 3.3}],  # 5V exceeds a 3.3V limit
    }
    out = solve(spec)
    assert out["status"] == "LIMIT_VIOLATION"
    assert out["limit_ok"] is False


def test_led_current_limit():
    spec = {
        "formula": "Iled = (Vsupply - Vf) / R",
        "solve_for": "R",
        "knowns": {"Iled": 0.010, "Vsupply": 3.3, "Vf": 2.0},
        "series": "E24",
        "verify": {"target": "(Vsupply - Vf) / R", "ideal": 0.010, "tol_pct": 10.0},
    }
    out = solve(spec)
    assert out["status"] == "OK"
    assert out["verify"]["within_tol"] is True
