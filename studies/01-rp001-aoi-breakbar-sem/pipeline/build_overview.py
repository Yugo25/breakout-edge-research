"""RP-001 の現状をまとめた説明ページ（studies/01-rp001-aoi-breakbar-sem/results/overview.html）を作る。

使い方: python3 studies/01-rp001-aoi-breakbar-sem/pipeline/build_overview.py   （先に run_all.sh を実行）
内容:   1. 事象のチャート（AOI・反応・ブレイク足・エントリー・SL・+1R/+2R・その後20本と結果）
        2. 段階2の指標の相関、段階4（v0.6・v0.7）の関門の結果、指標ごとの5分位
        3. 関門を通らなかったモデルと、次に考えられるモデル（ページの本文）
チャートの事象は学習用（探索期間の 2015〜2022年）だけから選ぶ。内部確認用・確認期間・保留期間は使わない。
"""
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from common import EVENTS, HORIZON, MAIN_SPREAD, RESULTS, SEED, SL_EXTRA_ATR, TABLE, TRAIN_YEARS, WORK

from breakout.data import load_bars

HERE = Path(__file__).resolve().parent
PER_GROUP = 4
PAD = 10                 # 最初の反応より前に見せる本数
rng = np.random.default_rng(SEED)


def levels(bars, b, d, A, spread=MAIN_SPREAD):
    """チャートに引く線（bid の価格に換算）と、+1R・+2R・SL に届いた足。規則は outcome-rules.md。"""
    x = bars[b]
    if d == 1:
        entry = x["c"] + spread                       # ask で入る
        sl = x["l"] - (spread + SL_EXTRA_ATR * A)     # bid の安値で判定
        R = entry - sl
        tp = {k: entry + k * R for k in (1, 2)}       # bid の高値で判定
        hit_sl = lambda y: y["l"] <= sl
        hit_tp = lambda y, k: y["h"] >= tp[k]
        disp = dict(entry=entry, sl=sl, tp1=tp[1], tp2=tp[2])
    else:
        entry = x["c"]                                # bid で入る
        sl_ask = x["h"] + spread + SL_EXTRA_ATR * A   # ask の高値で判定 → bid では sl_ask − spread
        R = sl_ask - entry
        tp = {k: entry - k * R for k in (1, 2)}       # ask の安値で判定 → bid では tp − spread
        hit_sl = lambda y: y["h"] + spread >= sl_ask
        hit_tp = lambda y, k: y["l"] + spread <= tp[k]
        disp = dict(entry=entry, sl=sl_ask - spread, tp1=tp[1] - spread, tp2=tp[2] - spread)
    first = dict(sl=None, tp1=None, tp2=None)
    for i in range(b + 1, min(len(bars), b + 1 + HORIZON)):
        y = bars[i]
        if first["sl"] is None and hit_sl(y):
            first["sl"] = i
        for k in (1, 2):
            key = f"tp{k}"
            if first[key] is None and first["sl"] is None and hit_tp(y, k):
                first[key] = i
    return disp, first, R / A


def chart_item(bars, e, row, group):
    b, d, A = e["b"], (1 if e["dir"] == "long" else -1), e["atr"]
    s = e["first_react"] - PAD
    end = min(len(bars), b + 1 + HORIZON)
    win = bars[s:end]
    disp, first, risk = levels(bars, b, d, A)
    hit1 = int(row["hit1R_035"])
    assert hit1 == int(first["tp1"] is not None), f"成果の再計算がテーブルと一致しない: b={b}"
    if first["tp1"] is not None:
        result = "+2R に到達" if first["tp2"] is not None else "+1R に到達"
    elif first["sl"] is not None:
        result = "SL"
    else:
        result = "期限切れ（20本）"
    rel = lambda i: None if i is None else i - s
    return dict(
        id=f"b{b}", group=group, time=e["time_utc"][:16].replace("T", " "), dir=e["dir"],
        t=[x["t"] for x in win], o=[x["o"] for x in win], h=[x["h"] for x in win],
        l=[x["l"] for x in win], c=[x["c"] for x in win],
        brk=b - s, zone=[e["zone_bot"], e["zone_top"]], price=e["zone_price"],
        reacts=[dict(i=r["bar"] - s, p=r["price"]) for r in e["reactions"]],
        touches=[q - s for q in e["touch_bars"]],
        lv={k: round(v, 3) for k, v in disp.items()},
        hits={k: rel(v) for k, v in first.items()},
        result=result, net=round(float(row["net_tp1_035"]), 2),
        f=dict(n_react=int(row["n_react"]), density=round(row["density_atr"], 2), n_touch=int(row["n_touch"]),
               t_reject=round(row["t_reject_close"], 2), t_dwell=round(row["t_dwell"], 1),
               body=round(row["bb_body_atr"], 2), wick=round(row["bb_wick_ratio"], 2),
               pen=round(row["bb_penetration_atr"], 2), risk=round(risk, 2), formation=int(e["formation"])),
    )


def pick_examples(bars, t, ev):
    train = t[(t["split"] == "explore") & t["year"].isin(TRAIN_YEARS)]
    q = lambda col, lo: train[train[col] <= train[col].quantile(.2)] if lo else train[train[col] >= train[col].quantile(.8)]
    groups = [("small", "ブレイク足が小さい（実体 下位20%）", q("bb_body_atr", True)),
              ("large", "ブレイク足が大きい（実体 上位20%）", q("bb_body_atr", False)),
              ("fewtouch", "接触が少ない（接触の本数 下位20%）", q("n_touch", True)),
              ("random", "ランダム", train)]
    items, used = [], set()
    for key, _, pool in groups:
        pool = pool[~pool["b"].isin(used)]
        for _, row in pool.loc[rng.choice(pool.index, PER_GROUP, replace=False)].sort_values("b").iterrows():
            used.add(row["b"])
            items.append(chart_item(bars, ev[row["b"]], row, key))
    labels = {k: v for k, v, _ in groups}
    return items, labels, len(train)


def ext_item(bars, e, row, group, horizon=24, spread=MAIN_SPREAD):
    """v0.7 の伸び（outcome-rules.md §3）をチャートに描くための線と点。線は bid の価格に換算する。"""
    b, d, A, A_f = e["b"], (1 if e["dir"] == "long" else -1), e["atr"], row["a_f"]
    x = bars[b]
    if d == 1:
        entry = x["c"] + spread
        line = x["l"] - (spread + SL_EXTRA_ATR * A)
        disp = dict(entry=entry, deny=line, fixed=entry - A_f, t1=entry + A_f, t2=entry + 2 * A_f)
        lo_hit = lambda y: y["l"] <= line
        fav = lambda y: y["h"]
    else:
        entry = x["c"]
        line_ask = x["h"] + spread + SL_EXTRA_ATR * A
        disp = dict(entry=entry, deny=line_ask - spread, fixed=entry + A_f - spread,
                    t1=entry - A_f - spread, t2=entry - 2 * A_f - spread)
        lo_hit = lambda y: y["h"] + spread >= line_ask
        fav = lambda y: y["l"]
    s = e["first_react"] - PAD
    end = min(len(bars), b + 1 + horizon)
    deny_i, best_i, best = None, None, None
    for i in range(b + 1, end):
        y = bars[i]
        if lo_hit(y):
            deny_i = i
            break
        if best is None or (fav(y) - best) * d > 0:
            best, best_i = fav(y), i
    if best is None:
        ext = 0.0
    elif d == 1:
        ext = max(0.0, (best - entry) / A_f)                 # bid の高値 − ask のエントリー
    else:
        ext = max(0.0, (entry - (best + spread)) / A_f)      # bid のエントリー − ask の安値
    assert abs(ext - row["ext"]) < 1e-3, f"伸びの再計算がテーブルと一致しない: b={b} {ext} {row['ext']}"
    win = bars[s:end]
    if deny_i is not None:
        result = "否定（" + ("+1×ATR 到達後" if row["ext_hit1"] == 1 else "+1×ATR 未到達") + "）"
    else:
        result = "24本以内に否定されず"
    rel = lambda i: None if i is None else i - s
    return dict(
        id=f"x{b}", group=group, time=e["time_utc"][:16].replace("T", " "), dir=e["dir"],
        t=[y["t"] for y in win], o=[y["o"] for y in win], h=[y["h"] for y in win],
        l=[y["l"] for y in win], c=[y["c"] for y in win],
        brk=b - s, first=0 + PAD, zone=[e["zone_bot"], e["zone_top"]],
        reacts=[dict(i=r["bar"] - s, p=r["price"]) for r in e["reactions"]],
        lv={k: round(v, 3) for k, v in disp.items()},
        deny=rel(deny_i), best=None if best is None else dict(i=rel(best_i), p=round(best, 3)),
        result=result,
        f=dict(ext=round(row["ext"], 2), hit1=int(row["ext_hit1"]), hit2=int(row["ext_hit2"]), a_f=round(A_f, 2),
               atr14=round(A, 2), quiet=round(float(np.exp(row["quiet"])), 2), dist=round(row["dist"], 2),
               body=round(row["bb_body_atr"], 2), pen=round(row["bb_penetration_atr"], 2),
               n_react=int(row["n_react"]), n_touch=int(row["n_touch"]), formation=int(row["formation"]),
               ext_fx=round(row["ext_fx"], 2), denied_fx=int(row["denied_fx"])),
    )


def pick_ext_examples(bars, ev):
    """v0.7 のチャート：学習用の事象から、4つのグループで4件ずつ（乱数シード固定）。"""
    t = pd.read_csv(WORK / "ext_table.csv")
    train = t[(t["split24"] == "explore") & t["year"].isin(TRAIN_YEARS)]
    r2 = np.random.default_rng(SEED + 7)
    groups = [("small", "ブレイク足が小さい（実体 下位20%）", train[train["bb_body_atr"] <= train["bb_body_atr"].quantile(.2)]),
              ("large", "ブレイク足が大きい（実体 上位20%）", train[train["bb_body_atr"] >= train["bb_body_atr"].quantile(.8)]),
              ("bigext", "大きく伸びた（伸び 上位10%）", train[train["ext"] >= train["ext"].quantile(.9)]),
              ("random", "ランダム", train)]
    items, used = [], set()
    for key, _, pool in groups:
        pool = pool[~pool["b"].isin(used)]
        for _, row in pool.loc[r2.choice(pool.index, PER_GROUP, replace=False)].sort_values("b").iterrows():
            used.add(row["b"])
            items.append(ext_item(bars, ev[row["b"]], row, key))
    return items, {k: v for k, v, _ in groups}


def parse_gate():
    out = (RESULTS / "stage4_gate.out").read_text()
    years = [dict(year=int(m[0]), n=int(m[1]), ll=[float(x) for x in m[3:]])
             for m in re.findall(r"^(20\d\d)\s+(\d+)\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)$", out, re.M)]
    years = [dict(year=y["year"], n=y["n"], M0=y["ll"][0], M1=y["ll"][1], M_AOI=y["ll"][2], M_BB=y["ll"][3]) for y in years]
    quint = {}
    for m in re.finditer(r"^(\w+)\s+[\d.]+\s+[\d.]+〜[\d.]+\s+[\d.]+\s+[\d.]+\s+((?:[\d.]+% ){4}[\d.]+%)", out, re.M):
        quint[m[1]] = [float(x.rstrip("%")) for x in m[2].split()]
    model_q = {}
    for m in re.finditer(r"^(M0|M1|M_AOI|M_BB)\s+((?:[\d.]+% ){4}[\d.]+%)", out, re.M):
        model_q[m[1]] = [float(x.rstrip("%")) for x in m[2].split()]
    g = pd.read_csv(RESULTS / "stage4_gate.csv")
    ind = g[g["analysis"].str.startswith("4a")].to_dict("records")
    mods = g[g["analysis"].str.startswith("4b")].to_dict("records")
    # AUC などは、レポートと同じく出力ファイルの表示値（小数3桁）を使う
    shown = {m[0]: float(m[1]) for m in re.findall(r"^(M0|M1|M_AOI|M_BB)\s+\d+\s+[\d.]+\s+[\d.]+\s+([\d.]+)", out, re.M)}
    for r in mods:
        r["auc"] = shown[r["setting"]]
    assert len(shown) == 4 and len(years) == 8 and len(quint) == 9 and len(model_q) == 4, "stage4_gate.out の読み取りに失敗"
    return dict(years=years, quint=quint, model_q=model_q, ind=ind, models=mods)


def parse_ext():
    """段階4（v0.7）の結果（stage4_ext.out・stage4_ext.csv）。"""
    out = (RESULTS / "stage4_ext.out").read_text()
    quint = {}
    for k in ("c_count", "c_tight", "c_bb", "bb_body"):
        m = re.search(rf"^{k}\s+.*?((?:[\d.]+% ){{4}}[\d.]+%)", out, re.M)
        quint[k] = [float(x.rstrip("%")) for x in m[1].split()]
    base = float(re.search(r"に到達 ([\d.]+)%", out)[1]) / 100
    e = pd.read_csv(RESULTS / "stage4_ext.csv")
    coef = {r["setting"]: r["coef"] for r in e[e["analysis"].str.startswith("4a")].to_dict("records")}
    mods = e[e["analysis"] == "4b 主な分析"][["setting", "loss", "delta", "d_lo", "d_hi", "top_bottom"]]
    mods = mods.astype(object).where(mods.notna(), None).to_dict("records")
    names = {"M0": "M0 共変量", "M_AOI": "M_AOI + AOIの2軸", "M_BB": "M_BB + ブレイク足", "M_add": "M_add + 両方",
             "M_int": "M_int + 両方 + 交互作用"}
    qnames = {"c_count": "AOIの回数", "c_tight": "AOIの密集・押し返し", "c_bb": "ブレイク足の強さ", "bb_body": "ブレイク足：実体"}
    return dict(quint=quint, base=base, coef={k: coef[k] for k in quint}, models=mods, names=names, qnames=qnames)


def main():
    bars = load_bars()
    t = pd.read_csv(TABLE)
    ev = {e["b"]: e for e in json.loads(EVENTS.read_text())["events"]}
    items, labels, n_train = pick_examples(bars, t, ev)
    xitems, xlabels = pick_ext_examples(bars, ev)

    d2 = pd.read_csv(WORK / "stage2_data.csv")
    keys = ["n_react", "dens_rev", "t_reject_close", "t_dwell_rev", "t_wick", "n_touch", "bb_body", "bb_wick_rev", "bb_pen"]
    corr = d2[keys].corr().round(3).values.tolist()

    train = t[(t["split"] == "explore") & t["year"].isin(TRAIN_YEARS)]
    scatter = train[["bb_body_atr", "risk_atr_035"]].round(3).values.tolist()

    # ブレイク足の実体の5分位ごとの結果の内訳（記述。TP 1R 固定、スプレッド 0.35ドル）
    q = pd.qcut(train["bb_body_atr"], 5, labels=False)
    kind = np.where(train["hit1R_035"] == 1, "tp", np.where(train["net_tp1_035"] <= -0.999, "sl", "exp"))
    mix = [dict(q=int(k), n=int((q == k).sum()), **{c: round(float(((q == k) & (kind == c)).sum() / (q == k).sum() * 100), 1)
                                                    for c in ("tp", "sl", "exp")},
                risk=round(float(train.loc[q == k, "risk_atr_035"].median()), 2)) for k in range(5)]

    data = dict(items=items, groups=labels, xitems=xitems, xgroups=xlabels, n_train=n_train, corr=dict(keys=keys, r=corr, n=len(d2)),
                gate=parse_gate(), ext=parse_ext(), scatter=scatter, mix=mix,
                q99=[round(float(train["bb_body_atr"].quantile(.99)), 2), round(float(train["risk_atr_035"].quantile(.99)), 2)],
                r_body_risk=round(float(train[["bb_body_atr", "risk_atr_035"]].corr().iloc[0, 1]), 3))
    html = (HERE / "overview_template.html").read_text()
    html = html.replace("/*DATA*/null", json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    (RESULTS / "overview.html").write_text(html)
    print(f"{RESULTS / 'overview.html'}: チャート {len(items)}件、{len(html) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
