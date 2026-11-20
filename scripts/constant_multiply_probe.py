"""A bounded pre-build measurement for constant-multiply candidates on iCE40."""

import json
import math
import os
import subprocess
import tempfile
import time
from dataclasses import replace
from pathlib import Path

import replay_hardware_shortlist as archive

from hw.engine.cycle_cost import depends_on_input, operations
from hw.scripts.baseline import countLuts

FLOW = "read_verilog candidate.v; synth_ice40 -top candidate; write_json candidate.json"
PINS = archive.ROOT / "results/pace-cycle-selection/native/environment.json"


def constant_multiply(formula):
    return any(
        node.value in {"mul", "mulh", "mulhsu", "mulhu"}
        and depends_on_input(node.children[0]) != depends_on_input(node.children[1])
        for node in operations(archive.parse_formula(formula))
    )


def screen(pool, cap, builds, offset, probe):
    """Only inspect the initial requested prefix. The callback receives a formula, never a core outcome."""
    receipts = {}
    replacement = {}
    for c in archive.ranking(pool, "integrated_cycle", cap)[:builds]:
        if offset is None or not constant_multiply(c.formula) or c.formula in receipts:
            continue
        receipt = probe(c.formula)
        receipts[c.formula] = receipt
        if receipt["status"] == "ok":
            replacement[c.formula] = max(0, receipt["isolated_lut4"] + offset)
    updated = [
        replace(c, integrated_prediction=replacement[c.formula]) if c.formula in replacement else c
        for c in pool
    ]
    return updated, receipts


class ProbeCache:
    def __init__(self, directory, yosys=None):
        self.directory = Path(directory)
        tools = json.loads(PINS.read_text())["tools"]
        paths = {
            "bin/yosys": "yosys",
            "libexec/yosys": "oss-cad-suite/libexec/yosys",
            "libexec/yosys-abc": "oss-cad-suite/libexec/yosys-abc",
        }
        self.hashes = {k: tools[v]["sha256"] for k, v in paths.items()}
        self.yosys = Path(yosys).resolve() if yosys is not None else None
        if self.yosys is not None:
            if self.yosys != self.yosys.parents[1] / "bin/yosys":
                raise ValueError("Expected the PACE protocol's OSS CAD Suite bin/yosys launcher")
            for rel, pinned in self.hashes.items():
                path = self.yosys.parents[1] / rel
                if archive.digest(path.read_bytes()) != pinned:
                    raise ValueError(f"Pinned executable mismatch: {rel}")
            self.directory.mkdir(parents=True, exist_ok=True)

    def __call__(self, formula):
        rtl = archive.generate_rtl(formula)
        inputs = {
            "formula": formula,
            "rtl_sha256": archive.digest(rtl.encode()),
            "flow": FLOW,
            "tool_sha256": self.hashes,
        }
        key = archive.digest(json.dumps(inputs, sort_keys=True).encode())
        path = self.directory / (key + ".json")

        def read():
            row = json.loads(path.read_text())
            if row["inputs"] != inputs or row["status"] not in {"ok", "failed"}:
                raise ValueError(f"Invalid mapping receipt: {path}")
            if row["status"] == "ok" and (type(row["isolated_lut4"]) is not int or row["isolated_lut4"] < 0):
                raise ValueError(f"Invalid LUT count: {path}")
            if not math.isfinite(row["elapsed_seconds"]) or row["elapsed_seconds"] < 0:
                raise ValueError(f"Invalid probe duration: {path}")
            return row

        if path.is_file():
            return read()
        if self.yosys is None:
            return {"inputs": inputs, "status": "unavailable"}
        # Serialize native work and publish the completed or failed receipt in one rename.
        import fcntl  # Native mapping is supported on the PACE Linux toolchain.

        lock = os.open(self.directory, os.O_RDONLY)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if path.exists():
                return read()
            with tempfile.TemporaryDirectory() as scratch:
                work = Path(scratch)
                (work / "candidate.v").write_text(rtl)
                start = time.monotonic()
                try:
                    subprocess.run(
                        [self.yosys, "-Q", "-q", "-p", FLOW],
                        cwd=work,
                        check=True,
                        timeout=60,
                        capture_output=True,
                    )
                    netlist = work / "candidate.json"
                    result = {
                        "status": "ok",
                        "isolated_lut4": countLuts(netlist),
                        "netlist_sha256": archive.digest(netlist.read_bytes()),
                    }
                except (subprocess.SubprocessError, OSError, ValueError, KeyError) as exc:
                    error = (getattr(exc, "stderr", None) or b"").decode(errors="replace")
                    result = {"status": "failed", "error": str(exc), "stderr_tail": error[-2000:]}
                row = {"inputs": inputs, **result, "elapsed_seconds": time.monotonic() - start}
                with tempfile.NamedTemporaryFile(mode="w", dir=self.directory, delete=False) as tmp:
                    json.dump(row, tmp, indent=2, allow_nan=False)
                    tmp.write("\n")
                os.replace(tmp.name, path)
                return row
        finally:
            os.close(lock)
