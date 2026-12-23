#!/usr/bin/env python3
"""Build and score the quality probe. Makes no model calls.

    python3 quality.py build <repo_root> <empty_out_dir> [--runs N]
    python3 quality.py score A=a.json [S=s.json W=w.json]

`score` reads the finished workspaces, so the runs need --keep-temp. PREREG-*.md says
what each arm is for and what the numbers decide.
"""

import json
import random
import re
import shlex
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path[:0] = [str(HERE), str(HERE.parent / "iterative-verification-trigger"),
                str(REPO / "makers-toolkit/skills/skill-activation-testing/scripts")]
import build_arms  # noqa: E402
import skilltest  # noqa: E402
from tasks import TASKS  # noqa: E402

TOOLS = ["Read", "Glob", "Grep", "Skill"]
SKILL = f"skills/{build_arms.TARGET}/SKILL.md"
ANCHOR = "## Core Principle\n"
MAX_ERROR_RATE = 0.1
# Unfinished work is still work: only runs the service broke are left out of the score.
RAN_OUT = re.compile(r"max.?turns|turn (cap|limit)|^timed out after \d+s", re.I)


def scaffold(files):
    lines = ["#!/bin/bash", "set -euo pipefail"]
    for name, text in files.items():
        lines += [f"mkdir -p {shlex.quote(str(Path(name).parent))}", f"printf %s {shlex.quote(text)} > {shlex.quote(name)}"]
    return "\n".join(lines) + "\n"


def case_yaml(name, prompt, runs):
    q = json.dumps
    return "\n".join([
        'schema_version: "1.1"', f"name: {q(name)}", f"runs: {runs}",
        "context:", "  scaffold_script: setup.sh",
        "execution:", "  max_turns: 80", "  timeout_seconds: 1500",
        f"  allowed_tools: {q(TOOLS)}", f"  prompt: {q(prompt)}",
        "graders:", "  - name: fired", "    type: tool_used", "    tool: Skill",
        f"    input_match: {q(skilltest.skill_match(build_arms.TARGET))}"]) + "\n"


def build(repo, out, runs=6):
    out = Path(out).resolve()
    built = build_arms.build(repo, out / "source")
    arms = {k: out / k / "research-toolkit" for k in "ASW"}
    for label, source in (("A", "H"), ("S", "R"), ("W", "R")):
        shutil.copytree(built[source], arms[label])
    shutil.rmtree(out / "source")
    shutil.copy(HERE / "candidates/plain.txt", arms["S"] / "hooks/cue.txt")
    skill = arms["W"] / SKILL
    text = skill.read_text(encoding="utf-8")
    if text.count(ANCHOR) != 1:
        raise ValueError(f"{skill}: expected one {ANCHOR.strip()!r}")
    skill.write_text(text.replace(ANCHOR, (HERE / "candidates/loop.md").read_text(encoding="utf-8") + ANCHOR), encoding="utf-8")
    for arm in arms.values():
        for name, (_, files, prompt) in TASKS.items():
            case = arm / "evals" / name
            case.mkdir(parents=True)
            (case / "case.yaml").write_text(case_yaml(name, prompt, runs), encoding="utf-8")
            (case / "setup.sh").write_text(scaffold(files), encoding="utf-8")
    return arms


def check(task, workspace):
    """Check a copy: the checks run Claude's code, and the kept workspace is the evidence."""
    with tempfile.TemporaryDirectory(dir=Path.home()) as t:
        copy = Path(t) / "ws"
        shutil.copytree(workspace, copy, symlinks=True)
        return TASKS[task][0](copy)


def score_arm(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    tasks, errors, total, scored, fired, clean, cost, failed = {}, [], 0, 0, 0, 0, 0.0, {}
    for case in data["cases"]:
        missed = seen = 0
        for run in case["arms"]["with"]:
            total += 1
            cost += run["costUsd"] or 0
            if run["error"]:
                errors.append(f"{case['name']}: {run['error']}")
                if not RAN_OUT.search(str(run["error"])):
                    continue
            scored += 1
            got = check(case["name"], Path(run["tracePath"]).parents[1] / "home/cwd")
            bad = [k for k, ok in got.items() if not ok]
            missed, seen = missed + len(bad), seen + len(got)
            clean += not bad
            fired += any(g["passed"] for g in run["graders"] if g["name"] == "fired")
            for k in bad:
                failed[f"{case['name']}.{k}"] = failed.get(f"{case['name']}.{k}", 0) + 1
        tasks[case["name"]] = (missed, seen)
    void = [w for w, bad in (("partial", data["partial"]), ("too many errors", len(errors) > MAX_ERROR_RATE * total),
                             ("a task is missing", any(not tasks.get(t, (0, 0))[1] for t in TASKS))) if bad]
    return {"tasks": tasks, "errors": errors, "runs": total, "scored": scored, "fired": fired, "clean": clean, "cost": cost, "failed": failed, "void": void}


def rate(tasks):
    """Every task counts the same, whatever its number of checks."""
    return sum(m / n for m, n in tasks.values() if n) / max(1, sum(1 for _, n in tasks.values() if n))


def compare(base, cand):
    """Share of checks missed, base minus cand: above 0 means cand is better."""
    ids = [t for t in TASKS if base[t][1] and cand[t][1]]
    deltas = [base[t][0] / base[t][1] - cand[t][0] / cand[t][1] for t in ids]
    rng = random.Random(0)
    means = sorted(sum(rng.choices(deltas, k=len(deltas))) / len(deltas) for _ in range(10000))
    return {"diff": sum(deltas) / len(deltas), "lo": means[250], "hi": means[9749], "p": skilltest.sign_flip_p(deltas, rng)}


def main(argv):
    if argv[:1] == ["build"] and len(argv) in (3, 5):
        for k, v in build(argv[1], argv[2], int(argv[4]) if len(argv) == 5 else 6).items():
            print(k, v)
        return
    if argv[:1] != ["score"] or len(argv) < 2:
        sys.exit(__doc__)
    arms = {a.split("=", 1)[0]: score_arm(a.split("=", 1)[1]) for a in argv[1:]}
    for k, a in arms.items():
        ok = a["scored"]
        print(f"{k}: missed {rate(a['tasks']):.1%} of checks; no miss in {a['clean']}/{ok} runs; skill fired {a['fired']}/{ok}; "
              f"USD {a['cost']:.2f} ({a['cost'] / max(1, a['runs']):.2f} a run); errors {len(a['errors'])}/{a['runs']}")
        print("   by task:", ", ".join(f"{t} {m}/{n}" for t, (m, n) in a["tasks"].items()))
        print("   missed:", ", ".join(f"{c} x{n}" for c, n in sorted(a["failed"].items(), key=lambda x: -x[1])) or "none")
        for x in a["errors"] + [f"VOID: {v}" for v in a["void"]]:
            print("  ", x)
    for b, c in (("A", "S"), ("A", "W"), ("S", "W")):
        if b in arms and c in arms and not arms[b]["void"] and not arms[c]["void"]:
            r = compare(arms[b]["tasks"], arms[c]["tasks"])
            print(f"{c} against {b}: {r['diff']:+.1%} fewer missed [{r['lo']:+.1%}, {r['hi']:+.1%}], p={r['p']:.3f}, "
                  f"cost x{(arms[c]['cost'] / arms[c]['runs']) / (arms[b]['cost'] / arms[b]['runs']):.2f}")


if __name__ == "__main__":
    main(sys.argv[1:])
