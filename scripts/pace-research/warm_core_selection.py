"""Rank singleton instructions using only core measurements bought on earlier workloads."""

import json
import sys
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import replay_hardware_shortlist as archive

RESULTS = ROOT / "results/cpu-node-pace"


@dataclass(frozen=True)
class Estimate:
    formula: str
    identity: str
    saved_cycles: int
    retired: int
    delta: float | None


@dataclass(frozen=True)
class KnownCore:
    first_program: str
    delta: int
    clock: float


def choose(pool, history, stock, cap, allowance):
    stock_cycles = int(stock["cycles"])
    stock_clock = Fraction(stock["fmax_mhz"])

    def priority(candidate):
        known = history.get(candidate.formula)
        area = known.delta if known else candidate.delta
        clock = Fraction(str(known.clock)) if known else stock_clock
        remaining = stock_cycles - candidate.saved_cycles
        if remaining <= 0:
            raise ValueError("Cycle forecast must leave positive program cycles")
        projected = Fraction(stock_cycles, remaining) * min(1, clock / stock_clock)
        overshoot = max(0, area - cap) if area is not None else 0
        return overshoot, -projected, -candidate.retired, candidate.formula

    return sorted(pool, key=priority)[:allowance]


def campaign(pools, stock, cap, allowance, use_history, measure):
    history = {}
    results = {}
    for program in sorted(pools):
        pool = pools[program]
        known = {c.identity: history[c.formula].first_program for c in pool if c.formula in history}
        prefix = choose(pool, history if use_history else {}, stock[program], cap, allowance)
        opened = []
        for c in prefix:
            outcome = measure(program, c)
            opened.append(outcome)
            if outcome["verified"]:
                entry = KnownCore(program, outcome["lut_delta"], outcome["fmax_mhz"])
                previous = history.setdefault(c.formula, entry)
                if (entry.delta, entry.clock) != (previous.delta, previous.clock):
                    raise ValueError("Same singleton produced different area or median clock in this archive")
        winner = archive.best(opened, cap)
        results[program] = dict(known_before=known, attempts=[
            dict(candidate_id=o["candidate_id"], formula=o["formula"], core=o["build"],
                 status=archive.status(o, cap), lut_delta=o.get("lut_delta"),
                 program_cycles=o.get("cycles"), fmax_mhz=o.get("fmax_mhz"), speedup=o.get("speedup"))
            for o in opened], verified_best=winner["speedup"] if winner else 1.0,
            selected=winner["candidate_id"] if winner else None)
    return results


def main():
    path = RESULTS / "base217-cycle-first-shortlist.json"
    frozen = json.loads(path.read_text())
    inventory = archive.shortlist(archive.public_inventory())
    stock = {r["benchmark"]: r for r in archive.rows(ROOT / "hw/results/baseline.csv")}
    lookup = {(r["program"], r["formula"]): r
              for r in archive.rows(archive.RESULTS / "sweep-top10-placeable.csv")}
    pools, candidates = {}, {}
    for p, members in inventory.items():
        points = frozen["candidate_details_by_program"][p]
        assert points.keys() == {c.identity for c in members}
        pools[p] = []
        for c in members:
            row = points[c.identity]
            assert row["formula"] == c.formula and row["retired_saved"] == c.saved
            pools[p].append(Estimate(c.formula, c.identity, row["forecast_cycles_saved"], c.saved,
                                     row["predicted_lut_delta"]))
            candidates[c.identity] = c

    def measure(p, estimate):
        return archive.open_build(candidates[estimate.identity], lookup[p, estimate.formula], stock)

    decisions = {p: [] for p in sorted(pools)}
    totals = []
    for cap in archive.CAPS:
        for n in (1, 3):
            control = campaign(pools, stock, cap, n, False, measure)
            warm = campaign(pools, stock, cap, n, True, measure)
            improved = regressed = changed = known_members = hits = 0
            for p in decisions:
                before, after = control[p], warm[p]
                expected, = (r["cycle_first"] for r in frozen["decisions_by_program"][p]
                             if r["cap"] == cap and r["allowance"] == n)
                old = [a["candidate_id"] for a in before["attempts"]]
                new = [a["candidate_id"] for a in after["attempts"]]
                assert old == [a["candidate_id"] for a in expected["attempts"]]
                assert before["verified_best"] == expected["score"] and before["selected"] == expected["winner"]
                changed += old != new
                improved += after["verified_best"] > before["verified_best"]
                regressed += after["verified_best"] < before["verified_best"]
                known_members += len(after["known_before"])
                hits += sum(i in after["known_before"] for i in new)
                decisions[p].append(dict(cap=cap, allowance=n, cold=before, warm=after))
            totals.append(dict(cap=cap, allowance=n, programs=len(pools), changed_prefixes=changed,
                               improved=improved, regressed=regressed, known_members=known_members,
                               warm_attempts_reusing_a_core=hits))
    return dict(configuration=archive.CONFIG, protocol="warm-core-protocol.md",
                prior_sha256=archive.digest(path.read_bytes()), decisions_by_program=decisions, totals=totals)


if __name__ == "__main__":
    print(json.dumps(main(), indent=2, allow_nan=False))
