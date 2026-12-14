#!/usr/bin/env bash
# Build technical-report.pdf from technical-report.md (pandoc + headless Chrome; math as MathML).
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
pandoc technical-report.md -f markdown-implicit_figures -t html5 -s --mathml \
  --css "$PWD/report.css" --metadata title=" " -o "$tmp/report.html"
sed -i 's#<header id="title-block-header">.*</header>##; s#<title> </title>#<title>Technical report</title>#; s#\.\./figures/headline\.png#headline.png#' "$tmp/report.html"
cp ../figures/headline.png "$tmp/"
google-chrome --headless=new --no-sandbox --disable-gpu --no-pdf-header-footer \
  --print-to-pdf="$PWD/technical-report.pdf" "file://$tmp/report.html"
