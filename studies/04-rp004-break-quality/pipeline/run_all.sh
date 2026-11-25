#!/usr/bin/env bash
# RP-004（ブレイクの形）をデータから順に実行する。先に bash studies/01-rp001-aoi-breakbar-sem/pipeline/run_all.sh を実行しておくこと（第6版との対応に使う）。
set -euo pipefail
cd "$(dirname "$0")"
python3 stage0_detect.py --check 50   # 第7版の事象・先読みの点検・件数 → work/rp004/aoi_events.json、studies/04-rp004-break-quality/results/stage0_detect.out
# 段階0のAOI判定の出題（studies/04-rp004-break-quality/results/stage0_review/ は回答と対になる記録なので、ここでは作り直さない）。作ったときのコマンド：
#   python3 tools/expert-review/make_round.py --round 1 --strata v7 --seed 20261110 --events work/rp004/aoi_events.json \
#       --dir studies/04-rp004-break-quality/results/stage0_review --exclude studies/01-rp001-aoi-breakbar-sem/results/stage0_review studies/03-rp003-break-confirmation/results/break_review
#   python3 tools/expert-review/build_page.py --round 1 --v7 --dir studies/04-rp004-break-quality/results/stage0_review
python3 stage0_review.py            # 段階0のAOI判定の判定 → studies/04-rp004-break-quality/results/stage0_review/round1_analysis.out
# 段階1（続伸する形のすり合わせ）の出題（回答と対になる記録なので作り直さない）。作ったときのコマンド：
#   python3 tools/expert-review/make_quality_round.py --round 1
#   python3 tools/expert-review/build_page.py --kind quality --round 1
#   python3 tools/expert-review/make_quality_round.py --round 2 --design r2 --seed 20261112 ; build_page.py --kind quality --round 2
#   python3 tools/expert-review/make_quality_round.py --round 3 --design r3 --seed 20261113 ; build_page.py --kind quality --round 3
#   python3 tools/expert-review/make_quality_round.py --round 4 --design r4 --seed 20261114 ; build_page.py --kind quality --round 4
#   python3 tools/expert-review/make_quality_round.py --round 5 --design final --seed 20261115 ; build_page.py --kind quality --round 5
#   python3 tools/expert-review/make_quality_round.py --round 6 --design score --seed 20261116 ; build_page.py --kind quality --round 6
python3 quality_round.py --round 4   # 段階1の集計 → studies/04-rp004-break-quality/results/quality_review/round4_analysis.out
python3 quality_final.py            # 段階1の最終確認の判定 → studies/04-rp004-break-quality/results/quality_review/round5_analysis.out
python3 fit_quality_score.py        # 形の点数の重み（本人の判断140件）→ studies/04-rp004-break-quality/results/quality_score.json
python3 quality_score_check.py     # 形の点数の確認の判定 → studies/04-rp004-break-quality/results/quality_review/round6_analysis.out
python3 build_table.py               # 段階2：探索期間の形の点数と成果 → work/rp004/table.csv
python3 stage2_describe.py           # 段階2の記述 → studies/04-rp004-break-quality/results/stage2_describe.out
python3 stage2_figure.py             # 段階2の図 → studies/04-rp004-break-quality/results/stage2_quintiles.png
python3 stage2_rr.py                # §5.2 R の成果（探索的）→ studies/04-rp004-break-quality/results/stage2_rr.out・png
python3 build_page.py               # 報告ページ → studies/04-rp004-break-quality/results/quality_page.html
