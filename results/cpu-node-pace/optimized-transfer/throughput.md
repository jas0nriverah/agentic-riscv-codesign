# Matched simulator throughput on PACE

The two-worker schedule completed **1.895× as many simulator runs per wall second** on PACE allocation 7241215. The eight serial runs took 51.239 s and the eight parallel runs took 27.040 s. The workers used 50.980 CPU seconds in serial and 51.082 in parallel. All 16 runs matched the archived exit word, error status, total cycles, window cycles, and retirements. [Raw timing and correctness receipt](throughput.json)

Each batch ran the same four retained simulator and firmware pairs. CPU4 ran CRC32 frequency followed by AHA early capture. CPU5 ran CRC32 cycle-first followed by AHA ordinary placement. In serial, the CPU5 queue began after the CPU4 queue finished. In parallel, both queues started together and each kept the same order and CPU affinity. The four batches ran serial, parallel, parallel, serial.

The runner copied the simulators and firmware into node-local scratch, verified their hashes, then started the timing. Firmware marker addresses and simulation cycle limits came from the original runs. Wall time is elapsed host time. Worker CPU time is user plus system time. Individual rows use Linux `wait4`, and batch totals use the change in `RUSAGE_CHILDREN`. The timing covers these four jobs in this allocation. It used zero additional cluster jobs, simulator compilations, FPGA mappings or routes. [Frozen timing protocol](throughput-protocol.json) · [CRC32 baselines](crc32.json) · [AHA baselines](aha-mont64.json)

| Pass | Schedule | Wall s | Worker CPU s | User s | System s | Verified runs |
|---:|---|---:|---:|---:|---:|---:|
| 1 | Serial | 25.627 | 25.490 | 25.438 | 0.052 | 4 |
| 2 | Parallel | 13.514 | 25.534 | 25.475 | 0.059 | 4 |
| 3 | Parallel | 13.526 | 25.548 | 25.491 | 0.058 | 4 |
| 4 | Serial | 25.612 | 25.490 | 25.442 | 0.049 | 4 |

Aggregate throughput was 0.1561 runs/s in serial and 0.2959 runs/s in parallel. Each rate divides the eight completed runs by the sum of the two batch wall times for that schedule.

## Per-run timing

| Pass | Simulator job | CPU | Wall s | Worker CPU s | User s | System s |
|---:|---|---:|---:|---:|---:|---:|
| 1 | CRC32 frequency | 4 | 6.231 | 6.199 | 6.188 | 0.011 |
| 1 | AHA early capture | 4 | 7.256 | 7.221 | 7.208 | 0.013 |
| 1 | CRC32 cycle-first | 5 | 4.208 | 4.175 | 4.161 | 0.014 |
| 1 | AHA ordinary placement | 5 | 7.930 | 7.895 | 7.881 | 0.014 |
| 2 | CRC32 frequency | 4 | 6.238 | 6.210 | 6.194 | 0.016 |
| 2 | AHA early capture | 4 | 7.274 | 7.237 | 7.224 | 0.013 |
| 2 | CRC32 cycle-first | 5 | 4.196 | 4.177 | 4.160 | 0.017 |
| 2 | AHA ordinary placement | 5 | 7.948 | 7.909 | 7.896 | 0.013 |
| 3 | CRC32 frequency | 4 | 6.259 | 6.220 | 6.205 | 0.015 |
| 3 | AHA early capture | 4 | 7.265 | 7.230 | 7.216 | 0.014 |
| 3 | CRC32 cycle-first | 5 | 4.207 | 4.186 | 4.170 | 0.016 |
| 3 | AHA ordinary placement | 5 | 7.959 | 7.913 | 7.900 | 0.013 |
| 4 | CRC32 frequency | 4 | 6.229 | 6.200 | 6.189 | 0.011 |
| 4 | AHA early capture | 4 | 7.255 | 7.220 | 7.207 | 0.013 |
| 4 | CRC32 cycle-first | 5 | 4.197 | 4.174 | 4.163 | 0.011 |
| 4 | AHA ordinary placement | 5 | 7.930 | 7.896 | 7.882 | 0.014 |

## Replay

Use the retained inputs identified in the original receipts and run on the same allocation with CPU4 and CPU5 reserved for the four batches. The runner requires the committed protocol and source bytes and validates each retained simulator and image before timing. [Replay script](../../../scripts/pace-research/pace_simulator_throughput.py)

```bash
module load gcc/12.3.0 python/3.11.9
taskset -c 4,5 timeout 400 python3 scripts/pace-research/pace_simulator_throughput.py \
  --freeze 3f3adb159749a7d03fb88dc40dbe0f31c599d5bd \
  --output /tmp/pace-simulator-throughput.json
```
