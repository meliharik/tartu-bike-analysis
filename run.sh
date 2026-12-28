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
python -m bikelab.run tartu --data work --context "$CONTEXT" --out results --only pipeline extras exposure destination graphs forecast
python analysis/month.py work "$CONTEXT" results                      # the days of July and the concert
python analysis/routes.py "$WORK" "$CONTEXT" results/tartu            # which way, which turn, which end
python analysis/street_map.py "$WORK" "$CONTEXT" results/tartu        # rides on every street

python nordic-bikes/site/build.py --only tartu --results results --out docs
python nordic-bikes/site/findings.py --page tartu --docs docs --results results --out FINDINGS.md
