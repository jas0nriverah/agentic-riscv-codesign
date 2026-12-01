.DEFAULT_GOAL := help
PYTHON ?= python
.PHONY: help test reproduce predict figures feature-check coverage-check
help:
	@echo 'make selection-replay  Verify the 32 archived build-selection decisions'
	@echo 'make reproduce  Verify saved evidence and recompute three benchmark summaries'
	@echo 'make predict    Run the default pretrained model on cached arithmetic features'
	@echo 'make figures    Regenerate the model and improvement diagrams'
	@echo 'make feature-check  Replay the matched feature comparison without training'
	@echo 'make coverage-check  Audit targeted coverage and fresh policy validation'
	@echo 'make test       Run current implementation and replay tests'
	@echo 'make hw-baseline  Build and measure the stock PicoRV32 (optional tools)'
	@echo 'make candidates   Extract Embench instruction candidates (optional tools)'
	@echo './start.sh        Set up and run the verified local demo'
.PHONY: selection-replay
selection-replay: PYTHON = python3
selection-replay:
	@bash -o pipefail -c '"$(PYTHON)" scripts/pace-research/build_acquisition.py --replay results/cpu-node-pace/build-acquisition/points.json | cmp - results/cpu-node-pace/build-acquisition/decisions.json'
	@echo 'Verified all 32 selection scenarios against the archived decisions.'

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
# uses riscv64-unknown-elf- when it is installed and xPack's riscv-none-elf- otherwise
CANDIDATE_MAX_SIZE ?= 5
CANDIDATE_UNARY_MAX_SIZE ?=
CANDIDATE_LIMIT_ARGS = --max-size $(CANDIDATE_MAX_SIZE) $(if $(CANDIDATE_UNARY_MAX_SIZE),--unary-max-size $(CANDIDATE_UNARY_MAX_SIZE))
RISCV_PREFIX ?= $(if $(shell command -v riscv64-unknown-elf-gcc),riscv64-unknown-elf-,riscv-none-elf-)
CC          := $(RISCV_PREFIX)gcc
SPIKE       := spike

CFLAGS      := -march=rv32im -mabi=ilp32 -O2 -std=gnu17 -DCPU_MHZ=1 -DWARMUP_HEAT=1
LDFLAGS     := -nostartfiles -T src/spike-setup/memory-layout.ld
SPIKE_FLAGS := --isa=rv32im_zicntr -m16

EMBENCH     := benchmarks/embench
SETUP       := src/spike-setup/startup.S benchmarks/embench-hooks.c \
               $(EMBENCH)/support/main.c $(EMBENCH)/support/beebsc.c

PROGRAMS    := aha-mont64 crc32 edn huffbench matmult-int nettle-aes nettle-sha256 wikisort

SRC_aha-mont64    := aha-mont64/mont64.c
SRC_crc32         := crc32/crc_32.c
SRC_qrduino       := qrduino/qrencode.c qrduino/qrframe.c qrduino/qrtest.c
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
	$(CC) $(CFLAGS) -I $(EMBENCH)/support $(LDFLAGS) $(SETUP) $(addprefix $(EMBENCH)/src/,$(SRC_$*)) -lm -o $@

run: all
	for p in $(PROGRAMS); do $(SPIKE) $(SPIKE_FLAGS) generated/programs/$$p.elf; echo "$$p: exit $$?"; done

generated/traces/%.jsonl: generated/programs/%.elf src/tracing.py
	mkdir -p generated/traces
	$(SPIKE) $(SPIKE_FLAGS) --log-commits --log=/dev/stdout $< | python3 src/tracing.py $@

trace: $(PROGRAMS:%=generated/traces/%.jsonl)

.PHONY: check-candidate-limits
generated/candidates/.limits: check-candidate-limits
	@mkdir -p $(@D)
	@printf '%s\n' '$(CANDIDATE_LIMIT_ARGS)' | cmp -s - $@ || printf '%s\n' '$(CANDIDATE_LIMIT_ARGS)' > $@

generated/candidates/%.json: generated/traces/%.jsonl generated/programs/%.elf src/candidates.py generated/candidates/.limits
	mkdir -p generated/candidates
	python3 src/candidates.py $< generated/programs/$*.elf $@ $(CANDIDATE_LIMIT_ARGS) --objdump $(RISCV_PREFIX)objdump

candidates: $(PROGRAMS:%=generated/candidates/%.json)

include hw/hw.mk
