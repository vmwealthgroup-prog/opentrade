"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

type Health = { status: string; service: string; mode: string };
type Signal = {
  symbol: string; signal: string; candle_time_ist: string; close: number;
  ema20: number; ema200: number; adx14: number; plus_di: number; minus_di: number;
  atr14: number; entry_reference?: number; stop_reference?: number; target1_reference?: number;
};
type ScanResponse = {
  source: string; timeframe: string; generated_at_ist: string;
  universe_source: string; universe_count: number | null; attempted_count: number;
  verified_data_count: number; error_count: number; mapping_error_count: number;
  results: Signal[]; errors: { symbol: string; error: string }[]; note: string;
};

const API = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8010").replace(/\/$/, "");
const fmt = (v?: number) => v == null ? "—" : v.toLocaleString("en-IN", { maximumFractionDigits: 2 });
const time = (v?: string) => v ? new Date(v).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" }) : "—";

export default function Home() {
  const [health, setHealth] = useState<Health | null>(null);
  const [apiError, setApiError] = useState("");
  const [symbol, setSymbol] = useState("");
  const [data, setData] = useState<ScanResponse | null>(null);
  const [universeCount, setUniverseCount] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const [healthLoading, setHealthLoading] = useState(true);
  const [showErrors, setShowErrors] = useState(false);

  const checkHealth = useCallback(async () => {
    setHealthLoading(true);
    try {
      const r = await fetch(`${API}/health`, { cache: "no-store" });
      if (!r.ok) throw new Error(`API returned HTTP ${r.status}`);
      setHealth(await r.json()); setApiError("");
    } catch (e) {
      setHealth(null); setApiError(e instanceof Error ? e.message : "Cannot reach API");
    } finally { setHealthLoading(false); }
  }, []);

  useEffect(() => {
    void checkHealth();
    fetch(`${API}/universe`, { cache: "no-store" })
      .then(r => r.ok ? r.json() : Promise.reject(new Error(`Universe HTTP ${r.status}`)))
      .then(d => setUniverseCount(typeof d.count === "number" ? d.count : null))
      .catch(() => setUniverseCount(null));
  }, [checkHealth]);

  const runScan = async () => {
    setLoading(true); setData(null); setApiError("");
    try {
      const q = symbol.trim() ? `?symbols=${encodeURIComponent(symbol.trim().toUpperCase().endsWith(".NS") ? symbol.trim().toUpperCase() : symbol.trim().toUpperCase() + ".NS")}` : "";
      const r = await fetch(`${API}/scan${q}`, { cache: "no-store" });
      const body = await r.json();
      if (!r.ok) throw new Error(body.detail || `Scan failed with HTTP ${r.status}`);
      setData(body);
    } catch (e) { setApiError(e instanceof Error ? e.message : "Scan failed"); }
    finally { setLoading(false); }
  };

  const bullish = useMemo(() => data?.results.filter(x => x.signal === "BULLISH") ?? [], [data]);
  const bearish = useMemo(() => data?.results.filter(x => x.signal === "BEARISH") ?? [], [data]);
  const noSignal = useMemo(() => data?.results.filter(x => x.signal === "NO_SIGNAL") ?? [], [data]);

  return (
    <main className="shell">
      <header className="topbar">
        <a className="brand" href="#"><span className="brand-mark">V</span><span>VM <b>VIRA ALGO</b><small>MARKET INTELLIGENCE</small></span></a>
        <div className="top-actions"><span className="market-label">NSE F&O · 5 MIN</span><span className={health?.status === "ok" ? "status online" : "status offline"}><i />{health?.status === "ok" ? "API CONNECTED" : healthLoading ? "CONNECTING" : "API OFFLINE"}</span></div>
      </header>

      <section className="hero">
        <div><div className="eyebrow">RESEARCH TERMINAL / INDIA</div><h1>Market <em>Scanner</em></h1><p>EMA crossover intelligence with ADX directional confirmation.</p></div>
        <div className="hero-note"><span className="pulse" /> RESEARCH MODE <small>Orders are not placed</small></div>
      </section>

      {apiError && <div className="alert"><strong>Connection / request issue</strong><span>{apiError}</span><button onClick={checkHealth}>Retry API</button></div>}

      <section className="metrics">
        <article className="metric"><span>API STATUS</span><strong className={health?.status === "ok" ? "green" : "muted"}>{health?.status === "ok" ? "ONLINE" : "—"}</strong><small>{health?.mode || "Waiting for backend"}</small></article>
        <article className="metric"><span>F&O UNIVERSE</span><strong>{universeCount ?? "—"}</strong><small>Candidate symbols from public masters</small></article>
        <article className="metric"><span>VERIFIED DATA</span><strong>{data ? data.verified_data_count : "—"}</strong><small>{data ? `of ${data.attempted_count} attempted` : "After scan"}</small></article>
        <article className="metric"><span>SCAN ERRORS</span><strong className={data?.error_count ? "red" : ""}>{data ? data.error_count : "—"}</strong><small>Missing / stale / unmapped data</small></article>
      </section>

      <section className="panel scan-panel">
        <div className="panel-heading"><div><div className="eyebrow">SIGNAL ENGINE</div><h2>Run market scan</h2></div><span className="tag">YAHOO FINANCE · INDICATIVE</span></div>
        <div className="scan-controls">
          <label className="symbol-input"><span>OPTIONAL SINGLE SYMBOL</span><input value={symbol} onChange={e => setSymbol(e.target.value)} onKeyDown={e => e.key === "Enter" && void runScan()} placeholder="e.g. RELIANCE or RELIANCE.NS" /></label>
          <button className="scan-button" onClick={() => void runScan()} disabled={loading || health?.status !== "ok"}>{loading ? <><span className="spinner" /> SCANNING…</> : "▶  SCAN F&O UNIVERSE"}</button>
        </div>
        <div className="rule-line"><span>STRATEGY</span> EMA 20 / EMA 200 crossover <b>+</b> ADX(14) above 25 <b>+</b> DI direction <span className="rule-right">COMPLETED 5-MIN CANDLES ONLY</span></div>
      </section>

      {data && <>
        <section className="result-summary"><div><div className="eyebrow">LATEST SCAN</div><h2>Signal overview</h2><p>Generated {time(data.generated_at_ist)} · {data.universe_source}</p></div><div className="summary-pills"><span className="bull-pill">{bullish.length} BULLISH</span><span className="bear-pill">{bearish.length} BEARISH</span><span className="neutral-pill">{noSignal.length} NO SIGNAL</span></div></section>
        <section className="signal-grid">
          <article className="signal-card bull-card"><div className="signal-title"><span className="dot green-dot" /> BULLISH SETUPS <b>{bullish.length}</b></div>{bullish.length ? bullish.map(x => <SignalRow key={x.symbol} item={x} />) : <p className="empty">No verified bullish crossover in this scan.</p>}</article>
          <article className="signal-card bear-card"><div className="signal-title"><span className="dot red-dot" /> BEARISH SETUPS <b>{bearish.length}</b></div>{bearish.length ? bearish.map(x => <SignalRow key={x.symbol} item={x} />) : <p className="empty">No verified bearish crossover in this scan.</p>}</article>
        </section>
        <section className="panel table-panel"><div className="panel-heading"><div><div className="eyebrow">DATA-VERIFIED RESULTS</div><h2>All analysed symbols</h2></div><span className="tag">{data.verified_data_count} VERIFIED</span></div><div className="table-wrap"><table><thead><tr><th>SYMBOL</th><th>SIGNAL</th><th>LAST CLOSE</th><th>ADX</th><th>+DI</th><th>−DI</th><th>CANDLE (IST)</th></tr></thead><tbody>{data.results.map(x => <tr key={x.symbol}><td className="symbol-cell">{x.symbol}</td><td><span className={x.signal === "BULLISH" ? "text-green" : x.signal === "BEARISH" ? "text-red" : "text-muted"}>{x.signal}</span></td><td>{fmt(x.close)}</td><td>{fmt(x.adx14)}</td><td>{fmt(x.plus_di)}</td><td>{fmt(x.minus_di)}</td><td>{time(x.candle_time_ist)}</td></tr>)}</tbody></table></div></section>
        {data.errors.length > 0 && <section className="panel errors-panel"><button className="error-toggle" onClick={() => setShowErrors(!showErrors)}>{showErrors ? "Hide" : "Show"} {data.errors.length} data / mapping errors <span>{showErrors ? "−" : "+"}</span></button>{showErrors && <div className="error-list">{data.errors.map((x,i) => <div key={x.symbol + i}><b>{x.symbol}</b><span>{x.error}</span></div>)}</div>}</section>}
        <p className="disclaimer">{data.note}</p>
      </>}

      {!data && <section className="empty-state"><div className="empty-icon">⌁</div><h2>Ready when you are</h2><p>Run the full F&O scan or enter one NSE symbol to inspect its latest verified 5-minute setup.</p></section>}
      <footer><span>© VM VIRA ALGO · RESEARCH TERMINAL</span><span>NOT SEBI REGISTERED · NOT INVESTMENT ADVICE · NO ORDER EXECUTION</span></footer>
    </main>
  );
}

function SignalRow({ item }: { item: Signal }) {
  return <div className="setup-row"><div><strong>{item.symbol}</strong><small>ADX {fmt(item.adx14)} · Close {fmt(item.close)}</small></div><div className="levels"><span>ENTRY <b>{fmt(item.entry_reference)}</b></span><span>STOP <b>{fmt(item.stop_reference)}</b></span><span>T1 <b>{fmt(item.target1_reference)}</b></span></div></div>;
}