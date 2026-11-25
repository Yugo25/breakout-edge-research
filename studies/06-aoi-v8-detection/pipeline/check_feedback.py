"""第8版の候補を、フィードバック F1〜F20（studies/06-aoi-v8-detection/feedback/）と照らし合わせる（F7 は表示、F16 はまだブレイクしていない線なので除く）。

使い方: python3 studies/06-aoi-v8-detection/pipeline/check_feedback.py [algo=v8|v81] [key=value ...]   例: algo=v81 tip=0.2
"""
import datetime as dt
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/feedback"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import diagnose as D  # noqa: E402
import line_aoi as V  # noqa: E402
import cli  # noqa: E402

TZ = ZoneInfo("America/Toronto")
FB = ROOT / "studies/06-aoi-v8-detection/feedback/data"

# 期待：expect=(向き, ブレイク足, 線の下限, 線の上限, 本人の反応の足) / absent=(向き, 足の範囲, 線の下限, 線の上限)
CASES = [
    dict(id="F1", sym="SPX500USD", extra=FB / "SPX500USD_1h_2026-11-05_2026-11-09.json", rng=(2100, 2144),
         expect=[("long", 2142, 7425, 7435, [2103, 2121, 2122, 2123, 2124, 2132, 2133, 2134, 2141])]),
    dict(id="F2", sym="EURUSD", rng=(2165, 2215),
         expect=[("short", 2208, 1.1214, 1.1217, [2175, 2177, 2196, 2197, 2198, 2199, 2204, 2205])]),
    dict(id="F3", sym="NAS100USD", rng=(2040, 2080),
         expect=[("short", 2062, 27980, 28010, None), ("long", 2071, 28285, 28335, None)]),
    dict(id="F4", sym="XAUUSD", rng=(1862, 1880), absent=[("short", (1868, 1876), 4055, 4070)]),
    dict(id="F5", sym="XAUUSD", rng=(1830, 1862),
         expect=[("short", 1860, 4105, 4120, None)], absent=[("long", (1843, 1848), 4125, 4136)]),
    # F6（2026-11-09、第8.1版の indicator の画面）：本人「なぜ検出しているのか」
    dict(id="F6", sym="XAUUSD", rng=(1765, 1780), absent=[("long", (1768, 1776), 4175, 4185)]),       # 10-16 03:00 前後の 4180
    dict(id="F6", sym="XAUUSD", rng=(1600, 1615), absent=[("short", (1604, 1612), 4135, 4145)]),      # 10-07 00:00 前後の 4140
    dict(id="F6", sym="USDJPY", rng=(2180, 2195), absent=[("short", (2183, 2190), 158.08, 158.16)]),  # 11-04 21:00 前後の 158.13（安値 158.17〜158.21 の線は別）
    # F8（2026-11-09、第8.2版の indicator のリプレイ、XAUUSD 9月）：4395 より 4390 の線の方が良い（09-10 06:00 の下抜け）
    dict(id="F8", sym="XAUUSD", rng=(1170, 1180), expect=[("short", 1177, 4388, 4392, None)]),
    # F8 ②〜⑤：反発のあと大きく長く離れ、久しぶりに戻ってそのまま抜けた。「AOI のブレイクとは言えない」
    dict(id="F8", sym="XAUUSD", rng=(1185, 1186), absent=[("short", (1185, 1185), 4336, 4346)]),     # 09-10 14:00 の 4340
    dict(id="F8", sym="XAUUSD", rng=(1269, 1270), absent=[("long", (1269, 1269), 4333, 4343)]),      # 09-16 06:00 の 4338
    dict(id="F8", sym="XAUUSD", rng=(1294, 1295), absent=[("long", (1294, 1294), 4355, 4365)]),      # 09-17 08:00 の 4360
    dict(id="F8", sym="XAUUSD", rng=(1311, 1312), absent=[("long", (1311, 1311), 4375, 4385)]),      # 09-18 02:00 の 4380
    # F9（2026-11-09、第8.2版の indicator）：反応のあと離れた空白の期間があり、直下に戻ってそのまま抜けた。「幅ではなく時間の問題」
    dict(id="F9", sym="SPX500USD", rng=(2062, 2063), absent=[("short", (2062, 2062), 7523, 7533)]),   # 11-03 20:00 の 7528
    dict(id="F9", sym="SPX500USD", rng=(1780, 1781), absent=[("short", (1780, 1780), 7684, 7694)]),   # 10-16 13:00 の 7688
    dict(id="F9", sym="JP225USD", rng=(2062, 2063), absent=[("short", (2062, 2062), 61900, 62050)]),  # 11-03 20:00 の 61960
    # F10〜F20（2026-11-09、第8.3版の indicator）。expect_any=(向き, 足の範囲, 線の下限, 線の上限)：範囲のどこかで出ること
    dict(id="F10", sym="AUDUSD", rng=(2197, 2198), expect=[("short", 2197, 0.70010, 0.70035, None)]),        # 11-05 09:00 の 0.70020
    dict(id="F11", sym="XAUUSD", extra=FB / "XAUUSD_1h_2026-11-06_2026-11-09.json", rng=(2151, 2152),
         expect=[("long", 2151, 4128, 4134, None)]),                                                        # 11-09 14:00 の 4130
    dict(id="F12", sym="XAUUSD", rng=(1977, 1986), expect_any=[("short", (1977, 1985), 4019, 4030)]),        # 10-29 の 4028
    dict(id="F13", sym="GBPUSD", rng=(2148, 2149), absent=[("long", (2148, 2148), 1.3415, 1.3420)]),        # 11-03 08:00 の 1.34176
    dict(id="F14", sym="NZDUSD", rng=(2208, 2209), absent=[("short", (2208, 2208), 0.5589, 0.5594)]),       # 11-05 20:00 の 0.55915
    dict(id="F15", sym="EURJPY", extra=FB / "EURJPY_1h_2026-11-06_2026-11-09.json", rng=(2251, 2252),
         absent=[("long", (2251, 2251), 177.08, 177.16)]),                                                  # 11-09 15:00 の 177.125
    dict(id="F17", sym="EURUSD", rng=(2076, 2077), absent=[("short", (2076, 2076), 1.1132, 1.1138)]),       # 10-29 08:00 の 1.11350
    dict(id="F18", sym="EURUSD", rng=(1955, 1956), absent=[("short", (1955, 1955), 1.1212, 1.1217)]),       # 10-22 07:00 の 1.12140
    dict(id="F18", sym="EURUSD", rng=(2005, 2006), absent=[("short", (2005, 2005), 1.1188, 1.1193)]),       # 10-26 09:00 の 1.11900
    dict(id="F19", sym="EURUSD", rng=(1856, 1857), absent=[("long", (1856, 1856), 1.1238, 1.1244)]),        # 10-16 04:00 の 1.12410
    dict(id="F20", sym="EURUSD", rng=(1794, 1795), absent=[("long", (1794, 1794), 1.1194, 1.1200)]),        # 10-13 14:00 の 1.11973
    dict(id="F20", sym="EURUSD", rng=(1801, 1802), absent=[("long", (1801, 1801), 1.1201, 1.1207)]),        # 10-13 21:00 の 1.12035
]


def main():
    mod, p, name, _ = cli.parse(sys.argv[1:])
    print("algo", name, "params", p)
    score = dict(expect_ok=0, expect_n=0, absent_ok=0, absent_n=0, tp=0, fp=0, fn=0)
    for c in CASES:
        bars = D.load(c["sym"], c.get("extra"))
        ts = lambda i: dt.datetime.fromtimestamp(bars[i]["t"], TZ).strftime("%m-%d %H:%M")  # noqa: E731
        ev, atr = mod.detect(bars, p, range(*c["rng"]))
        print(f"\n== {c['id']} {c['sym']}")
        for e in ev:
            bl = f" 上の線 {e['blocker']:.6g}（反応{len(e['blocker_touches'])}）" if e.get("blocker") is not None else ""
            if "tips" in e:
                bl += f" ヒゲ先{len(e['tips'])} 実体の端{len(e['bodies'])}"
            print(f"  事象 足{e['b']} {ts(e['b'])} {e['dir']} 線 {e['L']:.6g} 反応{len(e['touches'])} はみ出し{len(e['pokes'])} 形成{e['formation']}{bl}")
            print(f"     反応: {', '.join(ts(q) for q in e['touches'])}")
        for d, b, lo, hi, user in c.get("expect", []):
            score["expect_n"] += 1
            hit = [e for e in ev if e["dir"] == d and e["b"] == b and lo <= e["L"] <= hi]
            ok = bool(hit)
            score["expect_ok"] += ok
            msg = f"  期待 {d} {ts(b)} 線 {lo}〜{hi}: {'○' if ok else '×'}"
            if ok and user:
                got = set(hit[0]["touches"])
                tp, fp, fn = len(got & set(user)), sorted(got - set(user)), sorted(set(user) - got)
                score["tp"] += tp; score["fp"] += len(fp); score["fn"] += len(fn)
                msg += f"  反応の一致 {tp}/{len(user)}  余分 {[ts(q) for q in fp]}  不足 {[ts(q) for q in fn]}"
            elif user:
                score["fn"] += len(user)
            print(msg)
        for d, (b0, b1), lo, hi in c.get("expect_any", []):
            score["expect_n"] += 1
            hit = [e for e in ev if e["dir"] == d and b0 <= e["b"] <= b1 and lo <= e["L"] <= hi]
            score["expect_ok"] += bool(hit)
            print(f"  期待（範囲のどこか） {d} {ts(b0)}〜{ts(b1)} 線 {lo}〜{hi}: {'○' if hit else '×'}")
        for d, (b0, b1), lo, hi in c.get("absent", []):
            score["absent_n"] += 1
            hit = [e for e in ev if e["dir"] == d and b0 <= e["b"] <= b1 and lo <= e["L"] <= hi]
            score["absent_ok"] += not hit
            print(f"  出ないこと {d} {ts(b0)}〜{ts(b1)} 線 {lo}〜{hi}: {'○' if not hit else '×'}")
    print("\nscore", score)
    return score


if __name__ == "__main__":
    main()
