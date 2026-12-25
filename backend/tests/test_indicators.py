import pandas as pd
import pytest
from fastapi import HTTPException

from app.main import _indicators, _normalise_frame, health, scan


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


def test_normalise_handles_yahoo_multiindex_columns():
    idx = pd.date_range("2026-01-01", periods=3, freq="5min", tz="UTC")
    columns = pd.MultiIndex.from_product(
        [["Open", "High", "Low", "Close", "Volume"], ["TEST.NS"]]
    )
    frame = pd.DataFrame([[10, 11, 9, 10.5, 100]] * 3, index=idx, columns=columns)
    result = _normalise_frame(frame)
    assert list(result.columns) == ["Open", "High", "Low", "Close", "Volume"]
    assert str(result.index.tz) == "Asia/Kolkata"


def test_health_is_research_only():
    result = health()
    assert result["status"] == "ok"
    assert result["mode"] == "research-only"


def test_scan_requires_symbols_or_configured_universe(monkeypatch):
    monkeypatch.setattr("app.main._symbols_from_env", lambda: [])
    with pytest.raises(HTTPException) as exc:
        scan(None)
    assert exc.value.status_code == 400


def test_scan_deduplicates_symbols_and_reports_symbol_errors(monkeypatch):
    calls = []
    def fake_analyse(symbol):
        calls.append(symbol)
        if symbol == "BAD.NS":
            raise ValueError("No data")
        return {"symbol": symbol, "signal": "NO_SIGNAL"}

    monkeypatch.setattr("app.main.analyse_symbol", fake_analyse)
    result = scan(["reliance.ns", "RELIANCE.NS", "bad.ns"])
    assert calls == ["RELIANCE.NS", "BAD.NS"]
    assert len(result["results"]) == 1
    assert result["errors"][0]["symbol"] == "BAD.NS"


def test_normalise_keeps_only_completed_candles():
    now = pd.Timestamp.now(tz="Asia/Kolkata").floor("5min")
    idx = pd.DatetimeIndex([now - pd.Timedelta(minutes=10), now - pd.Timedelta(minutes=5), now])
    frame = pd.DataFrame({
        "Open": [10, 11, 12], "High": [11, 12, 13],
        "Low": [9, 10, 11], "Close": [10.5, 11.5, 12.5],
        "Volume": [100, 100, 100],
    }, index=idx)
    result = _normalise_frame(frame)
    assert len(result) == 2
    assert result.index[-1] == now - pd.Timedelta(minutes=5)
