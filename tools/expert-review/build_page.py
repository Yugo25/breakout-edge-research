"""template.html に出題データを埋め込んで、判定ページ（1つのHTML）を作る。

使い方: python3 tools/expert-review/build_page.py --round 6 [--dir studies/01-rp001-aoi-breakbar-sem/results/stage0_review]
        python3 tools/expert-review/build_page.py --kind break --round 1 [--dir studies/03-rp003-break-confirmation/results/break_review]
出力:   <dir>/round<N>.html。回答はページの保存先（AOI判定はコレクション aoi_review_r<N>、
        ブレイク判定は break_review_r<N>）に保存される。

--kind break（RP-003 §5b）は、同じ雛形の問い・選択肢・理由のタグを、ブレイク判断用に差し替える。
--kind quality（RP-004 §4）は、問いを「このブレイクは、続伸する形ですか」にする。コレクションは quality_review_r<N>。
--neutral（最終確認、§5b.4）は、青い背景の足を「AOIを初めて終値で越えた足」と書かない（前に浅く越えた足がある出題も混ぜるため）。
"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent

BREAK_TEXT = [
    ("機械が検出したAOI（金色の帯）を見て、あなたがAOIと呼べるかを判定してください。ブレイク足（青い背景）より後の値動きは見せていません。",
     "金色の帯はAOI、青い背景の足は、終値で初めてAOIを越えた足です。あなたなら、この足の確定でブレイクと判断するかを答えてください。この足より後の値動きは見せていません。"),
    ("この帯は、AOIと呼べますか", "この足（青い背景）の確定で、ブレイクと判断しますか"),
    ('data-v="ok" aria-pressed="false">呼べる<', 'data-v="ok" aria-pressed="false">ブレイクと判断する<'),
    ('data-v="ng" aria-pressed="false">呼べない<', 'data-v="ng" aria-pressed="false">まだ判断しない<'),
    ("理由（「呼べない」「迷う」のとき。複数選べます）", "理由（複数選べます。「ブレイクと判断する」のときも、決め手があれば選んでください）"),
    ("メモ（自分ならどの価格をAOIにするか、など）", "メモ（どこまで抜けたらブレイクと見るか、何を見て判断したか、など）"),
    ("例：本当のAOIは帯より少し上の、2回止められた高値", "例：上端は越えたが、前のヒゲの高値を終値で越えるまでは待つ"),
    ("const TAGS = ['反応が弱い・少ない', '反応の価格がそろっていない', '帯が広すぎる・狭すぎる', '別の価格を見ている', 'もっと長い期間のAOIを見る', '上位足の文脈が足りない', 'その他'];",
     "const TAGS = ['抜け幅が十分', '抜け幅が足りない', '実体が小さい・ヒゲが長い', '実体が大きく勢いがある', 'ヒゲの外側（前の高値・安値）を越えていない', 'すぐ先に別の抵抗・支持がある', 'もっと前の足で既に抜けている', 'AOIそのものに違和感', '上位足の文脈', 'その他'];"),
    ("（呼べる ${ok}件）", "（ブレイクと判断 ${ok}件）"),
    ('<span class="lg-break">ブレイク足</span>', '<span class="lg-break">判断する足（AOIを初めて終値で越えた足）</span>'),
]

QUALITY_TEXT = [
    ("機械が検出したAOI（金色の帯）を見て、あなたがAOIと呼べるかを判定してください。ブレイク足（青い背景）より後の値動きは見せていません。",
     "金色の帯はAOI、青い背景の足はブレイク足です。この足の形を見て、続伸するブレイクの形かを答えてください。次のAOIまでの距離など、形以外のことは考えずに判断してください。この足より後の値動きは見せていません。"),
    ("この帯は、AOIと呼べますか", "このブレイクは、続伸する形ですか"),
    ('data-v="ok" aria-pressed="false">呼べる<', 'data-v="ok" aria-pressed="false">続伸する形<'),
    ('data-v="ng" aria-pressed="false">呼べない<', 'data-v="ng" aria-pressed="false">続伸しない形<'),
    ("理由（「呼べない」「迷う」のとき。複数選べます）", "理由（複数選べます。「続伸する形」のときも、決め手があれば選んでください）"),
    ("メモ（自分ならどの価格をAOIにするか、など）", "メモ（形のどこを見て判断したか、など）"),
    ("例：本当のAOIは帯より少し上の、2回止められた高値", "例：実体は十分だが、ブレイク方向のヒゲが実体と同じくらい長い"),
    ("const TAGS = ['反応が弱い・少ない', '反応の価格がそろっていない', '帯が広すぎる・狭すぎる', '別の価格を見ている', 'もっと長い期間のAOIを見る', '上位足の文脈が足りない', 'その他'];",
     "const TAGS = ['ブレイク方向のヒゲが長い', '反対側のヒゲが長い', '実体が小さい', '足全体が小さい', '足が大きすぎる（伸び切り）', '実体が大きく勢いがある', 'ヒゲが短く素直', '抜け幅が足りない（ブレイクとは言いにくい）', '抜け幅が足りない（ブレイクだが続伸には小さい）', 'AOIそのものに違和感', 'ブレイクはもっと前の足', 'その他'];"),
    ("（呼べる ${ok}件）", "（続伸する形 ${ok}件）"),
]

ap = argparse.ArgumentParser()
ap.add_argument("--round", type=int, required=True)
ap.add_argument("--kind", choices=["aoi", "break", "quality"], default="aoi")
ap.add_argument("--dir")
ap.add_argument("--neutral", action="store_true")
ap.add_argument("--v7", action="store_true", help="RP-004 段階0：題名・保存先・理由のタグを第7版の点検用にする")
a = ap.parse_args()
d = Path(a.dir or ROOT / dict(aoi="studies/01-rp001-aoi-breakbar-sem/results/stage0_review", brk="studies/03-rp003-break-confirmation/results/break_review",
                             quality="studies/04-rp004-break-quality/results/quality_review").get(a.kind, "studies/03-rp003-break-confirmation/results/break_review"))

page = (HERE / "template.html").read_text()
if a.kind == "break":
    for old, new in BREAK_TEXT:
        assert old in page, old[:40]
        page = page.replace(old, new)
    if a.neutral:
        for old, new in [("金色の帯はAOI、青い背景の足は、終値で初めてAOIを越えた足です。", "金色の帯はAOI、青い背景の足が判断する足です。"),
                         ("判断する足（AOIを初めて終値で越えた足）", "判断する足")]:
            assert old in page, old
            page = page.replace(old, new)
    page = page.replace("aoi_review_r1", f"break_review_r{a.round}").replace("AOI判定 第1回", f"ブレイク判定 第{a.round}回")
elif a.kind == "quality":
    for old, new in QUALITY_TEXT:
        assert old in page, old[:40]
        page = page.replace(old, new)
    page = page.replace("aoi_review_r1", f"quality_review_r{a.round}").replace("AOI判定 第1回", f"続伸する形 第{a.round}回")
elif a.v7:
    page = page.replace("aoi_review_r1", f"aoi_review_v7_r{a.round}").replace("AOI判定 第1回", f"AOI判定（第7版の点検 第{a.round}回）")
else:
    page = page.replace("aoi_review_r1", f"aoi_review_r{a.round}").replace("AOI判定 第1回", f"AOI判定 第{a.round}回")
if a.v7:
    old = "'上位足の文脈が足りない', 'その他'];"
    assert old in page
    page = page.replace(old, "'上位足の文脈が足りない', 'ブレイク足より前に既にブレイクされている', 'その他'];")
page = page.replace("/*ITEMS*/null", (d / f"round{a.round}_items.json").read_text())
out = d / f"round{a.round}.html"
out.write_text(page)
print(out, round(out.stat().st_size / 1024), "KB")
