"""論文（paper.md）を PDF（paper.pdf）にする。

使い方: python3 studies/01-rp001-aoi-breakbar-sem/paper/build_pdf.py   （先に make_figures.py を実行。Google Chrome と Noto CJK フォントが必要）
Markdown を A4 用に整形した HTML にし、Chrome のヘッドレス印刷で PDF にする。
"""
import base64
import re
import subprocess
import sys
from pathlib import Path

import markdown

HERE = Path(__file__).resolve().parent
CSS = """
@page { size: A4; margin: 20mm 18mm 20mm 18mm; }
html { font-size: 10pt; }
body { font-family: "Noto Serif CJK JP", serif; color: #1d2126; line-height: 1.75; text-align: justify; }
h1, h2, h3, th, .meta, figcaption, table, code, pre { font-family: "Noto Sans CJK JP", sans-serif; }
h1 { font-size: 17pt; line-height: 1.4; margin: 0 0 4pt; text-align: left; }
h1 + h2 { font-size: 12pt; font-weight: 500; color: #3a3f45; margin: 0 0 8pt; border: none; padding: 0; }
h2 { font-size: 12.5pt; margin: 18pt 0 6pt; padding-bottom: 3pt; border-bottom: 1px solid #c9c5bb; break-after: avoid; }
h3 { font-size: 10.5pt; margin: 12pt 0 4pt; break-after: avoid; }
p { margin: 0 0 6pt; orphans: 3; widows: 3; }
p > strong:first-child { font-family: "Noto Sans CJK JP", sans-serif; }
hr { border: none; border-top: 1px solid #c9c5bb; margin: 12pt 0; }
ul, ol { margin: 0 0 6pt; padding-left: 18pt; }
li { margin: 1pt 0; }
blockquote { margin: 6pt 0; padding: 4pt 12pt; border-left: 3px solid #b07a12; background: #f6f4ef; }
table { border-collapse: collapse; width: 100%; font-size: 8.3pt; margin: 4pt 0 10pt; break-inside: avoid; }
th, td { border-top: 1px solid #d9d6cd; border-bottom: 1px solid #d9d6cd; padding: 3pt 5pt; text-align: left; vertical-align: top; }
th { background: #f2f0ea; font-weight: 700; }
img { max-width: 100%; display: block; margin: 6pt auto 2pt; break-inside: avoid; }
p:has(> img) { break-inside: avoid; margin: 0; }
code { font-size: 8.5pt; background: #f2f0ea; padding: 0 2pt; border-radius: 2pt; }
pre { background: #f2f0ea; padding: 6pt 8pt; font-size: 8pt; line-height: 1.5; white-space: pre-wrap; break-inside: avoid; }
pre code { background: none; padding: 0; }
a { color: #1d4f8a; text-decoration: none; }
img[alt^="図4"] { max-width: 68%; }
img[alt^="図3"] { max-width: 92%; }
.abstract-en { font-family: "Noto Serif", "Noto Serif CJK JP", serif; }
"""


def main():
    md = (HERE / "paper.md").read_text()
    html = markdown.markdown(md, extensions=["tables", "fenced_code", "sane_lists"])
    # 図はファイルを埋め込む（PDF を1ファイルで完結させるため）
    def embed(m):
        data = base64.b64encode((HERE / m[1]).read_bytes()).decode()
        return f'src="data:image/png;base64,{data}"'
    html = re.sub(r'src="(figures/[^"]+\.png)"', embed, html)
    doc = f'<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8"><title>AOIとブレイク足の価格の痕跡は、ブレイク後の値動きを予測するか（RP-001）</title><style>{CSS}</style></head><body>{html}</body></html>'
    tmp = HERE / ".paper_print.html"
    tmp.write_text(doc)
    out = HERE / "paper.pdf"
    chrome = next((c for c in ("google-chrome", "chromium", "chromium-browser") if subprocess.run(["which", c], capture_output=True).returncode == 0), None)
    if not chrome:
        sys.exit("Chrome が見つかりません")
    subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={out}", tmp.as_uri()], check=True, capture_output=True, timeout=180)
    tmp.unlink()
    print(f"{out}（{out.stat().st_size / 1024:.0f} KB）")


if __name__ == "__main__":
    main()
