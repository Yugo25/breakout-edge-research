# 箱の2要素モデルの検定（studies/00-early-exploration/design/box-model.md §4）。探索期間のみ。
# 使い方: Rscript studies/00-early-exploration/stats/box_analysis.R
suppressPackageStartupMessages({library(lme4); library(pROC)})
set.seed(42)
d <- read.csv("studies/00-early-exploration/stats/box_events.csv"); d <- d[d$split == "explore", ]   # 確認期間はここで除外
b <- read.csv("studies/00-early-exploration/stats/box_baseline.csv"); b <- b[b$split == "explore", ]
d$lt <- log(d$touches_broken); d$ld <- log(d$duration)
d$zt <- as.numeric(scale(d$lt)); d$zd <- as.numeric(scale(d$ld))
cat("事象数:", nrow(d), " 相関(log反応回数, log形成時間) =", round(cor(d$lt, d$ld), 2), "\n")
ctrl <- glmerControl(optimizer = "bobyqa")

cat("\n==== H1・H2：混合効果ロジスティック回帰（係数は標準化した対数1SDあたり）====\n")
m0 <- glmer(Y1_hit1R ~ 1 + (1|symbol) + (1|date), data = d, family = binomial, control = ctrl)
m  <- glmer(Y1_hit1R ~ zt + zd + (1|symbol) + (1|date), data = d, family = binomial, control = ctrl)
cf <- summary(m)$coefficients
one <- function(z) pnorm(z, lower.tail = FALSE)
print(round(cbind(cf, "片側p" = one(cf[, "z value"])), 4))
cat("オッズ比 [95%CI]:\n"); ci <- confint(m, parm = c("zt","zd"), method = "Wald")
print(round(exp(cbind(OR = fixef(m)[c("zt","zd")], ci)), 3))
cat("\nH0'（2要素まとめて）: "); print(anova(m0, m)[2, c("Chisq","Df","Pr(>Chisq)")])
mi <- glmer(Y1_hit1R ~ zt * zd + (1|symbol) + (1|date), data = d, family = binomial, control = ctrl)
cat("交互作用 zt:zd: "); print(round(summary(mi)$coefficients["zt:zd", ], 4))
cat("反応回数を両側の合計にした場合: ")
d$ztt <- as.numeric(scale(log(d$touches_total)))
mt <- glmer(Y1_hit1R ~ ztt + zd + (1|symbol) + (1|date), data = d, family = binomial, control = ctrl)
print(round(summary(mt)$coefficients["ztt", ], 4))

cat("\n==== 補助1：箱のブレイク vs ランダムな足 ====\n")
boot_mean <- function(x, dates, B = 2000) {
  g <- split(x, dates); k <- names(g)
  replicate(B, mean(unlist(g[sample(k, length(k), replace = TRUE)])))
}
for (v in c("Y1_hit1R", "R_tp1")) {
  bx <- boot_mean(d[[v]], d$date); bb <- boot_mean(b[[v]], b$date, 500)
  cat(sprintf("%-9s 箱 %.3f [%.3f, %.3f]   ランダムな足 %.3f [%.3f, %.3f]\n", v,
      mean(d[[v]]), quantile(bx, .025), quantile(bx, .975),
      mean(b[[v]]), quantile(bb, .025), quantile(bb, .975)))
}
cat("（参考）箱の R_tp2 平均:", round(mean(d$R_tp2), 3), "  Y2:", round(mean(d$Y2_hit2R), 3), "\n")
cat("リスク幅（ATR比）の中央値: 箱", round(median(d$risk_atr), 2), " ランダム", round(median(b$risk_atr), 2), "\n")

cat("\n==== 補助2：用量反応 ====\n")
tab <- function(g, lab) {
  s <- do.call(rbind, lapply(split(d, g), function(x) data.frame(n = nrow(x), Y1 = mean(x$Y1_hit1R),
       Y2 = mean(x$Y2_hit2R), R_tp1 = mean(x$R_tp1), R_tp2 = mean(x$R_tp2))))
  cat("--", lab, "--\n"); print(round(s, 3))
  t <- table(g, d$Y1_hit1R); print(prop.trend.test(t[, "1"], rowSums(t))$p.value)
}
tab(pmin(d$touches_broken, 6), "反応回数（6以上はまとめる）")
tab(cut(d$duration, c(7, 9, 11, 13, 16, 240), labels = c("8-9","10-11","12-13","14-16","17+")), "形成時間（本）")

cat("\n==== 補助3：月ごとのブロック交差検証 ====\n")
d$month <- substr(d$date, 1, 7); d$p <- NA
for (mo in unique(d$month)) {
  fit <- glm(Y1_hit1R ~ zt + zd, data = d[d$month != mo, ], family = binomial)
  d$p[d$month == mo] <- predict(fit, d[d$month == mo, ], type = "response")
}
r <- roc(d$Y1_hit1R, d$p, quiet = TRUE); cat(sprintf("AUC = %.3f [%.3f, %.3f]\n", auc(r), ci.auc(r)[1], ci.auc(r)[3]))

cat("\n==== 分散分解 ====\n")
vc <- as.data.frame(VarCorr(m)); tot <- sum(vc$vcov) + pi^2/3
cat(sprintf("ICC 日付=%.3f 銘柄=%.3f   McFadden擬似R²=%.4f\n", vc$vcov[vc$grp=="date"]/tot,
            vc$vcov[vc$grp=="symbol"]/tot, 1 - as.numeric(logLik(m))/as.numeric(logLik(m0))))
