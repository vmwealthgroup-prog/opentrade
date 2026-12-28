# VM VIRA ALGO — OpenTrade

Research-first market intelligence and signal-scanning platform for NSE F&O equities.

## Frontend dashboard

A Next.js + TypeScript + Tailwind dashboard is available in `frontend/`. It displays API status, F&O universe size, verified scan counts, bullish/bearish setups, reference entry/stop/target levels, and per-symbol data errors. It is research-only and does not place orders.

### Run the frontend (Windows PowerShell)

```powershell
cd frontend
Copy-Item .env.local.example .env.local
npm install
npm run dev
```

Open `http://localhost:3000`. Keep the backend running separately at `http://127.0.0.1:8010`.

### Run the backend (Windows PowerShell)

```powershell
cd backend
py -3.12 -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8010
```

The backend allows read-only GET/OPTIONS requests from the local frontend origins on port 3000.

## Current scope
- Yahoo Finance market-data adapter (indicative data; not an exchange/broker feed).
- Completed 5-minute candle processing; candles older than 20 minutes are rejected as stale.
- EMA 20 / EMA 200 crossover with ADX(14), +DI / -DI confirmation.
- ATR-based reference stop-loss and target levels.
- Research-only: this service does not place orders or connect to a broker.
- No fabricated signals: symbols with missing, stale, or insufficient candles return an explicit error.

## Run locally
Python 3.11+ is recommended.

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8010
```

Open `http://127.0.0.1:8010/health` or `http://127.0.0.1:8010/docs`.

Example scan:
```
GET /scan?symbols=RELIANCE.NS&symbols=HDFCBANK.NS
```

Leave `VIRA_SYMBOLS` blank to scan the merged public F&O universe. The API combines the latest CSV release from [MaheshTechnicals/FNO-Stocks-list](https://github.com/MaheshTechnicals/FNO-Stocks-list) with active stock underlyings joined from FYERS public NSE F&O and cash masters. It uses the union of both lists; if one source is unavailable, the other can still provide the universe. The `/scan` endpoint attempts each candidate Yahoo `.NS` ticker and reports successful fresh-data analyses separately from symbol/data errors. Set `VIRA_SYMBOLS` to a comma-separated list only for a manual override. The returned attempted/verified/error counts make partial coverage explicit; failed symbols are never silently treated as no-signal.

## Signal rules
A bullish signal requires a fresh EMA20 cross above EMA200 on completed 5-minute candles, ADX(14) above the configured threshold, and +DI above -DI. Bearish logic is the inverse. Entry is the latest completed candle close; stop and target references use ATR(14). These are analytical reference levels, not execution prices or recommendations.

## Data and risk notes
Yahoo Finance availability, symbol mapping, timestamps, and intraday history can vary. The scanner rejects a signal when its latest completed candle is more than 20 minutes old; this deliberately suppresses stale signals outside active market data periods. The API reports provider errors per symbol and does not infer missing prices. Validate any result independently before use. No order placement, live trading, profit guarantee, or investment advice is provided.

## Tests
```bash
pip install -r requirements-dev.txt
pytest -q
```


### Discover the current stock F&O universe

Start the API from the `backend` directory, then request:

```text
GET http://127.0.0.1:8010/universe
```

The endpoint joins active NSE F&O underlyings from the FYERS public symbol master with active NSE cash-equity (`-EQ`) entries. It returns candidate Yahoo Finance tickers (for example, `SYMBOL.NS`), the source master update dates, and an explicit `candidate_not_yahoo_verified` status. A candidate is not a verified Yahoo mapping: scan results are only reportable after Yahoo returns enough completed, fresh candles. If either master cannot be refreshed or the join is empty, the endpoint returns an error rather than a partial universe.

FYERS symbol-master files are a third-party instrument reference, not an NSE-hosted feed. Yahoo Finance data may be delayed or incomplete.
