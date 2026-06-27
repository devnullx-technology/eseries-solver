from eseries_solver.eseries import snap, all_values, SERIES


def test_exact_e96_value_snaps_to_itself():
    val, err = snap(8870.0, "E96")
    assert val == 8870.0
    assert abs(err) < 1e-9


def test_snap_picks_nearest_and_reports_error():
    # 9.7k is not an E24 value; nearest is 10k (+3.09%)
    val, err = snap(9700.0, "E24")
    assert val == 10000.0
    assert round(err * 100, 2) == 3.09


def test_all_series_present():
    for s in ("E6", "E12", "E24", "E48", "E96"):
        assert s in SERIES


def test_e24_has_24_significands():
    assert len(SERIES["E24"]) == 24
    assert len(SERIES["E96"]) == 96


def test_all_values_in_range():
    vals = all_values("E12", lo=100, hi=1000)
    assert min(vals) >= 100
    assert max(vals) <= 1000
    assert 470.0 in vals


def test_negative_value_rejected():
    try:
        snap(-5.0)
        assert False, "expected ValueError"
    except ValueError:
        pass
