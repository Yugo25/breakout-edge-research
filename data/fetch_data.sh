#!/usr/bin/env bash
# Download the price data used by the studies and convert it to this repository's format.
#
# Price data is NOT redistributed in this repository (the providers' terms do not allow it).
# This script rebuilds the Dukascopy and HistData files from the providers themselves.
# data/SHA256SUMS lists checksums of the files used in the reported results; a re-download can
# differ slightly if a provider revises its history.
#
# Requirements: Node.js (for npx dukascopy-node), Python 3.11+, `pip install histdata`.
# Runtime: roughly 30–60 minutes, mostly the 1-minute downloads.
#
# Usage: bash data/fetch_data.sh [download_dir]
set -euo pipefail
cd "$(dirname "$0")/.."
DL="${1:-$HOME/Downloads/dukascopy}"
mkdir -p "$DL"

duka() {  # instrument timeframe from to
  npx --yes dukascopy-node -i "$1" -from "$3" -to "$4" -t "$2" -f csv -v -dir "$DL"
  ls -t "$DL"/"$1"-"$2"-bid-*.csv | head -1
}

for sym in XAUUSD EURUSD; do
  inst=$(echo "$sym" | tr 'A-Z' 'a-z')
  # 1h and 5m: 2015-01-01 .. 2026-10-30
  python3 data/convert_dukascopy.py "$(duka "$inst" h1 2015-01-01 2026-10-31)" --symbol "$sym"
  python3 data/convert_dukascopy.py "$(duka "$inst" m5 2015-01-01 2026-10-31)" --symbol "$sym" --interval 5m
  # 1m is stored in two files: 2015-2024 (exploration + confirmation years) and 2025 onward
  python3 data/convert_dukascopy.py "$(duka "$inst" m1 2015-01-01 2025-01-01)" --symbol "$sym" --interval 1m
  mv "data/ohlcv-1m-dukascopy/$sym.json.gz" "data/ohlcv-1m-dukascopy/${sym}_2015-2024.json.gz"
  python3 data/convert_dukascopy.py "$(duka "$inst" m1 2025-01-01 2026-10-31)" --symbol "$sym" --interval 1m
done

# Nikkei 225 (JPN.IDX/JPY), 2026 only — used for method v1 checks
for tf in h1:1h m5:5m m1:1m; do
  python3 data/convert_dukascopy.py "$(duka jpnidxjpy "${tf%%:*}" 2026-01-01 2026-11-17)" \
    --symbol JPNIDXJPY --interval "${tf##*:}"
done

cat <<'EOF'

Dukascopy data done.

S&P 500 (SPXUSD) comes from HistData.com (Dukascopy refused these downloads with HTTP 403):
  pip install histdata
  # download the 1-minute files 2015..2026-10 as described at the top of data/convert_histdata.py
  python3 data/convert_histdata.py <unzipped CSVs...> --symbol SPXUSD

TradingView (OANDA feed) files in ohlcv-1h-oanda/, ohlcv-oanda-2026-11/ and ohlcv-1h/ cannot be
redistributed or scripted; they were exported from TradingView with the OANDA:<SYMBOL> feed and are
needed only by the early exploration (study 00), the trade-journal study (05) and a few tests.

Check against the files used in the paper:  (cd data && sha256sum -c SHA256SUMS)
EOF
