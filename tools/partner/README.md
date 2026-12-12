# 裁量の相棒の道具

本人がライブのブレイクを送ってきたときに、Claude が使う道具。手順は [議論の手順](../../docs/method/discussion-protocol.md)。

| ファイル | 中身 |
|---|---|
| [`measure.py`](measure.py) | 1本の 1h ブレイクについて、[手順書](../../docs/method/discretionary-manual.md)の数値（A・実体÷A・実体÷値幅・u_H・D・rel・確定からの分・直近の山）と関門・採点・機械の判定を出す。R6 の検出（`src/breakout/eqrebound.py`）をそのまま使い、D・rel は RP-014 と同じ式。R6 が本人の線を認めなければ「N1 の疑い」と出す |

入力は TradingView の get-ohlcv の結果（`OANDA:<銘柄>`、1h、220本、`format=columns`）を JSON に保存したもの。220本の窓で全期間と同じ線・数値になることを `tests/test_partner_measure.py` で確かめている。

```bash
python3 tools/partner/measure.py bars.json --symbol XAUUSD --close "2026-12-11 09:00" --line 3790.9 --spread 0.30
```
