import pandas as pd

from line_balance import ELEMENTS, rpw_balance, run, standards


def test_future_state_meets_takt_with_fewer_operators():
    res, *_ = run()
    assert not res["as_is"]["meets_takt"] and res["future"]["meets_takt"]
    assert res["future"]["stations"] < res["as_is"]["stations"]
    assert res["future"]["stations"] >= res["theoretical_min_stations"]


def test_balance_respects_precedence_and_takt():
    res, obs, std = run()
    va = std[std.type == "Value-add"]
    stations = rpw_balance(va, res["takt_s"])
    pos = {e: i for i, st in enumerate(stations) for e in st}
    for e, (_, _, preds, _) in ELEMENTS.items():
        assert all(pos[p] <= pos[e] for p in preds)
    assert all(sum(va.loc[e, "standard_s"] for e in st) <= res["takt_s"] for st in stations)


def test_standard_time_formula():
    obs = pd.DataFrame({"element": ["x"] * 4, "cycle": range(4), "observed_s": [10.0] * 4, "rating": 1.1, "type": "Value-add"})
    s = standards(obs)
    assert abs(s.loc["x", "standard_s"] - 10 * 1.1 * 1.12) < 1e-9
    assert s.loc["x", "n_required"] == 0


def test_capacity_limit_is_functional_test():
    res, *_ = run()
    assert res["scenarios"]["+40%"]["constraint"] == "G Functional test"
