from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from urllib.request import Request, urlopen

FO_MASTER_URL = "https://public.fyers.in/sym_details/NSE_FO_sym_master.json"
CM_MASTER_URL = "https://public.fyers.in/sym_details/NSE_CM_sym_master.json"


def _download_master(url: str, timeout: int = 20) -> dict[str, Any]:
    request = Request(url, headers={"User-Agent": "VM-VIRA-ALGO/1.0"})
    with urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict) or not payload:
        raise ValueError(f"Invalid or empty symbol master: {url}")
    return payload


def _active(value: Any) -> bool:
    try:
        return int(value.get("tradeStatus", 1)) == 1
    except (TypeError, ValueError, AttributeError):
        return False


def build_equity_fno_universe(
    fo_master: dict[str, Any], cm_master: dict[str, Any]
) -> list[dict[str, str]]:
    """Join active NSE F&O underlyings to active NSE cash EQ instruments."""
    cash_by_symbol: dict[str, str] = {}
    for ticker, item in cm_master.items():
        if not isinstance(item, dict) or not _active(item):
            continue
        ticker_text = str(ticker).upper()
        if not ticker_text.endswith("-EQ"):
            continue
        if str(item.get("exchangeName", "NSE")).upper() != "NSE":
            continue
        candidates = {
            str(item.get("exSymbol", "")).strip().upper(),
            str(item.get("exSymName", "")).strip().upper(),
        }
        candidates.discard("")
        for symbol in candidates:
            cash_by_symbol[symbol] = ticker_text

    underlyings: set[str] = set()
    for item in fo_master.values():
        if not isinstance(item, dict) or not _active(item):
            continue
        if str(item.get("exchangeName", "NSE")).upper() != "NSE":
            continue
        underlying = str(item.get("underSym", "")).strip().upper()
        if underlying:
            underlyings.add(underlying)

    return [
        {
            "symbol": symbol,
            "yahoo_symbol_candidate": f"{symbol}.NS",
            "cash_master_ticker": cash_by_symbol[symbol],
            "mapping_status": "candidate_not_yahoo_verified",
        }
        for symbol in sorted(underlyings)
        if symbol in cash_by_symbol
    ]


def load_equity_fno_universe() -> dict[str, Any]:
    fo_master = _download_master(FO_MASTER_URL)
    cm_master = _download_master(CM_MASTER_URL)
    symbols = build_equity_fno_universe(fo_master, cm_master)
    if not symbols:
        raise ValueError("No active stock F&O underlyings matched the NSE cash EQ master")
    dates = sorted({
        str(item.get("lastUpdate"))
        for item in list(fo_master.values()) + list(cm_master.values())
        if isinstance(item, dict) and item.get("lastUpdate")
    })
    return {
        "source": "FYERS public NSE symbol masters",
        "fo_master_url": FO_MASTER_URL,
        "cash_master_url": CM_MASTER_URL,
        "master_last_update_dates": dates,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "count": len(symbols),
        "symbols": symbols,
        "note": (
            "Universe membership is derived from the FYERS symbol masters. "
            "Yahoo .NS values are candidates only; each quote must succeed and "
            "pass freshness/history checks before a signal can be reported."
        ),
    }
