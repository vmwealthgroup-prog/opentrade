from __future__ import annotations

import csv
import io
import json
import re
from datetime import datetime, timezone
from typing import Any
from urllib.request import Request, urlopen

FYERS_FO_MASTER_URL = "https://public.fyers.in/sym_details/NSE_FO_sym_master.json"
FYERS_CM_MASTER_URL = "https://public.fyers.in/sym_details/NSE_CM_sym_master.json"
GITHUB_RELEASE_API = "https://api.github.com/repos/MaheshTechnicals/FNO-Stocks-list/releases/latest"

# Reverse only known upstream TradingView sanitizations; never guess.
GITHUB_YAHOO_ALIASES = {"BAJAJ_AUTO": "BAJAJ-AUTO", "M_M": "M&M", "NAM_INDIA": "NAM-INDIA", "L_T": "L&T"}


def _read_url(url: str, timeout: int = 20, accept: str = "*/*") -> bytes:
    request = Request(
        url,
        headers={
            "User-Agent": "VM-VIRA-ALGO/1.0 (public NSE F&O universe)",
            "Accept": accept,
        },
    )
    with urlopen(request, timeout=timeout) as response:
        return response.read()


def _download_master(url: str, timeout: int = 20) -> dict[str, Any]:
    payload = json.loads(_read_url(url, timeout).decode("utf-8"))
    if not isinstance(payload, dict) or not payload:
        raise ValueError(f"Invalid or empty symbol master: {url}")
    return payload


def _download_github_symbols(timeout: int = 20) -> dict[str, Any]:
    """Read the CSV asset attached to the public FNO-Stocks-list latest release."""
    release = json.loads(
        _read_url(GITHUB_RELEASE_API, timeout, "application/vnd.github+json").decode("utf-8")
    )
    assets = release.get("assets", [])
    asset = next(
        (
            item for item in assets
            if str(item.get("name", "")).lower().startswith("derivatives_symbols")
            and str(item.get("name", "")).lower().endswith(".csv")
        ),
        None,
    )
    if not asset or not asset.get("browser_download_url"):
        raise ValueError("Latest GitHub release has no derivatives symbols CSV asset")
    csv_text = _read_url(asset["browser_download_url"], timeout, "text/csv").decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(csv_text))
    symbols = set()
    for row in reader:
        raw = row.get("Symbol") or row.get("symbol")
        symbol = str(raw or "").strip().upper()
        if symbol and symbol != "SYMBOL" and re.fullmatch(r"[A-Z0-9_&-]+", symbol):
            symbols.add(symbol)
    if not symbols:
        raise ValueError("GitHub F&O CSV contained no usable stock symbols")
    return {
        "source": "MaheshTechnicals/FNO-Stocks-list GitHub release",
        "release_tag": release.get("tag_name"),
        "published_at": release.get("published_at"),
        "asset_name": asset.get("name"),
        "symbols": sorted(symbols),
    }


def _active(value: Any) -> bool:
    try:
        return int(value.get("tradeStatus", 0)) == 1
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
            "membership_sources": ["FYERS"],
            "mapping_status": "candidate_not_yahoo_verified",
        }
        for symbol in sorted(underlyings)
        if symbol in cash_by_symbol
    ]


def load_equity_fno_universe() -> dict[str, Any]:
    """Merge GitHub's public list and FYERS' active F&O/cash masters.

    Either source can be unavailable; scanning continues with the other source.
    If both fail, raise rather than returning an empty or misleading universe.
    """
    source_status: dict[str, Any] = {}
    merged: dict[str, dict[str, Any]] = {}

    try:
        github = _download_github_symbols()
        for source_symbol in github["symbols"]:
            yahoo_underlying = GITHUB_YAHOO_ALIASES.get(source_symbol, source_symbol)
            unresolved = "_" in source_symbol and source_symbol not in GITHUB_YAHOO_ALIASES
            canonical_symbol = yahoo_underlying if not unresolved else source_symbol
            merged[canonical_symbol] = {
                "symbol": canonical_symbol,
                "source_symbol": source_symbol,
                "yahoo_symbol_candidate": None if unresolved else f"{yahoo_underlying}.NS",
                "membership_sources": ["GitHub"],
                "mapping_status": "unresolved_github_sanitization" if unresolved else "candidate_not_yahoo_verified",
            }
        source_status["github"] = {
            "status": "ok",
            "source": github["source"],
            "release_tag": github.get("release_tag"),
            "published_at": github.get("published_at"),
            "asset_name": github.get("asset_name"),
            "count": len(github["symbols"]),
        }
    except Exception as exc:
        source_status["github"] = {"status": "error", "error": str(exc)}

    try:
        fo_master = _download_master(FYERS_FO_MASTER_URL)
        cm_master = _download_master(FYERS_CM_MASTER_URL)
        fyers_symbols = build_equity_fno_universe(fo_master, cm_master)
        if not fyers_symbols:
            raise ValueError("No active stock F&O underlyings matched the NSE cash EQ master")
        for item in fyers_symbols:
            symbol = item["symbol"]
            if symbol in merged:
                merged[symbol]["membership_sources"].append("FYERS")
                merged[symbol]["cash_master_ticker"] = item["cash_master_ticker"]
                merged[symbol]["yahoo_symbol_candidate"] = item["yahoo_symbol_candidate"]
                merged[symbol]["mapping_status"] = item["mapping_status"]
            else:
                merged[symbol] = item
        dates = sorted({
            str(item.get("lastUpdate"))
            for item in list(fo_master.values()) + list(cm_master.values())
            if isinstance(item, dict) and item.get("lastUpdate")
        })
        source_status["fyers"] = {
            "status": "ok",
            "source": "FYERS public NSE symbol masters",
            "master_last_update_dates": dates,
            "count": len(fyers_symbols),
        }
    except Exception as exc:
        source_status["fyers"] = {"status": "error", "error": str(exc)}

    if not merged:
        errors = "; ".join(
            f"{name}: {detail.get('error', 'unavailable')}"
            for name, detail in source_status.items()
        )
        raise ValueError(f"All public F&O universe sources failed ({errors})")

    symbols = []
    for symbol in sorted(merged):
        item = merged[symbol]
        item["membership_sources"] = sorted(set(item["membership_sources"]))
        symbols.append(item)

    return {
        "source": "Combined public GitHub + FYERS F&O universe",
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "count": len(symbols),
        "sources": source_status,
        "symbols": symbols,
        "note": (
            "The symbol universe is the union of the public GitHub release list and "
            "the FYERS active F&O/cash masters. GitHub may be updated monthly; FYERS "
            "master refreshes independently. Yahoo .NS tickers remain candidates only; "
            "signals require enough completed, fresh Yahoo candles."
        ),
    }
