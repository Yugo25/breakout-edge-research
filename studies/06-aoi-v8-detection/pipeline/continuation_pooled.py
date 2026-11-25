"""continuation.py の追補（2026-11-11、本人の指摘による）：時点ごとではなく、1件につき1つの数で事象とランダムを比べ、分布の尾を見る。

本人の指摘：「AOI のブレイクの青い線は、gold・EURUSD 共に他の線よりも上にあるように見える」。
時点ごとの値は同じ事象から作るので独立でない。1〜24時間の6時点の平均を1件1つの数にして比べ、
平均と中央値の違い（大きく動いた事象の偏り）を、24時間後の分布の尾で確かめる。
使い方: python3 studies/06-aoi-v8-detection/pipeline/continuation_pooled.py   （continuation.py の後）
"""
import pandas as pd, numpy as np, sys
sys.argv=sys.argv[:1]; sys.path.insert(0,"studies/06-aoi-v8-detection/pipeline"); import level_test as LT
rng=np.random.default_rng(20261110)
D=pd.read_csv("studies/06-aoi-v8-detection/results/continuation/paths.csv.gz")
H=["d12","d24","d48","d96","d144","d288"]           # 1〜24時間
D["avg"]=D[H].mean(axis=1)
D["avgc"]=D[H].clip(-3,3).mean(axis=1)
def row(nm,col,X):
    e=X[X.grp=="事象"]; out=f"{nm}: 事象 {e[col].mean():+.3f}"
    for g in ("ランダム","ただの高値"):
        c=X[X.grp==g]; lo,hi=LT.boot_diff(e[col],e.date,c[col],c.date,rng,b=4000)
        out+=f" ｜{g} {c[col].mean():+.3f} 差 {e[col].mean()-c[col].mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）"
    return out
print("## 1〜24時間の6時点の平均（1件につき1つの数）")
for sym in ("XAUUSD","EURUSD",None):
    X=D if sym is None else D[D.sym==sym]
    print(row(f"{sym or 'まとめて'} そのまま","avg",X)); print(row(f"{sym or 'まとめて'} ±3ATRで丸め","avgc",X))
print("\n## 24時間後の分布：ブレイク方向に大きく動いた割合と、逆に大きく動いた割合")
for sym in ("XAUUSD","EURUSD",None):
    X=D if sym is None else D[D.sym==sym]
    for g in ("事象","ランダム","ただの高値"):
        x=X[X.grp==g].d288
        print(f"{sym or 'まとめて'} {g}: n {len(x)}  +2ATR超 {(x>2).mean():.1%} / -2ATR未満 {(x<-2).mean():.1%}  +3超 {(x>3).mean():.1%} / -3未満 {(x<-3).mean():.1%}  中央値 {x.median():+.3f}  上位10% {x.quantile(.9):+.2f} 下位10% {x.quantile(.1):+.2f}")
print("\n## 8時間後・24時間後：事象 − ランダム の分位点の差")
for n in ("d96","d288"):
    for sym in ("XAUUSD","EURUSD"):
        X=D[D.sym==sym]; e=X[X.grp=="事象"][n]; r=X[X.grp=="ランダム"][n]
        print(n,sym," ".join(f"q{int(q*100)} {e.quantile(q)-r.quantile(q):+.2f}" for q in (.1,.25,.5,.75,.9)))
# 尾の差の区間
print("\n## 24時間後に +2ATR 超の割合 − −2ATR 未満の割合（事象 − ランダム）")
for sym in ("XAUUSD","EURUSD",None):
    X=D if sym is None else D[D.sym==sym]
    X=X.assign(tail=np.where(X.d288>2,1.0,np.where(X.d288<-2,-1.0,0.0)))
    e,r=X[X.grp=="事象"],X[X.grp=="ランダム"]
    lo,hi=LT.boot_diff(e["tail"],e.date,r["tail"],r.date,rng,b=4000)
    print(f"{sym or "まとめて"}: 事象 {e["tail"].mean():+.3f} ランダム {r["tail"].mean():+.3f} 差 {e["tail"].mean()-r["tail"].mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）")
