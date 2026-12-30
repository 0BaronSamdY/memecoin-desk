/* Разделы монитора, встроенные в главную страницу */
(function(){
"use strict";


var RAW="https://raw.githubusercontent.com/0BaronSamdY/memecoin-desk/feature/trading-brain-v4-foundation/";
var LOCAL={"learning_report.json":"learning_report.json","strategy_versions.json":"strategy_versions.json","paper2_state.json":"paper2_state.json","monitoring/daily_log.jsonl":"daily_log.jsonl","v4_decision_log.jsonl":"decision_log.jsonl","paper2_trades.jsonl":"trades.jsonl"};
function $(id){return document.getElementById("mn-"+id);}
var S={paper:null,learn:null,agents:null,strategies:[],decisions:[],daily:[],trades:[],source:null,watch:null};
var timer=null;
function esc(v){return String(v==null?"":v).replace(/[&<>"']/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];});}
function num(v,d){return (v==null||v===""||isNaN(v))?"—":Number(v).toFixed(d==null?2:d);}
function signed(v){return v==null||isNaN(v)?"—":(v>0?"+":v<0?"−":"")+Math.abs(v).toFixed(2);}
function tone(v){return v>0.004?"ok":v<-0.004?"bad":"";}
function when(ts){return new Date(ts*1000).toLocaleString("ru-RU",{day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"});}
function day(ts){return new Date(ts*1000).toLocaleDateString("ru-RU");}
function jlines(t){return t.split(/\r?\n/).filter(Boolean).map(function(l){try{return JSON.parse(l);}catch(e){return null;}}).filter(Boolean);}
function fetchText(url){var c=new AbortController(),h=setTimeout(function(){c.abort();},8000);return fetch(url,{signal:c.signal,cache:"no-store"}).then(function(r){return r.ok?r.text():null;}).catch(function(){return null;}).then(function(t){clearTimeout(h);return t;});}
/* если работает сторож на сервере, свежее состояние на сервере; иначе в ветке v4 на GitHub */
function get(path){
  var live=!!(S.watch&&S.watch.active);
  var gh=function(){return fetchText(RAW+path).then(function(t){return t==null?null:{t:t,src:"github"};});};
  var srv=function(){return fetchText("/monitor/data/"+LOCAL[path]).then(function(t){return t==null?null:{t:t,src:live?"watch":"server"};});};
  return (live?srv:gh)().then(function(x){return x||(live?gh:srv)();});
}
function parse(a){try{return a?JSON.parse(a.t):null;}catch(e){return null;}}
function readPaper(p){
  if(!p||p.cash==null)return null;
  var pos=Object.keys(p.positions||{}).map(function(k){return p.positions[k];});
  var value=0,cost=0;
  pos.forEach(function(q){var v=q.qty*(q.last_price||q.entry_exec);value+=v;cost+=q.filled_notional+(q.fees_paid||0);});
  var start=p.balance_initial||1000,eq=p.cash+value;
  var series=(Array.isArray(p.equity)?p.equity:[]).filter(function(e){return Array.isArray(e)&&e.length>1;});
  var peak=start,maxdd=0;
  series.map(function(e){return e[1];}).concat([eq]).forEach(function(v){peak=Math.max(peak,v);maxdd=Math.max(maxdd,(peak-v)/peak*100);});
  return {start:start,cash:p.cash,equity:eq,positions:pos,exposure:value,unrealized:value-cost,realized:p.realized_pnl||0,maxdd:maxdd,series:series,alerts:p.alerts||[]};
}
function load(){
  return fetchText("/monitor/watch").then(function(t){S.watch=parse(t==null?null:{t:t});}).then(loadData);
}
function loadData(){
  return Promise.all(["learning_report.json","strategy_versions.json","paper2_state.json","monitoring/daily_log.jsonl","v4_decision_log.jsonl","paper2_trades.jsonl"].map(get)).then(function(a){
    var paper=readPaper(parse(a[2]));
    if(paper){S.paper=paper;S.source=a[2].src;}else{S.source=null;}
    var r=parse(a[0]);
    if(r){var m=r.summary||r;S.learn={evaluated:m.evaluated||0,wins:m.wins||0,fp:m.false_positives||0,fn:m.false_negatives||0,win_rate:m.win_rate,accuracy:m.accuracy,at:r.generated_at};S.agents=r.agent_reliability||null;}
    var v=parse(a[1]);
    if(v)S.strategies=Array.isArray(v)?v:Object.values(v.versions||v);
    if(a[3])S.daily=jlines(a[3].t);
    if(a[4])S.decisions=jlines(a[4].t).slice(-60).reverse();
    if(a[5])S.trades=jlines(a[5].t);
    render();
  });
}
function lastTs(){var p=S.paper;return Math.max(S.watch&&S.watch.active&&S.watch.last_check||0,p&&p.series.length?p.series[p.series.length-1][0]:0,S.learn&&S.learn.at||0);}
function age(sec){return sec<3600?Math.max(1,Math.round(sec/60))+" мин":sec<172800?Math.round(sec/3600)+" ч":Math.round(sec/86400)+" дн";}
function renderStatus(){
  var st=$("status"),n=$("stale"),ts=lastTs(),old=Date.now()/1000-ts;
  if(!S.source){st.className="status bad";st.textContent="Монитор: нет связи";n.hidden=false;n.className="notice warn";n.textContent=S.paper?"Не удалось обновить данные. Показаны последние загруженные.":"Данные не загрузились. Повторю через 30 секунд.";return;}
  var stale=!ts||old>5400;
  st.className="status "+(stale?"warn":"ok");
  st.textContent=ts?("Данные бота: "+age(old)+" назад"):"Данные без времени";
  n.hidden=!(stale||S.source==="server");n.className="notice warn";
  n.textContent=S.source==="server"?"GitHub недоступен: показана копия с сервера, она может быть старой.":"Данные не обновлялись "+(ts?age(old):"неизвестно сколько")+". Проверьте, работает ли бот.";
}
function fact(label,value,cls){return '<div><span>'+label+'</span><b class="'+(cls||"")+'">'+value+'</b></div>';}
function renderAlerts(){
  var out=[],p=S.paper;
  (p&&p.alerts||[]).slice(-3).reverse().forEach(function(x){out.push('<div class="bad">'+esc(x.symbol)+', '+when(x.ts)+': продано на '+num(x.drop_pct,1)+'% ниже входа при стопе '+num(x.stop_pct,0)+'%.</div>');});
  if(p&&p.maxdd>8)out.push('<div class="bad">Просадка '+num(p.maxdd,1)+'% от максимума капитала.</div>');
  Object.keys(S.agents||{}).forEach(function(k){var v=S.agents[k],ok=v.OK||0,err=v.ERROR||0,ins=v.INSUFFICIENT_DATA||0;if(err)out.push('<div class="bad">Агент '+esc(k)+': ошибок '+err+'.</div>');else if(!ok&&ins)out.push('<div class="warn">Агент '+esc(k)+': нет данных в '+ins+' из '+ins+' запусков.</div>');});
  $("alerts").innerHTML=out.join("")||'<div class="empty">'+(p?"Проблем не найдено.":"Нет данных для проверки.")+'</div>';
}
function renderPositions(){
  var p=S.paper,el=$("posList");
  if(!p){el.innerHTML='<div class="empty">Нет данных.</div>';return;}
  el.innerHTML=p.positions.map(function(q){var last=q.last_price||q.entry_exec,pl=q.qty*last-q.filled_notional-(q.fees_paid||0),price=function(v){return v?Number(v).toPrecision(4):"—";};
    return '<div><div class="row"><b>'+esc(q.symbol||"?")+'</b><b class="'+tone(pl)+'">'+signed(pl)+' $</b></div><div class="facts">'+fact("Вход",price(q.entry_exec))+fact("Сейчас",price(last))+fact("Стоп",price(q.sl))+fact("Цель",price(q.tp))+fact("Вложено",num(q.filled_notional)+" $")+'</div></div>';}).join("")||'<div class="empty">Открытых позиций нет.</div>';
}
var REASONS={stop_loss:"Стоп-лосс",trailing_stop:"Скользящий стоп",take_profit:"Цель +20%"};
function renderHistory(){
  var opened={},closed=[];
  S.trades.forEach(function(t){if(t.kind==="OPEN")opened[t.position_id]=t;else if(t.kind==="CLOSE")closed.push(t);});
  if(!closed.length){$("histList").innerHTML='<div class="empty">Закрытых сделок в журнале пока нет.</div>';return;}
  var total=0,wins=0,price=function(v){return v?Number(v).toPrecision(4):"—";};
  var gain=0,loss=0,worst=null;
  closed.forEach(function(t){var v=t.realized_pnl||0;total+=v;if(v>0){wins++;gain+=v;}else loss+=v;if(!worst||v<worst.realized_pnl)worst=t;});
  $("histList").innerHTML='<div class="facts" style="margin:0">'+fact("Сделок в журнале",closed.length)+fact("В плюс",wins+" из "+closed.length)+fact("Итог по ним",signed(total)+" $",tone(total))+
    fact("Средний плюс",wins?signed(gain/wins)+" $":"—","ok")+fact("Средний минус",closed.length>wins?signed(loss/(closed.length-wins))+" $":"—","bad")+fact("Худшая сделка",esc(worst.symbol||"?")+" "+signed(worst.realized_pnl)+" $",tone(worst.realized_pnl))+'</div>'+
    closed.slice().reverse().map(function(t){var o=opened[t.position_id]||{};
      return '<div><div class="row"><b>'+esc(t.symbol||"?")+'</b><b class="'+tone(t.realized_pnl)+'">'+signed(t.realized_pnl)+' $ ('+signed(t.return_pct)+'%)</b></div><div>'+esc(REASONS[t.reason]||t.reason||"—")+'</div><div class="mut">Вход '+price(o.exec_price)+' → выход '+price(t.exec_price)+'</div><div class="cap">'+(o.ts?when(o.ts)+" → ":"")+(t.ts?when(t.ts):"")+'</div></div>';}).join("");
}
function css(n){return getComputedStyle(document.getElementById("monBlock")).getPropertyValue(n).trim();}
function setupCanvas(c){var dpr=window.devicePixelRatio||1,w=c.clientWidth,h=c.clientHeight;c.width=w*dpr;c.height=h*dpr;var x=c.getContext("2d");x.setTransform(dpr,0,0,dpr,0,0);x.clearRect(0,0,w,h);x.font='12px "IBM Plex Sans",system-ui,sans-serif';return [x,w,h];}
function css(n){return getComputedStyle(document.documentElement).getPropertyValue(n).trim();}
function renderLearn(){
  var L=S.learn;
  if(!L){$("kLearn").innerHTML='<div class="empty">Нет данных.</div>';$("learnBar").innerHTML="";}
  else{
    var pct=function(v){return v==null?"—":(v*100).toFixed(1)+"%";};
    $("kLearn").innerHTML=fact("Оценено",L.evaluated)+fact("Успешные",L.wins)+fact("Ложные сигналы",L.fp,L.fp?"bad":"")+fact("Пропущенные",L.fn)+fact("Доля успешных",pct(L.win_rate))+fact("Точность",pct(L.accuracy));
    var ne=Math.max(0,L.evaluated-L.wins-L.fp),seg=function(n,c){return '<div style="width:'+(n/L.evaluated*100)+'%;background:var(--'+c+')"></div>';};
    $("learnBar").innerHTML=L.evaluated?'<div class="stack">'+seg(L.wins,"green")+seg(L.fp,"red")+seg(ne,"amber")+'</div><div class="cap">Успешные '+L.wins+', ложные '+L.fp+', нейтральные '+ne+'</div>':'<div class="cap">Пока ни одно решение не оценено.</div>';
  }
  var d=S.decisions.slice(0,40).reverse();$("oppWrap").hidden=d.length<2;
  if(d.length<2)return;
  var r=setupCanvas($("oppChart")),x=r[0],w=r[1],h=r[2],X=function(i){return 30+i*(w-38)/(d.length-1);},Y=function(v){return 10+(100-v)/100*(h-20);};
  x.strokeStyle=css("--line");x.fillStyle=css("--muted");[0,50,100].forEach(function(v){x.beginPath();x.moveTo(30,Y(v));x.lineTo(w-8,Y(v));x.stroke();x.fillText(v,0,Y(v)+4);});
  d.forEach(function(q,i){x.beginPath();x.arc(X(i),Y(q.opportunity_score||0),4,0,7);x.fillStyle=css((q.decision||"").indexOf("BUY")>=0?"--green":q.decision==="REJECT"?"--red":"--amber");x.fill();});
}
function renderAgents(){
  var el=$("agentBars"),a=S.agents;
  if(!a){el.innerHTML='<div class="empty">Нет данных.</div>';return;}
  var none=[];
  el.innerHTML=Object.keys(a).map(function(k){var v=a[k]||{},ok=v.OK||0,err=v.ERROR||0,ins=v.INSUFFICIENT_DATA||0,t=ok+err+ins;
    if(!ok&&!err){none.push(k);return "";}
    return '<div class="agent"><span>'+esc(k)+'</span><div class="track"><i style="width:'+(t?ok/t*100:0)+'%"></i></div><span class="'+(err?"bad":!ok&&ins?"warn":"mut")+'">'+(err?"ошибок "+err:ok+" из "+t)+'</span></div>';}).join("");
  if(none.length)el.innerHTML+='<div class="mut">Нет данных: '+esc(none.join(", "))+'</div>';
}
var NAMES={INSUFFICIENT_DATA:"Мало данных",BUY_CANDIDATE:"Кандидат",STRONG_BUY_CANDIDATE:"Сильный кандидат",WATCH:"Наблюдать",REJECT:"Отклонён"};
var STATUS={active:"Активна",candidate:"Кандидат",superseded:"Заменена"};
var GROUPS=[["buy","Кандидаты"],["watch","Наблюдать"],["out","Отклонённые"]],feedTab="buy";
function groupOf(d){return d.indexOf("BUY")>=0?"buy":d==="WATCH"?"watch":"out";}
/* S.decisions идёт от новых к старым: берём последнюю оценку каждой монеты */
function latestByToken(){var seen=new Map();S.decisions.forEach(function(q){var k=q.token_address||q.symbol;if(seen.has(k))seen.get(k).n++;else seen.set(k,{q:q,n:1});});return Array.from(seen.values());}
var WHYNOT={falling_knife:"резко падает",chasing_pump:"уже разогнана",too_young:"моложе суток",age_unknown:"возраст неизвестен",low_liquidity:"мало ликвидности",safety_not_ok:"нет проверки безопасности"};
var BLOCKS={liquidity:"мало ликвидности",lp_lock:"ликвидность не заблокирована",mint_authority:"можно допечатать монеты",freeze_authority:"можно заморозить монеты",safety_data:"нет проверки безопасности",safety_data_present:"нет проверки безопасности",market_data:"нет рыночных данных",market_data_present:"нет рыночных данных",data_freshness:"данные устарели",sellability_honeypot:"может не продаться"};
function reason(q){
  var out=[];
  (q.warnings||[]).forEach(function(w){if(String(w).indexOf("veto: ")===0){var k=String(w).slice(6);out.push(WHYNOT[k]||k);}});
  var m=/Blockers: ([^.]+)\./.exec(q.explanation||"");
  if(m)m[1].split(", ").forEach(function(k){var t=BLOCKS[k]||k;if(out.indexOf(t)<0)out.push(t);});
  return out.join(", ");
}
function renderFeed(){
  var all=latestByToken(),g={buy:[],watch:[],out:[]};
  all.forEach(function(x){g[groupOf(x.q.decision||"")].push(x);});
  $("feedTabs").innerHTML=GROUPS.map(function(t){return '<button data-g="'+t[0]+'" aria-pressed="'+(t[0]===feedTab)+'">'+t[1]+' '+g[t[0]].length+'</button>';}).join("");
  var empty=all.length?"В этой колонке пока пусто.":"Журнал решений пока не публикуется ботом, поэтому показать нечего.";
  $("feed").innerHTML=g[feedTab].map(function(x){var q=x.q,d=q.decision||"",k=groupOf(d),c=k==="buy"?"ok":d==="REJECT"?"bad":"warn",t=String(q.token_address||"");
    var link=/^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(t)?'<a href="https://dexscreener.com/solana/'+t+'" target="_blank" rel="noopener">DexScreener ↗</a>':'';
    return '<div><div class="row"><b>'+esc(q.symbol||"?")+'</b><span class="tag '+c+'">'+esc(NAMES[d]||d)+'</span></div><div>Оценка <b>'+num(q.opportunity_score,1)+'</b> · Риск '+num(q.risk_score,1)+' · Уверенность '+num(q.confidence,2)+'</div><div class="mut">Фильтр риска: '+(q.risk_gate==="PASS"?"пройден":q.risk_gate==="BLOCK"?"блок":esc(q.risk_gate||"—"))+'</div>'+(reason(q)?'<div class="mut">Почему нет: '+esc(reason(q))+'</div>':"")+'<div class="row"><span class="cap">'+(q.timestamp?when(q.timestamp):"")+(x.n>1?" · проверок: "+x.n:"")+'</span>'+link+'</div></div>';}).join("")||'<div class="empty">'+empty+'</div>';
}
$("feedTabs").onclick=function(e){var b=e.target.closest("button");if(b){feedTab=b.dataset.g;renderFeed();}};
function renderStrat(){
  var list=S.strategies.slice().sort(function(a,b){return (b.status==="active")-(a.status==="active");});
  $("stratTable").innerHTML=list.length?'<tr><th>Версия</th><th>Статус</th><th>Заметка</th></tr>'+list.map(function(s){var st=String(s.status||"").toLowerCase();return '<tr><td><b>'+esc(s.version)+'</b></td><td class="'+(st==="active"?"ok":"mut")+'">'+esc(STATUS[st]||st||"—")+'</td><td>'+esc(s.note||"")+'</td></tr>';}).join(""):'<tr><td class="empty">Нет данных.</td></tr>';
}
function dailyRows(){
  if(S.daily.length){return S.daily.filter(function(q){return inRange(Date.parse(q.date)/1000+86400);}).map(function(q){var p=q.paper||{};return {date:q.date,n:q.decisions_today,eq:p.equity,re:p.realized_pnl,dd:p.max_drawdown_pct,st:q.strategy_active};}).reverse();}
  var by={};(S.paper?S.paper.series:[]).forEach(function(e){if(inRange(e[0]))by[day(e[0])]=e[1];});
  return Object.keys(by).map(function(k){return {date:k,eq:by[k]};}).reverse();
}
function renderDaily(){
  var d=dailyRows(),full=S.daily.length>0;
  $("dailyTable").innerHTML=!d.length?'<tr><td class="empty">За этот период данных нет.</td></tr>':'<tr><th>Дата</th><th>Капитал</th>'+(full?'<th>Решений</th><th>Закрытый результат</th><th>Просадка</th><th>Стратегия</th>':'')+'</tr>'+d.map(function(q){return '<tr><td>'+esc(q.date)+'</td><td>'+num(q.eq)+'</td>'+(full?'<td>'+(q.n||0)+'</td><td>'+num(q.re)+'</td><td>'+num(q.dd)+'%</td><td>'+esc(q.st||"—")+'</td>':'')+'</tr>';}).join("");
}
function inRange(ts){return ts>=Date.now()/1000-30*86400;}
function render(){renderStatus();renderAlerts();renderPositions();renderHistory();renderFeed();renderAgents();renderLearn();renderStrat();renderDaily();}
$("learnBox").addEventListener("toggle",function(){renderLearn();});
$("export").onclick=function(){var a=document.createElement("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(S,null,2)],{type:"application/json"}));a.download="memecoin-dashboard.json";a.click();};
load();setInterval(load,30000);
})();
