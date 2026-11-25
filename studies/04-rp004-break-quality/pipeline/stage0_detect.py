"""RP-004 段階0（第7版）：事象の検出・先読みの点検・件数・第6版との対応。

使い方: python3 studies/04-rp004-break-quality/pipeline/stage0_detect.py [--check 50]
出力:   work/rp004/aoi_events.json、studies/04-rp004-break-quality/results/stage0_detect.out、studies/04-rp004-break-quality/results/fingerprints.json

期間の分割の除外幅は、成果の観測本数（24本）に合わせる（horizon=24）。AOIとブレイクの定義には関わらない。
指紋（回帰テスト用）は、既定の PARAMS_V7（horizon=20）で検出した全事象のもの。
"""
import argparse
import hashlib
import json
from collections import Counter

from common import EVENTS, EXT_HORIZON, RESULTS, ROOT

from breakout.aoi import PARAMS_V7, check_lookahead, detect_events
from breakout.data import load_bars


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", type=int, default=50)
    a = ap.parse_args()
    bars = load_bars()
    out = []

    base, _, _ = detect_events(bars, PARAMS_V7)
    h = hashlib.sha256(json.dumps(base, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    (RESULTS / "fingerprints.json").write_text(json.dumps(
        {"aoi_detection_v7": {"n_events": len(base), "sha256": h}}, indent=2) + "\n")

    p = dict(PARAMS_V7, horizon=EXT_HORIZON)
    events, _, reactions = detect_events(bars, p)
    EVENTS.write_text(json.dumps(dict(version=7, params=p, events=events), ensure_ascii=False))
    out.append(f"検出の第7版：反応 {len(reactions):,}件 / 事象 {len(events):,}件（期間の除外幅 {EXT_HORIZON}本）")
    out.append("  区分ごと: " + ", ".join(f"{k} {v}" for k, v in sorted(Counter(e['split'] for e in events).items())))
    out.append("  探索期間の向き: " + ", ".join(f"{k} {v}" for k, v in
                                          sorted(Counter(e['dir'] for e in events if e['split'] == 'explore').items())))

    v6 = json.loads((ROOT / "work/rp001/aoi_events.json").read_text())["events"]
    key6 = {(e["dir"], e["zone_top"], e["zone_bot"]): e["b"] for e in v6}
    bset6 = {(e["dir"], e["b"]) for e in v6}
    same_zone = [e for e in events if (e["dir"], e["zone_top"], e["zone_bot"]) in key6]
    same_bar = sum(key6[(e["dir"], e["zone_top"], e["zone_bot"])] == e["b"] for e in same_zone)
    later = sum(key6[(e["dir"], e["zone_top"], e["zone_bot"])] < e["b"] for e in same_zone)
    out.append(f"第6版（{len(v6):,}件）との対応：同じ帯 {len(same_zone):,}件（同じブレイク足 {same_bar:,}件・遅れて確定 {later:,}件）、"
               f"第6版にない帯 {len(events) - len(same_zone):,}件。第6版のブレイク足と同じ足の事象 "
               f"{sum((e['dir'], e['b']) in bset6 for e in events):,}件")

    if a.check:
        ng = check_lookahead(bars, events, a.check, p)
        out.append(f"先読みの点検：{min(a.check, len(events))}件中 不一致 {ng}件（基準：全件一致）")
    (RESULTS / "stage0_detect.out").write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
