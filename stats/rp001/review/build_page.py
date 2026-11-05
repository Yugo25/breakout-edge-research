"""template.html に出題データを埋め込んで、判定ページを作る。

使い方: python3 stats/rp001/review/build_page.py --round 1   # → round1.html
"""
import argparse
from pathlib import Path

HERE = Path(__file__).parent

ap = argparse.ArgumentParser()
ap.add_argument("--round", type=int, required=True)
a = ap.parse_args()

page = (HERE / "template.html").read_text()
page = (page.replace("/*ITEMS*/null", (HERE / f"round{a.round}_items.json").read_text())
            .replace("aoi_review_r1", f"aoi_review_r{a.round}")
            .replace("AOI判定 第1回", f"AOI判定 第{a.round}回"))
out = HERE / f"round{a.round}.html"
out.write_text(page)
print(out, round(out.stat().st_size / 1024), "KB")
