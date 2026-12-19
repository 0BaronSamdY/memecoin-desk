#!/usr/bin/env python3
# Sprint 2 polish (stale/duplicate warnings) + additive Trading Brain UI (static page).
import os, sys, subprocess

def patch(path, old, new):
    if not os.path.exists(path):
        print("WARN missing:", path); return
    s = open(path, encoding="utf-8").read()
    if old not in s:
        print("skip (target absent/already fixed):", path); return
    open(path, "w", encoding="utf-8").write(s.replace(old, new, 1))
    print("patched:", path)

# 1) remove stale safety warning (Liquidity Agent now provides the estimate)
patch("agents/safety_agent.py",
      '        warnings.append("price_impact: not estimated yet (Liquidity Agent pending)")\n', '')
# 2) dedupe warnings in decision engine
patch("brain4/decision_engine.py",
      '        if raw.get("whale_activity") is None:\n            warns.append("whale_activity: INSUFFICIENT_DATA (no verified source)")\n',
      '        if raw.get("whale_activity") is None:\n            warns.append("whale_activity: INSUFFICIENT_DATA (no verified source)")\n        warns = list(dict.fromkeys(warns))\n')

HTML = '''<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Trading Brain v4 — Memecoin Desk</title>
<style>
:root{color-scheme:dark}
body{margin:0;font-family:system-ui,sans-serif;background:#0b0e14;color:#e6e6e6}
header{padding:14px 16px;background:#11151f;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px}
h1{font-size:18px;margin:0}
.badge{padding:3px 10px;border-radius:12px;font-size:12px;background:#1f6feb33;color:#79c0ff;border:1px solid #1f6feb}
main{padding:12px;max-width:900px;margin:0 auto}
.card{background:#11151f;border:1px solid #232a36;border-radius:10px;padding:12px;margin-bottom:12px}
.row{display:flex;gap:8px;flex-wrap:wrap}
.kv{flex:1;min-width:110px;background:#0b0e14;border-radius:8px;padding:8px}
.kv b{display:block;font-size:16px}
.kv span{font-size:11px;color:#8b949e}
input{width:100%;box-sizing:border-box;padding:10px;border-radius:8px;border:1px solid #232a36;background:#0b0e14;color:#e6e6e6}
button{padding:10px 14px;border-radius:8px;border:0;background:#1f6feb;color:#fff;font-weight:600;margin-top:8px}
button.ghost{background:#232a36}
.dec{border-left:4px solid #238636}
.dec.REJECT,.dec.INSUFFICIENT_DATA{border-left-color:#da3633}
.dec.WATCH{border-left-color:#d29922}
.muted{color:#8b949e;font-size:12px}
.err{color:#ff7b72}
pre{white-space:pre-wrap;word-break:break-word;font-size:12px}
a{color:#79c0ff}
</style>
</head>
<body>
<header>
  <h1>🧠 Trading Brain v4</h1>
  <span class="badge" id="mode">…</span>
</header>
<main>
  <div class="card" id="status"><span class="muted">Загрузка статуса… (войди в / сначала)</span></div>
  <div class="card">
    <b>Анализ токена (admin)</b>
    <input id="mint" placeholder="Solana mint address">
    <button id="go">Анализировать</button>
    <button class="ghost" id="refresh">Обновить историю</button>
    <div id="result"></div>
  </div>
  <div id="decisions"></div>
</main>
<script>
async function j(url, opt){
  var r = await fetch(url, opt);
  var ct = r.headers.get("content-type") || "";
  if (ct.indexOf("json") < 0) throw new Error("Нужен вход: открой / и залогинься, затем вернись сюда.");
  if (!r.ok){ var e={}; try{ e=await r.json(); }catch(_){} throw new Error(e.error || ("HTTP "+r.status)); }
  return r.json();
}
function esc(s){ return String(s==null?"":s).replace(/[&<>"]/g, function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;","\\"":"&quot;"}[c];}); }
function card(d){
  var cls = d.decision || "";
  return '<div class="card dec '+esc(cls)+'">'
    + '<b>'+esc(d.symbol||"?")+'</b> <span class="muted">'+esc((d.token_address||"").slice(0,8))+'…</span>'
    + '<div class="row" style="margin-top:8px">'
    + '<div class="kv"><b>'+esc(d.opportunity_score)+'</b><span>Opportunity ('+esc(d.opportunity_category)+')</span></div>'
    + '<div class="kv"><b>'+esc(d.risk_score)+'</b><span>Risk ('+esc(d.risk_level)+')</span></div>'
    + '<div class="kv"><b>'+esc(d.confidence)+'</b><span>Confidence</span></div>'
    + '<div class="kv"><b>'+esc(d.risk_gate)+'</b><span>Risk Gate</span></div>'
    + '</div>'
    + '<div style="margin-top:8px"><b>'+esc(d.decision)+'</b> <span class="muted">['+esc(d.trading_mode)+']</span></div>'
    + '<pre class="muted">'+esc(d.explanation)+'</pre>'
    + '</div>';
}
async function loadStatus(){
  try{
    var s = await j("/api/v4/system/status");
    document.getElementById("mode").textContent = s.trading_mode + (s.live_enabled ? " / LIVE" : " / LIVE off");
    document.getElementById("status").innerHTML = '<div class="row">'
      + '<div class="kv"><b>'+esc(s.version)+'</b><span>version</span></div>'
      + '<div class="kv"><b>'+s.agents.length+'</b><span>agents</span></div>'
      + '<div class="kv"><b>'+esc(s.trading_mode)+'</b><span>mode</span></div>'
      + '<div class="kv"><b>'+ (s.live_enabled?"ON":"OFF") +'</b><span>live</span></div></div>';
  }catch(e){ document.getElementById("status").innerHTML = '<span class="err">'+esc(e.message)+'</span> <a href="/">Войти</a>'; }
}
async function loadDecisions(){
  var box = document.getElementById("decisions");
  try{
    var d = await j("/api/v4/brain/decisions?limit=20");
    box.innerHTML = d.decisions.length ? d.decisions.slice().reverse().map(card).join("") : '<div class="card muted">Пока нет решений. Запусти анализ.</div>';
  }catch(e){ box.innerHTML = '<div class="card err">'+esc(e.message)+'</div>'; }
}
document.getElementById("go").onclick = async function(){
  var out = document.getElementById("result");
  out.innerHTML = '<span class="muted">Анализирую…</span>';
  try{
    var d = await j("/api/v4/brain/analyze", {method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({token_address: document.getElementById("mint").value.trim()})});
    out.innerHTML = card(d);
    loadDecisions();
  }catch(e){ out.innerHTML = '<span class="err">'+esc(e.message)+'</span>'; }
};
document.getElementById("refresh").onclick = loadDecisions;
loadStatus(); loadDecisions();
</script>
</body>
</html>
'''

UITEST = '''# Sprint 2 UI — additive static page checks (offline).
import os, subprocess, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
class TestBrainUi(unittest.TestCase):
    def test_page_exists_and_uses_api(self):
        p = os.path.join(ROOT, "static", "brain_v4.html")
        self.assertTrue(os.path.exists(p))
        s = open(p, encoding="utf-8").read()
        self.assertIn("/api/v4/brain/decisions", s)
        self.assertIn("/api/v4/system/status", s)
    def test_index_untouched(self):
        out = subprocess.run(["git", "diff", "--name-only", "HEAD", "--", "templates/index.html"],
                             cwd=ROOT, capture_output=True, text=True).stdout.strip()
        self.assertEqual(out, "")
if __name__ == "__main__":
    unittest.main()
'''

def main():
    if not os.path.isfile("app.py"):
        sys.exit("ERROR: run from repo root")
    os.makedirs("static", exist_ok=True)
    hp = "static/brain_v4.html"
    if os.path.exists(hp):
        print("skip existing:", hp)
    else:
        open(hp, "w", encoding="utf-8").write(HTML)
        print("created:", hp)
    tp = "tests/test_v4_ui.py"
    if os.path.exists(tp):
        print("skip existing:", tp)
    else:
        open(tp, "w", encoding="utf-8").write(UITEST)
        print("created:", tp)
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
