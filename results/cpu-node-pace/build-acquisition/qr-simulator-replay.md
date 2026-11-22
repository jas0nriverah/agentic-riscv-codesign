# Replaying QR table firmware on the previously paid +73 core

On the reconstructed QR pilot core, the patched table firmware verified in **12,605,690 cycles**, saving **534,855 cycles** over intact table software. Using the original routed clock ratio, this is **1.02580× over stock table software** and **1.07153× over the original stock program**. The physical implementation retains its archived +73 LUT4 cost. No FPGA build, map, route, or new Slurm job ran. [Cycle and clock receipt](qr-simulator-replay.json)

The frozen follow-up reuses the original QR pilot’s single-slot `andi(sra(in0,in1),1)` core, `85c5c0cc1dbc`. It reconstructs one Verilator software executable from the original hardware revision, with the original one-worker command and FUSED=2. The generator reproduces the archived manifest byte for byte. The receipt records the generated dispatch, unit and source-list hashes, the archive-matched CPU and loader hashes, and the archived Verilator and host compiler identities. The wrapper changes only the path to the retained OSS CAD installation. [Frozen protocol](qr-simulator-protocol.json) · [Execution receipt](qr-simulator-replay.json)

Both original firmware controls run before the table variants. The reconstructed marked firmware matches the original stock flat image, and all 18 original fused source locations, instructions, PCs and execution counts match the archived placement. The original program verifier and exact stock and fused counters match the original pilot on the reconstructed simulator. The intact table program also matches the earlier retained stock observer, including cycles and retirements. The patched table binary matches the prior Spike qualification, which verified all six QR frame snapshots and operands at every replaced site. [Original pilot](../../pace-cycle-selection/native/85c5c0cc1dbc.json) · [Patched table verification](qr-table-pilot-transfer.md)

| Firmware on reconstructed core | Verified timed cycles | Timed retirements |
|---|---:|---:|
| Original stock control | 13,726,360 | 2,774,781 |
| Original fused control | 13,191,525 | 2,642,316 |
| Intact table control | 13,140,545 | 2,779,591 |
| Patched table | **12,605,690** | **2,647,121** |

Each of the ten archived route reports for both physical implementations matches its recorded clock. The exact medians are 62.91593 MHz for stock and 61.91202 MHz for the candidate. The score applies their ratio of 0.98404 to the measured 1.04243× cycle speedup over intact table firmware. The measured saving matches the earlier operand-profile projection. [Profile and prediction](qr-table-pilot-transfer.json)

The single simulator compilation took 12.546 seconds. The measured replay took 45.13 seconds elapsed, including 42.53 seconds user time and 1.50 seconds system time. The simulator and its build log are retained in the Git-ignored `generated/qr-pilot-simulator-26d0b4ea` directory. The retained executable’s SHA-256 matches the executable used for all four runs.

## Reproduce

Use the pinned OSS CAD Suite and xPack bin directory, the QR scratch root from the table experiment, and the patched scratch root from the functional transfer. The command requires one allocated CPU and the archived GCC 12.3 and Python 3.11.9 runtimes. Scratch and durable output paths are fresh. The script records elapsed time and current artifact paths.

```sh
module load gcc/12.3.0 python/3.11.9
work=$(mktemp -d)
PYTHONPATH=. taskset -c "$cpu" timeout -k 5 900 python3 scripts/pace-research/qr_pilot_simulator_replay.py \
  --work "$work" --cad "$cad" --cross "$cross_bin" --qr "$qr_work" --patched "$patched_work" \
  --retain "$evidence_dir" > "$work.json"
```
