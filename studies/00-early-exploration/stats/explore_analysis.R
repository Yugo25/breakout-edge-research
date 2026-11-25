# 探索期間だけの分析（確認期間 split=="confirm" は読み込んだ直後に捨てる）
# 使い方: Rscript studies/00-early-exploration/stats/explore_analysis.R
suppressPackageStartupMessages({library(lme4); library(lavaan); library(pROC)})
set.seed(42)

d <- read.csv("studies/00-early-exploration/stats/events.csv")
d <- d[d$split == "explore", ]          # ← 確認期間はここで除外。以降は一切使わない
d <- d[!is.na(d$x1_trend_align), ]
cat("探索期間の事象数:", nrow(d), "\n")

# ---- 前処理：歪んだ変数の変換 → 1%/99%で丸め → 標準化 ----
w <- function(x) { q <- quantile(x, c(.01, .99), na.rm = TRUE); pmin(pmax(x, q[1]), q[2]) }
z <- function(x) { x <- w(x); (x - mean(x, na.rm = TRUE)) / sd(x, na.rm = TRUE) }
d <- within(d, {
  a2_react_mag <- log(a2_react_mag); a5_edge_dist <- log1p(a5_edge_dist)
  a8_equality <- log1p(a8_equality * 10); a11_react_shrink <- log(a11_react_shrink)
  a13_interval_shrink <- log(a13_interval_shrink + 0.05)
  b1_risk_atr <- log(b1_risk_atr); b3_close_ext <- log1p(b3_close_ext)
})
line_v <- c("a1_n_react","a2_react_mag","a3_respect_rate","a4_react_vol","a5_edge_dist",
            "a6_establish","a7_recency","a8_equality","a9_dwell","a10_htf",
            "a11_react_shrink","a12_approach_slope","a13_interval_shrink")
brk_v <- c("b1_risk_atr","b2_body_ratio","b3_close_ext","b4_brk_vol","b5_gap")
ctx_v <- c("x1_trend_align","x2_room_R","x4_atr_pct")
for (v in c(line_v, brk_v, ctx_v)) if (!v %in% c("a10_htf","b5_gap","x1_trend_align")) d[[v]] <- z(d[[v]])
for (v in c("a4_react_vol","b4_brk_vol","a11_react_shrink","a12_approach_slope","a13_interval_shrink"))
  d[[v]][is.na(d[[v]])] <- 0           # 欠損は平均（0）で埋め、反発3回未満は has3 で区別する
d$month <- substr(d$date, 1, 7)

# ---- 要素の割り当て（studies/00-early-exploration/design/aoi-model.md）----
comp <- list(
  SAL = c("a5_edge_dist","a8_equality","a10_htf"),
  DEF = c("a1_n_react","a2_react_mag","a3_respect_rate","a4_react_vol"),
  FRE = c("a7_recency"),
  FUE = c("a9_dwell","a6_establish"),
  EXH = c("a11_react_shrink","a12_approach_slope","a13_interval_shrink","has3")
)

cat("\n==== 1. 反映型の要素は1つにまとまるか（CFA）====\n")
cfa_def <- cfa('DEF =~ a1_n_react + a2_react_mag + a3_respect_rate + a4_react_vol', data = d, estimator = "MLR")
print(round(fitMeasures(cfa_def, c("cfi.robust","rmsea.robust","srmr")), 3))
print(standardizedSolution(cfa_def)[1:4, c("rhs","est.std","pvalue")])
d3 <- d[d$has3 == 1, ]
cfa_exh <- cfa('EXH =~ a11_react_shrink + a12_approach_slope + a13_interval_shrink', data = d3, estimator = "MLR")
print(round(fitMeasures(cfa_exh, c("cfi.robust","rmsea.robust","srmr")), 3))
print(standardizedSolution(cfa_exh)[1:3, c("rhs","est.std","pvalue")])
cat("相関（線の材料）:\n"); print(round(cor(d[, line_v]), 2))

cat("\n==== 2. 混合効果ロジスティック回帰 ====\n")
f_A <- paste("Y1_hit1R ~", paste(c(line_v, "has3"), collapse = " + "), "+ (1|symbol) + (1|date)")
f_B <- paste("Y1_hit1R ~", paste(c(line_v, "has3", brk_v, ctx_v, "x3_session"), collapse = " + "), "+ (1|symbol) + (1|date)")
f_0 <- "Y1_hit1R ~ 1 + (1|symbol) + (1|date)"
ctrl <- glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 2e5))
m0 <- glmer(as.formula(f_0), data = d, family = binomial, control = ctrl)
mA <- glmer(as.formula(f_A), data = d, family = binomial, control = ctrl)
mB <- glmer(as.formula(f_B), data = d, family = binomial, control = ctrl)
cat("\n-- モデルA（線の材料のみ）--\n"); print(round(summary(mA)$coefficients, 3))
cat("\n-- モデルB（すべて）--\n"); print(round(summary(mB)$coefficients, 3))
cat("\n-- 尤度比検定 --\n")
print(anova(m0, mA, test = "Chisq"))
f_Bnoline <- paste("Y1_hit1R ~", paste(c(brk_v, ctx_v, "x3_session"), collapse = " + "), "+ (1|symbol) + (1|date)")
mBn <- glmer(as.formula(f_Bnoline), data = d, family = binomial, control = ctrl)
cat("\nブレイク足・文脈に、線の材料を加えたときの改善（V5の予行）:\n"); print(anova(mBn, mB, test = "Chisq"))

cat("\n==== 3. 要素ごとの寄与（モデルBから1要素ずつ外す）====\n")
all_terms <- c(line_v, "has3", brk_v, ctx_v, "x3_session")
for (nm in names(comp)) {
  keep <- setdiff(all_terms, comp[[nm]])
  m <- glmer(as.formula(paste("Y1_hit1R ~", paste(keep, collapse = " + "), "+ (1|symbol) + (1|date)")),
             data = d, family = binomial, control = ctrl)
  a <- anova(m, mB, test = "Chisq")
  cat(sprintf("%s: Δdeviance=%.2f  df=%d  p=%.4f\n", nm, a$Chisq[2], a$Df[2], a$`Pr(>Chisq)`[2]))
}
for (nm in c("ブレイク足", "文脈")) {
  drop <- if (nm == "ブレイク足") brk_v else c(ctx_v, "x3_session")
  m <- glmer(as.formula(paste("Y1_hit1R ~", paste(setdiff(all_terms, drop), collapse = " + "), "+ (1|symbol) + (1|date)")),
             data = d, family = binomial, control = ctrl)
  a <- anova(m, mB, test = "Chisq")
  cat(sprintf("%s: Δdeviance=%.2f  df=%d  p=%.4f\n", nm, a$Chisq[2], a$Df[2], a$`Pr(>Chisq)`[2]))
}

cat("\n==== 4. 防衛の実績 × 防衛の消耗（交互作用）====\n")
d$DEF_s <- as.numeric(scale(rowMeans(d[, comp$DEF])))
d$EXH_s <- as.numeric(scale(rowMeans(d[, c("a11_react_shrink","a12_approach_slope","a13_interval_shrink")])))
mI <- glmer(as.formula(paste("Y1_hit1R ~", paste(setdiff(all_terms, character(0)), collapse = " + "),
            "+ DEF_s:EXH_s + (1|symbol) + (1|date)")), data = d, family = binomial, control = ctrl)
print(round(summary(mI)$coefficients["DEF_s:EXH_s", ], 4))

cat("\n==== 5. 分散分解 ====\n")
vc <- as.data.frame(VarCorr(mB))
tot <- sum(vc$vcov) + pi^2 / 3
cat(sprintf("ICC 日付=%.3f  銘柄=%.3f  （残差 π²/3 を含む潜在尺度）\n", vc$vcov[vc$grp=="date"]/tot, vc$vcov[vc$grp=="symbol"]/tot))
ll <- function(m) as.numeric(logLik(m))
cat(sprintf("McFadden擬似R²（固定効果分, 帰無=ランダム効果のみ）: A=%.4f  B=%.4f\n",
            1 - ll(mA)/ll(m0), 1 - ll(mB)/ll(m0)))

cat("\n==== 6. 月ごとのブロック交差検証（予測は学習に使っていない月）====\n")
months <- sort(unique(d$month))
d$pA <- NA; d$pB <- NA; d$pN <- NA
gA <- paste("Y1_hit1R ~", paste(c(line_v, "has3"), collapse = " + "))
gB <- paste("Y1_hit1R ~", paste(all_terms, collapse = " + "))
gN <- "Y1_hit1R ~ a1_n_react"      # 単純な基準（反発回数だけ）
for (mo in months) {
  tr <- d$month != mo; te <- d$month == mo
  for (k in list(c("pA", gA), c("pB", gB), c("pN", gN))) {
    m <- glm(as.formula(k[2]), data = d[tr, ], family = binomial)
    d[te, k[1]] <- predict(m, newdata = d[te, ], type = "response")
  }
}
for (k in c("pN","pA","pB")) {
  r <- roc(d$Y1_hit1R, d[[k]], quiet = TRUE); ci <- ci.auc(r)
  cat(sprintf("%s  AUC=%.3f [%.3f, %.3f]\n", k, auc(r), ci[1], ci[3]))
}
cat("（pN=反発回数だけ, pA=線の材料, pB=すべて）\n")
d$qA <- cut(rank(d$pA), 5, labels = 1:5); d$qB <- cut(rank(d$pB), 5, labels = 1:5)
cat("\n5分位ごとの成績（交差検証の予測で分けたもの）:\n")
agg <- function(q) do.call(rbind, lapply(split(d, d[[q]]), function(s)
  data.frame(n = nrow(s), Y1 = mean(s$Y1_hit1R), Y2 = mean(s$Y2_hit2R),
             R_open = mean(s$Y4_trade_R_open), R_limit = mean(s$Y4_trade_R_limit, na.rm = TRUE),
             fill = mean(s$limit_filled))))
cat("-- モデルA（AOIの質の得点）--\n"); print(round(agg("qA"), 3))
cat("-- モデルB（すべて）--\n"); print(round(agg("qB"), 3))
cat("\n傾向検定（モデルAの5分位とY1）: "); tb <- table(d$qA, d$Y1_hit1R)
print(prop.trend.test(tb[, "1"], rowSums(tb)))

write.csv(d[, c("symbol","time_utc","dir","Y1_hit1R","Y4_trade_R_open","Y4_trade_R_limit","pA","pB","pN")],
          "studies/00-early-exploration/stats/explore_oof_predictions.csv", row.names = FALSE)
