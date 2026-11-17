"""MT5 の EA の記録（EQB_<銘柄>.csv）と、研究の実装（Python・Dukascopy）の事象を、1h の確定ブレイクごとに突き合わせる。

使い方: python3 pipelines/method_v1/compare_ea.py <EQB_EURUSD.csv> --sym EURUSD [--trades results/method-v1/trades_1m.csv]
出力: 画面と results/method-v1/ea_check_<銘柄>.md

- EA の記録は 1.62 から（`InpLog`）。時刻は UTC（研究と同じ）。
- 比べるのは、研究の trades_1m.csv にある期間（探索期間のうち1分足のある範囲）だけ。確認期間・保留期間の行は数えるだけで、中身は見ない。
- 一致を数えるもの：1h の確定ブレイク（同じ確定時刻・同じ向き）、見送りの理由、入ったかどうか、入値・SL・TP の差（×R）、結果（R）。
"""
import argparse
import csv
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
import sys  # noqa: E402
sys.path.insert(0, str(ROOT / "src"))
from breakout.splits import period_of  # noqa: E402
import datetime as dt  # noqa: E402


def ts(s):
    return int(dt.datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=dt.timezone.utc).timestamp())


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
            ev[(r["t0_utc"], r["dir"])]["skip"] = r["reason"]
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
    ap.add_argument("--trades", default=str(ROOT / "results/method-v1/trades_1m.csv"))
    a = ap.parse_args()
    ea = load_ea(a.ea_csv)
    with open(a.trades) as f:
        py = {(r["t0"], r["dir"]): r for r in csv.DictReader(f) if r["sym"] == a.sym}
    t_lo = min(ts(k[0]) for k in py)
    t_hi = max(ts(k[0]) for k in py)
    split = Counter(period_of(ts(k[0]))[0] for k in ea)
    eak = {k: v for k, v in ea.items() if t_lo <= ts(k[0]) <= t_hi and period_of(ts(k[0]))[0] == "explore"}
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
    out = ROOT / f"results/method-v1/ea_check_{a.sym}.md"
    out.write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
