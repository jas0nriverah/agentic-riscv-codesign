.DEFAULT_GOAL := help
# uses the environment ./start.sh creates when it exists and python3 otherwise
PYTHON ?= $(if $(wildcard $(CURDIR)/.venv/bin/python),$(CURDIR)/.venv/bin/python,python3)
.PHONY: help test reproduce predict figures feature-check coverage-check
help:
	@echo 'make reproduce  Verify saved evidence and recompute three benchmark summaries'
	@echo 'make predict    Run the default pretrained model on cached arithmetic features'
	@echo 'make figures    Regenerate the model and improvement diagrams'
	@echo 'make feature-check  Replay the matched feature comparison without training'
	@echo 'make coverage-check  Audit targeted coverage and fresh policy validation'
	@echo 'make test       Run current implementation and replay tests'
	@echo 'make hw-baseline  Build and measure the stock PicoRV32 (optional tools)'
	@echo 'make candidates   Extract Embench instruction candidates (optional tools)'
	@echo 'make hw-tools     Show which compiler, simulators and FPGA tools a build would use'
	@echo 'make hw-select PROGRAM=crc32  Run the selection policies on measured hardware candidates'
	@echo './start.sh        Set up and run the verified local demo'
test:
	$(PYTHON) -m pytest -q
reproduce:
	$(PYTHON) scripts/reproduce.py --check
predict:
	$(PYTHON) scripts/predict.py --model base --candidates results/arithmetic-stress/candidates.json --features results/arithmetic-stress/features.json --output generated/predictions.json
figures:
	$(PYTHON) scripts/render_project_diagrams.py
	$(PYTHON) scripts/render_research_figures.py
	$(PYTHON) scripts/render_feature_comparison.py
	$(PYTHON) scripts/render_selection_validation.py
	$(PYTHON) scripts/render_targeted_coverage.py

feature-check:
	$(PYTHON) scripts/replay_feature_comparison.py
	$(PYTHON) scripts/replay_selection_stability.py
	$(PYTHON) scripts/replay_selection_validation.py replay

coverage-check:
	$(PYTHON) scripts/check_coverage.py

# Workload extraction and hardware integration from main.
XPACK_BIN   := $(HOME)/tools/xpack-riscv-none-elf-gcc-15.2.0-1/bin
# uses xPack's riscv-none-elf- from its install folder or PATH and riscv64-unknown-elf- otherwise
RISCV_PREFIX ?= $(if $(wildcard $(XPACK_BIN)/riscv-none-elf-gcc),$(XPACK_BIN)/riscv-none-elf-,$(if $(shell command -v riscv-none-elf-gcc),riscv-none-elf-,riscv64-unknown-elf-))
CC          := $(RISCV_PREFIX)gcc
# uses the pinned Spike build in ~/tools when it exists and the one on PATH otherwise
SPIKE       := $(if $(wildcard $(HOME)/tools/spike/bin/spike),$(HOME)/tools/spike/bin/spike,spike)

CFLAGS      := -march=rv32im -mabi=ilp32 -O2 -std=gnu17 -DCPU_MHZ=1 -DWARMUP_HEAT=1
LDFLAGS     := -nostartfiles -T src/spike-setup/memory-layout.ld
SPIKE_FLAGS := --isa=rv32im_zicntr -m16

EMBENCH     := benchmarks/embench
SETUP       := src/spike-setup/startup.S benchmarks/embench-hooks.c \
               $(EMBENCH)/support/main.c $(EMBENCH)/support/beebsc.c

PROGRAMS    := aha-mont64 crc32 edn huffbench matmult-int nettle-aes nettle-sha256 wikisort

SRC_aha-mont64    := aha-mont64/mont64.c
SRC_crc32         := crc32/crc_32.c
SRC_edn           := edn/libedn.c
SRC_huffbench     := huffbench/libhuffbench.c
SRC_matmult-int   := matmult-int/matmult-int.c
SRC_nettle-aes    := nettle-aes/nettle-aes.c
SRC_nettle-sha256 := nettle-sha256/nettle-sha256.c
SRC_wikisort      := wikisort/libwikisort.c

.PHONY: all run trace candidates
.DELETE_ON_ERROR:

all: $(PROGRAMS:%=generated/programs/%.elf)

generated/programs/%.elf: $(SETUP) src/spike-setup/memory-layout.ld
	mkdir -p generated/programs
	$(CC) $(CFLAGS) -I $(EMBENCH)/support $(LDFLAGS) $(SETUP) $(EMBENCH)/src/$(SRC_$*) -lm -o $@

run: all
	for p in $(PROGRAMS); do $(SPIKE) $(SPIKE_FLAGS) generated/programs/$$p.elf; echo "$$p: exit $$?"; done

generated/traces/%.jsonl: generated/programs/%.elf src/tracing.py
	mkdir -p generated/traces
	$(SPIKE) $(SPIKE_FLAGS) --log-commits --log=/dev/stdout $< | $(PYTHON) src/tracing.py $@

trace: $(PROGRAMS:%=generated/traces/%.jsonl)

generated/candidates/%.json: generated/traces/%.jsonl generated/programs/%.elf src/candidates.py
	mkdir -p generated/candidates
	$(PYTHON) src/candidates.py $< generated/programs/$*.elf $@ --objdump $(RISCV_PREFIX)objdump

candidates: $(PROGRAMS:%=generated/candidates/%.json)

include hw/hw.mk
