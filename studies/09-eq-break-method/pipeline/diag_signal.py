# 使い方: python3 studies/09-eq-break-method/pipeline/diag_signal.py > studies/09-eq-break-method/results/diag_signal_2015_2022.txt
"""1h の EQ ブレイク自体に、抜けた方向への続きがあるか（2015〜2022、探索期間）。
確定足の終値から、+kA と −kA のどちらに先に届くか（24本以内、1h の高値・安値で判定。同じ足で両方は「不明」）。
比べる相手：(1) 同じ期間のすべての 1h 足を、ランダムな向きで、(2) 直近20本の高値（安値）を終値で抜けた足（ただのブレイク）。"""
import sys; sys.path.insert(0,'src')
import numpy as np, datetime as dt
from breakout import eqlevel as E
from breakout.data import load_bars, atr_series
from breakout.splits import split_of
def first_touch(H,L,C,b,d,A,k,hz=24):
    up=C[b]+d*k*A; dn=C[b]-d*k*A
    for q in range(b+1,min(b+1+hz,len(C))):
        hi_ = H[q]>=up if d==1 else L[q]<=up
        lo_ = L[q]<=dn if d==1 else H[q]>=dn
        if hi_ and lo_: return 0
        if hi_: return 1
        if lo_: return -1
    return 0
rng=np.random.default_rng(1)
for sym in ("XAUUSD","EURUSD"):
    bars=load_bars(f"data/ohlcv-1h-dukascopy/{sym}.json"); atr=atr_series(bars)
    H=np.array([b['h'] for b in bars]);L=np.array([b['l'] for b in bars]);C=np.array([b['c'] for b in bars])
    ev,_=E.detect(bars)
    keep=lambda b: split_of(bars,b,25)=="explore" and bars[b]['t']<dt.datetime(2023,1,1,tzinfo=dt.timezone.utc).timestamp()
    for k in (0.5,1.0,2.0):
        res={}
        x=[first_touch(H,L,C,e['b'],1 if e['dir']=='long' else -1,e['atr'],k) for e in ev if keep(e['b'])]
        res['EQ break']=x
        idx=[b for b in range(200,len(bars)-30) if keep(b) and atr[b-1]]
        rb=rng.choice(idx,5000,replace=False)
        res['random']=[first_touch(H,L,C,b,rng.choice([1,-1]),atr[b-1],k) for b in rb]
        brk=[]
        for b in idx:
            if C[b]>H[b-20:b].max(): brk.append(first_touch(H,L,C,b,1,atr[b-1],k))
            elif C[b]<L[b-20:b].min(): brk.append(first_touch(H,L,C,b,-1,atr[b-1],k))
        res['20-bar breakout']=brk
        for nm,v in res.items():
            v=np.array(v); w=(v==1).sum(); l=(v==-1).sum(); n=w+l
            p=w/n; se=np.sqrt(p*(1-p)/n)
            print(sym,f"k={k}",f"{nm:16s}",f"n={len(v):5d}",f"P(+{k}A first)={p:.3f} ±{1.96*se:.3f}")
