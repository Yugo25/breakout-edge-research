"""期間の分割（RP-001 §9）。

探索期間では何度試してもよい。確認期間と保留期間は、事前登録してから1回だけ開ける。
成果の観測期間（ブレイク足の後 horizon 本）が区分の境界をまたぐ事象は除外する（purged）。
"""
import datetime as dt


def _ts(s):
    return int(dt.datetime.fromisoformat(s).replace(tzinfo=dt.timezone.utc).timestamp())


PERIODS = [
    ("explore", _ts("2015-01-01"), _ts("2023-01-01")),
    ("confirm", _ts("2023-01-01"), _ts("2025-01-01")),
    ("explore", _ts("2025-01-01"), _ts("2026-04-27")),
    ("holdout", _ts("2026-05-01"), _ts("2026-08-28")),
    ("explore", _ts("2026-09-01"), _ts("2100-01-01")),
]


def period_of(ts):
    """(区分名, その区分の終わり) を返す。どの区分にも入らなければ ("purged", None)。"""
    for name, a, b in PERIODS:
        if a <= ts < b:
            return name, b
    return "purged", None


def split_of(bars, b, horizon):
    """ブレイク足 b の区分。b+1〜b+horizon が区分の境界をまたぐ事象は "purged"。"""
    name, end = period_of(bars[b]["t"])
    if name == "purged":
        return "purged"
    last = bars[min(b + horizon, len(bars) - 1)]["t"]
    return name if last < end else "purged"
