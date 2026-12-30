#!/usr/bin/env bash
# From the raw files of the city to the page.
set -euo pipefail
cd "$(dirname "$0")"

python -m pip install -r requirements.txt
[ -d nordic-bikes ] || git clone --depth 1 https://github.com/meliharik/nordic-bikes
CONTEXT=nordic-bikes/context
WORK=work/tartu
mkdir -p "$WORK" results/tartu

python analysis/prepare.py "$WORK"                                    # workbook and GPS files to clean tables
python -m bikelab.prepare tartu --data work --context "$CONTEXT"      # heights and likely routes
python analysis/match.py "$WORK" "$CONTEXT"                           # GPS points to street paths
python -m bikelab.run tartu --data work --context "$CONTEXT" --out results --only pipeline extras destination graphs forecast knowledge
python analysis/month.py work "$CONTEXT" results                      # the days of July and the concert
python analysis/routes.py "$WORK" "$CONTEXT" results/tartu            # which way, which turn, which end

# results/transfer.json, the forecast by a network from the other four cities, is made in nordic-bikes
export PYTHONPATH=nordic-bikes/site/make
python analysis/page.py "$WORK" "$CONTEXT" results nordic-bikes/site/data   # everything the page draws and prints
(cd nordic-bikes/site && npm ci && node build.mjs tartu ../../docs)
python nordic-bikes/report/findings.py tartu --results results --out FINDINGS.md
