#!/usr/bin/env python3
"""Retrieve and verify the pinned public tool distributions on one CPU worker."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = ROOT / "results/pace-cycle-selection/native/environment.json"
CROSS = "xpack-riscv-none-elf-gcc-15.2.0-1"
EMBENCH = "embench-iot-0466a18e4f6b47e19598d7c6ba72916d54b68f65"
DISTRIBUTIONS = (
    ("embench.tar.gz", EMBENCH,
     "https://codeload.github.com/embench/embench-iot/tar.gz/0466a18e4f6b47e19598d7c6ba72916d54b68f65",
     "d836bb4afc47bccc5195fd00faa0f1f2f1b608211df74c35aa7985469e3c17f6"),
    ("xpack.tar.gz", CROSS,
     "https://github.com/xpack-dev-tools/riscv-none-elf-gcc-xpack/releases/download/v15.2.0-1/xpack-riscv-none-elf-gcc-15.2.0-1-linux-x64.tar.gz",
     "aaaa8060c914851a3e5ee1ba82cc3d6f80972f90638a05c6e823a37557a33758"),
    ("cad.tar.gz", "oss-cad-suite",
     "https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-10-19/oss-cad-suite-linux-x64-20261019.tgz",
     "ed9cbe56ed516bce72e97ccde489ab2be8d56a6a7f51068660e005b783b1c72f"),
)


def digest(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def ensure_distribution(tools, name, folder, url, expected):
    archive = tools / name
    if not archive.exists():
        temporary = archive.with_suffix(".partial")
        subprocess.run(
            ["curl", "--proto", "=https", "--tlsv1.2", "-fsSL", "--retry", "2",
             "--max-time", "300", "-o", temporary, url], check=True,
        )
        if digest(temporary) != expected:
            raise ValueError(f"Unexpected archive SHA-256 for {url}")
        temporary.rename(archive)
    elif digest(archive) != expected:
        raise ValueError(f"Unexpected archive SHA-256 for {archive}")
    if not (tools / folder).exists():
        with TemporaryDirectory(dir=tools, prefix="extract-") as temporary:
            subprocess.run(["tar", "-xzf", archive, "-C", temporary], check=True)
            (Path(temporary) / folder).rename(tools / folder)
    return {"url": url, "sha256": expected, "bytes": archive.stat().st_size}


def verify_tools(tools):
    reference = json.loads(REFERENCE.read_text())["tools"]
    cross_bin = tools / CROSS / "bin"
    cad = tools / "oss-cad-suite"
    files = {name: Path(shutil.which(name)) for name in ("python3", "gcc", "g++")}
    files.update({name: cad / "bin" / name for name in ("yosys", "nextpnr-ice40")})
    files.update({name: cross_bin / name for name in
                  ("riscv-none-elf-objdump", "riscv-none-elf-objcopy", "riscv-none-elf-nm")})
    files.update({name: tools / name for name in reference
                  if name.startswith(("oss-cad-suite/", CROSS + "/"))})
    checks = {}
    for name, path in files.items():
        actual = digest(path)
        expected = reference[name]["sha256"]
        if actual != expected:
            raise ValueError(f"Unexpected executable SHA-256 for {path}")
        checks[name] = {"sha256": actual, "pinned_reference_match": True}
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tools", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    tools = args.tools.resolve()
    tools.mkdir(mode=0o700, parents=True, exist_ok=True)
    distributions = {name: ensure_distribution(tools, name, folder, url, expected)
                     for name, folder, url, expected in DISTRIBUTIONS}
    receipt = {"schema": "isaforge-pace-sha256-tool-pins-v1", "distributions": distributions,
               "reference_sha256": digest(REFERENCE), "executables": verify_tools(tools),
               "spike_required": False, "hardware_builds": 0}
    args.out.write_text(json.dumps(receipt, indent=2) + "\n")


if __name__ == "__main__":
    main()
