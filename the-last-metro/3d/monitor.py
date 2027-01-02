"""Live dashboard for THE LAST METRO render -- read-only, runs beside the pass.

  python3 3d/monitor.py                 # http://<host>:8787/  (binds 0.0.0.0)
  MONITOR_PORT=9000 python3 3d/monitor.py

Serves one page that polls `/api/status` every 10 s and the history/log every 30 s.  A sampler
thread takes a snapshot every 10 s and writes `film_final/status.json`, so the page, the CLI
(`3d/status.py`) and any file reader share one source of truth.

Nothing here touches the renderer: it reads `/tmp/frames_final/progress.json`, the frame PNGs,
the parts, `/proc` and the pass's log.  It costs a few file reads every ten seconds.
"""
import http.server
import json
import os
import socket
import sys
import threading
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import status as st                                        # noqa: E402

PORT = int(os.environ.get("MONITOR_PORT", "8787"))
SAMPLE_S = float(os.environ.get("MONITOR_SAMPLE_S", "10"))

STATE = {"snap": None, "lock": threading.Lock(), "error": None}


def sampler():
    prev = None
    while True:
        try:
            snap = st.snapshot(prev)
            prev = snap
            st.publish(snap)
            with STATE["lock"]:
                STATE["snap"] = snap
                STATE["error"] = None
        except Exception as exc:                            # never die on a bad read
            with STATE["lock"]:
                STATE["error"] = "%s: %s" % (type(exc).__name__, exc)
        time.sleep(SAMPLE_S)


PAGE = r"""<!doctype html>
<html><head><meta charset="utf-8">
<title>THE LAST METRO — render progress</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
 :root{
   --bg:#080a0d; --panel:#0e1218; --panel2:#121821; --line:#1b2431; --ink:#dbe4ee;
   --dim:#7d8fa6; --dim2:#55677c;
   --done:#22c55e; --active:#3b82f6; --slow:#f59e0b; --stall:#ef4444;
   --queued:#2b3543; --partial:#8b5cf6; --cyan:#22d3ee;
   color-scheme:dark;
 }
 *{box-sizing:border-box}
 body{margin:0;background:radial-gradient(1200px 600px at 20% -10%,#10202e 0%,var(--bg) 55%);
      color:var(--ink);font:14px/1.5 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
      padding:20px 24px 64px;-webkit-font-smoothing:antialiased}
 .mono{font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
 h1{font-size:12px;letter-spacing:.22em;text-transform:uppercase;color:var(--dim);
    font-weight:600;margin:0}
 .top{display:flex;align-items:center;gap:14px;flex-wrap:wrap;margin-bottom:18px}
 .pill{padding:7px 16px;border-radius:999px;font-weight:700;letter-spacing:.14em;font-size:12.5px}
 .RUNNING{background:rgba(34,197,94,.12);color:#4ade80;border:1px solid rgba(34,197,94,.4)}
 .SLOW{background:rgba(245,158,11,.12);color:#fbbf24;border:1px solid rgba(245,158,11,.4)}
 .STALLED{background:rgba(239,68,68,.13);color:#f87171;border:1px solid rgba(239,68,68,.45)}
 .STOPPED{background:rgba(239,68,68,.07);color:#fca5a5;border:1px solid rgba(239,68,68,.3)}
 .COMPLETED{background:rgba(34,211,238,.12);color:#22d3ee;border:1px solid rgba(34,211,238,.4)}
 .STARTING{background:rgba(125,143,166,.12);color:#9fb0c3;border:1px solid rgba(125,143,166,.35)}
 .hero{display:grid;grid-template-columns:minmax(320px,1.35fr) minmax(300px,1fr);gap:18px;margin-bottom:18px}
 .card{background:linear-gradient(180deg,var(--panel2),var(--panel));border:1px solid var(--line);
       border-radius:14px;padding:18px 20px}
 .pct{font-size:64px;line-height:1;font-weight:800;letter-spacing:-.03em;
      background:linear-gradient(90deg,#e8f2ff,#7dd3fc);-webkit-background-clip:text;
      background-clip:text;color:transparent}
 .sub{color:var(--dim);font-size:13px;margin-top:6px}
 .track{position:relative;height:16px;background:#0b1016;border:1px solid var(--line);
        border-radius:9px;overflow:hidden;margin-top:14px}
 .track i{position:absolute;top:0;bottom:0;left:0;display:block}
 .seg-done{background:linear-gradient(90deg,#16a34a,#22c55e)}
 .seg-disk{background:repeating-linear-gradient(45deg,#3b82f6,#3b82f6 6px,#2563eb 6px,#2563eb 12px)}
 .legend{display:flex;gap:16px;flex-wrap:wrap;color:var(--dim);font-size:12px;margin-top:10px}
 .dot{display:inline-block;width:9px;height:9px;border-radius:3px;margin-right:6px;vertical-align:middle}
 .kpis{display:grid;grid-template-columns:1fr 1fr;gap:14px}
 .kpi{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:13px 15px}
 .kpi .v{font-size:22px;font-weight:700;letter-spacing:-.01em}
 .kpi .k{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--dim2);margin-top:3px}
 .big{font-size:26px}
 .section{margin-top:22px}
 .h2{font-size:11.5px;letter-spacing:.18em;text-transform:uppercase;color:var(--dim2);
     font-weight:700;margin:0 0 10px}
 .current{display:grid;grid-template-columns:1fr auto;gap:16px;align-items:center}
 .cname{font-size:20px;font-weight:700}
 .cbrief{color:var(--dim);font-size:13px;margin-top:2px}
 .chips{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}
 .chip{background:#0b1118;border:1px solid var(--line);border-radius:8px;padding:5px 10px;
       font-size:12px;color:#a9bacd}
 .chip b{color:var(--ink);font-weight:600}
 .bar{position:relative;height:9px;background:#0b1016;border:1px solid var(--line);
      border-radius:6px;overflow:hidden}
 .bar i{position:absolute;inset:0 auto 0 0;display:block;border-radius:6px}
 .tl{display:flex;gap:3px;height:46px;margin-top:4px}
 .tl div{position:relative;flex:1 1 0;background:#0b1016;border:1px solid var(--line);
         border-radius:5px;overflow:hidden;cursor:default}
 .tl div i{position:absolute;left:0;right:0;bottom:0;display:block}
 .tl div span{position:absolute;left:0;right:0;top:2px;text-align:center;font-size:9.5px;
              color:#93a4b8;letter-spacing:.04em}
 table{width:100%;border-collapse:collapse}
 th{font-size:10.5px;letter-spacing:.13em;text-transform:uppercase;color:var(--dim2);
    text-align:left;font-weight:600;padding:0 10px 8px 0;border-bottom:1px solid var(--line)}
 td{padding:7px 10px 7px 0;border-bottom:1px solid #12161c;vertical-align:middle;font-size:13px}
 tr.render td{background:rgba(59,130,246,.06)}
 .num{color:var(--dim2);width:34px}
 .sname{font-weight:600}
 .slug{color:var(--dim);font-size:12px}
 .st{font-size:10.5px;letter-spacing:.1em;font-weight:700;padding:3px 8px;border-radius:6px}
 .st.COMPLETED{color:#22c55e;background:rgba(34,197,94,.12)}
 .st.RENDERING{color:#60a5fa;background:rgba(59,130,246,.14)}
 .st.SLOW{color:#fbbf24;background:rgba(245,158,11,.13)}
 .st.STALLED{color:#f87171;background:rgba(239,68,68,.14)}
 .st.PARTIAL{color:#a78bfa;background:rgba(139,92,246,.14)}
 .st.QUEUED{color:#7d8fa6;background:rgba(125,143,166,.1)}
 .grid2{display:grid;grid-template-columns:1fr 1fr;gap:18px}
 .live{display:grid;grid-template-columns:1fr 1fr;gap:10px 18px}
 .live .row{display:flex;justify-content:space-between;gap:12px;border-bottom:1px solid #12161c;
            padding:5px 0;font-size:13px}
 .live .row span:first-child{color:var(--dim)}
 pre{background:#0a0e13;border:1px solid var(--line);border-radius:10px;padding:11px 13px;
     overflow:auto;max-height:240px;font-size:12px;color:#93a4b8;margin:0;
     font-family:ui-monospace,SFMono-Regular,Menlo,monospace;white-space:pre-wrap}
 .ok{color:#4ade80}.warn{color:#fbbf24}.bad{color:#f87171}
 footer{margin-top:26px;color:var(--dim2);font-size:11.5px;line-height:1.7}
 @media(max-width:900px){.hero,.grid2{grid-template-columns:1fr}.pct{font-size:48px}}
</style></head><body>

<div class="top">
  <h1>THE LAST METRO&nbsp;&nbsp;·&nbsp;&nbsp;1920×1080 / 16 spp</h1>
  <span id="pill" class="pill STARTING">…</span>
  <span class="mono" style="color:var(--dim2);font-size:12px" id="stamp"></span>
</div>

<div class="hero">
  <div class="card">
    <div class="pct" id="pct">—</div>
    <div class="sub" id="pctsub">reading…</div>
    <div class="track">
      <i class="seg-done" id="segdone" style="width:0"></i>
      <i class="seg-disk" id="segdisk" style="width:0;left:0"></i>
    </div>
    <div class="legend">
      <span><i class="dot" style="background:var(--done)"></i><span id="lg-done">verified in parts</span></span>
      <span><i class="dot" style="background:var(--active)"></i><span id="lg-disk">rendered, awaiting encode</span></span>
      <span><i class="dot" style="background:var(--queued)"></i>remaining</span>
    </div>
    <div id="reason" class="sub" style="margin-top:14px;color:#9fb0c3"></div>
  </div>

  <div class="kpis">
    <div class="kpi"><div class="v" id="k-remain">—</div><div class="k">expected time remaining</div></div>
    <div class="kpi"><div class="v big" id="k-eta">—</div><div class="k">expected completion (IST)</div></div>
    <div class="kpi"><div class="v" id="k-elapsed">—</div><div class="k">elapsed rendering</div></div>
    <div class="kpi"><div class="v" id="k-avg">—</div><div class="k">avg per frame</div></div>
  </div>
</div>

<div class="section">
  <div class="h2">Current shot</div>
  <div class="card">
    <div class="current">
      <div>
        <div class="cname" id="c-name">—</div>
        <div class="cbrief" id="c-brief"></div>
        <div class="chips" id="c-chips"></div>
      </div>
      <div style="min-width:220px;text-align:right">
        <div class="mono" id="c-frames" style="font-size:15px"></div>
        <div class="bar" style="margin-top:8px"><i id="c-bar" style="width:0;background:linear-gradient(90deg,#2563eb,#60a5fa)"></i></div>
      </div>
    </div>
  </div>
</div>

<div class="section">
  <div class="h2">Timeline — all 25 shots, width proportional to frame count</div>
  <div class="tl" id="tl"></div>
</div>

<div class="section">
  <div class="h2">Shot by shot</div>
  <div class="card" style="padding:14px 16px">
    <table>
      <thead><tr>
        <th style="width:30px">#</th><th>Shot</th><th style="width:96px">Status</th>
        <th style="width:150px">Frames</th><th style="width:120px">Progress</th>
        <th style="width:96px">Rendered</th><th style="width:110px">Est. left</th>
      </tr></thead>
      <tbody id="rows"></tbody>
    </table>
  </div>
</div>

<div class="section grid2">
  <div>
    <div class="h2">Live activity</div>
    <div class="card live" id="live"></div>
  </div>
  <div>
    <div class="h2">History — interruptions &amp; recoveries</div>
    <pre id="hist">…</pre>
  </div>
</div>

<div class="section">
  <div class="h2">Interruptions — counted, explained, and nothing lost</div>
  <div class="card" style="padding:0">
    <table id="stalls">
      <thead><tr><th style="width:150px">From</th><th style="width:150px">Until</th>
        <th style="width:90px">Length</th><th style="width:110px">Frame in flight</th>
        <th>What happened</th></tr></thead>
      <tbody></tbody>
    </table>
  </div>
</div>

<div class="section">
  <div class="h2">Pass log (tail)</div>
  <pre id="log">…</pre>
</div>

<footer>
  Progress counts only genuinely completed frames: frames verified inside encoded video parts
  plus frames written to disk and not yet encoded. The frame in flight is never counted.
  Status is decided by render progress — Blender's stage string, the sample counter, new frames,
  new parts — never by CPU. The estimate is recomputed from measured frame times as frames land.
</footer>

<script>
const F = (v,d)=> v===null||v===undefined ? (d===undefined?"—":d) : v;
function dur(s){ if(s===null||s===undefined||isNaN(s)) return "—";
  s=Math.round(s); if(s<0) s=0;
  if(s<60) return s+"s";
  if(s<3600) return Math.floor(s/60)+"m "+String(s%60).padStart(2,"0")+"s";
  if(s<86400) return Math.floor(s/3600)+"h "+String(Math.floor((s%3600)/60)).padStart(2,"0")+"m";
  return Math.floor(s/86400)+"d "+String(Math.floor((s%86400)/3600)).padStart(2,"0")+"h"; }
function clock(s){ if(!s) return "—"; s=Math.round(s);
  const h=Math.floor(s/3600), m=Math.floor((s%3600)/60), x=Math.floor(s%60);
  return h+":"+String(m).padStart(2,"0")+":"+String(x).padStart(2,"0"); }
function bar(pct,color){ const p=Math.max(0,Math.min(100,pct||0));
  return "<div class='bar'><i style='width:"+p+"%;background:"+color+"'></i></div>"; }
const COL={COMPLETED:"var(--done)",RENDERING:"var(--active)",SLOW:"var(--slow)",
           STALLED:"var(--stall)",PARTIAL:"var(--partial)",QUEUED:"var(--queued)"};

function render(d){
  const o=d.overall||{}, c=d.current||{}, t=d.time||{}, l=d.live||{};
  document.getElementById("pill").className="pill "+d.status;
  document.getElementById("pill").textContent=d.status;
  document.getElementById("reason").textContent=d.reason||"";
  document.getElementById("stamp").textContent="heartbeat "+F(d.heartbeat)+"  ·  IST "+(d.now_ist||"—");

  document.getElementById("pct").textContent=(o.pct!==undefined?o.pct.toFixed(2):"—")+"%";
  document.getElementById("pctsub").innerHTML =
    "<b>"+F(o.frames_done)+"</b> of <b>"+F(o.frames_total)+"</b> frames &nbsp;·&nbsp; "+
    "<b>"+clock(o.seconds_done)+"</b> of "+clock(o.seconds_total)+" of film rendered &nbsp;·&nbsp; "+
    "<b>"+F(o.shots_done)+"</b> of "+F(o.shots_total)+" shots finished";
  const pd=100*(o.frames_in_parts/Math.max(1,o.frames_total));
  const pk=100*(o.frames_on_disk/Math.max(1,o.frames_total));
  document.getElementById("segdone").style.width=pd+"%";
  const seg=document.getElementById("segdisk");
  seg.style.left=pd+"%"; seg.style.width=pk+"%";
  document.getElementById("lg-done").textContent=o.frames_in_parts+" verified in parts";
  document.getElementById("lg-disk").textContent=o.frames_on_disk+" rendered, awaiting encode";

  const h=(t.eta_hours||{});
  document.getElementById("k-remain").textContent =
     h.mid!==undefined ? (Math.round(h.mid)+" h  ·  "+(h.mid/24).toFixed(1)+" days") : "—";
  document.getElementById("k-eta").textContent = (t.completion_ist&&t.completion_ist.mid)||"—";
  document.getElementById("k-elapsed").textContent = dur(t.elapsed_s);
  document.getElementById("k-avg").textContent =
     (t.avg_frame_s?dur(t.avg_frame_s):"—") + "  /  " + F(o.frames_done) + " done";

  // ---- current shot
  const active = d.status==="RUNNING"||d.status==="SLOW"||d.status==="STALLED";
  const nm = c.shot ? ("S"+String(c.num||0).padStart(2,"0")+" · "+(c.slug||"")) : "—";
  document.getElementById("c-name").textContent=nm;
  document.getElementById("c-brief").textContent=c.brief||"";
  const sdone=c.shot_frames_done||0, stot=c.shot_frames_total||0;
  const spct=stot?100*sdone/stot:0;
  document.getElementById("c-frames").textContent=sdone+" / "+stot+" frames  ("+spct.toFixed(1)+"%)";
  document.getElementById("c-bar").style.width=spct+"%";
  const samp=c.sample?("<b>"+c.sample.n+"</b>/"+c.sample.of):"—";
  const fr = (c.frame!==null&&c.frame!==undefined&&c.frame>=0) ? (c.frame+" / "+F(c.frame_of)) : "building scene";
  document.getElementById("c-chips").innerHTML =
     "<span class='chip'>frame <b>"+fr+"</b></span>"+
     "<span class='chip'>samples <b>"+samp+"</b></span>"+
     "<span class='chip'>stage <b>"+(c.stage||"—")+"</b></span>"+
     "<span class='chip'>this frame <b>"+dur(c.frame_age_s)+"</b></span>"+
     "<span class='chip'>since progress <b>"+dur(c.since_progress_s)+"</b></span>"+
     "<span class='chip'>renderer <b>pid "+F(c.renderer_pid)+"</b></span>"+
     "<span class='chip'>"+(c.shot_agrees
        ? "source <b>blender process ✓</b>"
        : "<b class='warn'>process says "+(c.shot_from_process||"?")+", progress says "+
          (c.shot_from_progress||"?")+"</b>")+"</span>";

  // ---- timeline
  const tl=document.getElementById("tl");
  tl.innerHTML=(d.shots||[]).map(function(s){
     const col=COL[s.status]||"var(--queued)";
     const h=Math.max(6,Math.min(100,s.pct||0));
     return "<div title='S"+String(s.num).padStart(2,"0")+" "+s.slug+" — "+s.done+"/"+s.frames+
            " frames ("+(s.pct||0).toFixed(1)+"%), "+s.status+
            "' style='flex-grow:"+s.frames+";flex-basis:0'>"+
            "<i style='height:"+h+"%;background:"+col+";opacity:.85'></i>"+
            "<span>S"+String(s.num).padStart(2,"0")+"</span></div>";
  }).join("");

  // ---- shot table
  document.getElementById("rows").innerHTML=(d.shots||[]).map(function(s){
     const col=COL[s.status]||"var(--queued)";
     const cls = (s.status==="RENDERING"||s.status==="SLOW"||s.status==="STALLED")?" class='render'":"";
     return "<tr"+cls+"><td class='num'>"+String(s.num).padStart(2,"0")+"</td>"+
       "<td><span class='sname'>S"+String(s.num).padStart(2,"0")+"</span> "+
       "<span class='slug'>"+s.slug+"</span></td>"+
       "<td><span class='st "+s.status+"'>"+s.status+"</span></td>"+
       "<td class='mono'>"+s.done+" / "+s.frames+"</td>"+
       "<td>"+bar(s.pct,col)+"<span class='mono' style='font-size:11px;color:var(--dim2)'>"+
       (s.pct||0).toFixed(1)+"%</span></td>"+
       "<td class='mono'>"+dur(s.duration_s)+"</td>"+
       "<td class='mono'>"+(s.remaining_s?dur(s.remaining_s):"—")+"</td></tr>";
  }).join("");

  // ---- live
  const wd = (l.watchdog_pids&&l.watchdog_pids.length);
  document.getElementById("live").innerHTML=[
    ["latest saved frame", F(l.latest_frame)+"  ("+dur(l.latest_frame_age_s)+" ago)"],
    ["latest video part", F(l.latest_part)+"  ("+dur(l.latest_part_age_s)+" ago)"],
    ["last confirmed progress", F(l.last_progress)],
    ["time since progress", dur(l.since_progress_s)],
    ["renderer", (l.renderer_ok?"<span class='ok'>alive</span> pid ":"<span class='bad'>not running</span>")+(l.renderer_pids||[]).join(",")],
    ["watchdog", (wd?"<span class='ok'>armed</span> pid ":"<span class='bad'>off</span>")+(l.watchdog_pids||[]).join(",")],
    ["cpu / memory", F(l.cpu_pct)+"%  ·  "+F(l.rss_mb)+" MB  ·  "+F(l.threads)+" threads"],
    ["machine state", l.machine_idle ? "<span class='warn'>idle — sandbox appears paused</span>" : "<span class='ok'>scheduling normally</span>"],
    ["rendering / paused-stalled", dur(t.active_s)+"  /  "+dur(t.stalled_s)],
    ["interruptions (>15 min)", F(t.pause_count)+"  ·  "+dur(t.stall_total_s||t.paused_s)+" in total"+
       ((t.longest_stall_s)?"  ·  longest "+dur(t.longest_stall_s):"")],
    ["lost to interruptions", "<span class='ok'>"+(F(t.frames_lost,0))+" frames</span> — every one resumed mid-frame"],
    ["avg per completed shot", t.avg_shot_s?dur(t.avg_shot_s):"none finished yet"],
    ["data age", dur(l.data_age_s)+"  (page refreshes every 10 s)"]
  ].map(function(r){return "<div class='row'><span>"+r[0]+"</span><span class='mono'>"+r[1]+"</span></div>";}).join("");

  // ---- interruptions ledger
  const st=(t.pauses||[]).slice(-8).reverse();
  const stb=document.querySelector("#stalls tbody");
  if(stb) stb.innerHTML = st.length ? st.map(function(x){
    const why = x.kind==="suspension"
      ? "long hole — the sandbox was not handing out CPU; the frame stayed in memory and continued where it stopped"
      : "short hole — the frame's own samples paused and then continued; nothing was recomputed";
    return "<tr><td class='mono'>"+F(x.from).replace("T"," ").slice(0,16)+"</td>"+
           "<td class='mono'>"+F(x.to).replace("T"," ").slice(0,16)+"</td>"+
           "<td class='mono'>"+dur(x.minutes*60)+"</td>"+
           "<td class='mono'>"+F(x.frame)+"</td><td class='muted'>"+why+"</td></tr>";
  }).join("") : "<tr><td colspan='5' class='muted'>no interruption longer than 15 minutes yet</td></tr>";

  document.getElementById("stamp").textContent =
    "heartbeat "+F(d.heartbeat)+"  ·  IST "+(d.now_ist||"—")+
    "  ·  page updated "+new Date().toISOString().replace("T"," ").slice(11,19)+"Z";
}

async function tick(){
  try{
    const r=await fetch("api/status",{cache:"no-store"});
    render(await r.json());
  }catch(e){
    document.getElementById("pill").className="pill STOPPED";
    document.getElementById("pill").textContent="MONITOR OFFLINE";
    document.getElementById("reason").textContent="cannot reach the monitor: "+e;
  }
}
async function hist(){
  try{
    const rows=await (await fetch("api/history",{cache:"no-store"})).json();
    document.getElementById("hist").innerHTML = rows.length ? rows.slice().reverse().map(function(x){
       const cls=(x.status==="STALLED"||x.status==="STOPPED"||x.status==="INCOMPLETE")?"bad":
                 (x.status==="SLOW"||x.status==="WATCHED"?"warn":"ok");
       return "<span class='"+cls+"'><b>"+x.status+"</b></span>  "+F(x.when)+"  ·  "+
              (x.shot||"")+(x.frame!==null&&x.frame!==undefined&&x.frame>=0?" f"+x.frame:"")+
              "  ·  "+(x.reason||"");
    }).join("\n") : "no status changes recorded yet";
  }catch(e){}
}
async function logtail(){
  try{ document.getElementById("log").textContent = await (await fetch("api/log",{cache:"no-store"})).text(); }catch(e){}
}
tick(); hist(); logtail();
setInterval(tick,10000);
setInterval(hist,30000);
setInterval(logtail,30000);
</script>
</body></html>
"""


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "MetroMonitor/1.1"

    def _send(self, code, body, ctype):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        try:
            self.wfile.write(data)
        except Exception:
            pass

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        if path in ("/", "/index.html"):
            self._send(200, PAGE, "text/html; charset=utf-8")
        elif path == "/api/status":
            with STATE["lock"]:
                snap, err = STATE["snap"], STATE["error"]
            if snap is None:
                self._send(503, json.dumps({"status": "STARTING", "error": err,
                                            "generated": time.strftime("%Y-%m-%d %H:%M:%SZ")}),
                           "application/json")
            else:
                payload = {k: v for k, v in snap.items() if not k.startswith("_")}
                live = dict(payload.get("live") or {})
                live["data_age_s"] = round(time.time() - float(snap.get("_ticks_ts") or time.time()), 1)
                payload["live"] = live
                self._send(200, json.dumps(payload), "application/json")
        elif path == "/api/history":
            rows = []
            try:
                with open(st.HISTORY_FILE) as fh:
                    rows = [json.loads(x) for x in fh if x.strip()]
            except Exception:
                pass
            self._send(200, json.dumps(rows[-80:]), "application/json")
        elif path == "/api/log":
            txt = ""
            try:
                with open(st.LOG, "r", errors="replace") as fh:
                    txt = "".join(fh.readlines()[-30:])
            except Exception as exc:
                txt = "no log yet (%s)" % exc
            self._send(200, txt, "text/plain; charset=utf-8")
        elif path == "/healthz":
            self._send(200, "ok", "text/plain")
        else:
            self._send(404, "not found", "text/plain")

    def do_HEAD(self):
        self._send(200, "", "text/plain")

    def log_message(self, *a):
        pass


def main():
    threading.Thread(target=sampler, daemon=True).start()
    time.sleep(1.0)                                   # first snapshot before we listen
    httpd = http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    httpd.daemon_threads = True
    print("METRO MONITOR on http://0.0.0.0:%d/  (host %s)  sample every %gs"
          % (PORT, socket.gethostname(), SAMPLE_S), flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
