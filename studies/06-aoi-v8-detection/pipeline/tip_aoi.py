"""AOI 検出 第8.1版の候補（探索中・未固定）：ヒゲ先の線。

第8版の候補（line_aoi.py、実体の天井の線）を、線の比較 第1回（studies/06-aoi-v8-detection/results/compare_review/round1_analysis.md）と
本人の確認（2026-11-09：「AOI の価格はヒゲ先が最もそろう価格。実体の端のそろいも見る」「複数の AOI を同じ足で抜けたら、
直前まで値動きがいた AOI」）で直したもの。買い（上抜け）で書き、売りは上下反転して同じ処理を通す。

- 線 L の候補：直近 form_max 本の足の高値と、実体の上端
- 越えた足（リセット・ブレイク共通）：終値、または実体が L + brk×ATR を越えた足
- 反応：リセット後の足で、実体の上端が L + tol_body×ATR 以下で止まり、次のどちらか
    (a) 高値が L − tol_touch×ATR 以上に届いた足。ただし、リセット後に一度線から離れた（高値 < L − away×ATR）後の足
    (b) 第7版の反応（左3本より高い高値から θ×ATR 下がった足。判定時点までに確定）で、高値が L − swing_w×ATR 以上
- ヒゲ先：反応のうち、高値が L ± tip×ATR にある足。実体の端：反応のうち、実体の上端が L ± tip×ATR にある足
- はみ出し：リセット後、実体の上端が L + tol_body×ATR を越えたが、越えた足には届かない足
- 有効な線：反応 min_react 本以上、ヒゲ先 min_tips 本以上、形成期間（最初の反応からブレイク足まで）form_min〜form_max 本
- 線の良さ：(ヒゲ先の数 − w_poke×はみ出しの数 [+ w_body×実体の端の数], 実体の端の数) の大きい順。近い線（2×tip×ATR 以内。nms を与えれば nms×ATR 以内）は良いほうだけ残す
  （はみ出しは「実体が越えられなかった線」に反する。F2 では、ヒゲ先がそろうが実体に越えられた 1.1218 ではなく 1.1215）
- ブレイク：足 b の終値が L + brk×ATR を越える
- 選択：ブレイクされた線のうち、いちばん内側（買いでは低い）の線＝直前まで値動きがいた AOI（q21・F3）
- block（C5）：ブレイク足の終値の上 near×ATR 以内に、まだ越えられていない、良さが同じか上の線があれば事象にしない（F5、内包）
- min_rebound（第8.2版の候補、0 なら使わない）：反応を「反発」の回にまとめる。反応の足が出てから、価格が線から
  theta_rb×ATR 離れた（安値 ≤ L − theta_rb×ATR、または反応の足自身の終値がそこまで戻った）ら1回の反発。離れる前の反応の足は
  同じ回に入れる。ブレイク直前に線へ寄っていった足（離れないままブレイク）は反発に数えない。ヒゲ先は「線 ± tip×ATR に届いた
  足を含む反発」の回数で数え、それが min_rebound 回以上の線だけを有効とする（本人：「複数本の足が触れていても、1個の高安値
  からの反発なら、意識されている価格帯ではない」、2026-11-09）
- reset_k（第8.2版の候補、None なら brk と同じ）：線を「越えた」（リセット）とみなす実体・終値の幅。reset_k = tol_body
  にすると、浅くても実体が線を越えた足で AOI は終わる（本人：「上の線は5本前に実体でブレイクしている」「4180 は反応の幅が
  大きすぎる」、2026-11-09）。ブレイクの事象は、引き続き終値が brk×ATR 越えた足だけ
- indep_x（第8.3版の候補、None なら使わない）：「独立した反応点」で数える（本人：「独立した複数点が反応しているという概念」、
  久しぶりに戻って抜けた形の判定 第1回）。続く反発の間に線から indep_x×ATR 以上離れていなければ、同じ点にまとめる。
  far_f：反発のあと線から far_f×ATR 以上離れた後、ブレイク足の approach_k 本前以内に終わる点は、戻ってきた寄り付き（ブレイクの一部）として数えない。
  最後の点のあと far_f×ATR 以上離れてからブレイクした（久しぶりに戻ってそのまま抜けた）ときは、far_rule = "forbid" なら事象にしない、
  "need3" なら点が3つ以上を求める。それ以外は点が min_points 以上
- indep_bars・blank_bars・blank_ratio・blank_min（第8.3版の候補、時間で測る版。本人：「幅じゃなくて、時間の問題」）：続く反発の始まりが前の反発の終わりから
  indep_bars 本以上あとなら別の点、それより近ければ同じ点にまとめる。前の点から blank_bars 本以上反応のない空白のあと、ブレイク足の
  approach_k 本前以内に触れただけの点は、寄り付きとして数えない。最後の点の終わりからブレイク足まで blank_bars 本以上なら、
  久しぶりに戻って抜けた形として far_rule に従う。blank_ratio を使うと、空白の本数を「反応していた期間（最初の点の始まりから
  最後の点の終わりまで）の blank_ratio 倍（下限 blank_min 本）」にする（本人：「どれだけ反応されてなくて、どれだけぶりに戻ってきたか」）
- prior_near（変種、0 なら使わない）：ブレイクした線の最初の反応の前 prior_w 本に、線の外側 prior_near×ATR 以内で
  第7版の反応（高値・安値）があれば事象にしない（「別の高値に内包されている」、第8.1版の判定 第1回）
- 計算の範囲：ブレイクされうる線は、直近 form_min 本の実体の上端の最高（M）から brk×ATR を引いた価格より上、
  かつ終値から brk×ATR を引いた価格より下にしかない（それより下の線は、形成 form_min 本の間に越えられている）。
  そのため、終値が M を越えた足だけを調べ、線の候補を [M − brk×ATR − 2×tip×ATR, 終値 + near×ATR + 2×tip×ATR] に限る
  （近い線の間引きと block に関わる線を含めるための幅）。TradingView の indicator（aoi_break_v81.pine）も同じ範囲を使う
"""
import bisect
import datetime as dt
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from breakout.aoi import PARAMS_V7, find_reactions  # noqa: E402
from breakout.data import atr_series  # noqa: E402

# 既定は、2026-11-09 に F1〜F5・比較22件で選んだ設定（studies/06-aoi-v8-detection/reports/2026-11-09-aoi-v8-prototype.md §7）
PARAMS = dict(tol_touch=0.1, tol_body=0.1, swing_w=0.4, away=0.5, tip=0.2, brk=0.32, w_poke=1.0,
              min_react=3, min_tips=2, form_min=10, form_max=50, lookback=150, block=True, near=1.0,
              prior_w=30, prior_near=0.0, min_rebound=0, theta_rb=1.0, reset_k=None, cand_hi=None, nms=None, w_body=None,
              indep_x=None, far_f=None, approach_k=5, far_rule="forbid", min_points=2,
              indep_bars=None, blank_bars=None, blank_ratio=None, blank_min=0)


# 第8.2版の候補（2026-11-09）：反応のまとまり（反発）2回以上、浅い抜けで AOI は終わる。
# 根拠：本人の方針（F6）、3点の確認、実体で少し越えた足の判定 第1回（12件すべて「もう終わった」か「迷う」）。
PARAMS_V82 = dict(PARAMS, tip=0.15, min_react=1, min_tips=1, min_rebound=2, theta_rb=0.5, reset_k=0.1, cand_hi=4.0)
# 第8.3版の候補（2026-11-09、探索中・未固定）：独立した反応点を時間で数え、反応のない空白のあと戻って抜けた形を除く。
# 本人：「幅じゃなくて、時間の問題」「どれだけ反応されてなくて、どれだけぶりに戻ってきたか」
PARAMS_V83 = dict(PARAMS_V82, indep_bars=2, blank_ratio=1.5, blank_min=6, approach_k=3, far_rule="forbid", min_points=2)
# cand_hi：線の候補の上限を「直近 form_min 本の実体の最高 + cand_hi×ATR」に固定する（None なら第8.1版と同じく終値 + (near + 2×tip)×ATR）。
# まだブレイクされていない線の表示（indicator の点線）は終値を知らずに線を選ぶので、ブレイクの判定と同じ候補の範囲にするため（2026-11-09）


def mirror(bars):
    return [dict(t=x["t"], o=-x["o"], h=-x["l"], l=-x["h"], c=-x["c"]) for x in bars]


def body_hi(x):
    return max(x["o"], x["c"])


def crossed(x, L, A, p):
    k = p["brk"] if p.get("reset_k") is None else p["reset_k"]
    return x["c"] > L + k * A or body_hi(x) > L + k * A


class Long:
    """買いの判定。bars は上下反転済みのこともある。"""

    def __init__(self, bars, atr, p):
        self.bars, self.atr, self.p = bars, atr, p
        if p.get("reset_k") is not None:
            assert p["reset_k"] <= p["brk"]
        rx = [r for r in find_reactions(bars, atr, PARAMS_V7) if r["kind"] == "H"]
        self.swing = sorted((r["conf"], r["bar"]) for r in rx)
        self.swing_px = sorted((r["bar"], r["conf"], r["price"]) for r in rx)
        self.swing_conf = [c for c, _ in self.swing]

    def swings_upto(self, t):
        return {b for _, b in self.swing[:bisect.bisect_right(self.swing_conf, t)]}

    def line_state(self, b, L, A, swings):
        bars, p = self.bars, self.p
        lo = max(0, b - p["lookback"])
        r = lo - 1
        for q in range(b - 1, lo - 1, -1):
            if crossed(bars[q], L, A, p):
                r = q
                break
        q0 = next((q for q in range(r + 1, b) if bars[q]["h"] < L - p["away"] * A), b)
        reacts, pokes = [], []
        for q in range(r + 1, b):
            x = bars[q]
            if body_hi(x) > L + p["tol_body"] * A:
                pokes.append(q)
                continue
            touch = q > q0 and x["h"] >= L - p["tol_touch"] * A
            swing = q in swings and x["h"] >= L - p["swing_w"] * A
            if touch or swing:
                reacts.append(q)
        if len(reacts) < p["min_react"]:
            return None
        if p["min_rebound"] > 0:
            rset, eps, cur = set(reacts), [], None
            for q in range(reacts[0], b):
                if q in rset:
                    cur = (cur or []) + [q]
                    if bars[q]["c"] <= L - p["theta_rb"] * A:
                        eps.append(cur)
                        cur = None
                elif cur is not None and bars[q]["l"] <= L - p["theta_rb"] * A:
                    eps.append(cur)
                    cur = None
            eps = [g for g in eps if any(abs(bars[q]["h"] - L) <= p["tip"] * A for q in g)]
            if len(eps) < p["min_rebound"]:
                return None
            tips = [g[0] for g in eps]           # 反発の回（その最初の足で代表させる）
            bodies = [q for q in reacts if abs(body_hi(bars[q]) - L) <= p["tip"] * A]
            wb = self.p.get("w_body") or 0.0
            return dict(L=L, reacts=reacts, tips=tips, bodies=bodies, pokes=pokes, first=eps[0][0], reset=r,
                        rebounds=eps, key=(len(tips) - self.p["w_poke"] * len(pokes) + wb * len(bodies), len(bodies)))
        tips = [q for q in reacts if abs(bars[q]["h"] - L) <= p["tip"] * A]
        bodies = [q for q in reacts if abs(body_hi(bars[q]) - L) <= p["tip"] * A]
        if len(tips) < p["min_tips"]:
            return None
        return dict(L=L, reacts=reacts, tips=tips, bodies=bodies, pokes=pokes, first=reacts[0], reset=r,
                    key=(len(tips) - self.p["w_poke"] * len(pokes), len(bodies)))

    def points(self, s, b, A):
        """線 s の独立した反応点（反発の回をまとめたもの）と、最後の点のあとの「空白」。
        幅で測る版（indep_x・far_f）：空白は最後の点のあとの線からの最大の離れ（ATR）。
        時間で測る版（indep_bars・blank_bars）：空白は最後の点の終わりからブレイク足までの本数。"""
        bars, p, L = self.bars, self.p, s["L"]
        eps = s["rebounds"]
        if p.get("indep_bars") is not None:
            pts = [[eps[0]]]
            for i in range(1, len(eps)):
                if eps[i][0] - eps[i - 1][-1] >= p["indep_bars"]:
                    pts.append([eps[i]])
                else:
                    pts[-1].append(eps[i])
            if len(pts) >= 2 and pts[-1][0][0] - pts[-2][-1][-1] >= self.blank_limit(pts[:-1]) \
                    and b - pts[-1][-1][-1] <= p["approach_k"]:      # 空白のあと、ブレイク直前に触れただけ：寄り付き
                pts = pts[:-1]
            return pts, b - pts[-1][-1][-1]
        exc = lambda a, c: max([L - bars[q]["l"] for q in range(a + 1, c)] + [0]) / A  # noqa: E731
        pts = [[eps[0]]]
        for i in range(1, len(eps)):
            if exc(eps[i - 1][-1], eps[i][0]) >= p["indep_x"]:
                pts.append([eps[i]])
            else:
                pts[-1].append(eps[i])
        if p.get("far_f") is not None and len(pts) >= 2:     # 大きく離れた後、ブレイク直前に終わる点は寄り付き
            last = pts[-1]
            prev_end = pts[-2][-1][-1]
            if exc(prev_end, last[0][0]) >= p["far_f"] and b - last[-1][-1] <= p["approach_k"]:
                pts = pts[:-1]
        after = exc(pts[-1][-1][-1], b)
        return pts, after

    def blank_limit(self, pts):
        """これ以上反応がなければ「空白」とみなす本数。blank_ratio があれば、反応していた期間（最初の点の始まりから
        最後の点の終わりまでの本数）の blank_ratio 倍（下限 blank_min）。なければ blank_bars。"""
        p = self.p
        if p.get("blank_ratio") is not None:
            return max(p["blank_min"], p["blank_ratio"] * (pts[-1][-1][-1] - pts[0][0][0] + 1))
        return p["blank_bars"]

    def points_ok(self, s, b, A):
        pts, after = self.points(s, b, A)
        p = self.p
        if p.get("indep_bars") is not None and after >= self.blank_limit(pts):
            return False if p["far_rule"] == "forbid" else len(pts) >= 3
        if p.get("far_f") is not None and after >= p["far_f"]:
            return False if p["far_rule"] == "forbid" else len(pts) >= 3
        return len(pts) >= p["min_points"]

    def events(self, b_range):
        bars, p = self.bars, self.p
        out = []
        for b in b_range:
            A = self.atr[b - 1]
            if not A or b - p["form_max"] < 1:
                continue
            c = bars[b]["c"]
            M = max(body_hi(bars[q]) for q in range(b - p["form_min"], b))
            if not c > M:
                continue
            k = p["brk"] if p.get("reset_k") is None else p["reset_k"]
            lo_L = M - (k + 2 * p["tip"]) * A
            hi_L = c + (p["near"] + 2 * p["tip"]) * A if p.get("cand_hi") is None else M + p["cand_hi"] * A
            swings = self.swings_upto(b - 1)
            cands = sorted({v for q in range(b - p["form_max"], b) for v in (bars[q]["h"], body_hi(bars[q]))
                            if lo_L <= v <= hi_L})
            states = [s for s in (self.line_state(b, L, A, swings) for L in cands) if s]
            states = [s for s in states if b - s["first"] <= p["form_max"]]   # 形成の下限はブレイクする線だけに課す
            kept = []                       # 近い線は良いほうだけ
            for s in sorted(states, key=lambda s: s["key"], reverse=True):
                if all(abs(s["L"] - k["L"]) > (2 * p["tip"] if p.get("nms") is None else p["nms"]) * A for k in kept):
                    kept.append(s)
            broken = [s for s in kept if c > s["L"] + p["brk"] * A and b - s["first"] >= p["form_min"]]
            if not broken:
                continue
            s = min(broken, key=lambda s: s["L"])
            blk = [s2 for s2 in kept if s2["L"] > s["L"] and c <= s2["L"] + p["brk"] * A
                   and s2["L"] - c <= p["near"] * A and s2["key"] >= s["key"]]
            if blk and p["block"]:
                continue
            if (p.get("indep_x") is not None or p.get("indep_bars") is not None) and not self.points_ok(s, b, A):
                continue
            if p["prior_near"] > 0 and any(s["first"] - p["prior_w"] <= sb < s["first"] and sc <= b - 1
                                           and 0 < sp - s["L"] <= p["prior_near"] * A for sb, sc, sp in self.swing_px):
                continue
            out.append(dict(b=b, L=s["L"], touches=s["reacts"], tips=s["tips"], bodies=s["bodies"],
                            pokes=s["pokes"], first=s["first"], formation=b - s["first"], atr=A,
                            score=s["key"], blocker=blk[0]["L"] if blk else None,
                            blocker_touches=blk[0]["reacts"] if blk else None))
        return out


def detect(bars, p=PARAMS, b_range=None):
    atr = atr_series(bars, 14)
    rng = b_range if b_range is not None else range(p["form_min"] + 1, len(bars))
    out = []
    for d, bs in ((1, bars), (-1, mirror(bars))):
        for e in Long(bs, atr, p).events(rng):
            e["dir"] = "long" if d == 1 else "short"
            e["L"] *= d
            e["time_utc"] = dt.datetime.fromtimestamp(bars[e["b"]]["t"], dt.timezone.utc).strftime("%Y-%m-%d %H:%M")
            out.append(e)
    by_b = {}
    for e in out:      # 同じ足で買いと売りが両方あれば、ヒゲ先の多いほう
        if e["b"] not in by_b or e["score"] > by_b[e["b"]]["score"]:
            by_b[e["b"]] = e
    return [by_b[b] for b in sorted(by_b)], atr
