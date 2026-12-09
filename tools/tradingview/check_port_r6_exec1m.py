"""インジケーター「EQ Break R6 / exec 1m」（eq_break_r6_exec1m.pine、版 3.1）の1分足の処理を、Pine と同じ順・同じ式で
Python に写し、研究の実装（eqrebound.detect ＋ exec_ltf.simulate、run.py と同じ呼び方）と事象ごとに比べる（2026-11-25）。

Pine に特有で、研究の実装と書き方が違うところを確かめる：
  - 執行 R6：1分足の rebound-v6 を、系列の始めから途切れずに1本ずつ進める（Python は確定の200本前から当て直す）
  - 執行 eq17：判定する足とその前 170 本だけを配列に取り出して判定する（Python は確定の185本前から切り出す）
  - TP 用の 1h の山（f_levels：終値より上の近い順に20）と、過去の EQ の線（受け取った 1h の足の数で古さを数える）
  - SL の「水準の外」：その時間の高値・安値を付けた1分足を、UTC の1時間ごとに覚える
  - 取引の管理（期限 → SL → TP → 含み益と建値）。取引は同時にいくつでも持つ。待つ時間が過ぎた待ちは、次のブレイクを受け取る前に閉じる
1h の検出（Pine の f_reb）は eqrebound と同じことを 2026-11-24 に確かめたので、eqrebound.detect をそのまま使う。
1分足の EQ の判定そのもの（Pine の f_eq17）は pine_eq17_parity.py で break_at との一致を確かめたので、break_at を同じ窓で呼ぶ。

データ：Dukascopy の 1h・1分足。期間：探索期間 2025-01-01〜2026-04-27 の事象（run.py と同じ区分の判定）。比べるのは判定の一致だけで、成績は出さない。
Run: python3 tools/tradingview/check_port_r6_exec1m.py [--sym XAUUSD EURUSD] [--exec eq17 r6m] [--sl-from range pivot]
版 3.1（2026-11-25）：SL の起点の既定を「最初の反応からの最安値」（v2_sl_from="range"）にした。--sl-from pivot で版 3.0 の置き方を確かめる。
"""
import argparse
import bisect
import datetime as dt
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from breakout import eqlevel as E  # noqa: E402
from breakout import eqrebound as RB  # noqa: E402
from breakout import exec_ltf as X  # noqa: E402
from breakout.data import h1_path, load_bars, load_ltf_columns  # noqa: E402
from breakout.splits import split_of  # noqa: E402

NY = ZoneInfo("America/New_York")
SPREADS = {"XAUUSD": 0.35, "EURUSD": 0.00008}      # Pine の f_spread の既定と同じ
T_FROM, T_TO = "2025-01-01", "2026-04-27"
# インジケーターの既定（入力）
WIN, RR_MIN, TP_CAP, BE, BLK = 30, 1.1, 3.0, 0.8, (12, 17)
# 研究で固定した値（Pine の定数）
BURST, SL_PIV, SL_BUFA, BUF_C, RMIN_C, TPN_TOL, LV_K, LV_N, HOLD_H, E_SPAN = 5.0, 2, 0.3, 1.0, 4.0, 0.15, 3, 360, 24, 170
SL_FROM = "range"   # 入力「SL の起点」：range＝最初の反応からの最安値（版 3.1 の既定）／pivot＝直前の谷（版 3.0）
P_PY = dict(X.P_EXEC, tp_mode="next", tp_cap=TP_CAP, rr_min=RR_MIN)    # run.py の「R6＋eq17」「R6＋r6m」と同じ


def ts(s):
    return int(dt.datetime.fromisoformat(s).replace(tzinfo=dt.timezone.utc).timestamp())


def f_levels(hi, bt, cl, b):
    """Pine の f_levels（1h の足 b の時点。向きをそろえた値）。返り値：向きをそろえた値の昇順、近い20。"""
    lv, run = [], cl[b]
    for i in range(1, LV_N + 1):
        q = b - i
        if i > LV_K:
            p1 = all(hi[q] >= hi[q - j] and hi[q] >= hi[q + j] for j in range(1, LV_K + 1))
            p2 = all(bt[q] >= bt[q - j] and bt[q] >= bt[q + j] for j in range(1, LV_K + 1))
            if p1 and hi[q] >= run and hi[q] > cl[b]:
                lv.append(hi[q])
            if p2 and bt[q] >= run and bt[q] > cl[b]:
                lv.append(bt[q])
        run = max(run, cl[q])
    return sorted(set(lv))[:20]


def pine_port(sym, exec_, bars, ev, m):
    """Pine の1分足の処理を写したもの。返り値 {t0: dict(skip, entry, sl, tp, res, net)}（価格は実際の値）。"""
    sp = SPREADS[sym]
    t, o, h, l, c = (m[k] for k in "tohlc")
    n1 = len(t)
    t1 = np.array([b["t"] for b in bars], float)
    o1, h1, l1, c1 = (np.array([b[k] for b in bars], float) for k in "ohlc")
    evb = {e["b"]: e for e in ev}
    # 執行 R6：1分足の系列全体に rebound-v6 を通す（向きごと）。{足: (線〔向きをそろえた値〕, 1つ目のスイング)}
    r6 = {}
    if exec_ == "r6m":
        A1 = RB._atr(h, l, c)
        for d in (1, -1):
            O_, H_, L_, C_ = X.orient(o, h, l, c, d)
            r6[d] = {b_: (top, s1) for b_, top, s1, _s2, _bot in RB._run(t, O_, H_, L_, C_, A1, RB.P_REB6)}
    # 1h の足を受け取る1分足（確定時刻以降の最初の1分足）
    recv = {}
    for b in range(len(bars)):
        j = bisect.bisect_left(t, t1[b] + 3600)
        if j < n1:
            recv.setdefault(j, []).append(b)
    out, trs = {}, []
    S = dict(dir=0)
    hr = dict(key=None, hi=None, lo=None, hiT=None, loT=None, pHiT=None, pLoT=None)
    eqL = []                         # [線, 受け取ったときの通し番号, 上に使えるか, 下に使えるか]
    hourNo = 0
    lastC = None

    def skip(why, **kw):
        out[S["t0"]] = dict(skip=why, **kw)
        S["dir"] = 0

    for j in range(n1):
        tj, oj, hj, lj, cj = t[j], o[j], h[j], l[j], c[j]
        # (a) その時間の高値・安値を付けた1分足（UTC の1時間ごと）
        hk = int(tj // 3600)
        if hr["key"] is None or hk != hr["key"]:
            hr.update(pHiT=hr["hiT"], pLoT=hr["loT"], key=hk, hi=hj, lo=lj, hiT=tj, loT=tj)
        else:
            if hj > hr["hi"]:
                hr.update(hi=hj, hiT=tj)
            if lj < hr["lo"]:
                hr.update(lo=lj, loT=tj)
        # (b) 取引の管理
        for x in list(trs):
            if tj <= x["tT"]:
                continue
            ex = 0.0 if x["d"] == 1 else x["sp"]
            res = None
            if tj >= x["tt0"] + HOLD_H * 3600:
                outR, res = x["d"] * (lastC + ex - x["entry"]) / x["R"], "期限"
            elif (lj <= x["cur"]) if x["d"] == 1 else (hj + ex >= x["cur"]):
                fill = min(x["cur"], oj) if x["d"] == 1 else max(x["cur"], oj + ex)
                outR, res = x["d"] * (fill - x["entry"]) / x["R"], ("SL" if x["cur"] == x["sl"] else "BE")
            elif (hj >= x["tp"]) if x["d"] == 1 else (lj + ex <= x["tp"]):
                outR, res = x["d"] * (x["tp"] - x["entry"]) / x["R"], "TP"
            else:
                x["mfe"] = max(x["mfe"], x["d"] * ((hj if x["d"] == 1 else lj + ex) - x["entry"]) / x["R"])
                if BE > 0 and x["mfe"] >= BE:
                    x["cur"] = x["entry"]
            if res:
                out[x["tt0"]].update(res=res, net=outR)
                trs.remove(x)
        # 待つ時間が過ぎた待ちを閉じる
        if S["dir"] != 0 and tj >= S["t0"] + WIN * 60:
            skip("タイムアウト")
        # (c) 1h の確定を受け取る
        for b in recv.get(j, []):
            hourNo += 1
            keep = []
            for q in eqL:
                if hourNo - q[1] > LV_N:
                    continue
                if c1[b] > q[0]:
                    q[2] = False
                if c1[b] < q[0]:
                    q[3] = False
                keep.append(q)
            eqL = keep
            e = evb.get(b)
            if e is None:
                continue
            d = 1 if e["dir"] == "long" else -1
            t0 = t1[b] + 3600
            blocked = BLK[0] <= dt.datetime.fromtimestamp(t0, NY).hour < BLK[1]
            if e["gap"] or blocked:
                out[t0] = dict(skip="窓" if e["gap"] else "時間帯")
            else:
                O1, H1, L1, C1 = X.orient(o1, h1, l1, c1, d)
                S.update(dir=d, L=e["L"], t0=t0, neg=(l1[b] if d == 1 else h1[b]),
                         lv=f_levels(H1, np.maximum(O1, C1), C1, b),
                         lvE=[d * q[0] for q in eqL if (q[2] if d == 1 else q[3])])
            eqL.append([e["L"], hourNo, True, True])
        # (d) きっかけを待つ
        if S["dir"] != 0:
            d = S["dir"]
            if tj >= S["t0"] + WIN * 60:
                skip("タイムアウト")
            elif (d == 1 and lj < S["neg"]) or (d == -1 and hj > S["neg"]):
                skip("否定")
            elif j >= 2:
                O_, H_, L_, C_ = X.orient(o, h, l, c, d)        # 向きをそろえた系列（売りは上下反転）
                a1 = X.atr_ltf(h, l, c, j)
                lvl = b1 = None
                if a1 > 0:
                    if exec_ == "eq17":
                        s = max(0, j - E_SPAN)
                        Hs, Bs, Cs, Os = H_[s:j + 1], np.maximum(O_, C_)[s:j + 1], C_[s:j + 1], O_[s:j + 1]
                        spv = [(x, E._pivots(x, E.P_EQ["k"])) for x in (Hs, Bs)]
                        r = E.break_at(Hs, Bs, Cs, Os, spv, a1, j - s, E.P_EQ)
                        if r:
                            lvl, b1 = r["L"], s + r["first"]
                    elif j in r6[d]:
                        lvl, b1 = r6[d][j]
                cc = C_[j]
                if lvl is not None and cc > lvl:
                    buf, bw = BUF_C * sp, max(sp, TPN_TOL * a1)
                    if hj - lj > BURST * a1:
                        skip("急変")
                    else:
                        entry = cc + (sp if d == 1 else 0.0)
                        org = None
                        qq = j - SL_PIV if SL_FROM == "pivot" else b1
                        while qq > b1 and org is None:
                            if qq - SL_PIV >= 0 and all(L_[z] >= L_[qq] for z in range(qq - SL_PIV, qq + SL_PIV + 1)):
                                org = L_[qq]
                            qq -= 1
                        if org is None:
                            org = L_[max(b1, 0):j + 1].min()
                        sOrg = org - buf - SL_BUFA * a1
                        rmin = RMIN_C * sp
                        sl = None
                        if entry - sOrg >= rmin:
                            sl = sOrg
                        else:
                            pkT = hr["pHiT"] if d == 1 else hr["pLoT"]
                            s2 = L_[j]
                            q = j - 1
                            while pkT is not None and q >= 0 and t[q] >= pkT:
                                s2 = min(s2, L_[q])
                                q -= 1
                            sLvl = min(d * S["L"], s2) - buf
                            if entry - sLvl >= rmin:
                                sl = sLvl
                        if sl is None:
                            skip("SL近すぎ")
                        else:
                            R = entry - sl
                            up = [v for v in S["lv"] if v > entry and v > lvl + bw]
                            up += [v for v in S["lvE"] if v > entry and (v - buf - entry) / R >= RR_MIN]
                            up.sort()
                            if not up:
                                tp = entry + 2.0 * R
                            else:
                                tp = next((v - buf for v in up if (v - buf - entry) / R >= RR_MIN), up[-1] - buf)
                            if TP_CAP > 0 and (tp - entry) / R > TP_CAP:
                                tp = entry + TP_CAP * R
                            rr = (tp - entry) / R
                            if rr < RR_MIN:
                                skip("RR不足", entry=d * entry, sl=d * sl, tp=d * tp)
                            else:
                                out[S["t0"]] = dict(skip="", entry=d * entry, sl=d * sl, tp=d * tp)
                                trs.append(dict(d=d, entry=d * entry, sl=d * sl, tp=d * tp, cur=d * sl, R=R, sp=sp, mfe=0.0,
                                                tT=tj, tt0=S["t0"]))
                                S["dir"] = 0
        lastC = cj
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sym", nargs="*", default=["XAUUSD", "EURUSD"])
    ap.add_argument("--exec", nargs="*", default=["eq17", "r6m"], dest="ex")
    ap.add_argument("--sl-from", nargs="*", default=["range", "pivot"], dest="slf")
    a = ap.parse_args()
    global SL_FROM
    lo_t, hi_t = ts(T_FROM), ts(T_TO)
    all_ok = True
    for sym in a.sym:
        bars = load_bars(h1_path(sym))
        ev, _ = RB.detect(bars)
        m = load_ltf_columns(sym, "1m")
        k = (m["t"] >= lo_t - 20 * 86400) & (m["t"] < hi_t + 3 * 86400)
        m = {key: v[k] for key, v in m.items()}
        h1 = {key: np.array([b[key] for b in bars], float) for key in "ohlc"}
        for ex_, SL_FROM in [(x_, s_) for x_ in a.ex for s_ in a.slf]:
            pine = pine_port(sym, ex_, bars, ev, m)
            p = dict(P_PY, struct=ex_, v2_sl_from=SL_FROM)
            n = same = 0
            diffs, kinds = [], {}
            for e in ev:
                t0 = bars[e["b"]]["t"] + 3600
                if not (lo_t <= t0 < hi_t) or split_of(bars, e["b"], p["horizon_h"] + 1) != "explore" or bars[e["b"]]["t"] < m["t"][0] + 5 * 86400:
                    continue
                d = 1 if e["dir"] == "long" else -1
                O, H, L_, C = X.orient(m["o"], m["h"], m["l"], m["c"], d)
                _, _, ll, _ = X.orient(h1["o"], h1["h"], h1["l"], h1["c"], d)
                lv = X.tp_levels(h1["o"], h1["h"], h1["l"], h1["c"], ev, e["b"], d, p)
                r = X.simulate(m["t"], O, H, L_, C, 1, dict(tb=bars[e["b"]]["t"], L=d * e["L"], A=e["atr"], Lb=ll[e["b"]], gap=e["gap"]),
                               lv, SPREADS[sym], d, p)
                if r is None:
                    continue
                py = dict(skip={"構造なし": "タイムアウト"}.get(r["skip"], r["skip"]))
                if "entry" in r:
                    py.update(entry=d * r["entry"], sl=d * r["sl"], tp=d * r["tp"])
                if not r["skip"]:
                    py.update(res=r["res"], net=r["net"])
                pn = pine.get(t0, dict(skip="（受け取らず）"))
                ok = py["skip"] == pn.get("skip")
                for key in ("entry", "sl", "tp", "net"):
                    if key in py or key in pn:
                        ok &= key in py and key in pn and abs(py[key] - pn[key]) < 1e-9
                ok &= py.get("res") == pn.get("res")
                n += 1
                same += ok
                kinds[py["skip"] or "取引"] = kinds.get(py["skip"] or "取引", 0) + 1
                if not ok:
                    diffs.append((dt.datetime.fromtimestamp(t0, NY).strftime("%Y-%m-%d %H:%M"), e["dir"], py, pn))
            print(f"{sym} {ex_}（SL：{SL_FROM}）: {same}/{n} 件が一致（内訳：" + "・".join(f"{k_} {v_}" for k_, v_ in sorted(kinds.items(), key=lambda z: -z[1])) + "）")
            for x in diffs[:10]:
                print("  違う：", x[0], x[1], "\n    Python", x[2], "\n    Pine  ", x[3])
            all_ok &= same == n
    return all_ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
