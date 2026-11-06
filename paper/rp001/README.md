# RP-001 の論文

| ファイル | 内容 |
|---|---|
| [`paper.md`](paper.md) | 論文の本文（GitHub でそのまま読める） |
| [`paper.pdf`](paper.pdf) | 同じ内容の PDF（A4） |
| `figures/` | 図1〜図7 |
| `make_figures.py` | 図を作る。数値はすべて `pipelines/rp001` の出力から読む |
| `build_pdf.py` | `paper.md` を PDF にする（Google Chrome と Noto CJK フォントが必要） |

```bash
bash pipelines/rp001/run_all.sh        # 分析の出力を作る
python3 paper/rp001/make_figures.py    # 図
python3 paper/rp001/build_pdf.py       # PDF
```
