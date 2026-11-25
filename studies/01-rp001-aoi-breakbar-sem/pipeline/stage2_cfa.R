# RP-001 段階2（後半）：確認的因子分析（CFA）。探索期間のみ、成果は使わない。
#
# 使い方: Rscript studies/01-rp001-aoi-breakbar-sem/pipeline/stage2_cfa.R   （先に stage2_measurement.py を実行）
# 入力:   work/rp001/stage2_data.csv
# 出力:   studies/01-rp001-aoi-breakbar-sem/results/stage2_cfa.out   … 各モデルの標準化因子負荷・CR・AVE と判定
#         studies/01-rp001-aoi-breakbar-sem/results/stage2_cfa.csv   … 試行の記録に使う数値
#
# 方法は studies/01-rp001-aoi-breakbar-sem/protocol.md「段階2」の「分析の詳細」に従う。
#   主な分析：ロバスト最尤法（MLR）、日付単位のクラスター頑健標準誤差、潜在変数の分散を1に固定
#   因子の基準：標準化因子負荷がすべて期待する向きで .50 以上、CR ≥ .70、AVE ≥ .50
suppressPackageStartupMessages(library(lavaan))

args <- commandArgs(trailingOnly = FALSE)
here <- dirname(normalizePath(sub("--file=", "", args[grep("--file=", args)])))
root <- normalizePath(file.path(here, "..", ".."))
d <- read.csv(file.path(root, "work/rp001/stage2_data.csv"))
out_txt <- file.path(root, "studies/01-rp001-aoi-breakbar-sem/results/stage2_cfa.out")
out_csv <- file.path(root, "studies/01-rp001-aoi-breakbar-sem/results/stage2_cfa.csv")

ind <- c("n_react", "dens_rev", "t_reject_close", "t_dwell_rev", "t_wick", "n_touch",
         "bb_body", "bb_wick_rev", "bb_pen")
z <- d
for (v in ind) z[[v]] <- as.numeric(scale(d[[v]]))
nscore <- d                               # 感度分析(b)：正規得点（順位を正規分布の分位点に置き換える）
for (v in ind) {
  x <- d[[v]]; ok <- !is.na(x)
  nscore[[v]] <- NA
  nscore[[v]][ok] <- qnorm((rank(x[ok], ties.method = "average") - 0.5) / sum(ok))
}

lines <- character(); rows <- list()
say <- function(...) lines <<- c(lines, paste0(...))

fit_one <- function(name, vars, data, role, estimator = "MLR", cluster = "date", ordered = NULL,
                    equal = FALSE) {
  lhs <- if (equal) paste0("F =~ ", paste0("l*", vars, collapse = " + ")) else
    paste0("F =~ ", paste(vars, collapse = " + "))
  dd <- data[complete.cases(data[, vars]), c("date", vars)]
  warns <- character()
  fit <- withCallingHandlers(
    tryCatch(
      cfa(lhs, data = dd, std.lv = TRUE, estimator = estimator, ordered = ordered,
          cluster = if (is.null(cluster)) NULL else cluster),
      error = function(e) e),
    warning = function(w) {
      # 「1日1件の日が多い」は情報だけの警告（クラスター頑健SEはそのまま使える）なので記録しない
      if (!grepl("mean cluster size", conditionMessage(w)))
        warns <<- c(warns, gsub("\\s+", " ", conditionMessage(w)))
      invokeRestart("muffleWarning")
    })
  if (inherits(fit, "error")) {
    say(sprintf("%-34s 推定できなかった：%s", name, conditionMessage(fit)))
    return(invisible(NULL))
  }
  s <- standardizedSolution(fit)
  s <- s[s$op == "=~", ]
  # 因子の符号は任意なので、負荷の合計が正になる向きにそろえる（全部が負の場合は、向きを反転すれば基準を満たしうる）
  flip <- if (sum(s$est.std) < 0) -1 else 1
  lam <- flip * s$est.std
  ci <- if (flip == 1) cbind(s$ci.lower, s$ci.upper) else cbind(-s$ci.upper, -s$ci.lower)
  cr <- sum(lam)^2 / (sum(lam)^2 + sum(1 - lam^2))
  ave <- mean(lam^2)
  heywood <- any(abs(lam) >= 1)
  pass_load <- all(lam >= .50)
  passed <- pass_load && cr >= .70 && ave >= .50 && !heywood
  say(sprintf("%-34s n = %d、推定 %s%s", name, nrow(dd), estimator,
              if (!is.null(cluster)) "（日付クラスター頑健SE）" else ""))
  for (i in seq_along(vars))
    say(sprintf("    %-16s λ = %6.3f（95%%CI %6.3f〜%6.3f）", vars[i], lam[i], ci[i, 1], ci[i, 2]))
  for (w in unique(warns)) say("    lavaan の警告：", trimws(sub("lavaan WARNING:", "", w)))
  say(sprintf("    CR = %.3f、AVE = %.3f%s → %s", cr, ave, if (heywood) "、不適解（|λ| ≥ 1）" else "",
              if (passed) "因子の基準を満たす" else "因子の基準に届かない"))
  rows[[length(rows) + 1]] <<- data.frame(
    analysis = name, role = role, indicators = paste(vars, collapse = "+"), estimator = estimator,
    n = nrow(dd), loadings = paste(sprintf("%.3f", lam), collapse = ";"), min_loading = min(lam),
    cr = cr, ave = ave, heywood = as.integer(heywood), passed = as.integer(passed))
  invisible(list(lam = lam, cr = cr, ave = ave, passed = passed))
}

say("RP-001 段階2：測定モデル（後半）— 確認的因子分析")
say(sprintf("lavaan %s、%s", packageVersion("lavaan"), R.version.string))
say(sprintf("探索期間の事象 %d件。指標は向きをそろえて標準化した", nrow(d)))
say("因子の基準：標準化因子負荷がすべて .50 以上、CR ≥ .70、AVE ≥ .50（Hair et al., 2019; Fornell & Larcker, 1981）")
say("3指標の1因子モデルは自由度0のため、適合度指標は評価しない（Brown, 2015）")
say("因子の符号は任意なので、負荷の合計が正になる向きで示す。CR は負荷が同じ向きであることを前提にした量で、")
say("向きが混ざる場合は参考値にとどまる")
say("")

say("## 1. AOI：2指標（負荷の等値制約）")
fit_one("AOI 2指標（等値制約）", c("n_react", "dens_rev"), z, "参考", equal = TRUE)
r2 <- cor(z$n_react, z$dens_rev)
if (r2 < 0) {
  say(sprintf("    → 2指標の相関が負（r = %.3f）のため、等しい負荷の1因子では相関を再現できず、負荷はほぼ0になる。", r2))
  say("      この因子は成り立たない（段階2の前半 stage2_reliability.out も参照）")
}
say("")

say("## 2. AOI：第3指標の候補（主な分析）")
cands <- c("t_reject_close", "t_dwell_rev", "t_wick", "n_touch")
res <- list()
for (cnd in cands)
  res[[cnd]] <- fit_one(paste0("AOI 3指標 + ", cnd), c("n_react", "dens_rev", cnd), z, "主")
ok <- Filter(function(r) !is.null(r) && r$passed, res)
if (length(ok) == 0) {
  say("→ 因子の基準を満たす候補はない（第3指標として加えられるものはない）")
} else {
  best <- names(ok)[which.max(sapply(ok, function(r) r$ave))]
  say(sprintf("→ 基準を満たす候補のうち AVE が最大の %s を第3指標とする", best))
}
say("")

say("## 3. ブレイク足：3指標（主な分析）")
fit_one("BreakBar 3指標", c("bb_body", "bb_wick_rev", "bb_pen"), z, "主")
say("")

say("## 4. 感度分析（判定には使わない）")
say("(b) 正規得点")
for (cnd in cands)
  fit_one(paste0("(b) AOI 3指標 + ", cnd), c("n_react", "dens_rev", cnd), nscore, "感度分析(b)")
fit_one("(b) BreakBar 3指標", c("bb_body", "bb_wick_rev", "bb_pen"), nscore, "感度分析(b)")
say("(c) 反応回数を順序変数（2・3・4・5・6回以上）とした WLSMV")
zo <- z
zo$n_react <- ordered(pmin(d$n_react, 6))
for (cnd in cands)
  fit_one(paste0("(c) AOI 3指標 + ", cnd), c("n_react", "dens_rev", cnd), zo, "感度分析(c)",
          estimator = "WLSMV", cluster = NULL, ordered = "n_react")
say("(d) 買いと売りに分けた推定")
for (dr in c("long", "short")) {
  s <- z[z$dir == dr, ]
  for (cnd in cands)
    fit_one(sprintf("(d) %s AOI 3指標 + %s", dr, cnd), c("n_react", "dens_rev", cnd), s, "感度分析(d)")
  fit_one(sprintf("(d) %s BreakBar 3指標", dr), c("bb_body", "bb_wick_rev", "bb_pen"), s, "感度分析(d)")
}

say("")
say("## 5. 探索的な確認：AOIの6指標の構造（事前に決めた分析ではない。判定には使わない）")
say("探索的因子分析（最尤法、geomin 回転）。次の研究計画の改訂を考えるための材料")
aoi6 <- c("n_react", "dens_rev", "t_reject_close", "t_dwell_rev", "t_wick", "n_touch")
for (k in 1:3) {
  e <- suppressWarnings(efa(data = z[, aoi6], nfactors = k, rotation = "geomin", estimator = "ML"))
  if (inherits(e, "efaList")) e <- e[[1]]
  fm <- fitMeasures(e, c("chisq", "df", "cfi", "rmsea", "srmr"))
  L <- unclass(lavInspect(e, "std")$lambda)
  say(sprintf("%d因子：CFI = %.3f、RMSEA = %.3f、SRMR = %.3f", k, fm["cfi"], fm["rmsea"], fm["srmr"]))
  for (i in seq_along(aoi6))
    say(sprintf("    %-16s %s", aoi6[i], paste(sprintf("%6.2f", L[i, ]), collapse = " ")))
  if (k > 1) {
    P <- lavInspect(e, "std")$psi
    say(sprintf("    因子間相関：%s", paste(sprintf("%.2f", P[lower.tri(P)]), collapse = "、")))
  }
  rows[[length(rows) + 1]] <- data.frame(
    analysis = sprintf("探索的 AOI 6指標 EFA %d因子", k), role = "探索的", indicators = paste(aoi6, collapse = "+"),
    estimator = "ML", n = nrow(z), loadings = paste(sprintf("%.2f", L), collapse = ";"), min_loading = NA,
    cr = NA, ave = NA, heywood = NA, passed = NA)
}

writeLines(lines, out_txt)
write.csv(do.call(rbind, rows), out_csv, row.names = FALSE)
cat(lines, sep = "\n")
