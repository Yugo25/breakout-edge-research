"""AOI 検出 第8.4版の候補（探索中・未固定、2026-11-09）：接触して実体で止まった反応、独立した点、戻ってきた形、名残。

第8.3版の候補（tip_aoi.py の PARAMS_V83）を、第8.3版の indicator を見た本人のフィードバック F10〜F20
（studies/06-aoi-v8-detection/feedback/log.md、原因 C8・C9・C11・C12・C13・C14）で直したもの。買い（上抜け）で書き、売りは上下反転して同じ処理を通す。
第8.2版・第8.3版を作り直せるよう、tip_aoi.py は変えず、このファイルに分けた。

第8.3版からの違い（各項目はパラメータで切り替えられる。None・False なら第8.3版と同じ扱い）
- contact（C9・C11）：反応は「線に接触し（高値 ≥ L − eps×ATR）、実体は線の内側で止まった足」。ヒゲが線を越えてよいが、
  pierce×ATR より深く越えた足は、はみ出しと同じく線の良さから引く（C13）。反発は、ヒゲ先が線 ± tip×ATR にそろうことを求めない。
  第7版の反応（左3本より高い高値から1×ATR 下がった足）は、線に接触していなければ反応にしない。
  本人：「足が線に接触し、実体は線の手前で止まった」（F16）、「19:00 は反応に見えていなかった」（F13）
- indep_x（C11・C12・C14）：続く反発は、始まりが前の反発の終わりから indep_bars 本以上あとで、かつ、その間に線から
  indep_x×ATR 以上離れたときだけ別の点。本人：「反発で線から離れた幅が小さい」（F20）、F14 の 2本差の2つの点
- 戻ってきた形（C8・C12）：点を時間順に見て、前の点の終わりから次の点の始まりまでの空白が、それまで反応していた期間
  （最初の点の始まり〜前の点の終わり）の blank_ratio 倍（下限 blank_min 本）以上なら、そこで「離れて戻ってきた」とみなす。
  戻ってきてからの点が2つ以上なら、そこから新しく AOI ができたとして続けて見る。1つ以下（戻ってきて触れただけ）なら事象にしない。
  最後の点からブレイク足までの空白が同じ上限以上なら、事象にしない。第8.3版の「寄り付き（ブレイクの3本前以内）」は、
  これに含まれる（何本前でも、戻ってきて触れただけなら数えない）。本人：F15・F19（ブレイクの5本前に戻って触れた足を点に数えた）
- form_min（C14）：形成の下限（第8.3版は 10本）。本人：「形成が半日ほどと短い」（F20）
- remnant（C14）：同じ向きの直前の事象のブレイク足と、その線をヒゲで越えた足（形成期間の中）は、次の線の反応にしない。
  本人：「前の線の名残でできている」（F20：1.12035 の点は、1.1197 の線を越えたヒゲと、1.1197 のブレイク足の高値）
- tol_body（C13）：実体が線を越えてよい幅（第8.3版と同じ 0.1×ATR）。本人：F17 の不揃いの理由の1つ「実体まで線を越えた足」。
  ただし AOI が終わる幅 reset_k も 0.1×ATR なので、実体が 0.1×ATR より越えた足は、はみ出しではなく AOI の終わりになる。
  0.1×ATR 未満でわずかに越えた実体（F17 の 0.08×ATR）は、どちらにも入らない
- count_open：ブレイク直前に線で止まっていて、まだ線から離れていない反発も数える（F10：ヒゲで線を割り、実体で止まった直後に抜けた）
- valid_only：独立した点の規則を満たさない線は、近い線の間引きにも block にも使わない（接触で数えると、ブレイク直前の寄り付きの
  足だけでできた線が増え、それが外側の線として本来の線のブレイクを止めてしまうため）

触っていないもの：浅く越えた足で AOI だけ終わる（C10、F11・F12）。F11 は確定した次の足のデータがなく、F12 は2本目で線の内側に
戻っているので、2本で確定する規則を足しても F の事例では確かめられない。
"""
import datetime as dt

import tip_aoi as T
from tip_aoi import body_hi, crossed, mirror  # noqa: F401  （mirror は他のスクリプトが使う）
from breakout.data import atr_series

PARAMS_V84_BASE = dict(T.PARAMS_V83, contact=True, eps=0.05, pierce=0.6, use_swing=False, indep_x=1.0,
                       blank_ratio=1.0, blank_min=6, remnant=True, form_min=10, ret_gap=None, ret_mode="approach",
                       count_open=False, blank_x=None, valid_only=False)
# 第8.4版の候補（2026-11-09、探索中・未固定）。判定済み46件（最新の判定）と F1〜F20 の格子で選んだ（studies/06-aoi-v8-detection/results/trials.csv）
PARAMS_V84 = dict(PARAMS_V84_BASE, eps=0.05, pierce=0.6, tol_body=0.1, count_open=True, valid_only=True, indep_bars=2,
                  indep_x=1.25, blank_ratio=1.5, blank_min=6, approach_k=5, ret_mode="approach", remnant=False, form_min=12,
                  blank_x=None)


class Long84(T.Long):
    def line_state(self, b, L, A, swings, excl=frozenset()):
        p = self.p
        if not p.get("contact"):
            return super().line_state(b, L, A, swings)
        bars = self.bars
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
            if body_hi(x) > L + p["tol_body"] * A or x["h"] > L + p["pierce"] * A:
                pokes.append(q)
                continue
            if q in excl:
                continue
            touch = q > q0 and x["h"] >= L - p["eps"] * A
            swing = p.get("use_swing") and q in swings and x["h"] >= L - p["eps"] * A
            if touch or swing:
                reacts.append(q)
        if not reacts:
            return None
        rset, eps_, cur = set(reacts), [], None
        for q in range(reacts[0], b):
            if q in rset:
                cur = (cur or []) + [q]
                if bars[q]["c"] <= L - p["theta_rb"] * A:
                    eps_.append(cur)
                    cur = None
            elif cur is not None and bars[q]["l"] <= L - p["theta_rb"] * A:
                eps_.append(cur)
                cur = None
        if cur is not None and p.get("count_open"):      # ブレイク直前に線で止まっていた足（まだ離れていない反発）も数える
            eps_.append(cur)
        if len(eps_) < p["min_rebound"]:
            return None
        bodies = [q for q in reacts if abs(body_hi(bars[q]) - L) <= p["tip"] * A]
        return dict(L=L, reacts=reacts, tips=[g[0] for g in eps_], bodies=bodies, pokes=pokes, first=eps_[0][0],
                    reset=r, rebounds=eps_, key=(len(eps_) - p["w_poke"] * len(pokes), len(bodies)))

    def points(self, s, b, A):
        """独立した点と、戻ってきた形の判定。返り値：(点の一覧, 事象にしてよいか, 理由)。"""
        p, bars, L = self.p, self.bars, s["L"]
        if p.get("indep_x") is None or p.get("indep_bars") is None:     # 第8.3版の数え方
            pts, after = T.Long.points(self, s, b, A)
            if p.get("indep_bars") is not None and after >= self.blank_limit(pts):
                return pts, p["far_rule"] != "forbid" and len(pts) >= 3, "最後の点のあと空白が長い"
            return pts, len(pts) >= p["min_points"], ""
        dep = lambda a, c: max([L - bars[q]["l"] for q in range(a + 1, c)] + [0]) / A  # noqa: E731
        eps_ = s["rebounds"]
        pts = [[eps_[0]]]
        for g in eps_[1:]:
            prev = pts[-1][-1]
            if g[0] - prev[-1] >= p["indep_bars"] and dep(prev[-1], g[0]) >= p["indep_x"]:
                pts.append([g])
            else:
                pts[-1].append(g)
        lim = lambda grp: max(p["blank_min"], p["blank_ratio"] * (grp[-1][-1][-1] - grp[0][0][0] + 1))  # noqa: E731
        bx = p.get("blank_x") or 0.0       # 空白とみなすには、その間に線から blank_x×ATR 以上離れていること（決定 No.13：幅も関係）
        if p.get("ret_mode") == "approach":     # 第8.3版と同じ：空白のあと、ブレイク足の approach_k 本前以内に触れただけの点は数えない
            if len(pts) >= 2 and pts[-1][0][0] - pts[-2][-1][-1] >= lim(pts[:-1]) \
                    and dep(pts[-2][-1][-1], pts[-1][0][0]) >= bx and b - pts[-1][-1][-1] <= p["approach_k"]:
                pts = pts[:-1]
            if b - pts[-1][-1][-1] >= lim(pts) and dep(pts[-1][-1][-1], b) >= bx:
                return pts, False, "最後の点のあと空白が長い"
            if len(pts) < p["min_points"]:
                return pts, False, "独立した点が足りない"
            return pts, True, ""
        start = 0
        i = 0
        while i + 1 < len(pts):
            gap = pts[i + 1][0][0] - pts[i][-1][-1]
            if gap >= (lim(pts[start:i + 1]) if p.get("ret_gap") is None else p["ret_gap"]):
                if len(pts) - (i + 1) < 2:
                    return pts, False, "戻ってきて触れただけ"
                start = i + 1
            i += 1
        cur = pts[start:]
        if b - cur[-1][-1][-1] >= lim(cur):
            return pts, False, "最後の点のあと空白が長い"
        if len(cur) < p["min_points"]:
            return pts, False, "独立した点が足りない"
        return pts, True, ""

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
            excl = set()
            if p.get("remnant") and out:
                e0 = out[-1]
                if b - e0["b"] <= p["form_max"]:
                    excl = {e0["b"]} | {q for q in range(e0["first"], e0["b"])
                                        if bars[q]["h"] > e0["L"] + p["tip"] * e0["atr"]}
            k = p["brk"] if p.get("reset_k") is None else p["reset_k"]
            lo_L = M - (k + 2 * p["tip"]) * A
            hi_L = c + (p["near"] + 2 * p["tip"]) * A if p.get("cand_hi") is None else M + p["cand_hi"] * A
            swings = self.swings_upto(b - 1)
            cands = sorted({v for q in range(b - p["form_max"], b) for v in (bars[q]["h"], body_hi(bars[q]))
                            if lo_L <= v <= hi_L})
            states = [s for s in (self.line_state(b, L, A, swings, excl) for L in cands) if s]
            states = [s for s in states if b - s["first"] <= p["form_max"]]
            if p.get("valid_only"):          # 独立した点の規則を満たさない線は、間引きにも block にも使わない
                states = [s for s in states if self.points(s, b, A)[1]]
            kept = []
            for s in sorted(states, key=lambda s: s["key"], reverse=True):
                if all(abs(s["L"] - k2["L"]) > (2 * p["tip"] if p.get("nms") is None else p["nms"]) * A for k2 in kept):
                    kept.append(s)
            broken = [s for s in kept if c > s["L"] + p["brk"] * A and b - s["first"] >= p["form_min"]]
            if not broken:
                continue
            s = min(broken, key=lambda s: s["L"])
            blk = [s2 for s2 in kept if s2["L"] > s["L"] and c <= s2["L"] + p["brk"] * A
                   and s2["L"] - c <= p["near"] * A and s2["key"] >= s["key"]]
            if blk and p["block"]:
                continue
            pts, ok, _ = self.points(s, b, A)
            if not ok:
                continue
            out.append(dict(b=b, L=s["L"], touches=s["reacts"], tips=s["tips"], bodies=s["bodies"],
                            pokes=s["pokes"], first=s["first"], formation=b - s["first"], atr=A, points=len(pts),
                            score=s["key"], blocker=None, blocker_touches=None))
        return out


def detect(bars, p=PARAMS_V84, b_range=None):
    atr = atr_series(bars, 14)
    rng = b_range if b_range is not None else range(p["form_min"] + 1, len(bars))
    out = []
    for d, bs in ((1, bars), (-1, mirror(bars))):
        for e in Long84(bs, atr, p).events(rng):
            e["dir"] = "long" if d == 1 else "short"
            e["L"] *= d
            e["time_utc"] = dt.datetime.fromtimestamp(bars[e["b"]]["t"], dt.timezone.utc).strftime("%Y-%m-%d %H:%M")
            out.append(e)
    by_b = {}
    for e in out:
        if e["b"] not in by_b or e["score"] > by_b[e["b"]]["score"]:
            by_b[e["b"]] = e
    return [by_b[b] for b in sorted(by_b)], atr
