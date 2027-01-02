"""Render the live dashboard's data to a PNG, for a snapshot you can keep or paste.

The dashboard itself is the live page (`python3 3d/monitor.py`); this draws the same numbers
from `film_final/status.json` so there is a picture of the state at a moment in time.  It reads
only, touches no render state, and takes well under a second.

  python3 3d/dashboard_snapshot.py [out.png]
"""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
STATUS = os.path.join(HERE, "film_final/status.json")
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "MH_DASHBOARD.png")

W, H = 1400, 1760
BG = (8, 10, 13)
PANEL = (16, 21, 28)
LINE = (30, 40, 54)
INK = (219, 228, 238)
DIM = (125, 143, 166)
DIM2 = (85, 103, 124)
GREEN = (34, 197, 94)
BLUE = (59, 130, 246)
AMBER = (245, 158, 11)
RED = (239, 68, 68)
VIOLET = (139, 92, 246)
GREY = (43, 53, 67)
CYAN = (34, 211, 238)

FONTS = "/usr/share/fonts/truetype/dejavu"


def font(size, bold=False, mono=False):
    name = ("DejaVuSansMono%s.ttf" % ("-Bold" if bold else "")) if mono else \
           ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")
    try:
        return ImageFont.truetype(os.path.join(FONTS, name), size)
    except Exception:
        return ImageFont.load_default()


def dur(s):
    if s is None:
        return "—"
    s = int(max(0, s))
    if s < 60:
        return "%ds" % s
    if s < 3600:
        return "%dm%02ds" % (s // 60, s % 60)
    if s < 86400:
        return "%dh%02dm" % (s // 3600, (s % 3600) // 60)
    return "%dd%02dh" % (s // 86400, (s % 86400) // 3600)


def clock(s):
    if s is None:
        return "—"
    s = int(max(0, s))
    return "%d:%02d:%02d" % (s // 3600, (s % 3600) // 60, s % 60)


def main():
    d = json.load(open(STATUS))
    o, c, t, l, shots = d["overall"], d["current"], d["time"], d["live"], d["shots"]
    img = Image.new("RGB", (W, int(H)), BG)
    dr = ImageDraw.Draw(img)
    F = font

    dr.text((34, 30), "THE LAST METRO   ·   1920×1080 / 16 spp   ·   RENDER PROGRESS",
            font=F(15, True), fill=DIM)
    col = {"RUNNING": GREEN, "SLOW": AMBER, "STALLED": RED, "STOPPED": RED,
           "COMPLETED": CYAN}.get(d["status"], DIM)
    w = dr.textlength(d["status"], font=F(17, True))
    dr.rounded_rectangle((34, 62, 34 + w + 30, 98), radius=18, outline=col, width=2)
    dr.text((34 + 15, 70), d["status"], font=F(17, True), fill=col)
    dr.text((34 + w + 46, 74), d["reason"][:110], font=F(14), fill=(159, 176, 195))
    dr.text((34, 112), "heartbeat %s   ·   IST %s" % (d.get("heartbeat"), d.get("now_ist") or ""),
            font=F(12, mono=True), fill=DIM2)

    # ---- hero
    dr.rounded_rectangle((34, 140, 1330, 380), radius=16, fill=PANEL, outline=LINE)
    dr.text((60, 158), "%.2f%%" % o["pct"], font=F(96, True), fill=(232, 242, 255))
    dr.text((62, 268), "%d of %d frames   ·   %s of %s of film rendered   ·   %d of %d shots"
            % (o["frames_done"], o["frames_total"], clock(o["seconds_done"]),
               clock(o["seconds_total"]), o["shots_done"], o["shots_total"]),
            font=F(16), fill=DIM)
    bx0, bx1, by0, by1 = 62, 1300, 320, 344
    dr.rounded_rectangle((bx0, by0, bx1, by1), radius=8, fill=(11, 16, 22), outline=LINE)
    span = bx1 - bx0
    pd = span * o["frames_in_parts"] / max(1, o["frames_total"])
    pk = span * o["frames_on_disk"] / max(1, o["frames_total"])
    if pd > 0:
        dr.rounded_rectangle((bx0 + 1, by0 + 1, bx0 + pd, by1 - 1), radius=7, fill=GREEN)
    if pk > 0:
        dr.rectangle((bx0 + pd, by0 + 1, min(bx1 - 1, bx0 + pd + max(3, pk)), by1 - 1), fill=BLUE)
    dr.text((62, 352), "verified in parts: %d      rendered awaiting encode: %d      remaining: %d"
            % (o["frames_in_parts"], o["frames_on_disk"], o["frames_remaining"]),
            font=F(12), fill=DIM2)

    # ---- KPI boxes
    h = t.get("eta_hours") or {}
    kpis = [
        ("EXPECTED TIME REMAINING", "%.0f h  ·  %.1f days" % (h.get("mid", 0), h.get("mid", 0) / 24)),
        ("EXPECTED COMPLETION (IST)", (t.get("completion_ist") or {}).get("mid", "—")),
        ("ELAPSED RENDERING", dur(t.get("elapsed_s"))),
        ("AVG PER FRAME", dur(t.get("avg_frame_s"))),
    ]
    bw, gap = 630, 18
    for i, (k, v) in enumerate(kpis):
        x0 = 34 + (i % 2) * (bw + gap)
        y0 = 398 + (i // 2) * 96
        dr.rounded_rectangle((x0, y0, x0 + bw, y0 + 82), radius=14, fill=PANEL, outline=LINE)
        dr.text((x0 + 18, y0 + 14), v, font=F(20, True), fill=INK)
        dr.text((x0 + 18, y0 + 50), k, font=F(11, True), fill=DIM2)

    # ---- current shot
    y = 604
    dr.text((34, y), "CURRENT SHOT", font=F(12, True), fill=DIM2)
    y += 22
    dr.rounded_rectangle((34, y, 1330, y + 150), radius=14, fill=PANEL, outline=LINE)
    name = ("S%02d · %s" % (c.get("num") or 0, c.get("slug") or "—")) if c.get("shot") else "—"
    dr.text((54, y + 16), name, font=F(24, True), fill=INK)
    dr.text((54, y + 50), c.get("brief") or "", font=F(14), fill=DIM)
    chips = [
        # NB: `or -1` would turn frame 0 into "building scene" -- 0 is a real frame number
        "frame %s" % (("%s / %s" % (c["frame"], c["frame_of"]))
                      if (c.get("frame") if c.get("frame") is not None else -1) >= 0
                      else "building scene"),
        "samples %s" % (("%d/%d" % (c["sample"]["n"], c["sample"]["of"])) if c.get("sample") else "—"),
        "stage %s" % (c.get("stage") or "—"),
        "this frame %s" % dur(c.get("frame_age_s")),
        "since progress %s" % dur(c.get("since_progress_s")),
        "%d / %d frames" % (c.get("shot_frames_done") or 0, c.get("shot_frames_total") or 0),
        "renderer pid %s" % (c.get("renderer_pid") or "—"),
        ("source blender process ✓" if c.get("shot_agrees")
         else "process %s vs progress %s" % (c.get("shot_from_process"), c.get("shot_from_progress"))),
    ]
    x = 54
    for s_ in chips:
        wch = dr.textlength(s_, font=F(13)) + 22
        dr.rounded_rectangle((x, y + 92, x + wch, y + 120), radius=8, fill=(11, 17, 24), outline=LINE)
        dr.text((x + 11, y + 98), s_, font=F(13), fill=(169, 186, 205))
        x += wch + 10
    spct = 100.0 * (c.get("shot_frames_done") or 0) / max(1, c.get("shot_frames_total") or 1)
    dr.rounded_rectangle((54, y + 128, 1310, y + 138), radius=5, fill=(11, 16, 22), outline=LINE)
    if spct > 0:
        dr.rounded_rectangle((55, y + 129, 54 + (1256 * spct / 100.0), y + 137), radius=4, fill=BLUE)

    # ---- timeline
    y += 180
    dr.text((34, y), "TIMELINE — ALL 25 SHOTS, WIDTH PROPORTIONAL TO FRAME COUNT",
            font=F(12, True), fill=DIM2)
    y += 24
    total = sum(s["frames"] for s in shots) or 1
    x = 34
    tlw = 1296
    for s in shots:
        wblk = tlw * s["frames"] / total - 2
        colr = {"COMPLETED": GREEN, "RENDERING": BLUE, "SLOW": AMBER, "STALLED": RED,
                "PARTIAL": VIOLET, "QUEUED": GREY}.get(s["status"], GREY)
        dr.rounded_rectangle((x, y, x + wblk, y + 46), radius=5, fill=(11, 16, 22), outline=LINE)
        if s["pct"] > 0:
            fh = max(3, 46 * s["pct"] / 100.0)
            dr.rectangle((x + 1, y + 45 - fh, x + wblk - 1, y + 45), fill=colr)
        dr.text((x + 3, y + 3), "S%02d" % s["num"], font=F(9), fill=DIM)
        x += wblk + 2

    # ---- shot table
    y += 72
    dr.text((34, y), "SHOT BY SHOT", font=F(12, True), fill=DIM2)
    y += 22
    cols = [34, 96, 392, 512, 660, 1010, 1160]
    for cx, head in zip(cols, ["#", "SHOT", "STATUS", "FRAMES", "PROGRESS", "RENDERED", "EST. LEFT"]):
        dr.text((cx, y), head, font=F(10, True), fill=DIM2)
    y += 20
    for s in shots:
        colr = {"COMPLETED": GREEN, "RENDERING": BLUE, "SLOW": AMBER, "STALLED": RED,
                "PARTIAL": VIOLET, "QUEUED": DIM}.get(s["status"], DIM)
        active = s["status"] in ("RENDERING", "SLOW", "STALLED")
        if active:
            dr.rectangle((28, y - 3, 1330, y + 20), fill=(13, 22, 35))
        dr.text((34, y), "%02d" % s["num"], font=F(12, mono=True), fill=DIM2)
        dr.text((96, y), "S%02d  %s" % (s["num"], s["slug"]), font=F(13), fill=INK)
        dr.text((400, y), s["status"], font=F(11, True), fill=colr)
        dr.text((520, y), "%d / %d" % (s["done"], s["frames"]), font=F(12, mono=True), fill=(169, 186, 205))
        dr.rounded_rectangle((660, y + 4, 880, y + 13), radius=4, fill=(11, 16, 22), outline=LINE)
        if s["pct"] > 0:
            dr.rounded_rectangle((661, y + 5, 660 + 218 * s["pct"] / 100.0, y + 12), radius=3, fill=colr)
        dr.text((905, y), "%.1f%%" % s["pct"], font=F(12, mono=True), fill=DIM)
        dr.text((1010, y), dur(s.get("duration_s")), font=F(12, mono=True), fill=(150, 168, 188))
        dr.text((1160, y), dur(s.get("remaining_s")) if s.get("remaining_s") else "—",
                font=F(12, mono=True), fill=(150, 168, 188))
        y += 23

    # ---- live + footer
    y += 14
    dr.text((34, y), "LIVE ACTIVITY", font=F(12, True), fill=DIM2)
    y += 22
    rows = [
        ("latest saved frame", "%s   (%s ago)" % (l.get("latest_frame"), dur(l.get("latest_frame_age_s")))),
        ("latest video part", "%s   (%s ago)" % (l.get("latest_part"), dur(l.get("latest_part_age_s")))),
        ("last confirmed progress", str(l.get("last_progress"))),
        ("renderer / watchdog", "pid %s  /  pid %s" % (",".join(map(str, l.get("renderer_pids") or [])) or "—",
                                                       ",".join(map(str, l.get("watchdog_pids") or [])) or "—")),
        ("cpu / memory", "%s%%   %s MB   %s threads" % (l.get("cpu_pct"), l.get("rss_mb"), l.get("threads"))),
        ("rendering / paused-or-stalled", "%s  /  %s" % (dur(t.get("active_s")), dur(t.get("stalled_s")))),
        ("interruptions (>15 min)",
         "%s   %s in total   longest %s" % (t.get("pause_count"),
                                            dur(t.get("stall_total_s") or t.get("paused_s")),
                                            dur(t.get("longest_stall_s") or 0))),
        ("lost to interruptions",
         "%s frames — every one resumed mid-frame" % (t.get("frames_lost", 0))),
        ("renderer / watchdog health",
         "%s / %s" % ("renderer alive" if l.get("renderer_ok") else "renderer gone",
                      "watchdog armed" if l.get("watchdog_ok") else "watchdog off")),
    ]
    for k, v in rows:
        dr.text((34, y), k, font=F(13), fill=DIM)
        dr.text((300, y), str(v), font=F(13, mono=True), fill=INK)
        y += 21

    # ---- interruption ledger
    stalls = (t.get("pauses") or [])[-4:][::-1]
    if stalls:
        y += 12
        dr.text((34, y), "LAST INTERRUPTIONS", font=F(12, True), fill=DIM2)
        y += 20
        for x in stalls:
            when = "%s → %s" % (str(x.get("from"))[11:16], str(x.get("to"))[11:16])
            verdict = ("long hole: the sandbox stopped handing out CPU; the frame stayed in "
                       "memory and continued where it stopped" if x.get("kind") == "suspension"
                       else "short hole: the frame's samples paused, then continued; nothing recomputed")
            dr.text((34, y), when, font=F(13, mono=True), fill=INK)
            dr.text((215, y), dur(x.get("minutes", 0) * 60), font=F(13, mono=True), fill=AMBER)
            dr.text((300, y), x.get("frame") or "—", font=F(13, mono=True), fill=DIM)
            dr.text((410, y), verdict, font=F(12), fill=DIM2)
            y += 20

    dr.text((34, y + 14),
            "Static snapshot of the live dashboard (python3 3d/monitor.py → http://0.0.0.0:8787/). "
            "Counts only genuinely completed frames; the frame in flight is never counted.",
            font=F(11), fill=DIM2)
    img = img.crop((0, 0, W, min(y + 50, img.height)))
    img.save(OUT)
    print("wrote", OUT, img.size)


if __name__ == "__main__":
    main()
