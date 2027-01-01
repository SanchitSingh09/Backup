"""The reel's exposure targets, derived from the measured blocking pass (§144).

Every number here is a measurement, and the targets are *computed* from the
measurements rather than typed, so a transcription slip cannot creep back in.

BASE is each shot's mean 8-bit luminance with no grade applied, averaged over
both frames of the shot.  The first grade pass (§145, revision 1) graded against
frame 1 alone, which is why s09 -- frame 0 = 63.1, frame 1 = 22.0 -- received an
EV that drove its frame 0 to 118.  One statistic, used by the targets and by the
checker: the mean of every frame the shot has.

TARGET is a power law through BASE,

    target = TOP * (base / BASE_MAX) ** GAMMA

which keeps the film's own shape (its two brightest shots, s04/s05, are adjacent
in the cut, so the top of the curve is a step, not a jump) while bringing the
5.2x spread down to 1.48x top-to-bottom and 1.33x for the worst cut in shot
order.  1.33x is where the eye stops re-adapting between shots.
"""

TOP = 65.0
GAMMA = 0.2365
TOL = 0.10          # a shot passes when its measured mean is within 10 %

BASE = {
    "s01": 38.15, "s02": 35.85, "s03": 43.60, "s04": 123.55, "s05": 123.80,
    "s06": 37.75, "s07": 38.30, "s08": 39.50, "s09": 42.55, "s10": 23.80,
    "s11": 67.15, "s12": 65.85, "s13": 80.25, "s14": 88.35, "s15": 96.60,
    "s16": 72.75, "s17": 25.75, "s18": 50.00, "s19": 93.65, "s20": 68.35,
    "s21": 70.70, "s22": 61.10, "s23": 89.90, "s24": 28.80, "s25": 37.60,
}

BASE_MAX = max(BASE.values())

TARGET = {s: round(TOP * (b / BASE_MAX) ** GAMMA, 1) for s, b in BASE.items()}


def worst_cut(order=None):
    """Largest brightness step between neighbouring shots, in shot order."""
    order = order or sorted(TARGET)
    worst, where = 1.0, None
    for a, b in zip(order, order[1:]):
        r = max(TARGET[a], TARGET[b]) / min(TARGET[a], TARGET[b])
        if r > worst:
            worst, where = r, (a, b)
    return worst, where


if __name__ == "__main__":
    for s in sorted(TARGET):
        print("%s  base %6.2f  target %5.1f" % (s, BASE[s], TARGET[s]))
    r, where = worst_cut()
    print("range %.1f..%.1f  (%.2fx)  worst cut %.2fx at %s"
          % (min(TARGET.values()), max(TARGET.values()),
             max(TARGET.values()) / min(TARGET.values()), r, where))
