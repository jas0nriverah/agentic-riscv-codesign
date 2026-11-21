#!/usr/bin/env bash
set -euo pipefail

# Run on one allocated PACE CPU, with the pinned gcc and Python modules loaded.
# Arguments are the shared tool and Embench directory, a fresh scratch path,
# and a new output receipt path. Run from the repository root.
shared=$(realpath "$1")
scratch=$(realpath -m "$2")
receipt=$(realpath -m "$3")
repo=$(pwd)
revision=82f11c38
native="$repo/results/pace-cycle-selection/native"
build=4fbc042947e4
incumbent=85c5c0cc1dbc
engine="generated/hw/engine/$build"
baseline=generated/hw/pace-stock.csv
request="generated/$build.request.json"
archive="$native/evidence.tar.gz"
cross="$shared/xpack-riscv-none-elf-gcc-15.2.0-1/bin"
cad="$shared/oss-cad-suite"
mkdir -m 700 "$scratch"
mkdir "$scratch/work" "$scratch/bin" "$scratch/archive"
test ! -e "$receipt"
git -C "$repo" archive "$revision" | tar -x -C "$scratch/work"
cp -a "$shared/embench-iot-0466a18e4f6b47e19598d7c6ba72916d54b68f65/." "$scratch/work/benchmarks/embench/"
cp "$repo/hw/engine/route_gate.py" "$scratch/work/hw/engine/route_gate.py"

tar -xOf "$archive" "work/$baseline" > "$scratch/archive/baseline.csv"
for id in "$build" "$incumbent"; do
    tar -xOf "$archive" "work/generated/hw/engine/$id/results.json" > "$scratch/archive/$id.json"
done
tar -xOf "$archive" "work/$engine/manifest.json" > "$scratch/archive/manifest.json"
for mode in stock fused; do
    tar -xOf "$archive" "work/$engine/runs/$mode/qrduino.json" > "$scratch/archive/$mode.json"
done
mkdir -p "$scratch/work/generated/hw"
cp "$scratch/archive/baseline.csv" "$scratch/work/$baseline"

export ROUTING_VALIDATION_SCRATCH="$scratch" ROUTING_VALIDATION_CROSS="$cross" ROUTING_VALIDATION_CAD="$cad"
export ROUTING_VALIDATION_NATIVE="$native" ROUTING_VALIDATION_RECEIPT="$receipt"
export ROUTING_VALIDATION_REVISION="$(git -C "$repo" rev-parse "$revision")"
export ROUTING_VALIDATION_BUILD="$build" ROUTING_VALIDATION_INCUMBENT="$incumbent"
export VERILATOR_ROOT="$cad/share/verilator" OMP_NUM_THREADS=1
unset MAKEFLAGS MFLAGS
python3 - <<'PY'
import csv
import hashlib
import json
import os
import shutil
from pathlib import Path

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

scratch = Path(os.environ['ROUTING_VALIDATION_SCRATCH'])
cross = Path(os.environ['ROUTING_VALIDATION_CROSS'])
cad = Path(os.environ['ROUTING_VALIDATION_CAD'])
native = Path(os.environ['ROUTING_VALIDATION_NATIVE'])
build = os.environ['ROUTING_VALIDATION_BUILD']
incumbent = os.environ['ROUTING_VALIDATION_INCUMBENT']
work = scratch / 'work'
environment = json.loads((native / 'environment.json').read_text())
stock = json.loads((native / 'stock.json').read_text())
cpu_affinity = sorted(os.sched_getaffinity(0))
assert len(cpu_affinity) == 1, cpu_affinity
source_hashes = {**environment['work_hashes'], **stock['compared_source_hashes']}
for name, expected in source_hashes.items():
    assert digest(work / name) == expected, name
tools = {
    'python3': Path(shutil.which('python3')),
    'gcc': Path(shutil.which('gcc')),
    'g++': Path(shutil.which('g++')),
    'oss-cad-suite/libexec/verilator_bin': cad / 'libexec/verilator_bin',
    'xpack-riscv-none-elf-gcc-15.2.0-1/bin/riscv-none-elf-gcc': cross / 'riscv-none-elf-gcc',
    'xpack-riscv-none-elf-gcc-15.2.0-1/libexec/gcc/riscv-none-elf/15.2.0/cc1':
        cross.parent / 'libexec/gcc/riscv-none-elf/15.2.0/cc1',
    **{f'riscv-none-elf-{name}': cross / f'riscv-none-elf-{name}' for name in ('objdump', 'objcopy', 'nm')},
}
tool_hashes = {key: digest(path) for key, path in tools.items()}
for key, actual in tool_hashes.items():
    assert actual == environment['tools'][key]['sha256'], key
baseline = {r['benchmark']: r for r in csv.DictReader((scratch / 'archive/baseline.csv').open())}
assert baseline == stock['stock']
report_hashes = {}
for ident in (build, incumbent):
    archived = scratch / 'archive' / f'{ident}.json'
    receipt = json.loads((native / f'{ident}.json').read_text())
    report_hashes[ident] = digest(archived)
    assert report_hashes[ident] == receipt['receipt_sha256'], ident
    assert digest(native / 'requests.json') == receipt['request_sha256'], ident
requests = json.loads((native / 'requests.json').read_text())
pick = requests['policies']['integrated_cycle'][1]
manifest = json.loads((scratch / 'archive/manifest.json').read_text())
assert manifest['id'] == build and manifest['priority'] == [pick['formula']]
assert requests['cap'] == 250 and requests['program'] == 'qrduino'
assert requests['policies']['integrated_cycle'][0]['candidate_id'] == json.loads(
    (native / f'{incumbent}.json').read_text())['candidate_id']
(work / f'generated/{build}.request.json').write_text(json.dumps([
    {'formula': pick['formula'], 'size': pick['size'], 'benchmark': 'qrduino'}
]))
(scratch / 'pins.json').write_text(json.dumps({
    'source_sha256': source_hashes, 'pinned_executable_sha256': tool_hashes,
    'verilator_launcher_sha256': digest(cad / 'bin/verilator'),
    'completed_archive_receipt_sha256': report_hashes,
    'cpu_affinity': cpu_affinity,
}))
PY

cat > "$scratch/bin/riscv-none-elf-gcc" <<'SH'
#!/bin/bash
exec env -i PATH="$ROUTING_VALIDATION_CROSS:/usr/bin:/bin" "$ROUTING_VALIDATION_CROSS/riscv-none-elf-gcc" "$@"
SH
cat > "$scratch/bin/verilator" <<'SH'
#!/bin/bash
exec "$ROUTING_VALIDATION_CAD/bin/verilator" "$@"
SH
cat > "$scratch/bin/blocked-fpga-tool" <<'SH'
#!/bin/bash
echo "$0 $*" >> "$ROUTING_VALIDATION_SCRATCH/blocked-fpga-tools.log"
exit 97
SH
cat > "$scratch/bin/make" <<'SH'
#!/bin/bash
printf '%s\n' "${*: -1}" >> "$ROUTING_VALIDATION_SCRATCH/make-targets.log"
exec /usr/bin/make -o benchmarks/embench/.git RISCV_PREFIX=riscv-none-elf- \
    YOSYS="$ROUTING_VALIDATION_SCRATCH/bin/yosys" NEXTPNR="$ROUTING_VALIDATION_SCRATCH/bin/nextpnr-ice40" "$@"
SH
chmod +x "$scratch/bin/"*
for name in yosys yosys-abc nextpnr-ice40; do
    ln -s blocked-fpga-tool "$scratch/bin/$name"
done
export PATH="$scratch/bin:$cross:$PATH"

cd "$scratch/work"
stage_make=(make -j1 -o "$baseline" PROGRAMS=qrduino HW_SIM_JOBS=1 CANDIDATE_MAX_SIZE=4
    CANDIDATES="$request" EN_B="$engine" HW_BASELINE="$baseline")
time_path=/usr/bin/time
time_format='%e %U %S'
"$time_path" -f "$time_format" -o "$scratch/manifest.time" \
    timeout -k 2 30 "${stage_make[@]}" "$engine/manifest.json" > "$scratch/manifest.log" 2>&1
cmp "$engine/manifest.json" "$scratch/archive/manifest.json"
"$time_path" -f "$time_format" -o "$scratch/gate.time" \
    python3 hw/engine/route_gate.py --build-dir "$engine" --baseline "$baseline" --program qrduino \
    --cap 250 --incumbent "$scratch/archive/$incumbent.json" --run-request "$request" \
    --timeout-seconds 180 > "$scratch/gate.json" 2> "$scratch/gate.log"
"$time_path" -f "$time_format" -o "$scratch/marked.time" \
    timeout -k 2 30 "${stage_make[@]}" "$engine/programs/qrduino-marked.bin" > "$scratch/marked.log" 2>&1

python3 - <<'PY'
import hashlib
import json
import os
import platform
import subprocess
from pathlib import Path

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def read(path):
    return json.loads(path.read_text())

scratch = Path(os.environ['ROUTING_VALIDATION_SCRATCH'])
native = Path(os.environ['ROUTING_VALIDATION_NATIVE'])
build = os.environ['ROUTING_VALIDATION_BUILD']
incumbent = os.environ['ROUTING_VALIDATION_INCUMBENT']
engine = Path('generated/hw/engine') / build
gate = read(scratch / 'gate.json')
old_report = read(scratch / 'archive' / f'{build}.json')
old = old_report['programs']['qrduino']
pins = read(scratch / 'pins.json')
runs = {mode: read(engine / 'runs' / mode / 'qrduino.json') for mode in ('stock', 'fused')}
for mode, run in runs.items():
    assert run == read(scratch / 'archive' / f'{mode}.json'), mode
    assert run['exit_word'] == 1 and run['error'] is None, mode
expected = {'action': 'stop_cycles', 'cycles': old['cycles'], 'lut_delta': None, 'seed_reports_read': 0,
            'program': 'qrduino', 'cap': 250, 'build': build, 'incumbent': 1.0239}
assert {key: gate[key] for key in expected} == expected
if 'candidate_id' in gate:
    assert gate['candidate_id'] == old_report['rows'][0]['candidate_id']
    assert gate['formula'] == old_report['priority'][0]
    assert gate['stock_cycles'] == old['baseline_cycles'] and gate['stock_mhz'] == '62.92'
    assert gate['seed_mhz'] == []
assert not (scratch / 'blocked-fpga-tools.log').exists()
assert not any(Path('generated/hw').glob('**/synth'))
assert not any(Path('generated/hw').glob('**/route'))
make_log = (scratch / 'make-targets.log').read_text().splitlines()
assert make_log.count('1') == 1  # Verilator's nested single-job make ends with -j 1.
targets = [target for target in make_log if target != '1']
assert targets == [str(engine / name) for name in (
    'manifest.json', 'runs/stock/qrduino.json', 'runs/fused/qrduino.json', 'programs/qrduino-marked.bin'
)]
programs = {'stock': Path('generated/hw/programs/qrduino.bin'),
            **{mode: engine / f'programs/qrduino-{mode}.bin' for mode in ('fused', 'marked')}}
images = {mode: digest(path) for mode, path in programs.items()}
assert images['stock'] == images['marked'] == read(native / 'stock.json')['stock_flat_images']['qrduino']
sites = read(engine / 'sw/qrduino/sites.json')['sites']
assert sites == [{key: value for key, value in site.items() if key not in ('pcs', 'runs')}
                 for site in old['sites']]
symbols = {}
nm = Path(os.environ['ROUTING_VALIDATION_CROSS']) / 'riscv-none-elf-nm'
for line in subprocess.check_output([nm, engine / 'programs/qrduino-marked.elf'], text=True).splitlines():
    columns = line.split()
    if len(columns) == 3:
        symbols[columns[2]] = int(columns[0], 16)
for site in old['sites']:
    assert [f'{symbols[label]:#010x}' for label in site['labels']] == site['pcs']
timing = {stage: dict(zip(('elapsed_seconds', 'user_cpu_seconds', 'system_cpu_seconds'),
                         map(float, (scratch / f'{stage}.time').read_text().split())))
          for stage in ('manifest', 'gate', 'marked')}
payload = {
    'configuration': 'PicoRV32 ENABLE_MUL=1 ENABLE_DIV=1 FAST_MUL=0',
    'hardware_revision': os.environ['ROUTING_VALIDATION_REVISION'],
    'gate_source_sha256': digest(Path('hw/engine/route_gate.py')),
    'host': platform.node(), 'kernel': platform.release(), 'allocation': os.environ.get('SLURM_JOB_ID'),
    'max_native_workers': 1, **pins, 'timing': timing, 'gate': gate, 'make_targets': targets,
    'gate_invocation': '--run-request',
    'verilator_make_jobs': 1,
    'fpga_tool_attempts': 0, 'runs': runs, 'stock_and_fused_runs_match_archive': True,
    'flat_image_sha256': images, 'stock_and_marked_match_pilot_stock_image': True,
    'fused_archive_image_hash_available': False, 'rewrite_sites_and_marked_pcs_matching_archive': len(sites),
    'manifest_sha256': digest(engine / 'manifest.json'),
    'cycle_only_speedup': runs['stock']['window_cycles'] / runs['fused']['window_cycles'],
    'archived_final_speedup': old_report['rows'][0]['speedup'],
    'incumbent_build': incumbent,
}
with Path(os.environ['ROUTING_VALIDATION_RECEIPT']).open('x') as stream:
    json.dump(payload, stream, indent=2, allow_nan=False)
    stream.write('\n')
PY
