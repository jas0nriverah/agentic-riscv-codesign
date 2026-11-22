#!/usr/bin/env bash
# Recheck the captured hardware evidence and feed it to the normal build selector.
# Run from the repository root. Supply a new output directory.
set -euo pipefail
out=${1:?supply a new output directory}
mkdir "$out"
bundle=results/cpu-node-pace/shared-serial-measurement
inputs=results/cpu-node-pace/narrow-multiply
research=scripts/pace-research
(cd "$bundle" && sha256sum -c SHA256SUMS)
mkdir "$out/raw"
tar -xJf "$bundle/raw-evidence.tar.xz" -C "$out/raw"
receipt_sha=$(sha256sum "$out/raw/receipt.json" | cut -d' ' -f1)
python "$research/verify_edn_serial.py" "$out/raw" > "$out/validation.json"
python "$research/shared_serial.py" --evidence "$out/raw" --receipt-sha256 "$receipt_sha" > "$out/evaluation.json"
python "$bundle/critical_paths.py" "$out/raw" > "$out/paths.json"

xz -dc "$inputs/typed-matmult.elf.xz" > "$out/stock.elf"
xz -dc "$inputs/typed-matmult.pcs.u32.xz" > "$out/stock.pcs"
python -m hw.engine.find_signed16_multiply --program matmult-int --elf "$out/stock.elf" \
  --timed-pcs "$out/stock.pcs" --output "$out/sites.json" \
  --patch-formula 'mul(srai(slli(in0,16),16),srai(slli(in1,16),16))' --patched-flat "$out/serial.bin"
python - "$out/evaluation.json" > "$out/stock.csv" <<'PY'
import csv
import json
import sys

with open(sys.argv[1]) as stream:
    result = json.load(stream)
stock = result["physical"]["cores"]["stock"]
cycles = result["workloads"]["matmult-four-column-typed"]["stock"]["window_cycles"]
writer = csv.writer(sys.stdout)
writer.writerow(("benchmark", "cycles", "fmax_mhz", "luts", "match"))
writer.writerow(("matmult-int", cycles, stock["median_mhz"], stock["luts"], True))
PY
rank=(python scripts/replay_selection_headroom.py rank-next --program matmult-int
  --cap 250 --builds 1 --stock-baseline "$out/stock.csv" --placement "$inputs/typed-matmult-placement.csv"
  --signed16-sites "$out/sites.json" --base217-budget-screen results/cpu-node-pace/build-acquisition/base-predictions.json)
"${rank[@]}" --output "$out/request.json"
python "$research/shared_serial_rank_attempt.py" --workload matmult-four-column-typed \
  --selection "$out/request.json" --proof "$out/sites.json" --evidence "$out/raw" \
  --receipt-sha256 "$receipt_sha" --output "$out/history.json"
"${rank[@]}" --attempts "$out/history.json" --output "$out/decision.json"
