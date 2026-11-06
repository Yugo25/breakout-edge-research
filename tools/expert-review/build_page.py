"""template.html に出題データを埋め込んで、判定ページ（1つのHTML）を作る。

使い方: python3 tools/expert-review/build_page.py --round 6 [--dir results/rp001/stage0_review]
出力:   <dir>/round<N>.html。回答はページの保存先（コレクション aoi_review_r<N>）に保存される。
"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent

ap = argparse.ArgumentParser()
ap.add_argument("--round", type=int, required=True)
ap.add_argument("--dir", default=str(ROOT / "results/rp001/stage0_review"))
a = ap.parse_args()
d = Path(a.dir)

page = (HERE / "template.html").read_text()
page = (page.replace("/*ITEMS*/null", (d / f"round{a.round}_items.json").read_text())
            .replace("aoi_review_r1", f"aoi_review_r{a.round}")
            .replace("AOI判定 第1回", f"AOI判定 第{a.round}回"))
out = d / f"round{a.round}.html"
out.write_text(page)
print(out, round(out.stat().st_size / 1024), "KB")
