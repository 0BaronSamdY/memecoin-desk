#!/usr/bin/env python3
"""
Solana memecoin desk. PAPER TRADING ONLY (no wallet, no keys, no live mode).

Pipeline, hard handoffs, each stage only sees what the previous one passed:
Scout -> Filter -> Analyst -> Risk (stop set BEFORE entry) -> Executor (paper fill)
-> Risk (manages stop/trail every cycle) ; Logger records every event and every kill.

Setup:   pip install requests
Run:     python memecoin_desk.py            (leave it running overnight)
Morning: python memecoin_desk.py --report
Data:    DexScreener (pairs, volume, txns) + RugCheck (authorities, LP lock, holders). No API keys.
"""
import json, sys, time, traceback
import brain
import db
_RESTORED = False
from collections import Counter
from types import SimpleNamespace as NS
import requests
from notifier import notify_buy, notify_sell, notify_error

# ------------------------------ CONFIG ------------------------------
C = NS(
    age_min=30 * 60, age_max=72 * 3600, mcap_min=300_000, mcap_max=20_000_000,   # Scout
    liq_min=40_000, vol1h_min=50_000, top10_max=25.0, dev_max=3.0,               # Filter
    bundle_max=10.0, pump1h_max=80.0,
    lp_locked_min=90.0,        # ASSUMPTION: what "burned or locked" means in % of LP
    score_min=70,                                                                # Analyst
    equity=1000.0, max_pos_pct=8.0,                                              # Executor
    max_open=5,                # ASSUMPTION: cap on simultaneous positions
    stop_pct=6.0, arm_pct=12.0,                                                  # Risk
    trail_pct=6.0,             # ASSUMPTION: trail distance from peak once armed
    slip_pct=1.0,              # paper slippage each way (real memecoin slippage is worse)
    scan_every=90, rc_delay=2.5, max_eval=15, recheck=600, min_gap=300,
)
SMART_WALLETS = set()          # paste wallet addresses you trust; empty = component is skipped
W = dict(momentum=20, buyers=20, buy_sell=20, holder_growth=15, liq_mcap=15, smart=10)
LOG, STATE = "desk_log.jsonl", "paper_state.json"
DEX, RUG = "https://api.dexscreener.com", "https://api.rugcheck.xyz/v1"

# ------------------------------ RATE LIMITER + CACHE ------------------------------
class Limiter:
    """Глобальный троттлер запросов. Не даём превышать ~150 req/min (запас под лимит DexScreener 300)."""
    def __init__(self, min_interval=0.4):
        self.min_interval = min_interval
        self.last = 0.0

    def wait(self):
        dt = time.monotonic() - self.last
        if dt < self.min_interval:
            time.sleep(self.min_interval - dt)
        self.last = time.monotonic()

limiter = Limiter()
_cache = {}                 # url -> (data, timestamp)
CACHE_TTL = 60              # секунд жизни кэша
CACHE_CLEANUP_EVERY = 300   # чистить кэш раз в 5 минут
_last_cleanup = 0.0

# ------------------------------ helpers / LOGGER ------------------------------
def clamp(x):
    return max(0.0, min(1.0, x))

def log(event, **kw):  # Logger agent: append-only JSONL, every event
    with open(LOG, "a") as f:
        f.write(json.dumps({"ts": int(time.time()), "event": event, **kw}, default=str) + "\n")

def get(url, retries=5):
    """GET с retry + exponential backoff на 429 + кэш на CACHE_TTL секунд."""
    now = time.time()
    # Проверяем кэш
    if url in _cache:
        data, ts = _cache[url]
        if now - ts < CACHE_TTL:
            return data

    for attempt in range(retries):
        limiter.wait()
        try:
            r = requests.get(url, timeout=15)
        except requests.RequestException as e:
            log("error", where="get_request", url=url, err=str(e), attempt=attempt)
            time.sleep(2 ** attempt)
            continue

        if r.status_code == 429:
            ra = r.headers.get("Retry-After")
            wait = min(float(ra) if ra else 2 ** attempt, 60)
            log("rate_limited", url=url, wait=round(wait, 1), attempt=attempt)
            time.sleep(wait)
            continue

        r.raise_for_status()
        data = r.json()
        _cache[url] = (data, now)
        return data

    raise RuntimeError(f"rate limited after {retries} retries: {url}")

def _cleanup_cache():
    global _last_cleanup
    now = time.time()
    if now - _last_cleanup < CACHE_CLEANUP_EVERY:
        return
    for url in list(_cache.keys()):
        if now - _cache[url][1] > CACHE_TTL * 5:
            del _cache[url]
    _last_cleanup = now

def pairs_for(mints):
    out = []
    for i in range(0, len(mints), 30):
        try:
            batch = get(f"{DEX}/tokens/v1/solana/{','.join(mints[i:i + 30])}")
            out += batch
            # Пауза между батчами, но не после последнего
            if i + 30 < len(mints):
                time.sleep(0.5)
        except Exception as e:
            log("error", where="dex_pairs", err=str(e))
            time.sleep(0.3)
    return out

# ------------------------------ 1. SCOUT ------------------------------
def scout():
    mints = set()
    paths = ["/token-profiles/latest/v1", "/token-boosts/latest/v1"]

    for i, path in enumerate(paths):
        try:
            data = get(DEX + path)
            mints |= {x["tokenAddress"] for x in data if x.get("chainId") == "solana"}
            # Пауза между разными эндпоинтами
            if i < len(paths) - 1:
                time.sleep(1)
        except Exception as e:
            log("error", where="scout", err=str(e))
            time.sleep(1)

    best, now = {}, time.time()
    for p in pairs_for(list(mints)):
        mint = p.get("baseToken", {}).get("address")
        if p.get("chainId") != "solana" or mint not in mints or not p.get("pairCreatedAt"):
            continue
        age = now - p["pairCreatedAt"] / 1000
        mcap = p.get("marketCap") or p.get("fdv") or 0
        if not (C.age_min <= age <= C.age_max and C.mcap_min <= mcap <= C.mcap_max):
            continue
        liq = (p.get("liquidity") or {}).get("usd", 0)
        if mint not in best or liq > best[mint][1]:
            best[mint] = (p, liq)
    out = sorted((v for v in best.values()), key=lambda v: -v[1])
    log("scout", seen_tokens=len(mints), in_range=len(out))
    return [v[0] for v in out]

# ------------------------------ 2. FILTER ------------------------------
def rugcheck(mint):
    time.sleep(C.rc_delay)
    try:
        return get(f"{RUG}/tokens/{mint}/report")
    except Exception as e:
        log("error", where="rugcheck", mint=mint, err=str(e))
    return None

def filter_stage(p):
    """Returns (kill_reasons, detail, meta). meta is None if killed. Fails CLOSED on missing data."""
    liq = (p.get("liquidity") or {}).get("usd", 0)
    vol1h = (p.get("volume") or {}).get("h1", 0)
    pc1h = (p.get("priceChange") or {}).get("h1", 0)
    bad, d = [], dict(liq=liq, vol1h=vol1h, pc1h=pc1h)
    if liq < C.liq_min: bad.append("liq_low")
    if vol1h < C.vol1h_min: bad.append("vol1h_low")
    if pc1h > C.pump1h_max: bad.append("pumped_1h")
    if bad:                                  # cheap kills first: saves RugCheck calls
        return bad, d, None
    rc = rugcheck(p["baseToken"]["address"])
    if not rc or not ("token" in rc or "mintAuthority" in rc):
        return ["no_onchain_data"], d, None
    tok = rc.get("token") or {}
    if rc.get("mintAuthority") or tok.get("mintAuthority"): bad.append("mint_not_revoked")
    if rc.get("freezeAuthority") or tok.get("freezeAuthority"): bad.append("freeze_not_revoked")

    markets, pools, lp = rc.get("markets") or [], set(), None
    for m in markets:
        for k in ("pubkey", "liquidityA", "liquidityB", "liquidityAAccount", "liquidityBAccount"):
            if m.get(k):
                v = m[k]
                if isinstance(v, dict):
                    v = v.get("address", "")
                if v:
                    pools.add(v)
        if m.get("pubkey") == p["pairAddress"]:
            lp = (m.get("lp") or {}).get("lpLockedPct")
    d["lp_match"] = lp is not None
    if lp is None:                           # pair not matched: fall back to best market
        lp = max([(m.get("lp") or {}).get("lpLockedPct") or 0 for m in markets] or [0])
    if lp < C.lp_locked_min: bad.append("lp_not_locked")

    holders = sorted((h for h in rc.get("topHolders") or []
                      if h.get("address") not in pools and h.get("owner") not in pools),
                     key=lambda h: -float(h.get("pct") or 0))
    top10 = sum(float(h.get("pct") or 0) for h in holders[:10])
    creator = rc.get("creator")
    dev = next((float(h.get("pct") or 0) for h in holders if creator and h.get("owner") == creator), None)
    if dev is None:
        sup, bal = tok.get("supply"), rc.get("creatorBalance")
        dev = bal / sup * 100 if sup and bal else 0.0
    bundled = sum(float(h.get("pct") or 0) for h in holders if h.get("insider"))   # approximation
    rugs = rc.get("rugged") or any(
        "rug" in (r.get("name") or "").lower() and "creator" in (r.get("name") or "").lower()
        for r in rc.get("risks") or [])

    if top10 > C.top10_max: bad.append("top10_heavy")
    if dev > C.dev_max: bad.append("dev_holds_too_much")
    if rugs: bad.append("dev_rug_history")
    if bundled > C.bundle_max: bad.append("bundled_launch")

    d.update(lp=lp, top10=round(top10, 1), dev=round(dev, 1), bundled=round(bundled, 1))
    if bad:
        return bad, d, None
    return [], d, dict(holders=rc.get("totalHolders") or 0, owners={h.get("owner") for h in holders})

# ------------------------------ 3. ANALYST ------------------------------
def analyst(s, p, meta):
    """Score 0-100. Returns None until it has two holder snapshots (needed for holder growth)."""
    mint, now = p["baseToken"]["address"], time.time()
    snap = s["holders"].get(mint)
    if snap is None or now - snap[1] < C.min_gap:
        if snap is None:
            s["holders"][mint] = [int(meta["holders"] or 0), now]
        return None

    meta_holders = int(meta["holders"] or 0)
    snap_holders = int(snap[0] or 0)
    growth = (meta_holders - snap_holders) / max(snap_holders, 1) * 100 / ((now - snap[1]) / 3600)  # %/hour
    s["holders"][mint] = [meta_holders, now]

    pc, vol = p.get("priceChange") or {}, p.get("volume") or {}
    tx = (p.get("txns") or {}).get("h1") or {}
    buys, sells = tx.get("buys", 0), tx.get("sells", 0)
    accel = vol.get("h1", 0) / max(vol.get("h6", 0) / 6, 1)

    mcap = p.get("marketCap") or p.get("fdv") or 1
    liq = (p.get("liquidity") or {}).get("usd", 0)
    v = dict(
        momentum=0.4 * clamp(pc.get("h1", 0) / 40) + 0.3 * clamp(pc.get("m5", 0) / 5) + 0.3 * clamp((accel - 1) / 1.5),
        buyers=clamp(buys / 600),                    # PROXY: buy txn count, DexScreener has no unique-buyer field
        buy_sell=clamp((buys / max(sells, 1) - 1) / 0.6),
        holder_growth=clamp(growth / 15),
        liq_mcap=clamp((liq / mcap - 0.02) / 0.08),
    )
    if SMART_WALLETS:
        v["smart"] = clamp(len(SMART_WALLETS & meta["owners"]) / 3)
    score = 100 * sum(v[k] * W[k] for k in v) / sum(W[k] for k in v)   # skipped components drop out
    return round(score, 1), {k: round(x, 2) for k, x in v.items()}

# ------------------------------ 4+5. RISK (pre-trade) and EXECUTOR (paper) ------------------------------

def get_blacklist(s):
    """Возвращает множество символов, которые дали убыток >50%."""
    blacklist = set()
    for c in s.get("closed", []):
        if c.get("pct", 0) < -50:
            blacklist.add(c["symbol"])
    return blacklist

def equity(s):
    return s["cash"] + sum(x["qty"] * x["last"] for x in s["pos"].values())

def risk_plan(price):
    entry = price * (1 + C.slip_pct / 100)
    return entry, entry * (1 - C.stop_pct / 100)         # stop exists BEFORE the order is allowed

def executor(s, p, score):
    mint, sym = p["baseToken"]["address"], p["baseToken"]["symbol"]

    # SAFE PRICE CHECK
    price = float(p.get("priceUsd") or 0)
    if price <= 0:
        return log("skip", mint=mint, symbol=sym, why="invalid_or_missing_price")

    if mint in s["pos"] or len(s["pos"]) >= C.max_open:
        return log("skip", mint=mint, symbol=sym, why="already_open_or_max_open")
    
    # BLACKLIST CHECK: не покупаем токены с убытком >50% в истории
    blacklist = get_blacklist(s)
    if sym in blacklist:
        return log("skip", mint=mint, symbol=sym, why="blacklisted_after_loss")
    size = min(equity(s) * C.max_pos_pct / 100, s["cash"])               # hard 8% cap
    if size < 1:
        return log("skip", mint=mint, symbol=sym, why="no_cash")
    entry, stop = risk_plan(price)
    log("risk_approved", mint=mint, symbol=sym, entry=entry, stop=stop, size=size)
    size = round(max(1.0, min(size * brain.size_coef(), s["cash"], size)), 2)  # brain: адаптивный размер, не выше 8%
    s["cash"] -= size
    s["pos"][mint] = dict(symbol=sym, pair=p["pairAddress"], entry=entry, qty=size / entry, size=size,
                          stop=stop, peak=entry, last=entry, trail=False, opened=time.time(), score=score)
    log("fill", mode="PAPER", mint=mint, symbol=sym, entry=entry, size=size, stop=stop, score=score)
    fc = brain.forecast(score, size)
    s["pos"][mint]["fc"] = fc
    db.trade_open(mint=mint, symbol=sym, pair=p.get("pairAddress"), entry=entry, qty=size / entry, size=size, stop=stop, score=score, fc=fc)
    log("forecast", mint=mint, symbol=sym, score=score, p=fc["p"], ev_pct=fc["ev_pct"], ev_usd=fc["ev_usd"], conf=fc["conf"])
    try:
        from notifier import _send
        _send("🔮 %s: прогноз %s%.2f$ (p %d%%, EV %+.1f%%) · размер %.0f$" % (sym, "+" if fc["ev_usd"] >= 0 else "", fc["ev_usd"], round(fc["p"] * 100), fc["ev_pct"], size))
    except Exception:
        pass
    # Telegram: покупка
    try:
        notify_buy(sym, size/entry, entry, size)
    except Exception as e:
        print(f"TG buy error: {e}")

def risk_manage(s):
    if not s["pos"]:
        return
    px = {x["pairAddress"]: float(x.get("priceUsd") or 0) for x in pairs_for(list(s["pos"])) if x.get("priceUsd")}

    for mint, pos in list(s["pos"].items()):
        price = px.get(pos["pair"])
        if price is None or price <= 0:
            continue
        pos["last"], pos["peak"] = price, max(pos["peak"], price)
        if pos["peak"] >= pos["entry"] * (1 + C.arm_pct / 100):          # trail arms after +12%
            pos["trail"] = True
            pos["stop"] = max(pos["stop"], pos["peak"] * (1 - C.trail_pct / 100))
        if price <= pos["stop"]:
            fill = price * (1 - C.slip_pct / 100)
            pnl = pos["qty"] * fill - pos["size"]
            s["cash"] += pos["qty"] * fill
            s["closed"].append(dict(symbol=pos["symbol"], pnl=pnl, pct=pnl / pos["size"] * 100, trail=pos["trail"], fc=pos.get("fc")))
            brain.learn(dict(score=pos.get("score"), size=pos.get("size"), fc=pos.get("fc")), dict(pnl=pnl, pct=pnl / pos["size"] * 100, trail=pos["trail"]))
            db.trade_close(mint=mint, symbol=pos["symbol"], pnl=pnl, pct=pnl / pos["size"] * 100, trail=pos["trail"])
            log("learn", mint=mint, symbol=pos["symbol"], lessons=brain.lessons(), size_coef=round(brain.size_coef(), 2), pnl=round(pnl, 2))
            del s["pos"][mint]
            log("exit", mode="PAPER", mint=mint, symbol=pos["symbol"], pnl=round(pnl, 2),
                pct=round(pnl / pos["size"] * 100, 1), trailing=pos["trail"])
            # Telegram: продажа
            try:
                total_exit = pos["qty"] * fill
                pnl_pct = pnl / pos["size"] * 100
                notify_sell(pos["symbol"], pos["qty"], fill, total_exit, pnl, pnl_pct)
            except Exception as e:
                print(f"TG sell error: {e}")

# ------------------------------ LOOP ------------------------------
def cycle(s):
    global _RESTORED

    # Очистка старого кэша (раз в 5 минут)
    _cleanup_cache()

    if not _RESTORED:
        _RESTORED = True
        try:
            if db.available() and not s.get("closed") and not s.get("pos"):
                st = db.load_state()
                if st:
                    s["cash"], s["closed"], s["pos"] = st["cash"], st["closed"], st["pos"]
                import json as _json
                _json.dump(s, open("paper_state.json", "w"))
                with open("desk_log.jsonl", "w") as _f:
                    for _e in db.events_tail(200):
                        _f.write(_json.dumps(_e, default=str) + "\n")
                print("✅ Восстановлено из Postgres: закрытых", len(s["closed"]), ", открытых", len(s["pos"]))
        except Exception as _e:
            print("⚠️ restore из БД не удался:", _e)
    risk_manage(s)
    now, todo = time.time(), []
    for p in scout():
        if p["baseToken"]["address"] not in s["pos"] and now - s["seen"].get(p["baseToken"]["address"], 0) >= C.recheck:
            todo.append(p)
    for p in todo[:C.max_eval]:
        mint, sym = p["baseToken"]["address"], p["baseToken"]["symbol"]
        s["seen"][mint] = time.time()
        bad, d, meta = filter_stage(p)
        if bad:
            log("kill", stage="filter", mint=mint, symbol=sym, reasons=bad, detail=d)
            continue
        out = analyst(s, p, meta)
        if out is None:
            log("watch", mint=mint, symbol=sym, note="waiting for 2nd holder snapshot")
            continue
        score, comps = out
        if score < C.score_min:
            log("kill", stage="analyst", mint=mint, symbol=sym, reasons=[f"score_below_{C.score_min}"], score=score, comps=comps)
            continue
        log("pass", mint=mint, symbol=sym, score=score, comps=comps)
        executor(s, p, score)

def load():
    try:
        with open(STATE, "r") as f:
            return json.load(f)
    except Exception:
        return dict(cash=C.equity, pos={}, holders={}, closed=[], seen={})

def save(s):
    with open(STATE, "w") as f:
        json.dump(s, f)

def report():
    ev = []
    with open(LOG, "r") as f:
        for line in f:
            line = line.strip()
            if not line or not line.startswith("{"):
                continue
            try:
                ev.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    kills = Counter(r for e in ev if e["event"] == "kill" for r in e["reasons"])
    s = load()
    n, wins = len(s["closed"]), sum(c["pnl"] > 0 for c in s["closed"])
    print(f"Equity ${equity(s):.2f} (start ${C.equity:.2f}) | open {len(s['pos'])} | closed {n} | wins {wins}")
    print("Kills by reason:", dict(kills.most_common()))
    for c in s["closed"][-15:]:
        print(f"  {c['symbol']:<10} {c['pct']:+.1f}%  {'(trail)' if c['trail'] else ''}")

if __name__ == "__main__":
    if "--report" in sys.argv:
        report()
        sys.exit()
    state = load()
    print("PAPER desk running. Ctrl+C to stop. Log: desk_log.jsonl")
    try:
        while True:
            try:
                cycle(state)
                save(state)
            except Exception:
                log("error", where="cycle", err=traceback.format_exc()[-500:])
            time.sleep(C.scan_every)
    except KeyboardInterrupt:
        save(state)

# --- db sync: log wrapper ---
if db.available():
    _log0 = log

    def log(*a, **k):
        _log0(*a, **k)
        try:
            rec = dict(k)
            rec["event"] = a[0] if a else k.get("event")
            db.event(rec)
        except Exception:
            pass
