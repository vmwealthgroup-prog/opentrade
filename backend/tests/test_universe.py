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
