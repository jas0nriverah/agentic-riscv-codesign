"""Package the exact inputs, native reports and diagnostics for the SHA measurement."""

import argparse
import json
import tarfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ("work", "logs", "receipt", "output"):
        parser.add_argument("--" + argument, required=True, type=Path)
    args = parser.parse_args()
    receipt = json.loads(args.receipt.read_text())
    if receipt["status"] == "running":
        parser.error("wait for the runner to close its receipt")
    stock = Path("generated/hw")
    engine = stock / "engine"
    files = {Path("hw/synth/ice40.ys"), Path("hw/synth/core_top.pcf"),
             stock / "matched-stock.csv", stock / "programs/nettle-sha256.bin",
             stock / "programs/nettle-sha256.elf",
             stock / "runs/nettle-sha256.json", engine / "finder/nettle-sha256.json"}
    for name, core in receipt["cores"].items():
        if name != "stock" and "build" not in core:
            continue
        directory = stock if name == "stock" else engine / core["build"]
        for pattern in ("route/*/report.json", "route/*/nextpnr.log", "synth/core_top.json",
                        "synth/yosys.log", "runs/**/*.json", "rtl/cx_*.v", "rtl/pcpi_engine.v",
                        "programs/*.bin", "programs/*.elf", "sw/*/sites.json", "manifest.json", "results.json",
                        "critical_paths.csv", "report.json", "sim/build.log", "engine.ys"):
            files.update(path.relative_to(args.work) for path in (args.work / directory).glob(pattern))
    with args.output.open("xb") as stream:
        with tarfile.open(fileobj=stream, mode="w:xz", preset=6) as archive:
            for path in sorted(files):
                if (args.work / path).is_file():
                    archive.add(args.work / path, arcname=f"work/{path}")
            for path in sorted(args.logs.glob("*.log")):
                archive.add(path, arcname=f"logs/{path.name}")


if __name__ == "__main__":
    main()
