from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
import sys

import yfinance as yf

# Running from backend/scripts otherwise omits backend from sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.universe import load_equity_fno_universe


def main() -> int:
    report = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "universe": {},
        "yahoo_sample": [],
    }
    try:
        universe = load_equity_fno_universe()
    except Exception as exc:
        report["universe"] = {"status": "failed", "error": str(exc)}
        Path("source-validation.json").write_text(json.dumps(report, indent=2))
        print(json.dumps(report, indent=2))
        return 1

    report["universe"] = {
        "status": "ok",
        "count": universe["count"],
        "sources": universe["sources"],
    }
    candidates = [
        item["yahoo_symbol_candidate"]
        for item in universe["symbols"]
        if item.get("yahoo_symbol_candidate")
    ]
    # Sample the first ten names deterministically, including common special
    # tickers when they are present. This is a health check, not full coverage.
    preferred = ["RELIANCE.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS",
                 "TCS.NS", "BAJAJ-AUTO.NS", "M&M.NS", "NAM-INDIA.NS"]
    sample = [ticker for ticker in preferred if ticker in candidates]
    sample.extend(ticker for ticker in candidates if ticker not in sample)
    sample = sample[:10]

    for ticker in sample:
        item = {"ticker": ticker}
        try:
            frame = yf.download(
                ticker, period="5d", interval="5m", auto_adjust=True,
                progress=False, threads=False, timeout=20,
            )
            if frame is None or frame.empty:
                item.update(status="no_data", error="Yahoo returned no 5-minute candles")
            else:
                item.update(
                    status="ok",
                    rows=int(len(frame)),
                    last_candle=str(frame.index[-1]),
                )
        except Exception as exc:
            item.update(status="error", error=str(exc))
        report["yahoo_sample"].append(item)

    report["yahoo_sample_verified"] = sum(
        item["status"] == "ok" for item in report["yahoo_sample"]
    )
    report["yahoo_sample_count"] = len(report["yahoo_sample"])
    Path("source-validation.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    return 0 if report["yahoo_sample_verified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
