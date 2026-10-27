# 1hブレイク手法：SEM / CFA の lavaan 雛形
# 状態: 未実行（events.csv は未作成）。設計は docs/stats-approach.md §4 を参照。
# 前提: events.csv は stats/build_events.py（未作成）が出力する事象テーブル。

library(lavaan)
library(semTools)   # 信頼性(omega)・不変性・潜在交互作用

events <- read.csv("events.csv")

# --- 前処理 ---------------------------------------------------------------
# カウント変数は対数変換、または順序カテゴリにまとめる
events$log_touches  <- log1p(events$touches)
events$log_recent   <- log1p(events$touches_recent)
events$log_respect  <- log1p(events$body_respect)
events$log_age      <- log1p(events$age)
events$log_cross    <- log1p(events$cross_recent)
# human_grade: S=3, A=2, B=1, 違う=0（迷う・未判定はNA）
ordered_vars <- c("edge", "human_grade", "hit")


# --- 図B: CFA「AOIの質」 --------------------------------------------------
cfa_aoi <- '
  AOIQ =~ log_touches + log_recent + log_respect + edge + log_age + log_cross + human_grade
'
fit_cfa <- cfa(cfa_aoi, data = events,
               ordered = c("edge", "human_grade"),
               estimator = "WLSMV",
               cluster = "date")          # 日付クラスタに頑健な標準誤差
summary(fit_cfa, fit.measures = TRUE, standardized = TRUE)
semTools::compRelSEM(fit_cfa)            # 信頼性 omega
# log_cross の負荷は負になる想定。human_grade の標準化負荷 >= .40 が目標。


# --- 図C: 多母集団CFA（測定の不変性）---------------------------------------
# asset_class: FX / INDEX / METAL_BTC
fit_conf   <- cfa(cfa_aoi, data = events, group = "asset_class",
                  ordered = c("edge", "human_grade"), estimator = "WLSMV")
fit_metric <- cfa(cfa_aoi, data = events, group = "asset_class",
                  ordered = c("edge", "human_grade"), estimator = "WLSMV",
                  group.equal = "loadings")
fit_scalar <- cfa(cfa_aoi, data = events, group = "asset_class",
                  ordered = c("edge", "human_grade"), estimator = "WLSMV",
                  group.equal = c("loadings", "thresholds", "intercepts"))
lavTestLRT(fit_conf, fit_metric, fit_scalar)
# ΔCFI <= .01 なら、その水準の不変性を採用する
sapply(list(fit_conf, fit_metric, fit_scalar),
       function(f) fitMeasures(f, c("cfi.scaled", "rmsea.scaled")))


# --- 図D: 構造モデル + 媒介分析 --------------------------------------------
# mfe_R は外れ値を抑えるため上限で切る（例: 3R）
events$mfe_c <- pmin(events$mfe_R, 3)

sem_mech <- '
  # 測定モデル
  AOIQ  =~ log_touches + log_recent + log_respect + edge + log_cross
  BRK   =~ body_ratio + close_ext_atr + range_atr
  CTX   =~ trend_align + room_R + atr_pct

  # 構造モデル
  retest_occurred ~ a * AOIQ
  mfe_c           ~ b * retest_occurred + c * AOIQ + BRK + CTX
  hit             ~ d * mfe_c

  # 間接効果
  ind_retest := a * b * d      # AOIの質 → 押し戻り → 伸び → TP
  ind_direct := c * d          # AOIの質 → 伸び → TP
  total      := a * b * d + c * d
'
fit_sem <- sem(sem_mech, data = events,
               ordered = c("edge", "trend_align", "retest_occurred", "hit"),
               estimator = "WLSMV")
summary(fit_sem, fit.measures = TRUE, standardized = TRUE)
# 間接効果の信頼区間はブートストラップで（時間がかかる）:
# fit_boot <- sem(sem_mech, data = events, ordered = ..., se = "bootstrap", bootstrap = 2000)
# parameterEstimates(fit_boot, boot.ci.type = "perc")


# --- 図D の調整効果: 文脈で2群に分けて、パス係数の等しさを検定 ------------
# trend_align = 1（同方向）/ 0（逆方向）でグループ化し、c パスの等値制約を比べる
sem_mod <- '
  AOIQ =~ log_touches + log_recent + log_respect + edge + log_cross
  mfe_c ~ c(c1, c2) * AOIQ
  hit   ~ mfe_c
'
fit_free <- sem(sem_mod, data = events, group = "trend_align",
                ordered = c("edge", "hit"), estimator = "WLSMV",
                group.equal = "loadings")
fit_eq   <- sem(paste(sem_mod, "c1 == c2", sep = "\n"), data = events,
                group = "trend_align", ordered = c("edge", "hit"),
                estimator = "WLSMV", group.equal = "loadings")
lavTestLRT(fit_free, fit_eq)   # 有意なら、文脈によってAOIの質の効き方が変わる


# --- 図E: 二水準モデル（銘柄レベルの因子を分ける）--------------------------
# 注: 二水準SEMは連続変数のML/MLRが前提。順序変数は使えないので連続版で近似する。
ml_aoi <- '
  level: 1
    AOIQ_w =~ log_touches + log_recent + log_respect + log_age + log_cross
  level: 2
    AOIQ_b =~ log_touches + log_recent + log_respect + log_age + log_cross
'
fit_ml <- sem(ml_aoi, data = events, cluster = "symbol", estimator = "MLR")
summary(fit_ml, fit.measures = TRUE)
