"""MT5 の EA の記録（EQB_<銘柄>.csv）と、研究の実装（Python・Dukascopy）の事象を、1h の確定ブレイクごとに突き合わせる。

使い方: python3 studies/09-eq-break-method/pipeline/compare_ea.py <EQB_EURUSD.csv> --sym EURUSD [--trades studies/09-eq-break-method/results/trades_1m.csv]
出力: 画面と studies/09-eq-break-method/results/ea_check_<銘柄>.md

- EA の記録は 1.62 から（`InpLog`）。時刻は UTC（研究と同じ）。
- 比べるのは、研究の trades_1m.csv にある期間（探索期間のうち1分足のある範囲）だけ。確認期間・保留期間の行は数えるだけで、中身は見ない。
- 一致を数えるもの：1h の確定ブレイク（同じ確定時刻・同じ向き）、見送りの理由、入ったかどうか、入値・SL・TP の差（×R）、結果（R）。
"""
import argparse
import csv
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
import sys  # noqa: E402
sys.path.insert(0, str(ROOT / "src"))
from breakout.splits import period_of  # noqa: E402
import datetime as dt  # noqa: E402


def ts(s):
    return int(dt.datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=dt.timezone.utc).timestamp())


# 1.62 の記録は FILE_ANSI で書いたので、日本語の理由が「?」になる。文字数で元に戻す（1.63 からは英字の記号で書く）
QMARK = {"??????": "タイムアウト", "???": "時間帯", "??": "否定", "????": "構造なし", "?": "窓", "RR??": "RR不足", "SL???": "SL近すぎ"}
CODE = {"timeout": "タイムアウト", "time": "時間帯", "negated": "否定", "nostructure": "構造なし", "gap": "窓", "rr": "RR不足",
        "slnear": "SL近すぎ", "busy": "取引中", "order": "発注できない", "dir": "向きの設定"}


def reason_of(r):
    x = r["reason"]
    if x in CODE:
        return CODE[x]
    if x == "??????" and r.get("extra"):
        return "発注できない"
    return QMARK.get(x, x)


def load_ea(path):
    ev, pos = {}, {}
    with open(path, encoding="utf-8", errors="replace") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for c in ("time_utc", "t0_utc"):
            r[c] = r[c].replace(".", "-")                     # MT5 の日付（2025.01.07）を研究の形（2025-01-07）に
        k = r["kind"]
        if k == "event":
            ev[(r["t0_utc"], r["dir"])] = dict(t0=r["t0_utc"], dir=r["dir"], L=float(r["L"]), skip="", entry=None)
        elif k == "skip" and (r["t0_utc"], r["dir"]) in ev:
            ev[(r["t0_utc"], r["dir"])]["skip"] = reason_of(r)
        elif k == "entry" and (r["t0_utc"], r["dir"]) in ev:
            e = ev[(r["t0_utc"], r["dir"])]
            e.update(entry=float(r["price"]), sl=float(r["sl"]), tp=float(r["tp"]), R=float(r["R_or_atr"]), rr=float(r["rr"] or 0),
                     pos=r["position"], when=r["time_utc"], sig=(r["extra"].split("=")[1] if "=" in r["extra"] else ""))
            pos[r["position"]] = e
        elif k == "exit" and r["position"] in pos:
            e = pos[r["position"]]
            e["exit"] = float(r["price"])
            e["exit_reason"] = r["reason"]
    for e in ev.values():
        if e["entry"] is not None and "exit" in e:
            d = 1 if e["dir"] == "long" else -1
            e["net"] = d * (e["exit"] - e["entry"]) / e["R"] if e["R"] else None
    return ev


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ea_csv")
    ap.add_argument("--sym", required=True)
    ap.add_argument("--trades", default=str(ROOT / "studies/09-eq-break-method/results/trades_1m.csv"))
    a = ap.parse_args()
    ea = load_ea(a.ea_csv)
    with open(a.trades) as f:
        py = {(r["t0"], r["dir"]): r for r in csv.DictReader(f) if r["sym"] == a.sym}
    t_lo = min(ts(k[0]) for k in py)
    t_hi = max(ts(k[0]) for k in py)
    split = Counter(period_of(ts(k[0]))[0] for k in ea)
    eak = {k: v for k, v in ea.items() if t_lo <= ts(k[0]) <= t_hi and period_of(ts(k[0]))[0] == "explore"}
    if eak:                                            # 研究の側も、EA のテストした期間だけにそろえる
        e_lo, e_hi = min(ts(k[0]) for k in eak), max(ts(k[0]) for k in eak)
        py = {k: v for k, v in py.items() if e_lo <= ts(k[0]) <= e_hi}
    L = [f"# EA の記録と研究の実装の突き合わせ（{a.sym}）", "",
         f"EA の 1h の確定ブレイク：全体 {len(ea)}件（区分：{dict(split)}）。比べたのは、研究の記録のある探索期間（{dt.datetime.fromtimestamp(t_lo, dt.timezone.utc):%Y-%m-%d}〜{dt.datetime.fromtimestamp(t_hi, dt.timezone.utc):%Y-%m-%d}、UTC）の {len(eak)}件。"
         "確認期間・保留期間の行は、件数だけ数えて中身は見ていない。", ""]
    both = set(eak) & set(py)
    L += ["## 1h の確定ブレイク", "", "| | 件数 |", "|---|---|",
          f"| 両方で検出（同じ確定時刻・同じ向き） | {len(both)} |", f"| EA だけ | {len(set(eak) - set(py))} |", f"| 研究だけ | {len(set(py) - set(eak))} |", ""]
    # 行き先
    def dest_ea(e):
        return "取引" if e["entry"] is not None else (e["skip"] or "（記録なし）")

    def dest_py(r):
        return "取引" if not r["skip"] else r["skip"]
    tab = Counter((dest_py(py[k]), dest_ea(eak[k])) for k in both)
    L += ["## 両方で検出したブレイクの行き先（研究 → EA）", "", "| 研究 | EA | 件数 |", "|---|---|---|"]
    for (p, e), n in sorted(tab.items(), key=lambda x: -x[1]):
        L.append(f"| {p} | {e} | {n} |")
    L.append("")
    # 両方で取引
    tr = [k for k in both if dest_py(py[k]) == "取引" and dest_ea(eak[k]) == "取引" and eak[k].get("net") is not None]
    if tr:
        dn = np.array([eak[k]["net"] - float(py[k]["net"]) for k in tr])
        L += ["## 両方で取引したもの", "",
              f"{len(tr)}件。平均 Net R：研究 {np.mean([float(py[k]['net']) for k in tr]):+.3f}R、EA {np.mean([eak[k]['net'] for k in tr]):+.3f}R"
              f"（EA の R は、実際の入値から SL まで。コストは価格に含まれる分だけ）。結果が 0.1R 以上ずれた件数 {int((np.abs(dn) > 0.1).sum())}。", "",
              "| 確定（UTC） | 向き | 研究：結果 | EA：入値・SL・TP | EA：決済 | EA：結果 |", "|---|---|---|---|---|---|"]
        for k in sorted(tr, key=lambda k: -abs(eak[k]["net"] - float(py[k]["net"])))[:30]:
            e, r = eak[k], py[k]
            L.append(f"| {k[0]} | {k[1]} | {r['res']} {float(r['net']):+.2f}R（RR {float(r['rr']):.2f}） | {e['entry']}・{e['sl']}・{e['tp']}（RR {e['rr']:.2f}） | {e.get('exit_reason', '')} | {e['net']:+.2f}R |")
        L.append("")
    # 取引の出どころ別の成績（どちらの取引が、どこから来ているか）
    def grp_ea(k):
        if k not in py:
            return "EA だけが拾ったブレイク"
        return "両方で取引" if dest_py(py[k]) == "取引" else f"研究は見送り（{dest_py(py[k])}）"

    def grp_py(k):
        if k not in eak:
            return "研究だけが拾ったブレイク"
        return "両方で取引" if dest_ea(eak[k]) == "取引" else f"EA は見送り（{dest_ea(eak[k])}）"
    L += ["## 取引の出どころ別の成績", "", "| 側 | 出どころ | 取引 | 平均 Net R | 合計 |", "|---|---|---|---|---|"]
    for side, rows, g in (("EA", [k for k, v in eak.items() if v.get("net") is not None], grp_ea),
                          ("研究", [k for k, r in py.items() if not r["skip"]], grp_py)):
        by = {}
        for k in rows:
            by.setdefault(g(k), []).append(eak[k]["net"] if side == "EA" else float(py[k]["net"]))
        tot = [x for v in by.values() for x in v]
        for name in sorted(by, key=lambda n: -len(by[n])):
            v = by[name]
            L.append(f"| {side} | {name} | {len(v)} | {np.mean(v):+.3f}R | {np.sum(v):+.1f}R |")
        L.append(f"| {side} | **計** | {len(tot)} | {np.mean(tot):+.3f}R | {np.sum(tot):+.1f}R |")
    L.append("")
    out = ROOT / f"studies/09-eq-break-method/results/ea_check_{a.sym}.md"
    out.write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
