from __future__ import annotations

import os
from typing import Any

import pandas as pd
import yfinance as yf
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from app.universe import load_equity_fno_universe

load_dotenv()
app = FastAPI(title="VM VIRA ALGO API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=False,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["*"],
)
IST = "Asia/Kolkata"
INTERVAL = "5m"
CANDLE = pd.Timedelta(minutes=5)
MAX_CANDLE_AGE = pd.Timedelta(minutes=20)


def _symbols_from_env() -> list[str]:
    return [s.strip().upper() for s in os.getenv("VIRA_SYMBOLS", "").split(",") if s.strip()]


def _normalise_frame(frame: pd.DataFrame) -> pd.DataFrame:
    if frame is None or frame.empty:
        return pd.DataFrame()
    if isinstance(frame.columns, pd.MultiIndex):
        frame.columns = frame.columns.get_level_values(0)
    frame = frame.rename(columns=lambda c: str(c).strip().title())
    required = ["Open", "High", "Low", "Close", "Volume"]
    if any(c not in frame.columns for c in required):
        return pd.DataFrame()
    frame = frame[required].copy()
    idx = pd.DatetimeIndex(frame.index)
    if idx.tz is None:
        idx = idx.tz_localize("UTC")
    frame.index = idx.tz_convert(IST)
    frame = frame[~frame.index.duplicated(keep="last")].sort_index()
    frame = frame.apply(pd.to_numeric, errors="coerce").dropna()
    # Yahoo timestamps are candle-start times. Include only candles whose full
    # five-minute interval has elapsed; never use the currently forming candle.
    now = pd.Timestamp.now(tz=IST)
    return frame.loc[(frame.index + CANDLE) <= now]


def _indicators(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    close, high, low = out["Close"], out["High"], out["Low"]
    out["ema20"] = close.ewm(span=20, adjust=False, min_periods=20).mean()
    out["ema200"] = close.ewm(span=200, adjust=False, min_periods=200).mean()

    prev_close = close.shift(1)
    tr = pd.concat(
        [(high - low), (high - prev_close).abs(), (low - prev_close).abs()],
        axis=1,
    ).max(axis=1)
    up = high.diff()
    down = -low.diff()
    plus_dm = up.where((up > down) & (up > 0), 0.0)
    minus_dm = down.where((down > up) & (down > 0), 0.0)
    atr = tr.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    plus_di = 100 * plus_dm.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean() / atr
    minus_di = 100 * minus_dm.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean() / atr
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, float("nan"))
    out["atr14"] = atr
    out["plus_di"] = plus_di
    out["minus_di"] = minus_di
    out["adx14"] = dx.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    return out


def analyse_symbol(symbol: str, adx_min: float | None = None) -> dict[str, Any]:
    threshold = adx_min if adx_min is not None else float(os.getenv("VIRA_ADX_MIN", "25"))
    raw = yf.download(
        symbol, period="60d", interval=INTERVAL, auto_adjust=True,
        progress=False, threads=False,
    )
    candles = _normalise_frame(raw)
    if len(candles) < 220:
        raise ValueError(f"Insufficient completed 5-minute candles ({len(candles)}; need at least 220)")
    data = _indicators(candles).dropna()
    if len(data) < 2:
        raise ValueError("Insufficient indicator history")
    prev, last = data.iloc[-2], data.iloc[-1]
    age = pd.Timestamp.now(tz=IST) - last.name
    if age > MAX_CANDLE_AGE:
        raise ValueError(f"Latest completed candle is stale ({int(age.total_seconds() // 60)} minutes old)")
    bull_cross = prev.ema20 <= prev.ema200 and last.ema20 > last.ema200
    bear_cross = prev.ema20 >= prev.ema200 and last.ema20 < last.ema200
    direction = None
    if bull_cross and last.adx14 > threshold and last.plus_di > last.minus_di:
        direction = "BULLISH"
    elif bear_cross and last.adx14 > threshold and last.minus_di > last.plus_di:
        direction = "BEARISH"

    close, atr = float(last.Close), float(last.atr14)
    result: dict[str, Any] = {
        "symbol": symbol, "signal": direction or "NO_SIGNAL",
        "source": "Yahoo Finance", "timeframe": INTERVAL,
        "candle_time_ist": last.name.isoformat(),
        "close": round(close, 4), "ema20": round(float(last.ema20), 4),
        "ema200": round(float(last.ema200), 4), "adx14": round(float(last.adx14), 2),
        "plus_di": round(float(last.plus_di), 2), "minus_di": round(float(last.minus_di), 2),
        "atr14": round(atr, 4),
    }
    if direction == "BULLISH":
        result.update(entry_reference=round(close, 4), stop_reference=round(close - atr, 4),
                      target1_reference=round(close + 2 * atr, 4))
    elif direction == "BEARISH":
        result.update(entry_reference=round(close, 4), stop_reference=round(close + atr, 4),
                      target1_reference=round(close - 2 * atr, 4))
    return result


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "VM VIRA ALGO API", "mode": "research-only"}


@app.get("/universe")
def universe() -> dict[str, Any]:
    """Return the current stock F&O universe and unverified Yahoo ticker candidates."""
    try:
        return load_equity_fno_universe()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"F&O universe refresh failed: {exc}") from exc


@app.get("/scan")
def scan(symbols: list[str] | None = Query(default=None, max_length=500)) -> dict[str, Any]:
    universe_count = None
    universe_source = "explicit_symbols"
    mapping_errors: list[dict[str, str]] = []
    if symbols is not None:
        selected = [s.strip().upper() for s in symbols if s.strip()]
    elif _symbols_from_env():
        selected = _symbols_from_env()
        universe_source = "VIRA_SYMBOLS configuration"
    else:
        try:
            discovered = load_equity_fno_universe()
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"F&O universe refresh failed: {exc}") from exc
        selected = [
            item["yahoo_symbol_candidate"]
            for item in discovered["symbols"]
            if item.get("yahoo_symbol_candidate")
        ]
        mapping_errors = [
            {
                "symbol": item["symbol"],
                "error": "Yahoo ticker mapping unresolved; upstream GitHub symbol is sanitized.",
            }
            for item in discovered["symbols"]
            if not item.get("yahoo_symbol_candidate")
        ]
        universe_count = discovered["count"]
        universe_source = discovered["source"]
    if not selected and not mapping_errors:
        raise HTTPException(status_code=400, detail="No symbols available to scan")
    if len(selected) > 500:
        raise HTTPException(status_code=400, detail="Maximum 500 symbols per request")
    results, errors = [], []
    for symbol in dict.fromkeys(selected):
        try:
            results.append(analyse_symbol(symbol))
        except Exception as exc:
            errors.append({"symbol": symbol, "error": str(exc)})
    return {
        "source": "Yahoo Finance", "timeframe": INTERVAL,
        "generated_at_ist": pd.Timestamp.now(tz=IST).isoformat(),
        "universe_source": universe_source, "universe_count": universe_count,
        "attempted_count": len(dict.fromkeys(selected)),
        "verified_data_count": len(results), "error_count": len(errors) + len(mapping_errors),
        "mapping_error_count": len(mapping_errors),
        "results": results, "errors": errors + mapping_errors,
        "note": "Research references only; Yahoo data may be delayed or incomplete. No orders are placed.",
    }
