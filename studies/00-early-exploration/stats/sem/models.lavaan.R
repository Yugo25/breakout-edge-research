# 1hブレイク手法：SEM / 因子分析の lavaan 雛形（補助・探索的）
# 状態: 未実行（events.csv は未作成）。
# 位置づけ（2026-10-28 決定）:
#   主分析は「線の材料 → 結果」の予測モデル（studies/00-early-exploration/design/aoi-definition.md §6、lme4 で実施）。
#   ここのSEMは主張の根拠にはせず、しくみの理解に使う（studies/00-early-exploration/design/stats-approach.md §4.1）。
#   人の判定（human_grade）はモデルに入れない。
# 前提: events.csv は studies/00-early-exploration/stats/build_events.py（未作成）が出力する事象テーブル。
#   採用条件（実体で未ブレイク・反発2回以上）を通った事象のみ。変数名は aoi-definition.md §4〜5。

library(lavaan)
library(semTools)

events <- read.csv("events.csv")
explore <- subset(events, split == "explore")   # 分割の日付は prereg.md で固定


# --- 5要素モデル（studies/00-early-exploration/design/aoi-model.md 図1）--------------------------------
# 反映型: ② 防衛の実績 DEF、⑤ 防衛の消耗 EXH
# 形成型: ① 認知度 SAL、④ 燃料の蓄積 FUE（<~ で重み付き合成。重みは Y との関係から識別される）
# 単一指標: ③ 鮮度 = a7_recency
# a11〜a13 は反発3回以上の線のみ → 欠損は FIML（estimator = "MLR", missing = "fiml"）で扱う

# 手順1: 反映型の要素が1つにまとまるか（CFA）
cfa_def_exh <- '
  DEF =~ a1_n_react + a2_react_mag + a3_respect_rate + a4_react_vol
  EXH =~ a11_react_shrink + a12_approach_slope + a13_interval_shrink
'
fit_cfa <- cfa(cfa_def_exh, data = explore, estimator = "MLR", missing = "fiml", cluster = "date")
summary(fit_cfa, fit.measures = TRUE, standardized = TRUE)

# 手順2: 全体（要素 → AOIの質 → ブレイクの成否、ブレイク足・文脈は別経路）
# 誤差: 各指標の残差 = δ、Q の残差 = ζ_Q、Y の誤差 = ε（WLSMV のプロビット尺度で残差分散1に固定される）
five_factor <- '
  DEF =~ a1_n_react + a2_react_mag + a3_respect_rate + a4_react_vol
  EXH =~ a11_react_shrink + a12_approach_slope + a13_interval_shrink
  SAL <~ 1*a5_edge_dist + a8_equality + a10_htf
  FUE <~ 1*a9_dwell + a6_establish

  Q =~ NA*Y1_hit1R          # 形成型の高次合成は、結果を通してのみ識別される
  Q ~ g1*SAL + g2*DEF + g3*a7_recency + g4*FUE + g5*EXH
  Y1_hit1R ~ b1_risk_atr + b2_body_ratio + b3_close_ext + b4_brk_vol +
             x1_trend_align + x2_room_R + x4_atr_pct
'
# 注: 上の Q の識別は不安定になりやすい。実際には、各要素の得点を作ってから
#     glmer(Y1_hit1R ~ SAL + DEF + a7_recency + FUE + EXH + DEF:EXH + ブレイク足 + 文脈
#           + (1|symbol) + (1|date), family = binomial) で推定するのを主とし、SEM版は確認用とする。
# fit_five <- sem(five_factor, data = explore, ordered = "Y1_hit1R", estimator = "WLSMV")

# 分散分解（lme4 側）: 材料ブロックごとの尤度の低下、ICC（日・銘柄）、McFadden 擬似R²
#   performance::icc(m); performance::r2_mcfadden(m)


# --- 問い1: 線の材料に共通の因子（注文の集中）があるか ----------------------
# 原因（入る矢印）と痕跡（出る矢印）を分けた MIMIC がデータに合うかを見る
mimic_aoi <- '
  AOIQ =~ a1_n_react + a2_react_mag + a3_respect_rate + a4_react_vol
  AOIQ ~  a5_edge_dist + a6_establish + a7_recency + a8_equality + a9_dwell + a10_htf
'
fit_mimic <- sem(mimic_aoi, data = explore, estimator = "MLR", cluster = "date")
summary(fit_mimic, fit.measures = TRUE, standardized = TRUE)

# 定義上の重なり: 確立期間が長いほど反発回数は機械的に増える → 直接パスの要否を比べる
fit_dif <- sem(paste(mimic_aoi, "a1_n_react ~ a6_establish", sep = "\n"),
               data = explore, estimator = "MLR", cluster = "date")
lavTestLRT(fit_mimic, fit_dif)


# --- 問い2: 材料の予測力は、1つの因子を通して説明できるか -------------------
# 因子経由だけのモデル と 材料から結果への直接パスも許すモデル を比べる。
# 直接パスで大きく改善するなら、材料は1つの因子ではなく別々に効いている。
via_factor <- paste(mimic_aoi, "Y1_hit1R ~ AOIQ", sep = "\n")
with_direct <- paste(via_factor,
  "Y1_hit1R ~ a5_edge_dist + a7_recency + a9_dwell", sep = "\n")
fit_vf <- sem(via_factor,  data = explore, ordered = "Y1_hit1R", estimator = "WLSMV")
fit_wd <- sem(with_direct, data = explore, ordered = "Y1_hit1R", estimator = "WLSMV")
lavTestLRT(fit_vf, fit_wd)


# --- 問い3: 効き方は市場によって違うか（多母集団）---------------------------
# asset_class: FX / INDEX / METAL_BTC
fit_conf   <- sem(mimic_aoi, data = explore, group = "asset_class", estimator = "MLR")
fit_metric <- sem(mimic_aoi, data = explore, group = "asset_class", estimator = "MLR",
                  group.equal = "loadings")
fit_scalar <- sem(mimic_aoi, data = explore, group = "asset_class", estimator = "MLR",
                  group.equal = c("loadings", "intercepts"))
lavTestLRT(fit_conf, fit_metric, fit_scalar)
sapply(list(fit_conf, fit_metric, fit_scalar),
       function(f) fitMeasures(f, c("cfi.robust", "rmsea.robust")))
# ΔCFI <= .01 なら、その水準の不変性を採用する


# --- 問い4: ブレイク足の大きさ（＝リスク幅）が媒介しているか ----------------
# SLはブレイク足の高安値なので、ブレイク足が大きいほど R が大きく、+1R が遠くなる。
# 「AOIの質 → 大きなブレイク足 → 結果」の間接効果と、直接効果を分ける。
med <- '
  AOIQ =~ a1_n_react + a2_react_mag + a3_respect_rate + a4_react_vol
  b1_risk_atr ~ a * AOIQ
  Y1_hit1R    ~ b * b1_risk_atr + c * AOIQ + x1_trend_align + x2_room_R
  ind   := a * b
  total := a * b + c
'
fit_med <- sem(med, data = explore, ordered = "Y1_hit1R", estimator = "WLSMV")
summary(fit_med, standardized = TRUE)
# 間接効果の信頼区間はブートストラップで:
# fit_boot <- sem(med, data = explore, ordered = "Y1_hit1R", se = "bootstrap", bootstrap = 2000)
# parameterEstimates(fit_boot, boot.ci.type = "perc")


# --- 二水準モデル（銘柄レベルの因子を分ける）-------------------------------
# 二水準SEMは連続変数のML/MLRが前提
ml_aoi <- '
  level: 1
    AOIQ_w =~ a1_n_react + a2_react_mag + a3_respect_rate + a4_react_vol
  level: 2
    AOIQ_b =~ a1_n_react + a2_react_mag + a3_respect_rate + a4_react_vol
'
fit_ml <- sem(ml_aoi, data = explore, cluster = "symbol", estimator = "MLR")
summary(fit_ml, fit.measures = TRUE)
