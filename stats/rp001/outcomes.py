"""RP-001：1件の事象（またはランダムな足）について、売買の成果を計算する。

定義は docs/research-plans/001-protocol.md §2.3。データは bid なので、買いは ask（bid + スプレッド）で入り、
bid で決済する。売りは bid で入り、ask（bid + スプレッド）で決済する。
売りの場合は、決済に使う ask の足（bid + スプレッド）を上下反転し、買いと同じ式で計算する。
"""


def flip(x):
    """上下を反転した足（売りを買いと同じ式で計算するため）。"""
    return dict(t=x["t"], o=-x["o"], h=-x["l"], l=-x["h"], c=-x["c"])


def trade_for(bars, b, d, A, spread, sl_extra_atr=0.05, horizon=20):
    """事象（ブレイク足 b、向き d = 1 買い / -1 売り）の成果。

    返り値: dict
      hit1R, hit2R : SLより先に +1R / +2R に届いたか（同じ足で両方なら負け、期限切れは0）
      net_tp1, net_tp2 : TP を 1R / 2R に固定したときの損益（R単位。期限切れは最後の足の終値で決済）
      reach_r   : SL に触れるまで（最大 horizon 本）の順方向の最高到達点（R単位）
      adverse_r : +1R 到達・SL・horizon 本経過のうち最初の時点までの最大逆行（R単位、SL で 1 に頭打ち）
      bars_to_1r: +1R に届くまでの本数（届かなければ None）
      risk_atr  : R ÷ ATR
    """
    end = min(len(bars), b + 1 + horizon)
    if d == 1:
        # 買い：ask で入り、bid で決済。足は bid のまま。
        bb = bars[b]
        fut = bars[b + 1:end]
        entry = bb["c"] + spread
        sl = bb["l"] - (spread + sl_extra_atr * A)
    else:
        # 売り：bid で入り、ask で決済。ask の足（bid + spread）を反転して、買いと同じ式にする。
        ask = lambda x: dict(t=x["t"], o=x["o"] + spread, h=x["h"] + spread, l=x["l"] + spread, c=x["c"] + spread)
        bb = flip(bars[b])                       # SL の基準はブレイク足（bid）の高値
        fut = [flip(ask(x)) for x in bars[b + 1:end]]
        entry = bb["c"]                          # 反転した bid の終値 = 売りのエントリー
        sl = bb["l"] - (spread + sl_extra_atr * A)   # 反転した「高値 + スプレッド + 0.05ATR」
    R = entry - sl
    out = dict(risk_atr=R / A, hit1R=0, hit2R=0, net_tp1=None, net_tp2=None,
               reach_r=0.0, adverse_r=0.0, bars_to_1r=None)
    if R <= 0 or not fut:
        return None

    def run(mult):
        tp = entry + mult * R
        for x in fut:
            if x["l"] <= sl:
                return 0, -1.0
            if x["h"] >= tp:
                return 1, float(mult)
        return 0, (fut[-1]["c"] - entry) / R

    out["hit1R"], out["net_tp1"] = run(1)
    out["hit2R"], out["net_tp2"] = run(2)

    # 到達幅：SL に触れるまでの最高値（同じ足で SL に触れた場合、その足の高値は数えない）
    best = entry
    for x in fut:
        if x["l"] <= sl:
            break
        best = max(best, x["h"])
    out["reach_r"] = max(0.0, (best - entry) / R)

    # 逆行幅率：+1R・SL・期限のうち最初の時点までの最大逆行
    worst = entry
    for k, x in enumerate(fut, 1):
        if x["l"] <= sl:
            worst = sl
            break
        worst = min(worst, x["l"])
        if x["h"] >= entry + R:
            out["bars_to_1r"] = k
            break
    out["adverse_r"] = min(1.0, (entry - worst) / R)
    return out
