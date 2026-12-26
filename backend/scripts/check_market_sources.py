from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
import sys

import yfinance as yf

# Running from backend/scripts otherwise omits backend from sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.universe import load_equity_fno_universe


BATCH_SIZE = 25


def _extract_ticker_frame(batch_frame, ticker: str, batch_size: int):
    if batch_frame is None or batch_frame.empty:
        return None
    if not getattr(batch_frame.columns, "nlevels", 1) > 1:
        return batch_frame if batch_size == 1 else None
    for level in range(batch_frame.columns.nlevels):
        if ticker in batch_frame.columns.get_level_values(level):
            try:
                return batch_frame.xs(ticker, axis=1, level=level, drop_level=True)
            except (KeyError, ValueError):
                return None
    return None


def main() -> int:
    report = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "universe": {},
        "yahoo_results": [],
    }
    try:
        universe = load_equity_fno_universe()
    except Exception as exc:
        report["universe"] = {"status": "failed", "error": str(exc)}
        Path("source-validation.json").write_text(json.dumps(report, indent=2))
        print(json.dumps(report, indent=2))
        return 1

    symbols = universe["symbols"]
    candidates = [
        item["yahoo_symbol_candidate"]
        for item in symbols
        if item.get("yahoo_symbol_candidate")
    ]
    unresolved = [
        item["symbol"] for item in symbols
        if not item.get("yahoo_symbol_candidate")
    ]
    report["universe"] = {
        "status": "ok",
        "count": universe["count"],
        "sources": universe["sources"],
        "yahoo_candidate_count": len(candidates),
        "unresolved_mapping_count": len(unresolved),
        "unresolved_symbols": unresolved,
    }

    # Batch the complete candidate list to test real Yahoo ticker coverage,
    # rather than inferring coverage from a small hand-picked sample.
    for start in range(0, len(candidates), BATCH_SIZE):
        batch = candidates[start:start + BATCH_SIZE]
        try:
            downloaded = yf.download(
                tickers=batch,
                period="5d",
                interval="5m",
                auto_adjust=True,
                progress=False,
                threads=False,
                group_by="ticker",
                timeout=30,
            )
            batch_error = None
        except Exception as exc:
            downloaded = None
            batch_error = str(exc)

        for ticker in batch:
            item = {"ticker": ticker}
            if batch_error:
                item.update(status="error", error=batch_error)
            else:
                frame = _extract_ticker_frame(downloaded, ticker, len(batch))
                if frame is None or frame.empty:
                    item.update(status="no_data", error="Yahoo returned no 5-minute candles")
                else:
                    item.update(
                        status="ok",
                        rows=int(len(frame)),
                        last_candle=str(frame.index[-1]),
                    )
            report["yahoo_results"].append(item)

    verified = sum(item["status"] == "ok" for item in report["yahoo_results"])
    failed = len(report["yahoo_results"]) - verified
    report["yahoo_verified_count"] = verified
    report["yahoo_checked_count"] = len(report["yahoo_results"])
    report["yahoo_failed_count"] = failed
    report["yahoo_coverage_percent"] = (
        round(100 * verified / len(report["yahoo_results"]), 2)
        if report["yahoo_results"] else 0.0
    )
    Path("source-validation.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    return 0 if verified else 1


if __name__ == "__main__":
    raise SystemExit(main())
