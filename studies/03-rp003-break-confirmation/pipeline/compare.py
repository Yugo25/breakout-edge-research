"""RP-003 手順2：変種ごとに事象・成果を比べ、今の事象の行き先（同じ足・遅れて確定・外れる）を数える。

使い方: python3 studies/03-rp003-break-confirmation/pipeline/compare.py   （先に build_table.py を実行）
出力:   studies/03-rp003-break-confirmation/results/compare.out、studies/03-rp003-break-confirmation/results/compare.json、studies/03-rp003-break-confirmation/results/trials.csv、work/rp003/mapping.csv
方法：studies/03-rp003-break-confirmation/plan.md §5（結果を見る前にコミット 9106eed で決めた）。
"""
import json

import numpy as np
import pandas as pd
from common import B_BOOT, BASE, KS, RESULTS, SEED, SPREAD, WORK

rng = np.random.default_rng(SEED)
lines, trials = [], []
VARIANTS = [f"k{k}_{e}" for k in KS for e in ("inner", "outer")]
LABEL = {f"k{k}_inner": f"抜け幅 ≥ {k}×ATR" for k in KS}
LABEL.update({f"k{k}_outer": f"抜け幅 ≥ {k}×ATR かつ ヒゲの外側" for k in KS})


def say(s=""):
    lines.append(s)


def main():
    t = pd.read_csv(WORK / "variants.csv")
    assert t["year"].max() <= 2022
    dates = np.array(sorted(t["date"].unique()))
    by = {v: g.reset_index(drop=True) for v, g in t.groupby("variant")}
    # 日付ブロック：日付ごとの行番号を変種ごとに持っておき、同じ日付の再抽出を全変種に当てる
    idx = {v: {dt: ix for dt, ix in g.groupby("date").indices.items()} for v, g in by.items()}
    boot_dates = [rng.choice(dates, len(dates), replace=True) for _ in range(B_BOOT)]

    def boot_stat(v, col):
        y = by[v][col].to_numpy(dtype=float)
        out = np.empty(B_BOOT)
        for i, ds in enumerate(boot_dates):
            ix = [idx[v][dd] for dd in ds if dd in idx[v]]
            out[i] = y[np.concatenate(ix)].mean() if ix else np.nan
        return out

    say("RP-003 手順2：ブレイクの基準の変種の比較（学習用 2015〜2022年。内部確認用・確認期間・保留期間の成果は使わない）")
    say("fx_win：+1×ATR(形成時間) が −1 より先（24本）。hit1R・Net R：SL はブレイク足の外、TP 1R、20本。スプレッド 0.35ドル")
    say("差は、各変種 − 今の基準（k0.1_inner）。95%CI は、同じ日付ブロックで両方を再抽出したブートストラップ（2,000回）")
    say()
    base_fx, base_net = boot_stat(BASE, "fx_win"), boot_stat(BASE, "net_tp1")
    res = []
    say(f"{'変種':<34}{'件数':>6}{'fx_win（95%CI）':>22}{'差（95%CI）':>24}{'目安':>7}{'+1R':>7}{'Net R（TP 1R）':>18}{'Net R の差':>22}")
    for v in VARIANTS:
        g = by[v]
        fx = boot_stat(v, "fx_win")
        net = boot_stat(v, "net_tp1")
        bench = ((g["a_f"] - SPREAD) / (2 * g["a_f"])).clip(0, 1).mean()
        r = dict(variant=v, label=LABEL[v], n=len(g), fx=g["fx_win"].mean(), fx_lo=np.nanpercentile(fx, 2.5),
                 fx_hi=np.nanpercentile(fx, 97.5), bench=bench, hit1R=g["hit1R"].mean(), net=g["net_tp1"].mean(),
                 net_lo=np.nanpercentile(net, 2.5), net_hi=np.nanpercentile(net, 97.5),
                 pen_med=g["pen_atr"].median(), risk_med=g["risk_atr"].median())
        if v != BASE:
            dfx, dnet = fx - base_fx, net - base_net
            r.update(dfx=r["fx"] - by[BASE]["fx_win"].mean(), dfx_lo=np.nanpercentile(dfx, 2.5), dfx_hi=np.nanpercentile(dfx, 97.5),
                     dnet=r["net"] - by[BASE]["net_tp1"].mean(), dnet_lo=np.nanpercentile(dnet, 2.5),
                     dnet_hi=np.nanpercentile(dnet, 97.5))
            r["flag"] = bool((r["dfx_lo"] > 0 or r["dfx_hi"] < 0) and abs(r["dfx"]) >= 0.05)
            dtxt = f"{r['dfx'] * 100:+.1f}pt（{r['dfx_lo'] * 100:+.1f}〜{r['dfx_hi'] * 100:+.1f}）"
            ntxt = f"{r['dnet']:+.3f}（{r['dnet_lo']:+.3f}〜{r['dnet_hi']:+.3f}）"
        else:
            dtxt, ntxt = "基準", "基準"
        say(f"{LABEL[v]:<34}{r['n']:>6}   {r['fx']:.1%}（{r['fx_lo']:.1%}〜{r['fx_hi']:.1%}）{dtxt:>26}{bench:>7.1%}"
            f"{r['hit1R']:>7.1%}  {r['net']:+.3f}（{r['net_lo']:+.3f}〜{r['net_hi']:+.3f}）  {ntxt}")
        res.append(r)
        trials.append(dict(analysis="手順2 変種の比較", setting=v, n=len(g),
                           result=f"fx_win={r['fx']:.3f}" + (f"; diff={r['dfx'] * 100:+.1f}pt [{r['dfx_lo'] * 100:+.1f},{r['dfx_hi'] * 100:+.1f}]" if v != BASE else "")
                           + f"; net_tp1={r['net']:+.3f}", passed=int(r.get("flag", False)) if v != BASE else ""))
    say()
    say("抜け幅（中央値、ATR(14)）と R（中央値、ATR(14)）：" + "、".join(f"{LABEL[r['variant']]} {r['pen_med']:.2f}・{r['risk_med']:.2f}" for r in res if r["variant"].endswith("inner")))
    say()
    flagged = [r for r in res if r.get("flag")]
    say("## 判定（探索の目安：差の95%CI が0を含まず、|差| ≥ 5pt）")
    say("該当する変種：" + ("、".join(r["label"] for r in flagged) if flagged else "なし"))
    say("k1.0 の外側の線の版は、内側の版と同じ事象（ヒゲの反応は上端から 1×ATR 以内なので、1×ATR 抜けた終値は必ず外側も越える）")
    say()

    # 今の事象の行き先
    say("## 今の事象（k0.1_inner）の行き先")
    base = by[BASE]
    mapping = []
    for v in [x for x in VARIANTS if x != BASE]:
        g = by[v]
        out = {"same": 0, "delayed": 0, "dropped": 0}
        delays, moves = [], []
        for e in base.itertuples(index=False):
            m = g[(g["dir"] == e.dir) & ((g["zone_top"] - e.zone_top).abs() <= 0.5 * e.atr) &
                  ((g["zone_bot"] - e.zone_bot).abs() <= 0.5 * e.atr) & (g["b"] >= e.b) & (g["b"] <= e.b + 50)]
            if len(m) == 0:
                kind, mb = "dropped", None
            else:
                mb = int(m["b"].min())
                kind = "same" if mb == e.b else "delayed"
            out[kind] += 1
            mapping.append(dict(variant=v, b=e.b, kind=kind, b_new=mb))
            if kind == "delayed":
                row = m[m["b"] == mb].iloc[0]
                delays.append(mb - e.b)
        new = len(g) - out["same"] - out["delayed"]
        d_txt = f"、遅れの中央値 {np.median(delays):.0f}本（四分位 {np.percentile(delays, 25):.0f}〜{np.percentile(delays, 75):.0f}）" if delays else ""
        say(f"  {LABEL[v]:<34} 同じ足 {out['same']}件・遅れて確定 {out['delayed']}件・外れる {out['dropped']}件{d_txt}。"
            f"今の事象と対応しない新しい事象 {max(new, 0)}件")
        for kd, nn in out.items():
            trials.append(dict(analysis="手順2 行き先", setting=f"{v}/{kd}", n=len(base), result=str(nn)))
        res_v = next(r for r in res if r["variant"] == v)
        res_v.update(same=out["same"], delayed=out["delayed"], dropped=out["dropped"], new=max(new, 0),
                     delay_med=float(np.median(delays)) if delays else None)
    say()

    # 行き先ごとの今の事象の成績（記述）
    say("## 行き先ごとの、今の基準での成績（記述）")
    mp = pd.DataFrame(mapping)
    for v in ("k0.3_inner", "k0.5_inner", "k1.0_inner", "k0.1_outer"):
        sub = mp[mp["variant"] == v].merge(base[["b", "fx_win", "net_tp1"]], on="b")
        parts = []
        for kd in ("same", "delayed", "dropped"):
            s = sub[sub["kind"] == kd]
            if len(s):
                parts.append(f"{ {'same': '同じ足', 'delayed': '遅れて確定', 'dropped': '外れる'}[kd]} {len(s)}件 fx_win {s['fx_win'].mean():.1%}・Net R {s['net_tp1'].mean():+.3f}")
        dl = sub[sub["kind"] == "delayed"].merge(by[v][["b", "fx_win", "net_tp1"]].rename(
            columns={"b": "b_new", "fx_win": "fx_new", "net_tp1": "net_new"}), on="b_new", how="left")
        if len(dl):
            parts.append(f"遅れて確定した事象を厳しい基準の位置で入ると fx_win {dl['fx_new'].mean():.1%}・Net R {dl['net_new'].mean():+.3f}")
        say(f"  {LABEL[v]}：" + "、".join(parts))
        next(r for r in res if r["variant"] == v)["by_kind"] = {
            kd: dict(n=int((sub["kind"] == kd).sum()), fx=float(sub.loc[sub["kind"] == kd, "fx_win"].mean()) if (sub["kind"] == kd).any() else None)
            for kd in ("same", "delayed", "dropped")}
        next(r for r in res if r["variant"] == v)["by_kind"]["delayed_new"] = dict(
            n=int(len(dl)), fx=float(dl["fx_new"].mean()) if len(dl) else None)
    mp.to_csv(WORK / "mapping.csv", index=False)
    (RESULTS / "compare.out").write_text("\n".join(lines) + "\n")
    (RESULTS / "compare.json").write_text(json.dumps(res, ensure_ascii=False, default=float, indent=1))
    tr = pd.DataFrame(trials)
    tr.insert(0, "trial", range(1, len(tr) + 1))
    tr.to_csv(RESULTS / "trials.csv", index=False)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
