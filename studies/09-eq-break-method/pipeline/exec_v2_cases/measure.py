"""Measure the user's 1m EQ lines on OANDA 1m data (cases with data).
Index 75 in every window = first 1m bar after the 1h close (t_close).
Touch indices were read off the user's charts and matched to OANDA bars.
"""
import json, numpy as np

CASES = {
 # name: file, dir(+1 long/-1 short), touch indices (bars whose low/body form the line), break idx (user), user line price, note
 "C1 USDJPY 11-16 01:00": ("c01_usdjpy.json", -1, [54, 55, 71], 85, 159.378, "both swings before close"),
 "C2 SPX 11-16 09:00":    ("c02_spx.json",    -1, [85, 86, 101, 104], 105, 7516.6, "09:30 open bar"),
 "C3 US30 11-16 10:00":   ("c03_us30.json",   -1, [79, 80, 82, 84], 85, 52048.6, "FXCM on chart; OANDA shape differs"),
 "C4 USDJPY 11-16 22:00": ("c04_usdjpy.json", -1, [78, 79, 81, 82], 89, 159.355, "churn floor + micro bounce"),
 "C5 XAU 11-17 15:00":    ("c05_xau.json",    -1, [75, 76, 80, 81], None, 3843.6, "line at bodies, not wicks"),
 "C6 AUD 11-17 21:00":    ("c06_aud.json",    -1, [76, 77, 92, 93], 123, 0.67225, "break 48 min -> timeout"),
 "C9 SPX 11-19 12:00":    ("c09_spx.json",    -1, [89, 91, 92, 93, 94], None, 7207.2, "floor above spike low"),
}

def load(f):
    d = json.load(open("data/" + f))
    return {k: np.array(d[k], float) for k in "ohlc"}

def atr1m(b, i, n=14):
    h, l, c = b["h"], b["l"], b["c"]
    tr = [max(h[j] - l[j], abs(h[j] - c[j - 1]), abs(l[j] - c[j - 1])) for j in range(i - n, i)]
    return float(np.mean(tr))

for name, (f, d, touch, brk, line, note) in CASES.items():
    b = load(f)
    A = atr1m(b, 75)
    ext = b["l"] if d < 0 else b["h"]
    bodyx = np.minimum(b["o"], b["c"]) if d < 0 else np.maximum(b["o"], b["c"])
    tp = ext[touch]
    first, last = touch[0], touch[-1]
    # bounce between first and last touch (away from line, i.e. up for EQL)
    seg = slice(first + 1, last)
    if d < 0:
        bounce = (b["h"][seg].max() - line) if last - first > 1 else 0
    else:
        bounce = (line - b["l"][seg].min()) if last - first > 1 else 0
    # approach: how far price came from before first touch (12 bars)
    pre = slice(max(0, first - 15), first)
    appr = (b["h"][pre].max() - line) if d < 0 else (line - b["l"][pre].min())
    print(f"\n{name}  ({note})")
    print(f"  1m ATR14 at close = {A:.5g}")
    print(f"  touches idx {touch} -> rel. to close {[t-75 for t in touch]} min; ext {np.round(tp,5).tolist()}")
    print(f"  bodies at touches {np.round(bodyx[touch],5).tolist()}")
    print(f"  spread of touch extremes = {np.ptp(tp):.5g} = {np.ptp(tp)/A:.2f} ATR1m")
    print(f"  span first->last = {last-first} bars; bounce between = {bounce:.5g} = {bounce/A:.2f} ATR1m")
    print(f"  approach (15 bars before 1st touch) = {appr/A:.2f} ATR1m")
    if brk is not None:
        rng = b["h"][brk] - b["l"][brk]
        print(f"  break bar idx {brk} (+{brk-75} min after close), range = {rng/A:.2f} ATR1m, close beyond line by {abs(b['c'][brk]-line)/A:.2f} ATR1m")
        # pullback (origin) between last touch and break
        seg2 = slice(last + 1, brk + 1)
        if d < 0:
            orig = b["h"][last + 1:brk + 1].max()
            print(f"  origin high between last touch and break = {orig:.5g} ({(orig-b['c'][brk])/A:.2f} ATR1m from entry)")
        else:
            orig = b["l"][last + 1:brk + 1].min()
            print(f"  origin low = {orig:.5g} ({(b['c'][brk]-orig)/A:.2f} ATR1m)")
