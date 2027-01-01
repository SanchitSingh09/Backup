"""Live dashboard for THE LAST METRO render -- read-only, runs beside the pass.

  python3 3d/monitor.py                 # http://<host>:8787/  (binds 0.0.0.0)
  MONITOR_PORT=9000 python3 3d/monitor.py

Serves one page that polls `/api/status` every 10 s.  A sampler thread takes a snapshot every
10 s and writes `film_final/status.json`, so the same numbers are available to `3d/status.py`,
to this page, and to any file reader, with one source of truth.

Nothing here touches the renderer: it reads `/tmp/frames_final/progress.json`, the frame PNGs,
the parts, `/proc` and the pass's log.  It costs a few file reads every ten seconds.

The heartbeat (`film_final/heartbeat.json`) is rewritten every 30 s no matter what the renderer
is doing, so "the monitor is alive" stays answerable while a single frame grinds for an hour.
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


PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>THE LAST METRO — render status</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
 :root { color-scheme: dark; }
 body { background:#0b0d10; color:#d7dde5; font:14px/1.45 ui-monospace,SFMono-Regular,Menlo,monospace;
        margin:0; padding:22px 26px 60px; }
 h1 { font-size:15px; letter-spacing:.16em; text-transform:uppercase; color:#8fa3b8;
      font-weight:600; margin:0 0 14px; }
 .badge { display:inline-block; padding:6px 14px; border-radius:4px; font-weight:700;
          letter-spacing:.14em; font-size:15px; }
 .RUNNING  { background:#0d2f1c; color:#4ade80; border:1px solid #1c6b3f; }
 .SLOW     { background:#31260a; color:#fbbf24; border:1px solid #7a5a12; }
 .STALLED  { background:#341414; color:#f87171; border:1px solid #7f2222; }
 .STOPPED  { background:#2a1515; color:#fca5a5; border:1px solid #6b2020; }
 .COMPLETED{ background:#0c2c34; color:#22d3ee; border:1px solid #155e6b; }
 #reason { margin:10px 0 20px; color:#9fb0c3; max-width:1000px; }
 table { border-collapse:collapse; width:100%; max-width:1000px; }
 td { padding:4px 10px 4px 0; vertical-align:top; border-bottom:1px solid #171b21; }
 td.k { color:#6f8299; width:190px; white-space:nowrap; }
 .bar { height:8px; background:#14181e; border-radius:4px; width:100%; max-width:520px;
        overflow:hidden; margin-top:5px; }
 .bar > i { display:block; height:100%; background:#2f81f7; }
 h2 { font-size:12px; letter-spacing:.14em; text-transform:uppercase; color:#6f8299;
      margin:26px 0 8px; font-weight:600; }
 pre { background:#0f1216; border:1px solid #171b21; padding:10px 12px; overflow:auto;
       max-height:260px; font-size:12px; color:#93a4b8; margin:0; }
 .ev { font-size:12.5px; } .ev b { color:#cbd5e1; font-weight:600; }
 .warn { color:#fbbf24; } .bad { color:#f87171; } .ok { color:#4ade80; }
 #stamp { color:#55677c; margin-top:22px; font-size:12px; }
</style></head><body>
<h1>THE LAST METRO — 1920×1080 / 16 spp</h1>
<div><span id="badge" class="badge">…</span></div>
<div id="reason">reading…</div>
<table>
 <tr><td class="k">shot / frame</td><td id="shot">–</td></tr>
 <tr><td class="k">stage</td><td id="stage">–</td></tr>
 <tr><td class="k">samples</td><td id="samples">–</td></tr>
 <tr><td class="k">current frame time</td><td id="ft">–</td></tr>
 <tr><td class="k">since last progress</td><td id="sp">–</td></tr>
 <tr><td class="k">frames done</td><td id="fd">–</td></tr>
 <tr><td class="k">shots done</td><td id="sd">–</td></tr>
 <tr><td class="k">latest saved frame</td><td id="lf">–</td></tr>
 <tr><td class="k">latest video part</td><td id="lp">–</td></tr>
 <tr><td class="k">renderer cpu / rss</td><td id="cpu">–</td></tr>
 <tr><td class="k">estimate</td><td id="eta">–</td></tr>
 <tr><td class="k">monitor heartbeat</td><td id="hb">–</td></tr>
</table>
<h2>history — interruptions and recoveries</h2>
<pre id="hist">…</pre>
<h2>pass log (tail)</h2>
<pre id="log">…</pre>
<div id="stamp">updating every 10 s · page loads its own numbers from /api/status</div>
<script>
function dur(s){ if(s===null||s===undefined) return "–";
  s=Math.max(0,Math.round(s)); if(s<120) return s+" s";
  if(s<7200) return Math.floor(s/60)+"m "+String(s%60).padStart(2,"0")+"s";
  return Math.floor(s/3600)+"h "+String(Math.floor((s%3600)/60)).padStart(2,"0")+"m"; }
async function tick(){
  try{
    const r = await fetch("api/status", {cache:"no-store"});
    const s = await r.json();
    const b = document.getElementById("badge");
    b.className = "badge " + s.status; b.textContent = s.status;
    document.getElementById("reason").textContent = s.reason || "";
    document.getElementById("shot").textContent =
      (s.shot||"–") + "   frame " + (s.frame===null||s.frame===undefined?"–":s.frame) +
      " / " + (s.frame_of||"–");
    document.getElementById("stage").textContent = s.stage || "–";
    document.getElementById("samples").textContent = s.sample ? (s.sample.n+" / "+s.sample.of) : "–";
    document.getElementById("ft").textContent = dur(s.frame_age_s) + "   (expected " + dur(s.frame_expected_s) + ")";
    document.getElementById("sp").textContent = dur(s.since_progress_s);
    document.getElementById("fd").innerHTML = s.frames_done + " / " + s.frames_total +
      "   (" + s.frames_this_shot + " on disk for " + (s.shot||"?") + ")" +
      "<div class='bar'><i style='width:" + Math.min(100,100*s.frames_done/Math.max(1,s.frames_total)) + "%'></i></div>";
    document.getElementById("sd").innerHTML = s.shots_done + " / " + s.shots_total +
      "<div class='bar'><i style='width:" + Math.min(100,100*s.shots_done/Math.max(1,s.shots_total)) + "%'></i></div>";
    document.getElementById("lf").textContent = (s.latest_frame||"none") + "   (" + dur(s.latest_frame_age_s) + " ago)";
    document.getElementById("lp").textContent = (s.latest_part||"none yet") + "   (" + dur(s.latest_part_age_s) + " ago)";
    document.getElementById("cpu").textContent = (s.cpu_pct===null?"–":s.cpu_pct+" %") +
      "   " + s.rss_mb + " MB   threads " + s.threads + "   pid " + (s.pids||[]).join(",");
    if(s.eta && s.eta.hours){
      const h=s.eta.hours, c=s.eta.completion;
      document.getElementById("eta").textContent =
        Math.round(h.best)+" h best / "+Math.round(h.mid)+" h expected / "+Math.round(h.worst)+" h worst" +
        "   → " + c.mid + " UTC (expected)";
    } else { document.getElementById("eta").textContent = "–"; }
    document.getElementById("hb").textContent = s.heartbeat;
    document.getElementById("stamp").textContent = "last poll " + new Date().toISOString().replace("T"," ").slice(0,19) + "Z";
  }catch(e){ document.getElementById("reason").textContent = "monitor unreachable: " + e; }
}
async function hist(){
  try{
    const r = await fetch("api/history", {cache:"no-store"});
    const rows = await r.json();
    document.getElementById("hist").innerHTML = rows.length ? rows.map(function(x){
      const cls = x.status==="STALLED"||x.status==="STOPPED" ? "bad" :
                  (x.status==="SLOW" ? "warn" : "ok");
      return "<span class='ev'><b class='"+cls+"'>"+x.status+"</b>  "+x.when+"  ·  "+
             (x.shot||"")+" "+(x.frame===null||x.frame===undefined?"":"f"+x.frame)+
             "  ·  "+(x.reason||"")+"</span>";
    }).join("<br>") : "no status changes yet";
  }catch(e){}
}
async function logtail(){
  try{
    const r = await fetch("api/log", {cache:"no-store"});
    document.getElementById("log").textContent = await r.text();
  }catch(e){}
}
tick(); hist(); logtail();
setInterval(tick, 10000); setInterval(hist, 30000); setInterval(logtail, 30000);
</script>
</body></html>
"""


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "MetroMonitor/1.0"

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
                snap = STATE["snap"]
                err = STATE["error"]
            if snap is None:
                self._send(503, json.dumps({"status": "STARTING", "error": err}),
                           "application/json")
            else:
                payload = {k: v for k, v in snap.items() if not k.startswith("_")}
                self._send(200, json.dumps(payload), "application/json")
        elif path == "/api/history":
            rows = []
            try:
                with open(st.HISTORY_FILE) as fh:
                    rows = [json.loads(x) for x in fh if x.strip()]
            except Exception:
                pass
            self._send(200, json.dumps(rows[-60:]), "application/json")
        elif path == "/api/log":
            txt = ""
            try:
                with open(st.LOG, "r", errors="replace") as fh:
                    txt = "".join(fh.readlines()[-25:])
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
    host = socket.gethostname()
    print("METRO MONITOR on http://0.0.0.0:%d/  (host %s)  sample every %gs"
          % (PORT, host, SAMPLE_S), flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
