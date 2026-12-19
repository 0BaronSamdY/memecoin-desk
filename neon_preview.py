#!/usr/bin/env python3
# Concept 1 (Neon Aurora) preview page at a SEPARATE path. Working page untouched.
import os, sys, subprocess

HTML = r'''<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#07060f">
<title>Trading Brain v4 · Neon Aurora</title>
<style>
:root{--bg:#07060f;--srf:rgba(20,17,48,.66);--srf2:rgba(13,11,32,.8);--ln:#2b2660;--ln2:#3a3380;
--p:#9945ff;--g:#14f195;--b:#00c2ff;--m:#ff2e88;--a:#ffb020;--ok:#14f195;--warn:#ffb020;--bad:#ff4d6d;--mut:#8b93a7;
--txt:#eef0ff;--txt2:#b9bed8;--txt3:#7d84a3;--mono:ui-monospace,Menlo,Consolas,monospace;--sans:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
*{box-sizing:border-box;scrollbar-width:thin;scrollbar-color:var(--p) var(--bg)}
*::-webkit-scrollbar{width:9px}*::-webkit-scrollbar-track{background:var(--bg)}
*::-webkit-scrollbar-thumb{background:linear-gradient(var(--p),var(--b));border-radius:8px}
html,body{margin:0}
body{background:var(--bg);color:var(--txt);font-family:var(--sans);-webkit-font-smoothing:antialiased;overflow-x:hidden}
::selection{background:var(--p);color:#fff}
.bg{position:fixed;inset:0;z-index:-3;background:radial-gradient(1100px 640px at 10% -8%,#241052,transparent 60%),radial-gradient(900px 560px at 96% 2%,#062a33,transparent 55%),radial-gradient(860px 640px at 50% 112%,#2a0a3a,transparent 60%),linear-gradient(180deg,var(--bg),#0d0a1e)}
.aur{position:fixed;inset:-18%;z-index:-2;filter:blur(64px);opacity:.5;pointer-events:none}
.aur i{position:absolute;border-radius:50%;mix-blend-mode:screen;animation:drift 24s ease-in-out infinite alternate}
.aur i:nth-child(1){width:44vw;height:44vw;left:-6%;top:-8%;background:radial-gradient(circle,var(--p),transparent 65%)}
.aur i:nth-child(2){width:38vw;height:38vw;right:-8%;top:8%;background:radial-gradient(circle,var(--g),transparent 65%);animation-delay:-7s}
.aur i:nth-child(3){width:34vw;height:34vw;left:26%;bottom:-14%;background:radial-gradient(circle,var(--b),transparent 65%);animation-delay:-14s}
.aur i:nth-child(4){width:24vw;height:24vw;right:20%;bottom:10%;background:radial-gradient(circle,var(--m),transparent 65%);animation-delay:-3s;opacity:.55}
@keyframes drift{0%{transform:translate3d(0,0,0) scale(1)}50%{transform:translate3d(4%,6%,0) scale(1.1)}100%{transform:translate3d(-5%,-4%,0) scale(.95)}}
.grain{position:fixed;inset:0;z-index:-1;pointer-events:none;opacity:.05;background-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='140' height='140'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='2'/></filter><rect width='140' height='140' filter='url(%23n)'/></svg>")}
header{position:sticky;top:0;z-index:50;backdrop-filter:blur(16px) saturate(1.3);background:linear-gradient(180deg,rgba(9,7,20,.92),rgba(9,7,20,.7));border-bottom:1px solid var(--ln)}
.hw{max-width:1120px;margin:0 auto;padding:12px 16px;display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:10px;font-weight:800;font-size:18px;letter-spacing:-.02em}
.brand small{display:block;font-size:10px;font-weight:700;color:var(--txt3);letter-spacing:.18em;text-transform:uppercase}
.sp{flex:1}
.pill{display:inline-flex;align-items:center;gap:7px;padding:6px 12px;border-radius:999px;font-size:12px;font-weight:700;border:1px solid rgba(0,194,255,.5);color:#9fe4ff;background:rgba(0,194,255,.09);white-space:nowrap}
.pill .dot{width:8px;height:8px;border-radius:50%;background:var(--ok);box-shadow:0 0 10px var(--ok);animation:pu 2s infinite}
.pill.off{border-color:var(--ln2);color:var(--txt2);background:rgba(20,18,48,.7)}
.pill.off .dot{background:var(--bad);box-shadow:0 0 10px var(--bad);animation:none}
@keyframes pu{0%,100%{opacity:1}50%{opacity:.35}}
main{max-width:1120px;margin:0 auto;padding:18px 16px 80px}
section{margin-bottom:18px;animation:rise .6s cubic-bezier(.2,.8,.2,1) both}
section:nth-of-type(2){animation-delay:.06s}section:nth-of-type(3){animation-delay:.12s}section:nth-of-type(4){animation-delay:.18s}section:nth-of-type(5){animation-delay:.24s}
@keyframes rise{from{opacity:0;transform:translateY(16px)}to{opacity:1;transform:none}}
.card{background:linear-gradient(160deg,var(--srf),var(--srf2));border:1px solid var(--ln);border-radius:16px;box-shadow:0 18px 50px -18px rgba(0,0,0,.85);position:relative;overflow:hidden}
.card::before{content:"";position:absolute;inset:0 0 auto 0;height:1px;background:linear-gradient(90deg,transparent,var(--p),var(--g),transparent);opacity:.7}
.pad{padding:16px}
h2{font-size:12px;letter-spacing:.16em;text-transform:uppercase;color:var(--txt3);margin:0 0 12px;font-weight:800;display:flex;align-items:center;gap:8px}
h2::after{content:"";flex:1;height:1px;background:linear-gradient(90deg,var(--ln2),transparent)}
.banner{display:none;margin:0 0 14px;padding:12px 14px;border-radius:12px;font-size:13px;font-weight:600;border:1px solid rgba(255,176,32,.5);background:rgba(255,176,32,.1);color:#ffd88a}
.banner.show{display:block}.banner.err{border-color:rgba(255,77,109,.5);background:rgba(255,77,109,.1);color:#ffb3c0}
.banner a{color:#fff}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:12px}
.stat{padding:14px;border-radius:14px;border:1px solid var(--ln);background:rgba(7,6,15,.55);position:relative;overflow:hidden}
.stat b{display:block;font-family:var(--mono);font-size:23px;font-weight:800;background:linear-gradient(120deg,#fff,var(--g));-webkit-background-clip:text;background-clip:text;color:transparent}
.stat span{font-size:10px;color:var(--txt3);text-transform:uppercase;letter-spacing:.12em;font-weight:800}
.stat i{position:absolute;right:-14px;top:-14px;width:60px;height:60px;border-radius:50%;filter:blur(18px);opacity:.5}
.agents{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px}
.agent{padding:13px;border-radius:14px;border:1px solid var(--ln);background:rgba(7,6,15,.55);cursor:pointer;transition:.18s}
.agent:hover{transform:translateY(-3px);border-color:var(--p);box-shadow:0 12px 28px -14px rgba(153,69,255,.8)}
.agent .top{display:flex;align-items:center;gap:9px;margin-bottom:8px}
.ring{width:12px;height:12px;border-radius:50%;flex:none;position:relative}
.ring::after{content:"";position:absolute;inset:-4px;border-radius:50%;border:1px solid currentColor;opacity:.45}
.agent b{font-size:13px;text-transform:capitalize}
.agent .st{font-size:10px;font-weight:800;letter-spacing:.08em;padding:3px 7px;border-radius:6px;display:inline-block}
.agent .meta{font-size:10px;color:var(--txt3);margin-top:7px;font-family:var(--mono)}
.st.OK{background:rgba(20,241,149,.14);color:var(--ok)}.st.INSUFFICIENT_DATA{background:rgba(139,147,167,.16);color:#aab2c8}.st.ERROR{background:rgba(255,77,109,.16);color:var(--bad)}.st.IDLE{background:rgba(110,168,254,.14);color:#6ea8fe}
.gauges{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.gauge{text-align:center}
.gauge svg{width:100%;max-width:120px;height:auto;filter:drop-shadow(0 0 12px rgba(20,241,149,.25))}
.gauge .l{font-size:10px;letter-spacing:.12em;text-transform:uppercase;color:var(--txt3);font-weight:800;margin-top:4px}
svg.chart{width:100%;height:auto;display:block;overflow:visible}
.legend{display:flex;gap:12px;flex-wrap:wrap;margin-top:10px;font-size:11px;color:var(--txt2)}
.legend span{display:inline-flex;align-items:center;gap:6px}.legend i{width:10px;height:10px;border-radius:3px}
.deck{display:grid;grid-template-columns:1fr;gap:14px}
@media(min-width:860px){.deck{grid-template-columns:1.3fr 1fr}}
input[type=text],select{width:100%;padding:13px 14px;border-radius:12px;border:1px solid var(--ln2);background:rgba(7,6,15,.75);color:var(--txt);font-family:var(--mono);font-size:14px;outline:none;transition:.18s}
input[type=text]:focus,select:focus{border-color:var(--g);box-shadow:0 0 0 3px rgba(20,241,149,.15)}
.btn{padding:13px 20px;border-radius:12px;border:0;cursor:pointer;font-weight:800;font-size:14px;color:#04120b;background:linear-gradient(120deg,var(--g),#7cffcb 45%,var(--b));box-shadow:0 10px 26px -10px rgba(20,241,149,.7);transition:.18s}
.btn:hover{transform:translateY(-2px)}.btn:active{transform:scale(.97)}.btn[disabled]{opacity:.55;cursor:wait}
.btn.ghost{background:rgba(30,26,68,.9);color:var(--txt2);border:1px solid var(--ln2);box-shadow:none}
.chips{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}
.chip{padding:7px 12px;border-radius:999px;border:1px solid var(--ln2);background:rgba(7,6,15,.6);color:var(--txt2);font-size:12px;font-weight:700;cursor:pointer;font-family:var(--mono)}
.chip:hover{border-color:var(--g);color:var(--g)}
.controls{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;align-items:end}
.ctl label{display:block;font-size:10px;letter-spacing:.12em;text-transform:uppercase;color:var(--txt3);font-weight:800;margin-bottom:6px}
input[type=range]{width:100%;appearance:none;height:6px;border-radius:6px;background:linear-gradient(90deg,var(--p),var(--g));outline:none}
input[type=range]::-webkit-slider-thumb{appearance:none;width:20px;height:20px;border-radius:50%;background:#fff;border:3px solid var(--p);box-shadow:0 0 12px rgba(153,69,255,.8);cursor:pointer}
.declist{display:grid;gap:12px}
.dec{padding:15px;border-radius:16px;border:1px solid var(--ln);cursor:pointer;transition:.2s;background:linear-gradient(150deg,rgba(24,21,56,.8),rgba(13,11,32,.9));position:relative;overflow:hidden}
.dec::before{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;background:var(--dc,var(--mut));box-shadow:0 0 14px var(--dc,var(--mut))}
.dec:hover{transform:translateY(-3px);border-color:var(--ln2)}
.dec .head{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:11px}
.dec .sym{font-size:17px;font-weight:800}.dec .addr{font-family:var(--mono);font-size:11px;color:var(--txt3)}
.dec .time{margin-left:auto;font-size:11px;color:var(--txt3);font-family:var(--mono)}
.tag{padding:4px 10px;border-radius:8px;font-size:11px;font-weight:900;letter-spacing:.05em}
.meters{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:10px;margin-bottom:10px}
.meter{background:rgba(7,6,15,.6);border-radius:10px;padding:9px 10px}
.meter .lab{font-size:10px;color:var(--txt3);text-transform:uppercase;letter-spacing:.1em;font-weight:800}
.meter .val{font-family:var(--mono);font-size:16px;font-weight:800}
.bar{height:6px;border-radius:6px;background:rgba(255,255,255,.07);overflow:hidden;margin-top:6px}
.bar i{display:block;height:100%;border-radius:6px;transition:width .8s cubic-bezier(.2,.8,.2,1)}
.dec .expl{font-size:12px;color:var(--txt2);line-height:1.55;margin:0}
.mini{font-size:10px;font-weight:800;padding:3px 8px;border-radius:6px;border:1px solid var(--ln2);color:var(--txt2)}
.demoTag{background:rgba(255,176,32,.16);color:var(--warn);border-color:rgba(255,176,32,.5)}
.empty{padding:30px 16px;text-align:center;color:var(--txt3)}
.empty b{display:block;color:var(--txt2);font-size:15px;margin-bottom:6px}
.scrim{position:fixed;inset:0;background:rgba(4,3,10,.7);backdrop-filter:blur(4px);z-index:80;opacity:0;pointer-events:none;transition:.25s}
.scrim.open{opacity:1;pointer-events:auto}
.drawer{position:fixed;top:0;right:0;bottom:0;width:min(520px,100%);z-index:90;transform:translateX(102%);transition:transform .32s cubic-bezier(.2,.8,.2,1);background:linear-gradient(180deg,#141130,#0b0920);border-left:1px solid var(--ln2);display:flex;flex-direction:column}
.drawer.open{transform:none}
.dhead{padding:16px;border-bottom:1px solid var(--ln);display:flex;align-items:center;gap:10px}
.dbody{padding:16px;overflow-y:auto;flex:1}
.acc{border:1px solid var(--ln);border-radius:12px;margin-bottom:9px;overflow:hidden}
.acc summary{padding:11px 13px;cursor:pointer;display:flex;align-items:center;gap:9px;font-weight:700;font-size:13px;list-style:none;background:rgba(7,6,15,.5)}
.acc summary::-webkit-details-marker{display:none}
.acc .in{padding:12px 13px;font-size:12px;color:var(--txt2);border-top:1px solid var(--ln)}
.kvrow{display:flex;justify-content:space-between;gap:10px;padding:5px 0;border-bottom:1px dashed rgba(255,255,255,.06);font-family:var(--mono);font-size:11px}
.kvrow span:first-child{color:var(--txt3)}
.warnlist{margin:0;padding-left:16px;font-size:12px;color:#ffd88a;line-height:1.7}
pre.json{background:rgba(7,6,15,.8);border:1px solid var(--ln);border-radius:10px;padding:12px;font-size:11px;overflow:auto;max-height:240px;color:#a8ffd9;font-family:var(--mono)}
.toasts{position:fixed;left:50%;bottom:20px;transform:translateX(-50%);z-index:120;display:flex;flex-direction:column;gap:9px;width:min(440px,calc(100% - 24px))}
.toast{padding:13px 15px;border-radius:12px;border:1px solid var(--ln2);background:rgba(20,17,48,.96);backdrop-filter:blur(10px);font-size:13px;font-weight:600;box-shadow:0 18px 40px -16px #000;animation:tin .3s}
.toast.ok{border-color:rgba(20,241,149,.5)}.toast.err{border-color:rgba(255,77,109,.5)}
@keyframes tin{from{opacity:0;transform:translateY(16px)}to{opacity:1;transform:none}}
.iconbtn{width:36px;height:36px;border-radius:11px;border:1px solid var(--ln2);background:rgba(24,21,56,.8);color:var(--txt2);display:grid;place-items:center;cursor:pointer}
footer{max-width:1120px;margin:0 auto;padding:0 16px 40px;color:var(--txt3);font-size:11px;line-height:1.7}
.spin{width:16px;height:16px;border:2px solid rgba(255,255,255,.25);border-top-color:#04120b;border-radius:50%;display:inline-block;animation:sp .7s linear infinite;vertical-align:-3px;margin-right:8px}
@keyframes sp{to{transform:rotate(360deg)}}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
@media(max-width:520px){.brand{font-size:16px}.stat b{font-size:20px}}
</style>
</head>
<body>
<div class="bg"></div><div class="aur"><i></i><i></i><i></i><i></i></div><div class="grain"></div>
<header><div class="hw">
  <div class="brand"><svg width="30" height="30" viewBox="0 0 32 32" fill="none"><defs><linearGradient id="lg" x1="0" y1="0" x2="32" y2="32"><stop stop-color="#9945ff"/><stop offset="1" stop-color="#14f195"/></linearGradient></defs><path d="M6 21h16l4-4H10l-4 4Zm0-8h16l4-4H10L6 13Zm20-8H10L6 9h16l4-4Z" fill="url(#lg)"/><circle cx="26" cy="24" r="3.4" fill="#00c2ff"/></svg><div>Trading Brain<small>Neon Aurora · v4</small></div></div>
  <div class="sp"></div>
  <span class="pill" id="modePill"><span class="dot"></span><span id="modeTxt">…</span></span>
  <span class="pill off" id="connPill"><span class="dot"></span><span id="connTxt">offline</span></span>
  <button class="iconbtn" id="btnRefresh" aria-label="Обновить"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M21 12a9 9 0 1 1-2.6-6.4M21 3v6h-6"/></svg></button>
</div></header>
<main>
  <div class="banner" id="banner"></div>
  <section class="card pad"><h2>Command Deck</h2><div class="deck">
    <div><div style="display:flex;gap:10px;flex-wrap:wrap"><input type="text" id="mint" placeholder="Solana mint address…" spellcheck="false"><button class="btn" id="btnAnalyze">Анализировать</button></div><div class="chips" id="quick"></div></div>
    <div id="result"><div class="empty"><b>Готов к анализу</b>Режим SHADOW — сигналы не исполняются.</div></div>
  </div></section>
  <section><div class="stats" id="stats"></div></section>
  <section class="card pad"><h2>Agent Constellation</h2><div class="agents" id="agents"></div></section>
  <section class="card pad"><h2>Latest decision · gauges</h2><div class="gauges" id="gauges"></div><div id="gtitle" style="text-align:center;margin-top:8px;font-size:12px;color:var(--txt3)"></div></section>
  <section class="card pad"><h2>Opportunity timeline</h2><div id="timeline"></div></section>
  <section class="card pad"><h2>Фильтры</h2><div class="controls">
    <div class="ctl" style="grid-column:1/-1"><label>Поиск</label><input type="text" id="fSearch" placeholder="символ / адрес / решение"></div>
    <div class="ctl"><label>Решение</label><select id="fStatus"><option value="">Все</option><option>STRONG_BUY_CANDIDATE</option><option>BUY_CANDIDATE</option><option>WATCH</option><option>HOLD</option><option>SELL_CANDIDATE</option><option>REJECT</option><option>INSUFFICIENT_DATA</option></select></div>
    <div class="ctl"><label>Risk Gate</label><select id="fGate"><option value="">Все</option><option>PASS</option><option>BLOCK</option><option>INSUFFICIENT_DATA</option></select></div>
    <div class="ctl"><label>Сортировка</label><select id="fSort"><option value="time">Новые</option><option value="opp">Opportunity ↓</option><option value="risk">Risk ↓</option><option value="conf">Confidence ↓</option></select></div>
    <div class="ctl"><label>Min Opp: <span id="minVal">0</span></label><input type="range" id="fMin" min="0" max="100" value="0"></div>
  </div></section>
  <section><h2 style="padding:0 2px">Decision Log · <span id="decCount">0</span></h2><div class="declist" id="decisions"></div></section>
</main>
<footer>Аналитические статусы — не финансовые рекомендации. Режим SHADOW: решения не исполняются, LIVE заблокирован. Данные: DexScreener · RugCheck; отсутствующие помечаются INSUFFICIENT_DATA.</footer>
<div class="scrim" id="scrim"></div>
<aside class="drawer" id="drawer" aria-hidden="true"><div class="dhead"><b id="dTitle" style="flex:1">Decision</b><button class="iconbtn" id="dClose" aria-label="Закрыть">✕</button></div><div class="dbody" id="dBody"></div></aside>
<div class="toasts" id="toasts"></div>
<script>
(function(){"use strict";
var $=function(i){return document.getElementById(i);};
var DC={STRONG_BUY_CANDIDATE:"#14f195",BUY_CANDIDATE:"#3ddc97",WATCH:"#ffb020",HOLD:"#6ea8fe",SELL_CANDIDATE:"#ff2e88",REJECT:"#ff4d6d",INSUFFICIENT_DATA:"#8b93a7"};
var RC={LOW:"#14f195",MEDIUM:"#ffb020",HIGH:"#ff7a45",CRITICAL:"#ff4d6d"};
var SRC={scanner:"dexscreener",safety:"rugcheck",market:"dexscreener·SOL",momentum:"derived",liquidity:"AMM est.",whale:"нет источника",strategy:"brain.json",portfolio:"paper_state"};
var QUICK=[["BONK","DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"],["WIF","EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm"],["POPCAT","7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr"]];
var S={decisions:[],status:null,connected:false,demo:false,cfg:{search:"",status:"",gate:"",sort:"time",min:0},cur:null};
function esc(s){return String(s==null?"":s).replace(/[&<>"']/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];});}
function num(v,d){return(v==null||isNaN(v))?d:Number(v);}
function fmtT(ts){var d=new Date((ts||0)*1000);return d.toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"})+" · "+d.toLocaleDateString([],{day:"2-digit",month:"2-digit"});}
function toast(m,k){var t=document.createElement("div");t.className="toast "+(k||"");t.textContent=m;$("toasts").appendChild(t);setTimeout(function(){t.style.opacity="0";t.style.transition="opacity .3s";setTimeout(function(){t.remove();},320);},3200);}
function banner(m,k){var b=$("banner");if(!m){b.className="banner";b.innerHTML="";return;}b.className="banner show"+(k?" "+k:"");b.innerHTML=m;}
function api(u,o){return fetch(u,o).then(function(r){var ct=r.headers.get("content-type")||"";if(ct.indexOf("json")<0)throw new Error("Нужен вход: открой / и залогинься.");return r.json().then(function(j){if(!r.ok)throw new Error(j.error||("HTTP "+r.status));return j;});});}
function demo(){var now=Date.now()/1000,o=[],T=[["BONK","DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",74.8,0,"LOW","PASS","BUY_CANDIDATE","SIDEWAYS"],["WIF","EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm",81.2,10,"LOW","PASS","STRONG_BUY_CANDIDATE","UPTREND"],["POPCAT","7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr",52.4,30,"MEDIUM","PASS","WATCH","SIDEWAYS"],["RUGX","Hh1pQmV9cRk8sT4uWxYzA3bC6dE9fG2hJ5kL8mN1pQ4r",22.1,85,"CRITICAL","BLOCK","REJECT","DOWNTREND"]];
for(var i=0;i<T.length;i++){var t=T[i];o.push({decision_id:"demo-"+i,token_address:t[1],symbol:t[0],timestamp:now-i*900,opportunity_score:t[2],opportunity_category:t[2]>=75?"HIGH":t[2]>=60?"GOOD":"MODERATE",risk_score:t[3],risk_level:t[4],confidence:.86-i*.05,market_condition:t[7],decision:t[6],risk_gate:t[5],trading_mode:"DEMO",strategy_version:"demo",weights_version:"v4.0.1",data_quality:1,data_freshness_sec:1.2,explanation:"Opportunity "+t[2]+", gate="+t[5]+". Final: "+t[6]+". Mode DEMO — signal NOT executed.",warnings:["whale_activity: INSUFFICIENT_DATA (no verified source)"],agent_findings:[{agent:"scanner",status:"OK",duration_ms:200,scores:{},findings:[],warnings:[],sources:[]},{agent:"safety",status:"OK",duration_ms:300,scores:{mint_enabled:t[5]==="BLOCK"},findings:[],warnings:[],sources:[]},{agent:"whale",status:"INSUFFICIENT_DATA",duration_ms:0,scores:{},findings:["no verified source"],warnings:[],sources:[]}]});}
return o;}
function loadStatus(){return api("/api/v4/system/status").then(function(s){S.status=s;S.connected=true;$("modeTxt").textContent=s.trading_mode+(s.live_enabled?" / LIVE":" / LIVE off");$("connPill").className="pill";$("connTxt").textContent="online";}).catch(function(){S.connected=false;$("connPill").className="pill off";$("connTxt").textContent="offline";throw new Error("offline");});}
function loadDec(){return api("/api/v4/brain/decisions?limit=200").then(function(j){S.decisions=j.decisions||[];S.demo=false;});}
function loadAll(){return loadStatus().then(loadDec).then(function(){banner("");render();}).catch(function(e){S.decisions=demo();S.demo=true;banner("⚠ DEMO DATA — бэкенд недоступен ("+esc(e.message)+"). Показаны демонстрационные записи. <a href='/'>Войти</a>");render();});}
function filtered(){var c=S.cfg,q=c.search.toLowerCase();var a=S.decisions.filter(function(d){if(c.status&&d.decision!==c.status)return false;if(c.gate&&d.risk_gate!==c.gate)return false;if(num(d.opportunity_score,0)<c.min)return false;if(q&&((d.symbol||"")+" "+(d.token_address||"")+" "+(d.decision||"")).toLowerCase().indexOf(q)<0)return false;return true;});
a.sort(function(x,y){if(c.sort==="opp")return num(y.opportunity_score,0)-num(x.opportunity_score,0);if(c.sort==="risk")return num(y.risk_score,0)-num(x.risk_score,0);if(c.sort==="conf")return num(y.confidence,0)-num(x.confidence,0);return num(y.timestamp,0)-num(x.timestamp,0);});return a;}
function render(){renderStats();renderAgents();renderGauges();renderTimeline();renderList();}
function renderStats(){var a=filtered(),avg=0;for(var i=0;i<a.length;i++)avg+=num(a[i].opportunity_score,0);avg=a.length?avg/a.length:0;
var it=[[(S.status&&S.status.version)||"v4","версия","#9945ff"],[String((S.status&&S.status.agents||[]).length||8),"агентов","#14f195"],[String(a.length),"решений","#00c2ff"],[avg.toFixed(1),"avg opp","#ffb020"],[(S.status&&S.status.live_enabled)?"ON":"OFF","live","#ff4d6d"]];
$("stats").innerHTML=it.map(function(x){return '<div class="stat"><i style="background:'+x[2]+'"></i><b>'+esc(x[0])+'</b><span>'+esc(x[1])+'</span></div>';}).join("");}
function latest(){var a=S.decisions.slice().sort(function(x,y){return num(y.timestamp,0)-num(x.timestamp,0);});return a[0];}
function renderAgents(){var names=(S.status&&S.status.agents)||["scanner","safety","market","momentum","liquidity","whale","strategy","portfolio"];var d=latest(),m={};if(d&&d.agent_findings)d.agent_findings.forEach(function(f){m[f.agent]=f;});
$("agents").innerHTML=names.map(function(n){var f=m[n],st=f?f.status:"IDLE",col=st==="OK"?"#14f195":st==="ERROR"?"#ff4d6d":st==="INSUFFICIENT_DATA"?"#8b93a7":"#6ea8fe";
return '<div class="agent" data-a="'+esc(n)+'"><div class="top"><span class="ring" style="background:'+col+';color:'+col+';box-shadow:0 0 12px '+col+'"></span><b>'+esc(n)+'</b></div><span class="st '+esc(st)+'">'+esc(st)+'</span><div class="meta">'+esc(SRC[n]||"")+(f&&f.duration_ms!=null?" · "+f.duration_ms+"ms":"")+'</div></div>';}).join("");
Array.prototype.forEach.call(document.querySelectorAll(".agent"),function(el){el.onclick=function(){var d=latest();if(d)openDrawer(d.decision_id,el.getAttribute("data-a"));};});}
function gauge(v,max,col,lab){var p=Math.max(0,Math.min(1,num(v,0)/max)),R=42,C=2*Math.PI*R;
return '<div class="gauge"><svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="'+R+'" fill="none" stroke="#2b2660" stroke-width="8"/><circle cx="50" cy="50" r="'+R+'" fill="none" stroke="'+col+'" stroke-width="8" stroke-linecap="round" stroke-dasharray="'+(p*C)+' '+C+'" transform="rotate(-90 50 50)"/><text x="50" y="55" text-anchor="middle" fill="#eef0ff" font-size="19" font-weight="800" font-family="monospace">'+esc(typeof v==="number"?v.toFixed(v<1?2:1):v)+'</text></svg><div class="l">'+lab+'</div></div>';}
function renderGauges(){var d=S.cur||latest();if(!d){$("gauges").innerHTML='<div class="empty">Нет решений</div>';$("gtitle").textContent="";return;}
$("gauges").innerHTML=gauge(num(d.opportunity_score,0),100,"#14f195","Opportunity")+gauge(num(d.risk_score,0),100,RC[d.risk_level]||"#8b93a7","Risk")+gauge(num(d.confidence,0),1,"#9945ff","Confidence");
$("gtitle").textContent=(d.symbol||"?")+" · "+d.decision+" · gate "+d.risk_gate;}
function renderTimeline(){var a=filtered().slice().sort(function(x,y){return num(x.timestamp,0)-num(y.timestamp,0);});if(!a.length){$("timeline").innerHTML='<div class="empty">Нет данных</div>';return;}
var W=600,H=180,P=26,n=a.length,x=function(i){return n===1?W/2:P+i*(W-2*P)/(n-1);},y=function(v){return H-P-(num(v,0)/100)*(H-2*P);};
var g="";[0,50,100].forEach(function(v){g+='<line x1="'+P+'" y1="'+y(v)+'" x2="'+(W-P)+'" y2="'+y(v)+'" stroke="#2b2660"/>';});
var line="",area="";a.forEach(function(d,i){line+=(i?"L":"M")+x(i)+" "+y(d.opportunity_score)+" ";});
area="M"+x(0)+" "+y(a[0].opportunity_score)+" "+line.replace(/^M/,"L")+"L"+x(n-1)+" "+(H-P)+" L"+x(0)+" "+(H-P)+" Z";
var pts=a.map(function(d,i){return '<circle cx="'+x(i)+'" cy="'+y(d.opportunity_score)+'" r="4.5" fill="'+(DC[d.decision]||"#8b93a7")+'" stroke="#07060f" stroke-width="1.5"><title>'+esc(d.symbol)+" "+esc(d.decision)+'</title></circle>';}).join("");
$("timeline").innerHTML='<svg class="chart" viewBox="0 0 '+W+' '+H+'"><defs><linearGradient id="ag" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#9945ff" stop-opacity=".45"/><stop offset="1" stop-color="#14f195" stop-opacity="0"/></linearGradient></defs>'+g+'<path d="'+area+'" fill="url(#ag)"/><path d="'+line+'" fill="none" stroke="#14f195" stroke-width="2.4" style="filter:drop-shadow(0 0 6px rgba(20,241,149,.7))"/>'+pts+'</svg><div class="legend"><span><i style="background:#14f195"></i>Opportunity</span><span><i style="background:#9945ff"></i>точки = статус</span></div>';}
function meter(l,v,max,c){var p=Math.max(0,Math.min(100,num(v,0)/max*100));return '<div class="meter"><div class="lab">'+l+'</div><div class="val" style="color:'+c+'">'+esc(v)+'</div><div class="bar"><i style="width:'+p+'%;background:'+c+'"></i></div></div>';}
function renderList(){var a=filtered();$("decCount").textContent=a.length;if(!a.length){$("decisions").innerHTML='<div class="card empty"><b>Ничего не найдено</b>Измени фильтры или запусти анализ.</div>';return;}
$("decisions").innerHTML=a.map(function(d){var dc=DC[d.decision]||"#8b93a7",rc=RC[d.risk_level]||"#8b93a7",gc=d.risk_gate==="PASS"?"#14f195":d.risk_gate==="BLOCK"?"#ff4d6d":"#8b93a7";
var dm=d.trading_mode==="DEMO"?'<span class="mini demoTag">DEMO</span>':"";
return '<div class="dec" data-id="'+esc(d.decision_id)+'" style="--dc:'+dc+'"><div class="head"><span class="sym">'+esc(d.symbol||"?")+'</span><span class="addr">'+esc((d.token_address||"").slice(0,10))+'…</span><span class="tag" style="background:'+dc+'22;color:'+dc+'">'+esc(d.decision)+'</span>'+dm+'<span class="time">'+fmtT(d.timestamp)+'</span></div><div class="meters">'+meter("Opp",num(d.opportunity_score,0).toFixed(1),100,"#14f195")+meter("Risk",num(d.risk_score,0).toFixed(0),100,rc)+meter("Conf",num(d.confidence,0).toFixed(2),1,"#9945ff")+meter("Gate",d.risk_gate,1,gc)+'</div><p class="expl">'+esc(d.explanation)+'</p><div style="display:flex;gap:8px;margin-top:10px;flex-wrap:wrap"><span class="mini">'+esc(d.market_condition)+'</span><span class="mini">'+esc(d.trading_mode)+'</span></div></div>';}).join("");
Array.prototype.forEach.call(document.querySelectorAll(".dec"),function(el){el.onclick=function(){var id=el.getAttribute("data-id");for(var i=0;i<S.decisions.length;i++)if(S.decisions[i].decision_id===id){S.cur=S.decisions[i];renderGauges();openDrawer(id);} };});}
function openDrawer(id,fa){var d=null;for(var i=0;i<S.decisions.length;i++)if(S.decisions[i].decision_id===id){d=S.decisions[i];break;}if(!d)return;
$("dTitle").textContent=(d.symbol||"?")+" · "+d.decision;
var h='<div class="gauges" style="margin-bottom:14px">'+gauge(num(d.opportunity_score,0),100,"#14f195","Opportunity")+gauge(num(d.risk_score,0),100,RC[d.risk_level]||"#8b93a7","Risk")+gauge(num(d.confidence,0),1,"#9945ff","Confidence")+'</div>';
h+='<div class="kvrow"><span>decision_id</span><span>'+esc(d.decision_id)+'</span></div><div class="kvrow"><span>token</span><span>'+esc(d.token_address)+'</span></div><div class="kvrow"><span>gate</span><span>'+esc(d.risk_gate)+'</span></div><div class="kvrow"><span>market</span><span>'+esc(d.market_condition)+'</span></div><div class="kvrow"><span>mode</span><span>'+esc(d.trading_mode)+'</span></div>';
h+='<h2 style="margin-top:14px">Explanation</h2><p class="expl">'+esc(d.explanation)+'</p>';
if(d.warnings&&d.warnings.length)h+='<h2>Warnings</h2><ul class="warnlist">'+d.warnings.map(function(w){return "<li>"+esc(w)+"</li>";}).join("")+'</ul>';
h+='<h2>Agent findings</h2>';(d.agent_findings||[]).forEach(function(f){var st=f.status,col=st==="OK"?"#14f195":st==="ERROR"?"#ff4d6d":"#8b93a7";var op=(fa&&f.agent===fa)?" open":"";
var sc=Object.keys(f.scores||{}).map(function(k){return '<div class="kvrow"><span>'+esc(k)+'</span><span>'+esc(typeof f.scores[k]==="object"?JSON.stringify(f.scores[k]):f.scores[k])+'</span></div>';}).join("")||'<span style="color:var(--txt3)">нет метрик</span>';
h+='<details class="acc"'+op+'><summary><span class="ring" style="background:'+col+';color:'+col+'"></span>'+esc(f.agent)+'<span class="st '+esc(st)+'" style="margin-left:8px">'+esc(st)+'</span></summary><div class="in">'+sc+(f.error?'<div style="color:#ffb3c0;margin-top:8px">'+esc(f.error)+'</div>':"")+'</div></details>';});
h+='<h2>Raw JSON</h2><pre class="json">'+esc(JSON.stringify(d,null,2))+'</pre>';
$("dBody").innerHTML=h;$("drawer").classList.add("open");$("scrim").classList.add("open");$("drawer").setAttribute("aria-hidden","false");}
function closeDrawer(){$("drawer").classList.remove("open");$("scrim").classList.remove("open");$("drawer").setAttribute("aria-hidden","true");}
function analyze(){var m=$("mint").value.trim();if(m.length<32||m.length>64){toast("Некорректный mint (32–64)","err");return;}
var b=$("btnAnalyze");b.disabled=true;b.innerHTML='<span class="spin"></span>Анализ…';$("result").innerHTML='<div class="empty"><span class="spin" style="border-top-color:#14f195"></span>Агенты работают…</div>';
api("/api/v4/brain/analyze",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({token_address:m})}).then(function(d){S.decisions.unshift(d);S.cur=d;S.demo=false;banner("");
$("result").innerHTML='<div class="card pad" style="border-color:'+(DC[d.decision]||"#8b93a7")+'55"><div class="gauges">'+gauge(num(d.opportunity_score,0),100,"#14f195","Opportunity")+gauge(num(d.risk_score,0),100,RC[d.risk_level]||"#8b93a7","Risk")+gauge(num(d.confidence,0),1,"#9945ff","Confidence")+'</div><p class="expl" style="margin-top:10px">'+esc(d.explanation)+'</p></div>';
toast("Решение: "+d.decision,"ok");render();}).catch(function(e){$("result").innerHTML='<div class="empty" style="color:#ffb3c0"><b>Ошибка</b>'+esc(e.message)+'</div>';toast(e.message,"err");}).then(function(){b.disabled=false;b.textContent="Анализировать";});}
$("quick").innerHTML=QUICK.map(function(q){return '<button class="chip" data-m="'+q[1]+'">'+q[0]+'</button>';}).join("");
Array.prototype.forEach.call(document.querySelectorAll("#quick .chip"),function(el){el.onclick=function(){$("mint").value=el.getAttribute("data-m");analyze();};});
$("btnAnalyze").onclick=analyze;$("mint").addEventListener("keydown",function(e){if(e.key==="Enter")analyze();});
$("btnRefresh").onclick=function(){loadAll();};
$("fSearch").addEventListener("input",function(){S.cfg.search=this.value;render();});
["fStatus","fGate","fSort"].forEach(function(id){$(id).addEventListener("change",function(){S.cfg[{fStatus:"status",fGate:"gate",fSort:"sort"}[id]]=this.value;render();});});
$("fMin").addEventListener("input",function(){S.cfg.min=+this.value;$("minVal").textContent=this.value;render();});
$("dClose").onclick=closeDrawer;$("scrim").onclick=closeDrawer;document.addEventListener("keydown",function(e){if(e.key==="Escape")closeDrawer();});
loadAll();
})();
</script>
</body>
</html>
'''

NEON_TEST = '''# Concept 1 preview guards (offline).
import os, subprocess, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "static", "brain_v4_neon.html")
class TestNeonPreview(unittest.TestCase):
    def test_exists_and_uses_real_api(self):
        self.assertTrue(os.path.exists(P))
        s = open(P, encoding="utf-8").read()
        self.assertIn("/api/v4/brain/decisions", s)
        self.assertIn("/api/v4/system/status", s)
    def test_no_fake_or_live_controls(self):
        s = open(P, encoding="utf-8").read().upper()
        self.assertNotIn("EXECUTE TRADE", s)
        for fake in ("ALPHA_01", "BETA_SCALPER", "GAMMA_MOMENTUM", "DELTA_ARB"):
            self.assertNotIn(fake, s)
    def test_working_page_untouched(self):
        out = subprocess.run(["git", "diff", "--name-only", "HEAD", "--", "static/brain_v4.html", "templates/index.html"],
                             cwd=ROOT, capture_output=True, text=True).stdout.strip()
        self.assertEqual(out, "")
if __name__ == "__main__":
    unittest.main()
'''

def main():
    if not os.path.isfile("app.py"):
        sys.exit("ERROR: run from repo root")
    os.makedirs("static", exist_ok=True)
    os.makedirs("tests", exist_ok=True)
    for path, content in (("static/brain_v4_neon.html", HTML), ("tests/test_v4_neon.py", NEON_TEST)):
        if os.path.exists(path):
            print("skip existing:", path)
        else:
            open(path, "w", encoding="utf-8").write(content)
            print("created:", path)
    r = subprocess.run([sys.executable, "-m", "unittest", "tests.test_v4_neon", "-v"])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
