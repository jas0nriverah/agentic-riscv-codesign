# Native qrduino cycle stop

On one allocated PACE CPU, `--run-request` built and simulated only the second frozen qrduino singleton `4fbc042947e4`. The incumbent was the verified ten-seed `85c5c0cc1dbc` build at 1.0239× and +73 LUT4. The cap was +250 LUT4. The gate stopped after simulation because the candidate's stock-clock ceiling was 1.0049×. The make wrappers blocked and logged any attempted Yosys or nextpnr invocation. They recorded zero such attempts, and the scratch tree contained zero map or route outputs. [Machine-readable receipt](native-stop.json) · [Prior pilot](../../pace-cycle-selection/native/pilot.json)

The stock and fused simulation receipts matched the pilot exactly, including 13,726,360 and 13,659,620 measured-window cycles, 2,774,781 and 2,708,041 retired instructions, and successful program exits. The stock and marked binary hashes matched the prior stock image. All 56 rewrite site records and marked PCs matched the archived build. The receipt records the new fused image hash. The prior pilot saved simulation receipts and rewritten sites, with no fused binary or fused image hash available for byte comparison. [Prior environment and source pins](../../pace-cycle-selection/native/environment.json) · [Archived simulation and build receipts](../../pace-cycle-selection/native/evidence.tar.gz)

The measured gate invocation took **18.98 s elapsed** and **18.21 CPU seconds**. Manifest creation took 0.32 s elapsed and the additional marked-image check took 0.18 s. The separate `read_only_confirmation` used the updated gate on the same saved simulation receipts and returned the same action, the candidate identity, the 62.92 MHz stock clock, and an empty route prefix. It requested no make targets and contributes no time to the measured gate invocation. [Timing and both gate records](native-stop.json)

## Reproduction

From the repository root on PACE, use one allocated CPU and the extracted xPack, OSS CAD Suite and Embench trees matching the pilot. The script prepares the recorded hardware revision and verifies source, executable and completed receipt hashes before issuing the request. Pass a new scratch path and output path. The CPU number below was the one used for this run. [Reproduction script](reproduce-native-stop.sh)

```sh
module load python/3.11.9 boost/1.82.0-atomic
taskset -c 87 bash results/selection-iterations/routing/reproduce-native-stop.sh \
  /tmp/isaforge-software-tWef85 /tmp/qrduino-staged-scratch /tmp/qrduino-staged.json
```

The read-only check uses the repository's gate from the prepared scratch checkout without `--run-request`.

```sh
repo=$PWD
scratch=/tmp/qrduino-staged-scratch
cd "$scratch/work"
PYTHONDONTWRITEBYTECODE=1 python3 "$repo/hw/engine/route_gate.py" \
  --build-dir generated/hw/engine/4fbc042947e4 --baseline generated/hw/pace-stock.csv \
  --program qrduino --cap 250 --incumbent "$scratch/archive/85c5c0cc1dbc.json"
```
