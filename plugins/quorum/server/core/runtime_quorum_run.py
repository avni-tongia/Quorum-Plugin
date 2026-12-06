"""Checkpoints and results for a Quorum experiment. Standard library only.

Written into the experiment folder by Quorum. Your experiment code decides what
to run and how to score one sample; this file saves every sample as it happens,
skips what is already saved after a restart, and builds results/results.json.

    run = Run(smoke=False)
    if not run.done("GSM8K", "baseline", "q17", seed=0):
        run.record("GSM8K", "baseline", "q17", score=1, seed=0, compute={"tokens": 512}, raw={"answer": "42"})
    run.skip("optional_arm", "no kernel for this GPU")
    run.finish()
"""

import json
import math
import os
import platform
import random
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _mean(values):
    return sum(values) / len(values)


def _interval(values, rounds=2000):
    """95% bootstrap interval of the mean, resampling items. Same data, same interval."""
    if len(values) < 2:
        return None, None
    rng = random.Random(0)
    means = sorted(_mean(rng.choices(values, k=len(values))) for _ in range(rounds))
    return means[int(0.025 * rounds)], means[int(0.975 * rounds) - 1]


class Run:
    def __init__(self, root=None, smoke=False):
        self.root = Path(root) if root else HERE
        self.template = json.loads((self.root / "results_template.json").read_text())
        self.out = self.root / ("results_smoke" if smoke else "results")  # trial runs never mix with real ones
        self.out.mkdir(parents=True, exist_ok=True)
        self.path = self.out / "checkpoint.jsonl"
        self.benchmarks = {c["benchmark"] for c in self.template["cells"]}
        self.conditions = {c["condition"] for c in self.template["cells"]}
        self.rows, self.skipped = {}, {}
        if self.path.exists():
            text = self.path.read_text()
            for line in text.splitlines():
                try:
                    self._take(json.loads(line))
                except (ValueError, KeyError):
                    pass  # a line cut off by a crash is simply run again
            if text and not text.endswith("\n"):
                with open(self.path, "a") as f:
                    f.write("\n")
        print(f"[quorum] {len(self.rows)} samples already saved in {self.path}")

    def _take(self, row):
        if "skip" in row:
            self.skipped[(row["benchmark"], row["skip"])] = row["reason"]
        else:
            self.rows[(row["benchmark"], row["condition"], str(row["item"]), row["seed"])] = row

    def _save(self, row):
        with open(self.path, "a") as f:
            f.write(json.dumps(row) + "\n")
            f.flush()
            os.fsync(f.fileno())
        self._take(row)

    def _check(self, benchmark, condition):
        if condition not in self.conditions or (benchmark is not None and benchmark not in self.benchmarks):
            raise ValueError(f"'{benchmark}' x '{condition}' is not in the approved plan. Conditions: {sorted(self.conditions)}")

    def done(self, benchmark, condition, item, seed=0):
        return (benchmark, condition, str(item), seed) in self.rows

    def record(self, benchmark, condition, item, score, seed=0, compute=None, raw=None):
        """One scored sample. `raw` (outputs before grading) is kept so grading can be redone."""
        self._check(benchmark, condition)
        score = float(score)
        if not math.isfinite(score):
            raise ValueError("score must be a finite number")
        self._save({"benchmark": benchmark, "condition": condition, "item": str(item), "seed": seed, "score": score,
                    "compute": compute or {}, "raw": raw, "at": time.strftime("%Y-%m-%dT%H:%M:%S")})

    def skip(self, condition, reason, benchmark=None):
        """Say why something in the plan could not be run, instead of leaving a silent hole."""
        self._check(benchmark, condition)
        for b in [benchmark] if benchmark else sorted(self.benchmarks):
            if self.skipped.get((b, condition)) != reason:
                self._save({"benchmark": b, "skip": condition, "reason": reason})

    def _per_item(self, benchmark, condition):
        items = {}
        for (b, c, item, _), row in self.rows.items():
            if (b, c) == (benchmark, condition):
                items.setdefault(item, []).append(row["score"])
        return {k: _mean(v) for k, v in items.items()}

    def finish(self, deviations=(), notes=""):
        result = json.loads(json.dumps(self.template))
        for cell in result["cells"]:
            b, c = cell["benchmark"], cell["condition"]
            rows = [r for k, r in self.rows.items() if k[:2] == (b, c)]
            if not rows:
                cell["not_run_reason"] = self.skipped.get((b, c)) or "no samples recorded"
                continue
            items = list(self._per_item(b, c).values())
            cell["value"] = _mean(items)
            cell["ci_low"], cell["ci_high"] = _interval(items)
            cell["n"] = len(items)
            cell["seeds"] = sorted({r["seed"] for r in rows})
            for key in cell.get("compute", {}):
                found = [r["compute"][key] for r in rows if isinstance(r["compute"].get(key), (int, float))]
                cell["compute"][key] = _mean(found) if found else None
        for comp in result.get("comparisons", []):
            a, b = self._per_item(comp["benchmark"], comp["a"]), self._per_item(comp["benchmark"], comp["b"])
            shared = sorted(set(a) & set(b))
            if shared:
                diffs = [a[k] - b[k] for k in shared]
                comp["effect"] = _mean(diffs)
                comp["ci_low"], comp["ci_high"] = _interval(diffs)
        result["deviations_from_plan"] = list(deviations)
        result["environment"] = {"hardware": platform.machine(), "software": f"Python {platform.python_version()}",
                                 "date": time.strftime("%Y-%m-%d"), "git_commit": ""}
        result["notes"] = ("Values are means of per-item scores (fractions when scores are 0 or 1), seeds averaged within an item; "
                           "intervals are 95% bootstrap over items; comparison effects are paired differences over shared items. " + notes).strip()
        path = self.out / "results.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(result, indent=1))
        tmp.replace(path)
        filled = sum(1 for c in result["cells"] if c["value"] is not None)
        print(f"[quorum] {filled} of {len(result['cells'])} planned cells filled -> {path}")
        return path
