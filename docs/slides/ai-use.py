#!/usr/bin/env python3
"""Render the ISAForge briefing as editable PowerPoint and a matching PDF.

With python-pptx, ReportLab, and DejaVu Sans installed:
    python docs/slides/ai-use.py
Set DEJAVU_FONT_DIR if the fonts are installed outside the standard paths.
"""
import argparse
import json
import os
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Emu, Pt
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

WIDTH, HEIGHT = 960, 540
SLIDE_COUNT = 10
BG, PANEL, WHITE = "101C2E", "1D2D45", "F4F8FC"
MUTED, TEAL, GOLD, RULE = "B9CADC", "7AE4CF", "FFD385", "40546D"
REPO = "https://github.com/jas0nriverah/agentic-riscv-codesign/blob/main/"
ROOT = Path(__file__).resolve().parents[2]
CARRY = "results/cpu-node-pace/hard-carry/README.md"
ACQ = "results/cpu-node-pace/build-acquisition/README.md"
AUDIT = "results/model-evidence-audit/README.md"
STAGES = "results/cpu-node-pace/build-acquisition/stage-costs.json"
OUTCOMES = "results/cpu-node-pace/hard-carry/policy-outcomes.json"
SPEEDUP_SUMMARY = "results/cpu-node-pace/final-speedups/summary.json"
SPEEDUP_REPORT = "results/cpu-node-pace/final-speedups/README.md"
MODEL = "docs/model.md"
WIDTH_PROOF = "hw/engine/find_signed16_multiply.py"


class Deck:
    def __init__(self, out):
        out.mkdir(parents=True, exist_ok=True)
        self.out = out
        self.ppt = Presentation()
        self.ppt.slide_width = Pt(WIDTH)
        self.ppt.slide_height = Pt(HEIGHT)
        self.ppt.core_properties.title = "How AI was used in ISAForge"
        self.ppt.core_properties.subject = "Area estimation, build acquisition, and hardware verification"
        self.ppt.core_properties.author = "ISAForge"
        self.pdf = Canvas(str(out / "ai-use.pdf"), (WIDTH, HEIGHT), invariant=True)
        self.pdf.setTitle("How AI was used in ISAForge")
        self.pdf.setAuthor("ISAForge")
        self.pdf.setSubject(self.ppt.core_properties.subject)
        self.slide = None
        self.n = 0

    def rect(self, x, y, w, h, color):
        self.pdf.setFillColor("#" + color)
        self.pdf.rect(x, HEIGHT - y - h, w, h, stroke=0, fill=1)
        shape = self.slide.shapes.add_shape(1, Pt(x), Pt(y), Pt(w), Pt(h))
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor.from_string(color)
        shape.line.fill.background()

    def text(self, s, x, y, w, size=20, color=WHITE, bold=False, url=None):
        font = "DejaBold" if bold else "Deja"
        ink_width = pdfmetrics.stringWidth(s, font, size)
        if ink_width > w - 4 or x + w > WIDTH or y + size + 7 > HEIGHT:
            raise ValueError(f"Text exceeds bounds on slide {self.n}: {s!r} ({ink_width:.1f} > {w - 4})")
        self.pdf.setFillColor("#" + color)
        self.pdf.setFont(font, size)
        baseline = HEIGHT - y - size
        self.pdf.drawString(x, baseline, s)
        if url:
            self.pdf.linkURL(url, (x, baseline - 3, x + ink_width, baseline + size), relative=False)
        shape = self.slide.shapes.add_textbox(Pt(x), Pt(y - size * 0.075), Pt(w), Pt(size * 1.3))
        frame = shape.text_frame
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = Emu(0)
        frame.word_wrap = False
        run = frame.paragraphs[0].add_run()
        run.text = s
        run.font.name = "DejaVu Sans"
        run.font.size = Pt(size)
        run.font.bold = bold
        if url:
            run.hyperlink.address = url
        run.font.color.rgb = RGBColor.from_string(color)

    def lines(self, strings, x, y, w, size=19, lead=29, color=MUTED):
        for i, s in enumerate(strings):
            self.text(s, x, y + i * lead, w, size=size, color=color)

    def start(self, section, heading, subtitle, sources):
        if self.slide is not None:
            self.pdf.showPage()
        self.slide = self.ppt.slides.add_slide(self.ppt.slide_layouts[6])
        self.n += 1
        self.rect(0, 0, WIDTH, HEIGHT, BG)
        self.rect(0, 0, WIDTH, 5, TEAL)
        self.text(section, 50, 29, 860, 14, TEAL, True)
        self.text(heading, 50, 66, 865, 38, bold=True)
        self.text(subtitle, 50, 123, 865, 17, MUTED)
        self.rect(50, 484, 860, 1, RULE)
        x = 50
        for label, path in sources:
            w = pdfmetrics.stringWidth(label, "Deja", 11) + 6
            self.text(label, x, 499, w, 11, MUTED, url=REPO + path)
            x += w + 19
        self.text(f"{self.n} / {SLIDE_COUNT}", 859, 499, 53, 11, MUTED)

    def card(self, x, y, w, h, title, lines):
        self.rect(x, y, w, h, PANEL)
        self.text(title, x + 21, y + 19, w - 42, 19, TEAL, True)
        self.lines(lines, x + 21, y + 57, w - 42, 16, 25)

    def finish(self):
        self.pdf.showPage()
        self.pdf.save()
        self.ppt.save(str(self.out / "ai-use.pptx"))


def render(out):
    d = Deck(out)
    panels = json.loads((ROOT / AUDIT).with_name("diagnostics.json").read_text())["panels"]
    costs = json.loads((ROOT / STAGES).read_text())["totals"]["3"]
    workloads = json.loads((ROOT / OUTCOMES).read_text())["workloads"]
    speedups = json.loads((ROOT / SPEEDUP_SUMMARY).read_text())
    cohorts = speedups["cohorts"]
    matmult = workloads["matmult-four-column-typed"]
    stock_cycles = matmult["workload"]["stock_cycles"]
    custom_cycles = matmult["verified_outcomes"]["hard-carry"]["window_cycles"]
    clocks = {row["core"]: row["median_mhz"] for row in matmult["ranking"]}
    speedup = matmult["verified_best_speedup"]

    d.start("ISAFORGE  /  PROJECT BRIEFING", "How AI was used in ISAForge",
            "RISC-V custom instructions evaluated on a fixed FPGA target",
            [("Model pipeline", MODEL), ("PACE hardware evidence", CARRY)])
    d.card(50, 176, 274, 152, "Estimate area",
           ["A trained tree ensemble", "screens candidate circuits."])
    d.card(343, 176, 274, 152, "Run experiments",
           ["GPT agents help", "design and replay tests."])
    d.card(636, 176, 274, 152, "Verify hardware",
           ["Proofs, simulation and FPGA", "routing verify the result."])
    d.text(f"{speedup:.4f}× on optimized matmult", 50, 366, 855, 37, TEAL, True)
    d.text("Timing-adjusted program speedup at +154 integrated LUT4 over stock.", 50, 418, 855, 19, MUTED)

    d.start("LEARNED AREA ESTIMATION", "The forest predicts isolated LUT4",
            "Supervised regression for two-input RV32 expressions",
            [("Model pipeline", MODEL), ("Benchmark definitions", "docs/benchmarks.md")])
    d.card(50, 171, 274, 162, "1,665 circuits",
           ["RV32 expressions labeled", "with original RTL mapped", "by Yosys to iCE40 LUT4."])
    d.card(343, 171, 274, 162, "217 fixed features",
           ["Operator, original and", "normalized graph features,", "differences and mapping."])
    d.card(636, 171, 274, 162, "300 ExtraTrees",
           ["Random split thresholds.", "Each tree sees all training", "rows. Average the outputs."])
    d.text("32.16 LUT4 MAE", 50, 366, 390, 30, TEAL, True)
    d.lines(["192 held-out synthetic circuits. Matched dual-graph control scored 34.33.",
             "Integrated area and routed clock still require whole-core evidence."],
            50, 410, 855, 17, 27)

    d.start("DATA ACQUISITION", "The labeling rule changes what you find",
            "Retrospective replay using the same label budget for each rule",
            [("Labeling rules and cohort results", AUDIT)])
    d.rect(50, 169, 860, 220, PANEL)
    headers = [(70, 245, "Cohort"), (320, 138, "Labels spent"), (475, 165, "Near cap"),
               (650, 250, "Far from training")]
    for x, w, s in headers:
        d.text(s, x, 186, w, 16, TEAL, True)
    for i, (key, label) in enumerate([
        ("research-baselines", "Synthetic 192"),
        ("application-transfer", "Applications 327"),
        ("arithmetic-stress", "Arithmetic 32"),
        ("selection-validation", "Fresh features 40"),
    ]):
        panel = panels[key]
        near_cap = panel["fixed_20pct_query"]["cap_margin"]
        distant = panel["fixed_20pct_query"]["distance"]
        total = panel["any_cap_error"]
        row = (label, str(near_cap["queried"]), f"{near_cap['distinct_cap_errors_found']} of {total}",
               f"{distant['distinct_cap_errors_found']} of {total}")
        y = 225 + i * 38
        d.rect(69, y - 6, 821, 1, RULE)
        for (x, w, _), s in zip(headers, row):
            d.text(s, x, y, w, 19)
    d.lines(["Counts show recovered circuits with a budget error. Distance found larger numeric errors",
             "on the synthetic panel. The queried labels were evaluated without retraining."],
            50, 414, 865, 16, 25)

    d.start("BUILD ACQUISITION", "A simpler rule matched the replay",
            "32 program–cap trials, each with up to three requests",
            [("Frozen acquisition and holdout replay", ACQ), ("Stage costs", STAGES)])
    for i, (key, label, color) in enumerate([
        ("point", "Fixed point order", GOLD),
        ("empirical_gain", "Empirical expected improvement", TEAL),
        ("strict_cap_diagnostic", "Point cap + optimistic cycle bound", TEAL),
    ]):
        requests = costs[key]["simulations"]
        y = 183 + i * 62
        d.text(label, 50, y, 370, 17)
        d.rect(424, y + 1, requests * 4.9, 20, color)
        d.text(str(requests), 435 + requests * 4.9, y - 2, 54, 19, color, True)
    d.text("All three recovered the same verified endpoints in this replay.", 50, 376, 860, 20, bold=True)
    d.lines(["Empirical calibration held out the evaluation program and shared physical cores.",
             "Staging meant 31 fewer simulations versus fixed order, with 53 maps and 477 routes each."],
            50, 412, 865, 16, 25)

    d.start("AI-ASSISTED ENGINEERING", "Research agents and verification tools",
            "Codex coordinated GPT-6.2 Sol work under researcher-defined experiment limits",
            [("Frozen physical protocol", "results/cpu-node-pace/hard-carry/protocol.json"),
             ("Signed operand proof", WIDTH_PROOF), ("Replay and audit", CARRY)])
    d.card(50, 170, 420, 246, "GPT-assisted research",
           ["Inspect candidate traces and measured data.",
            "Develop and review RTL, replay scripts",
            "and tests. Compare software baselines",
            "and document failures and tradeoffs.",
            "Keep hypotheses and inputs traceable."])
    d.card(490, 170, 420, 246, "Deterministic evidence",
           ["Compiler produces stock firmware. Static",
            "proofs identify eligible signed-16 sites.",
            "Check outputs and instruction traces.",
            "Verilator supplies cycle counts. Yosys and",
            "nextpnr supply area and routed clocks."])
    d.text("The learned forest estimates isolated area. The LLM assists the research workflow.",
           50, 440, 864, 16, MUTED)

    d.start("WORKED HARDWARE RESULT", "Clock recovery produced the gain",
            "Four-column matmult on stock versus dedicated-carry PicoRV32",
            [("Measured cycles and clocks", CARRY), ("All paired routes", "results/cpu-node-pace/hard-carry/physical.json")])
    d.rect(50, 168, 860, 107, PANEL)
    d.text("Speedup = (stock cycles ÷ custom cycles) × min(1, custom MHz ÷ stock MHz)",
           71, 183, 824, 18, TEAL, True)
    d.text(f"({stock_cycles:,} ÷ {custom_cycles:,}) × "
           f"min(1, {clocks['hard-carry']:.4f} ÷ {clocks['stock']:.4f}) = {speedup:.4f}×",
           71, 224, 824, 20, bold=True)
    d.card(50, 294, 420, 141, "Same optimized software",
           ["45.5037 MHz with LUT carry gave 1.0839×.",
            "61.9752 MHz with dedicated carry gave",
            "1.4763× at identical verified cycles."])
    d.card(490, 294, 420, 141, "Original stock software",
           ["Four-column blocking alone gave 1.2517×.",
            "Blocking plus dedicated carry gave 1.8478×",
            "over the original unblocked stock program."])
    d.text("Clock uses the median across ten paired routes. The clamp caps the frequency multiplier at 1.",
           50, 450, 864, 15, MUTED)

    d.start("MEASURED TRANSFER", "The same core lost on H.264",
            "Dedicated carry at +154 integrated LUT4, under a +250 LUT4 cap",
            [("Paired outcomes", CARRY), ("Stock-only choices", "results/cpu-node-pace/hard-carry/policy-decisions.json")])
    d.rect(50, 169, 860, 215, PANEL)
    for x, w, s in [(72, 392, "Matched workload"), (465, 205, "Dedicated carry"), (682, 205, "Policy selection")]:
        d.text(s, x, 184, w, 16, TEAL, True)
    for i, (key, label, precision) in enumerate([
        ("matmult-four-column-typed", "Typed four-column matmult", 4),
        ("edn-fir-unrolled", "FIR-unrolled EDN", 4),
        ("edn", "Original EDN control", 4),
        ("h264", "Complete H.264 invocation", 5),
    ]):
        workload = workloads[key]
        gain = workload["verified_outcomes"]["hard-carry"]["timing_adjusted_speedup"]
        selection = {"hard-carry": "Dedicated carry", "stock": "Stock"}[workload["selected"]]
        row = (label, f"{gain:.{precision}f}×", selection)
        y = 223 + i * 36
        d.rect(69, y - 5, 821, 1, RULE)
        for j, (x, w, s) in enumerate(zip([72, 465, 682], [392, 205, 205], row)):
            d.text(s, x, y, w, 18, GOLD if i == 3 and j > 0 else WHITE)
    d.lines(["The stock-only selector chose stock before replay. Saving 2,508 cycles across 132",
             "verified products could not offset the measured clock penalty."],
            50, 412, 865, 17, 26)

    d.start("MATCHED +250 LUT4 STUDY", "Three families, with stock fallback",
            "Program time inferred from verified cycles and the median routed clock",
            [("Final PACE speedups", SPEEDUP_REPORT), ("Measured inputs", OUTCOMES)])
    shared = cohorts["shared_core_three_distinct"]
    d.rect(50, 167, 860, 181, PANEL)
    headers = [(69, 344, "Stock baseline"), (422, 151, "Stock time"), (582, 161, "Selected time"),
               (758, 141, "Speedup")]
    for x, w, label in headers:
        d.text(label, x, 180, w, 16, TEAL, True)
    for i, (data, label) in enumerate(zip(shared["rows"],
            ["Matmult, typed four-column", "EDN, FIR-unrolled", "H.264, complete invocation"])):
        y = 217 + i * 38
        d.rect(69, y - 5, 821, 1, RULE)
        row = (label, f"{data['stock_ms_at_median_mhz']:.4f} ms",
               f"{data['selected_ms_at_median_mhz']:.4f} ms",
               f"{data['timing_adjusted_speedup']:.4f}×")
        for (x, w, _), value in zip(headers, row):
            d.text(value, x, y, w, 17)
    for i, (key, label) in enumerate([
        ("maximum", "Maximum"), ("arithmetic_mean", "Arithmetic mean"), ("median", "Median"),
    ]):
        x = 50 + i * 293
        d.text(f"{shared[key]:.4f}×", x, 367, 270, 27, TEAL, True)
        d.text(label, x, 403, 270, 16, MUTED)
    d.text("Matmult and EDN use +154 LUT4 dedicated carry. H.264 runs on stock at +0 LUT4.",
           50, 449, 860, 16, MUTED)

    d.start("REPORTED SPEEDUP COHORTS", "The headline depends on the baseline",
            "Each cohort counts each program family once",
            [("Final PACE speedups", SPEEDUP_REPORT), ("Cohort data", SPEEDUP_SUMMARY),
             ("CRC32 clocks and controls", "results/cpu-node-pace/optimized-transfer/crc32.md")])
    d.rect(50, 163, 860, 230, PANEL)
    headers = [(69, 305, "Cohort"), (375, 65, "N"), (442, 95, "Max"),
               (543, 115, "Arith. mean"), (662, 117, "Geom. mean"), (786, 105, "Median")]
    for x, w, label in headers:
        d.text(label, x, 177, w, 15, TEAL, True)
    for i, (key, label) in enumerate([
        ("shared_core_two_primary", "+250 shared core, two primaries"),
        ("shared_core_three_distinct", "+250 shared core, with H.264"),
        ("mixed_cap_portfolio_six", "Mixed-cap portfolio, six programs"),
        ("mixed_cap_portfolio_seven", "Mixed-cap portfolio, with H.264"),
        ("archive_250_lut4_three_requests", "+250 archive, up to three requests"),
    ]):
        data = cohorts[key]
        y = 212 + 34 * i
        d.rect(69, y - 4, 821, 1, RULE)
        row = (label, str(data["programs"]), *(f"{data[k]:.4f}×"
               for k in ("maximum", "arithmetic_mean", "geometric_mean", "median")))
        for (x, w, _), value in zip(headers, row):
            d.text(value, x, y, w, 16)
    crc = speedups["separate_comparisons"]["crc32_over_original_stock"]
    d.text(f"CRC32 reached {crc['timing_adjusted_speedup']:.4f}× over original stock at +{crc['delta_lut4']} LUT4.",
           50, 407, 860, 19, GOLD, True)
    d.lines([f"Inferred time fell from {crc['stock_ms_at_median_mhz']:.4f} to {crc['selected_ms_at_median_mhz']:.4f} ms.",
             "The portfolio uses optimized stock for CRC32. Its optimized-baseline speedup is 1.5945×."],
            50, 437, 860, 15, 19)

    d.start("LIMITS AND NEXT MEASUREMENT", "Test the faster multiplier in the core",
            "Predeclared comparison against the verified dedicated-carry implementation",
            [("Next comparison and projections", CARRY),
             ("Isolated prototype check", "results/cpu-node-pace/hard-carry/booth/isolated.json")])
    d.card(50, 170, 420, 202, "Evidence to date",
           ["The radix-4 Booth prototype mapped",
            "to 87 standalone LUT4. RTL and mapped",
            "logic passed 4,145 functional cases.",
            "Integrated area and timing remain open."])
    d.card(490, 170, 420, 202, "Next matched comparison",
           ["Use the same +250 cap, optimized",
            "firmware, ten matched seeds and stock",
            "fallback. Measure program cycles and",
            "the routed median clock."])
    d.text("At modeled 13-cycle service, reaching 1.8× would require", 50, 396, 860, 19, bold=True)
    d.text("≥ 62.50 MHz on optimized EDN and ≥ 59.70 MHz on optimized matmult.",
           50, 425, 860, 20, TEAL, True)
    d.finish()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    font_dir = os.environ.get("DEJAVU_FONT_DIR")
    candidates = [
        Path("/usr/share/fonts/dejavu-sans-fonts"),
        Path("/usr/share/fonts/truetype/dejavu"),
    ]
    fonts = Path(font_dir) if font_dir else next(
        (p for p in candidates if (p / "DejaVuSans.ttf").is_file()), None
    )
    if fonts is None:
        parser.error("Install DejaVu Sans or set DEJAVU_FONT_DIR to its font directory.")
    pdfmetrics.registerFont(TTFont("Deja", str(fonts / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("DejaBold", str(fonts / "DejaVuSans-Bold.ttf")))
    render(args.output)


if __name__ == "__main__":
    main()
