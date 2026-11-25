"""RP-003 手順1：ブレイクの抜け幅の下限 k ごとに、全期間の事象を検出し直す。

使い方: python3 studies/03-rp003-break-confirmation/pipeline/detect_variants.py   （4通りを並列に実行。数分かかる）
        python3 studies/03-rp003-break-confirmation/pipeline/detect_variants.py --k 0.0   （手順4の出題用：AOIを初めて終値で越えた足）
        python3 studies/03-rp003-break-confirmation/pipeline/detect_variants.py --break-v1  （手順4の最終確認用：AOIの価格から 0.32×ATR の規則）
出力:   work/rp003/events_k{k}.json、work/rp003/events_break_v1.json
k = 0.1 は第6版と同じ事象になることを確かめる（RP-001 の work/rp001/aoi_events.json と比べる）。
"""
import json
from concurrent.futures import ProcessPoolExecutor

from common import KS, ROOT, WORK, events_path

from breakout.aoi import PARAMS_BREAK_V1, PARAMS_V6, detect_events
from breakout.data import load_bars


def run(k):
    bars = load_bars()
    events, _, _ = detect_events(bars, dict(PARAMS_V6, brk=k))   # 変種は第6版を基にする
    events_path(k).write_text(json.dumps(dict(k=k, events=events), separators=(",", ":")))
    return k, len(events)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=float, nargs="*")
    ap.add_argument("--break-v1", action="store_true")
    a = ap.parse_args()
    if a.break_v1:
        bars = load_bars()
        events, _, _ = detect_events(bars, PARAMS_BREAK_V1)
        (WORK / "events_break_v1.json").write_text(json.dumps(dict(params="break_v1", events=events), separators=(",", ":")))
        print(f"break_v1: {len(events)}件")
        return
    if a.k:
        for k in a.k:
            print(f"k = {k}: {run(k)[1]}件")
        return
    with ProcessPoolExecutor(max_workers=len(KS)) as ex:
        for k, n in ex.map(run, KS):
            print(f"k = {k}: {n}件")
    base = json.loads((ROOT / "work/rp001/aoi_events.json").read_text())["events"]
    mine = json.loads(events_path(0.1).read_text())["events"]
    key = lambda e: (e["b"], e["dir"], e["zone_top"], e["zone_bot"], e["n_react"], e["formation"])
    assert [key(e) for e in base] == [key(e) for e in mine], "k = 0.1 が第6版の事象と一致しない"
    print("k = 0.1 は第6版の事象と一致")


if __name__ == "__main__":
    main()
