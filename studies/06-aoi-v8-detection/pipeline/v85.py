"""AOI 第8.5版の候補（探索中・未固定、2026-11-10）：第8.4版の事象に、本人の評価から出た3つの見方を足す。

検出（線・反応・独立した点・ブレイク）は第8.4版の候補（v84.py の PARAMS_V84）のまま。事象ごとに、次を付ける。
本人の「強さの評価 第1回」（studies/06-aoi-v8-detection/results/v85_review/round1_analysis.md）で、機械がまだ見ていなかったもの。
買い（上抜け）で書き、売りは上下を反転して同じ処理を通す。A＝ブレイク足の1本前までの ATR(14)。

1. 先に控えている水準までの余地（room）
   水準＝直近 LOOK 本（ブレイク足は除く）の中の、確定した山と谷（左右 PIV 本より高い高値／低い安値）の価格。
   room_any    ：ブレイク足の終値より上にある、いちばん近い水準までの距離 ÷ A（なければ ROOM_CAP）
   room_strong ：±CLUSTER×A の中に山・谷が2つ以上集まっている水準に限った、同じ距離
   本人：「4580 の AOI も下に控えている」「1287 のサポートが下に控えている」「1198 くらいのレジスタンスが上に控えている」
2. 形の型（form）
   反発（第8.4版の反応のまとまり）を時間順に並べ、隣り合う反発の間（最後は、最後の反発からブレイク足まで）で
   いちばん長い空白を取る。空白が形成の本数の AWAY_FRAC 以上、かつその間に線から AWAY_DEP×A 以上離れていれば
   「離れて戻った型」（away）。そうでなければ「箱の型」（box）。
   early_span：いちばん長い空白の前に、反発していた本数（最初の反発の始まり〜空白の前の反発の終わり）
   late_reb  ：空白のあとの反発の回数
   本人：「AOI に反発しながらボックスレンジのように形成してブレイクする場合と、一回大きく離れてからの大きな動きで
   ブレイクするケースと、分けられる」「最初にしっかりと時間かけて反発しているものなら良い」
3. 反発の質（quality）
   reb_depth：反発ごとに、その反発の終わりから次の反発（最後はブレイク足）までに線から離れた最大の幅 ÷ A の中央値
   hug      ：形成中の足のうち、高値が線 − HUG×A 以上にある足の割合（線に張りついている度合い）
   本人：「反発が浅い・線に張りついている」「反発というよりは、下降の勢いが弱まっているだけ」「ずっと停滞して動きがないだけ」
"""
import statistics

P85 = dict(look=240, piv=3, cluster=0.25, room_cap=10.0, away_frac=0.5, away_dep=2.0, hug=0.5)


def pivots(bars, lo, hi, n):
    """足 lo〜hi−1 の中の確定した山・谷の価格（足 hi−1 までのデータで確定しているもの）。"""
    out = []
    for q in range(max(lo, n), hi - n):
        h, l = bars[q]["h"], bars[q]["l"]
        if all(h > bars[q - i]["h"] for i in range(1, n + 1)) and all(h >= bars[q + i]["h"] for i in range(1, n + 1)):
            out.append(h)
        if all(l < bars[q - i]["l"] for i in range(1, n + 1)) and all(l <= bars[q + i]["l"] for i in range(1, n + 1)):
            out.append(l)
    return out


def room(bars, b, A, p=P85):
    """買いの向きにそろえた bars。ブレイク足 b の終値より上の水準までの余地。"""
    c = bars[b]["c"]
    lv = pivots(bars, b - p["look"], b, p["piv"])
    above = sorted(v for v in lv if v > c)
    strong = [v for v in above if sum(abs(v - w) <= p["cluster"] * A for w in lv) >= 2]
    f = lambda xs: min(p["room_cap"], (xs[0] - c) / A) if xs else p["room_cap"]  # noqa: E731
    return dict(room_any=f(above), room_strong=f(strong), level_any=above[0] if above else None,
                level_strong=strong[0] if strong else None)


def form(bars, e_b, L, A, rebounds, first, p=P85):
    """買いの向きにそろえた bars・線 L。rebounds：反発ごとの足の番号の並び（第8.4版の line_state の "rebounds"）。"""
    dep = lambda a, c: max([L - bars[q]["l"] for q in range(a + 1, c)] + [0.0]) / A  # noqa: E731
    ends = [g[-1] for g in rebounds]
    starts = [g[0] for g in rebounds[1:]] + [e_b]
    gaps = [(s - t, dep(t, s), i) for i, (t, s) in enumerate(zip(ends, starts))]
    glen, gdep, gi = max(gaps)
    formation = e_b - first
    away = glen >= p["away_frac"] * formation and gdep >= p["away_dep"]
    hug = sum(bars[q]["h"] >= L - p["hug"] * A for q in range(first, e_b)) / max(1, formation)
    return dict(form="away" if away else "box", gap_frac=glen / max(1, formation), gap_dep=gdep,
                early_span=ends[gi] - rebounds[0][0] + 1, late_reb=len(rebounds) - 1 - gi,
                reb_depth=statistics.median(d for _, d, _ in gaps), hug=hug)
