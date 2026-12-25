import pandas as pd

from app.main import _indicators, _normalise_frame


def test_indicators_add_expected_columns():
    idx = pd.date_range("2026-01-01", periods=260, freq="5min", tz="Asia/Kolkata")
    close = pd.Series(range(100, 360), index=idx, dtype=float)
    frame = pd.DataFrame({
        "Open": close - 0.5, "High": close + 1,
        "Low": close - 1, "Close": close, "Volume": 1000,
    })
    result = _indicators(frame)
    for name in ("ema20", "ema200", "atr14", "plus_di", "minus_di", "adx14"):
        assert name in result.columns
    assert result["ema20"].notna().any()
    assert result["ema200"].notna().any()


def test_normalise_rejects_empty_frame():
    assert _normalise_frame(pd.DataFrame()).empty
