# 1hブレイク手法：SEM / MIMIC の lavaan 雛形
# 状態: 未実行（events.csv は未作成）。設計は docs/stats-approach.md §4 を参照。
# 前提: events.csv は stats/build_events.py（未作成）が出力する事象テーブル。

library(lavaan)
library(semTools)   # 信頼性(omega)・不変性・潜在交互作用

events <- read.csv("events.csv")

# --- 前処理 ---------------------------------------------------------------
# 変数の定義は docs/aoi-definition.md。events.csv は採用条件（実体で未ブレイク・反発2回以上）を通った事象のみ。
# 人の判定（human_grade）はモデルに入れない（2026-10-28 決定）。末尾の「人の判定の検証」で別に扱う。
events$c2_establish <- log1p(events$c2_establish)
events$c3_recency   <- log1p(events$c3_recency)
events$y1_n_react   <- log1p(events$y1_n_react)
# 探索・確認・保留の分割（日付は prereg.md で固定）
explore <- subset(events, split == "explore")
confirm <- subset(events, split == "confirm")


# --- 図B: MIMIC「AOIの質」 ------------------------------------------------
mimic_aoi <- '
  # 出る矢印（注文があることで生じた痕跡）
  AOIQ =~ y1_n_react + y2_react_mag + y3_respect_rate + y4_react_vol
  # 入る矢印（注文が溜まる原因）
  AOIQ ~ c1_edge_dist + c2_establish + c3_recency + c4_equality + c5_dwell + c6_htf
'
fit_mimic <- sem(mimic_aoi, data = explore, estimator = "MLR", cluster = "date")
summary(fit_mimic, fit.measures = TRUE, standardized = TRUE)
# 前提: CFI >= .95, RMSEA <= .06, SRMR <= .08, 指標の標準化負荷 >= .40
# 符号の確認: c1_edge_dist(-), c3_recency(-), c5_dwell(+)

# 定義上の重なり: 確立期間が長いほど反発回数は機械的に増える → 直接パスの要否を比べる
fit_dif <- sem(paste(mimic_aoi, "y1_n_react ~ c2_establish", sep = "\n"),
               data = explore, estimator = "MLR", cluster = "date")
lavTestLRT(fit_mimic, fit_dif)


# --- 二段階目: 探索期間の推定値を固定して、確認期間で得点を作る ------------
# 固定した推定値を start/fixed として与え、確認期間のデータで因子得点だけを計算する
pt <- parTable(fit_mimic)
pt$free <- 0; pt$ustart <- pt$est
fit_fixed <- sem(pt, data = confirm, estimator = "MLR")
confirm$aoi_score <- as.numeric(lavPredict(fit_fixed))
# 以降の本検定（V1〜V4）は lme4 で行う:
#   V1: glmer(F1_hit ~ scale(aoi_score) + (1|symbol) + (1|date), family = binomial, data = confirm)
#   V2: 5分位ごとの F1_hit 率に Cochran-Armitage 傾向検定
#   V3: ランダムな価格の実体ブレイクとの並べ替え検定（stats/ 側の Python で実施）
#   V4: 旧スコア（反発回数のみ）モデルとの尤度比検定・AUC差のブートストラップ


# --- 図C: 多母集団MIMIC（測定の不変性）------------------------------------
# asset_class: FX / INDEX / METAL_BTC
fit_conf   <- sem(mimic_aoi, data = explore, group = "asset_class", estimator = "MLR")
fit_metric <- sem(mimic_aoi, data = explore, group = "asset_class", estimator = "MLR",
                  group.equal = "loadings")
fit_scalar <- sem(mimic_aoi, data = explore, group = "asset_class", estimator = "MLR",
                  group.equal = c("loadings", "intercepts"))
lavTestLRT(fit_conf, fit_metric, fit_scalar)
# ΔCFI <= .01 なら、その水準の不変性を採用する
sapply(list(fit_conf, fit_metric, fit_scalar),
       function(f) fitMeasures(f, c("cfi.robust", "rmsea.robust")))


# --- 図D: 構造モデル + 媒介分析 --------------------------------------------
# mfe_R は外れ値を抑えるため上限で切る（例: 3R）
events$mfe_c <- pmin(events$mfe_R, 3)

sem_mech <- '
  # 測定モデル
  AOIQ  =~ y1_n_react + y2_react_mag + y3_respect_rate + y4_react_vol
  AOIQ  ~  c1_edge_dist + c2_establish + c3_recency + c4_equality + c5_dwell + c6_htf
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
               ordered = c("trend_align", "retest_occurred", "hit"),
               estimator = "WLSMV")
summary(fit_sem, fit.measures = TRUE, standardized = TRUE)
# 間接効果の信頼区間はブートストラップで（時間がかかる）:
# fit_boot <- sem(sem_mech, data = events, ordered = ..., se = "bootstrap", bootstrap = 2000)
# parameterEstimates(fit_boot, boot.ci.type = "perc")


# --- 図D の調整効果: 文脈で2群に分けて、パス係数の等しさを検定 ------------
# trend_align = 1（同方向）/ 0（逆方向）でグループ化し、c パスの等値制約を比べる
sem_mod <- '
  AOIQ =~ y1_n_react + y2_react_mag + y3_respect_rate + y4_react_vol
  mfe_c ~ c(c1, c2) * AOIQ
  hit   ~ mfe_c
'
fit_free <- sem(sem_mod, data = events, group = "trend_align",
                ordered = c("hit"), estimator = "WLSMV",
                group.equal = "loadings")
fit_eq   <- sem(paste(sem_mod, "c1 == c2", sep = "\n"), data = events,
                group = "trend_align", ordered = c("hit"),
                estimator = "WLSMV", group.equal = "loadings")
lavTestLRT(fit_free, fit_eq)   # 有意なら、文脈によってAOIの質の効き方が変わる


# --- 図E: 二水準モデル（銘柄レベルの因子を分ける）--------------------------
# 注: 二水準SEMは連続変数のML/MLRが前提。順序変数は使えないので連続版で近似する。
ml_aoi <- '
  level: 1
    AOIQ_w =~ y1_n_react + y2_react_mag + y3_respect_rate + y4_react_vol
  level: 2
    AOIQ_b =~ y1_n_react + y2_react_mag + y3_respect_rate + y4_react_vol
'
fit_ml <- sem(ml_aoi, data = events, cluster = "symbol", estimator = "MLR")
summary(fit_ml, fit.measures = TRUE)


# --- 人の判定の検証（モデルの外・docs/aoi-definition.md §8）----------------
# 判定済みの事象のみ。人の判定も「検証される側」として、機械の得点と同じ基準で比べる
# lab <- subset(confirm, !is.na(human_grade))
# m_h  <- glm(F1_hit ~ human_grade, family = binomial, data = lab)              # 予測力はあるか
# m_sh <- glm(F1_hit ~ scale(aoi_score) + human_grade, family = binomial, data = lab)  # 上乗せがあるか
# pROC::roc.test(pROC::roc(lab$F1_hit, lab$aoi_score), pROC::roc(lab$F1_hit, lab$human_grade))  # どちらが良いか
