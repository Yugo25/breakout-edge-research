"""手法 v1 の設定を変えて、事例との突き合わせと探索期間の集計をまとめて回す（既定の結果は上書きしない）。

使い方: python3 studies/09-eq-break-method/pipeline/trial.py --name k5-form30 --set eq.k=5 --set exec.form_min=30
  --set は eq.<名前>（eqlevel.P_EQ）か exec.<名前>（exec_ltf.P_EXEC）。値は JSON として読む（読めなければ文字列）。
出力: studies/09-eq-break-method/results/trials/<name>/ に cases*.out・summary_*.md・trades_*.csv。trials.csv には、いつもの場所に1行ずつ追記される。
"""
import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
from breakout import eqlevel as E  # noqa: E402
from breakout import exec_ltf as X  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--skip-5m", action="store_true", help="5分足の近似（時間がかかる）を回さない")
    ap.add_argument("--det", default="v17", choices=["v17", "r6"], help="1h の検出。r6 のときは、v1.7 の検出用の事例の突き合わせを回さない")
    ap.add_argument("--tp", default="nearest", choices=["nearest", "next"])
    ap.add_argument("--tf", default="1m", choices=["1m", "5m"], help="--sym のときの下位足")
    ap.add_argument("--htf", default="1h", choices=["1h", "4h"], help="--sym のときのブレイクを判定する足")
    ap.add_argument("--sym", nargs="*", default=None, help="この銘柄だけを1分足で回す（事例の突き合わせと5分足は回さない）。例：--sym SPXUSD")
    a = ap.parse_args()
    for kv in a.set:
        key, val = kv.split("=", 1)
        grp, name = key.split(".", 1)
        d = {"eq": E.P_EQ, "exec": X.P_EXEC}[grp]
        if name not in d:
            raise SystemExit(f"{key} という設定はない")
        try:
            d[name] = json.loads(val)
        except json.JSONDecodeError:
            d[name] = val
    out = ROOT / "studies/09-eq-break-method/results/trials" / a.name
    out.mkdir(parents=True, exist_ok=True)
    os.environ["METHOD_V1_OUT"] = str(out)
    (out / "settings.json").write_text(json.dumps(dict(set=a.set, det=a.det, tp=a.tp, sym=a.sym, tf=a.tf, htf=a.htf, eq=E.P_EQ, exec=X.P_EXEC), ensure_ascii=False, indent=1) + "\n")
    if a.sym:
        import run
        sys.argv = ["run.py", "--tf", a.tf, "--htf", a.htf, "--sym", *a.sym, "--det", a.det, "--tp", a.tp]
        run.main()
        return

    import check_cases
    import check_eur_may  # noqa: F401
    import check_gold_may
    import check_nikkei
    import run
    from cases_eur_may import CASES as CE, FORCE_1H as FE
    from cases_eur_v15 import CASES as CV, FORCE_1H as FV
    from check_eur_v15 import TITLE as TV
    runs = [["--tf", "1m"], ["--tf", "1m", "--sym", "JPNIDXJPY"]] + ([] if a.skip_5m else [["--tf", "5m"]])
    if a.det == "r6":
        for args in runs:
            sys.argv = ["run.py"] + args + ["--det", "r6", "--tp", a.tp]
            run.main()
        return
    check_cases.main()
    check_nikkei.main()
    check_gold_may.main()
    check_gold_may.run_cases("EURUSD", 0.00008, CE, FE, "# EURUSD 2026-05-22〜24：本人の指摘（EQ break v1.3 検証）と機械の突き合わせ", "cases_eur_may.out", digits=5)
    check_gold_may.run_cases("EURUSD", 0.00008, CV, FV, TV, "cases_eur_v15.out", digits=5)
    runs = [["--tf", "1m"], ["--tf", "1m", "--sym", "JPNIDXJPY"]] + ([] if a.skip_5m else [["--tf", "5m"]])
    for args in runs:
        sys.argv = ["run.py"] + args
        run.main()


if __name__ == "__main__":
    main()
