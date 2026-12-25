from fastapi.testclient import TestClient

from app import main


def test_scan_uses_discovered_universe_when_no_symbols_configured(monkeypatch):
    monkeypatch.setattr(main, "_symbols_from_env", lambda: [])
    monkeypatch.setattr(
        main,
        "load_equity_fno_universe",
        lambda: {
            "source": "test master",
            "count": 2,
            "symbols": [
                {"yahoo_symbol_candidate": "AAA.NS"},
                {"yahoo_symbol_candidate": "BBB.NS"},
            ],
        },
    )
    monkeypatch.setattr(
        main, "analyse_symbol",
        lambda symbol: {"symbol": symbol, "signal": "NO_SIGNAL"},
    )
    response = TestClient(main.app).get("/scan")
    assert response.status_code == 200
    body = response.json()
    assert body["universe_source"] == "test master"
    assert body["universe_count"] == 2
    assert body["attempted_count"] == 2
    assert body["verified_data_count"] == 2
    assert body["error_count"] == 0
    assert [item["symbol"] for item in body["results"]] == ["AAA.NS", "BBB.NS"]


def test_scan_reports_symbol_data_errors_without_calling_them_no_signal(monkeypatch):
    monkeypatch.setattr(main, "_symbols_from_env", lambda: [])
    monkeypatch.setattr(
        main,
        "load_equity_fno_universe",
        lambda: {
            "source": "test master",
            "count": 1,
            "symbols": [{"yahoo_symbol_candidate": "BAD.NS"}],
        },
    )
    def fail(symbol):
        raise ValueError("no fresh candles")
    monkeypatch.setattr(main, "analyse_symbol", fail)
    body = TestClient(main.app).get("/scan").json()
    assert body["attempted_count"] == 1
    assert body["verified_data_count"] == 0
    assert body["error_count"] == 1
    assert body["results"] == []
    assert body["errors"][0]["symbol"] == "BAD.NS"
