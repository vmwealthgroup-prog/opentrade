from app.universe import build_equity_fno_universe


def test_universe_joins_active_stock_underlyings_to_cash_eq_symbols():
    fo = {
        "NSE:RELIANCE-FUT": {"underSym": "RELIANCE", "tradeStatus": 1, "exchangeName": "NSE"},
        "NSE:NIFTY-INDEX-FUT": {"underSym": "NIFTY", "tradeStatus": 1, "exchangeName": "NSE"},
        "NSE:OLD-FUT": {"underSym": "OLDCO", "tradeStatus": 0, "exchangeName": "NSE"},
    }
    cm = {
        "NSE:RELIANCE-EQ": {"exSymbol": "RELIANCE", "tradeStatus": 1, "exchangeName": "NSE"},
        "NSE:OLDCO-EQ": {"exSymbol": "OLDCO", "tradeStatus": 1, "exchangeName": "NSE"},
    }
    result = build_equity_fno_universe(fo, cm)
    assert len(result) == 1
    assert result[0]["symbol"] == "RELIANCE"
    assert result[0]["yahoo_symbol_candidate"] == "RELIANCE.NS"
    assert result[0]["mapping_status"] == "candidate_not_yahoo_verified"


def test_universe_ignores_inactive_cash_symbols_and_non_eq_tickers():
    fo = {
        "NSE:ABC-FUT": {"underSym": "ABC", "tradeStatus": 1, "exchangeName": "NSE"},
        "NSE:XYZ-FUT": {"underSym": "XYZ", "tradeStatus": 1, "exchangeName": "NSE"},
    }
    cm = {
        "NSE:ABC-EQ": {"exSymbol": "ABC", "tradeStatus": 0, "exchangeName": "NSE"},
        "NSE:XYZ-INDEX": {"exSymbol": "XYZ", "tradeStatus": 1, "exchangeName": "NSE"},
    }
    assert build_equity_fno_universe(fo, cm) == []


def test_combined_universe_merges_github_and_fyers(monkeypatch):
    from app import universe

    monkeypatch.setattr(
        universe,
        "_download_github_symbols",
        lambda: {
            "source": "public GitHub",
            "release_tag": "latest",
            "published_at": "2026-12-01T00:00:00Z",
            "asset_name": "derivatives_symbols.218.csv",
            "symbols": ["RELIANCE", "TCS"],
        },
    )
    monkeypatch.setattr(
        universe,
        "_download_master",
        lambda url: (
            {
                "FUT": {
                    "underSym": "INFY",
                    "tradeStatus": 1,
                    "exchangeName": "NSE",
                }
            }
            if url == universe.FYERS_FO_MASTER_URL
            else {
                "INFY-EQ": {
                    "exSymbol": "INFY",
                    "tradeStatus": 1,
                    "exchangeName": "NSE",
                }
            }
        ),
    )

    result = universe.load_equity_fno_universe()
    by_symbol = {item["symbol"]: item for item in result["symbols"]}
    assert set(by_symbol) == {"INFY", "RELIANCE", "TCS"}
    assert by_symbol["INFY"]["membership_sources"] == ["FYERS"]
    assert by_symbol["RELIANCE"]["membership_sources"] == ["GitHub"]
    assert result["sources"]["github"]["status"] == "ok"
    assert result["sources"]["fyers"]["status"] == "ok"


def test_combined_universe_uses_github_when_fyers_fails(monkeypatch):
    from app import universe

    monkeypatch.setattr(
        universe,
        "_download_github_symbols",
        lambda: {
            "source": "public GitHub",
            "release_tag": "latest",
            "published_at": None,
            "asset_name": "derivatives_symbols.csv",
            "symbols": ["RELIANCE"],
        },
    )

    def fail_master(url):
        raise OSError("FYERS unavailable")

    monkeypatch.setattr(universe, "_download_master", fail_master)
    result = universe.load_equity_fno_universe()
    assert result["count"] == 1
    assert result["symbols"][0]["symbol"] == "RELIANCE"
    assert result["sources"]["fyers"]["status"] == "error"


def test_combined_universe_fails_only_when_both_sources_fail(monkeypatch):
    from app import universe

    monkeypatch.setattr(
        universe, "_download_github_symbols",
        lambda: (_ for _ in ()).throw(OSError("GitHub unavailable")),
    )
    monkeypatch.setattr(
        universe, "_download_master",
        lambda url: (_ for _ in ()).throw(OSError("FYERS unavailable")),
    )
    import pytest
    with pytest.raises(ValueError, match="All public F&O universe sources failed"):
        universe.load_equity_fno_universe()


def test_github_sanitized_symbols_are_not_guessed_as_yahoo_tickers(monkeypatch):
    from app import universe

    monkeypatch.setattr(
        universe,
        "_download_github_symbols",
        lambda: {
            "source": "public GitHub",
            "release_tag": "latest",
            "published_at": None,
            "asset_name": "derivatives_symbols.csv",
            "symbols": ["BAJAJ_AUTO", "M_M", "UNKNOWN_CO"],
        },
    )
    monkeypatch.setattr(
        universe,
        "_download_master",
        lambda url: (_ for _ in ()).throw(OSError("FYERS unavailable")),
    )
    result = universe.load_equity_fno_universe()
    by_symbol = {item["symbol"]: item for item in result["symbols"]}
    assert by_symbol["BAJAJ-AUTO"]["yahoo_symbol_candidate"] == "BAJAJ-AUTO.NS"
    assert by_symbol["BAJAJ-AUTO"]["source_symbol"] == "BAJAJ_AUTO"
    assert by_symbol["M&M"]["yahoo_symbol_candidate"] == "M&M.NS"
    assert by_symbol["M&M"]["source_symbol"] == "M_M"
    assert by_symbol["UNKNOWN_CO"]["yahoo_symbol_candidate"] is None
    assert by_symbol["UNKNOWN_CO"]["mapping_status"] == "unresolved_github_sanitization"


def test_github_csv_parser_accepts_sanitized_underscore_symbols(monkeypatch):
    import json
    from app import universe

    release = {
        "tag_name": "latest",
        "published_at": "2026-12-01T00:00:00Z",
        "assets": [{
            "name": "derivatives_symbols.218.csv",
            "browser_download_url": "https://example.test/list.csv",
        }],
    }
    responses = [
        json.dumps(release).encode(),
        b"Sr. No.,Symbol\\n1,BAJAJ_AUTO\\n2,M_M\\n3,RELIANCE\\n",
    ]
    monkeypatch.setattr(universe, "_read_url", lambda *args, **kwargs: responses.pop(0))
    result = universe._download_github_symbols()
    assert result["symbols"] == ["BAJAJ_AUTO", "M_M", "RELIANCE"]
