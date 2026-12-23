# PREREG: does the verification loop make the work better? (2026-12-23)

**DRAFT, not frozen.** No model call has been made for this design. It freezes after the
pilot, at the commit that replaces this line with "FROZEN", on the owner's approval of the
main run. From then on an edit to `tasks.py`, `quality.py` or `candidates/`, or to
`build_arms.py` in the trigger probe, voids the run. Build from the freeze commit.

## Question

The trigger probe found a reminder that makes `iterative-verification` fire on important
work (59/80, up from 0/80). Firing costs money and time. Does the finished work contain
fewer mistakes for it? And does the skill do better than one plain sentence saying the same?

The second question matters because the sentence is much cheaper to load and to maintain.

## Why the skill's text changes here

Past its opening lines the current skill is about facts: evidence tiers, sources, fresh
dates. It has nothing specific for checking a script or a plan, so testing the reminder
with today's text would mostly test the reminder. Arm W adds a short general loop at the
top (`candidates/loop.md`) that follows the owner's principle: rounds, two in a row with
nothing serious, nitpicks don't count, a cap of five. Today's text plus the reminder is not
an arm, since nobody proposes shipping it for non-factual work; so a pass for W says
nothing about today's text.

## Arms

| Arm | Session start says | Skill text |
|---|---|---|
| A | nothing | today's |
| S | one sentence: check it, fix, check again (`candidates/plain.txt`) | today's |
| W | the reminder that passed, naming the skill | today's, with the loop on top |

Skill descriptions are hidden in all three, as in the owner's cloud sessions.

## Tasks

Ten jobs where Claude makes the thing itself, which the trigger probe never tested: five
scripts or code changes, and five documents, plans or calculations. Each says why it
matters. None asks for checking.

Hidden checks score the result, 6 to 8 a task, 71 in all. They run the finished script or
read the finished file; no model judges anything. Each follows from the prompt or the
files given. `test_quality.py` shows that a correct solution passes every check and that 24
plausible slips are caught.

6 runs a task, 60 an arm, 180 in all, on Opus.

## Pilot, then freeze

22 runs, never counted later:

- **A, twice per task.** If A misses under 10% of the checks, there is too little to
  improve and the test would be a waste: stop, and make the tasks harder. A missed check
  that turns out to be unfair to a reasonable reading of the task gets fixed. Both may use
  only A's results.
- **W, once on `merge` and `announce`.** Only for mechanics: the shell runs, files land where
  the scorer looks, the skill fires, and what a run costs. Its misses are not looked at.

Every change is recorded here before the freeze. If tasks change, A is piloted again.

## What is measured

- **Main number:** the share of checks missed, averaged over tasks so that each counts the
  same. A run that hits the turn or time limit is scored on what it left behind, because
  dropping it would favour the arm that runs out more. Runs the service broke are dropped.
- Also reported: runs with no miss at all, how often the skill fired, cost per run.
- Intervals resample tasks; p is the sign-flip test on the ten per-task differences.

## Pass criteria

A candidate (S or W) passes if all hold against A:

1. it misses at least 5 percentage points fewer checks;
2. the interval for that difference lies above 0;
3. p is at most 0.05;
4. a run costs at most 3 times as much as in A.

| Result | What ships |
|---|---|
| W passes, and the interval for W against S lies above 0 | the reminder and the loop text |
| both pass, W not clearly better than S | the plain sentence; the loop adds nothing we can detect |
| only S passes | the plain sentence |
| only W passes, not clearly better than S | nothing yet; W is promising, and needs more runs against S |
| neither passes | nothing |
| S is VOID | no decision between W and S; rerun S |

If the skill fired in under 60% of W's runs, a fail for W means "it did not fire here", not
"the loop does not help". It still does not ship.

Whatever ships also needs its own pull request, and the plain sentence would first need the
trigger probe's small-task check, which only the reminder has passed.

**VOID:** an arm with over 10% of runs errored (which includes the limits of 80 turns and 25
minutes), a missing task, or a partial run.

## What this can detect

Simulated with this scoring, ten tasks and six runs, criteria 1 to 3:

| A misses | chance to pass if misses are cut by two thirds | by half | by a third |
|---|---|---|---|
| 10% | 55% | 38% | 11% |
| 20% | 91% | 69% | 35% |
| 30% | 98% | 86% | 47% |

So a large improvement is likely to show and a modest one is likely to be missed. A fail
means "no large improvement shown", not "no improvement".

## Cost

Not measured; no earlier run used tools like this. A guess from trigger-probe prices is
USD 0.20 to 0.60 a run for A and up to three times that for W. The pilot replaces the guess.

| | Runs | List price, guess |
|---|---|---|
| Pilot | 22 | USD 5 to 15 |
| Main run | 180 | USD 55 to 160 |

Runs draw on the owner's plan, not an API key. An arm that hits its cap is VOID, so the main
run's cap is set from the pilot: 1.5 times 60 runs at A's cost per run for A, and three times
that for S and W. It goes to the owner with the request to start.

## Running it

From the repo root. `Q` is this directory and `OUT` an empty directory outside the repo. The
runner needs `bubblewrap` and `socat` to allow a shell.

```bash
run() {  # arm, output name, runs at once, cap in USD, extra flags
  local arm=$1 name=$2 at_once=$3 cap=$4; shift 4
  env -u CLAUDE_CODE_SYNC_SKILLS -u CLAUDE_CODE_SYNC_PLUGINS \
    claude plugin eval "$OUT/$arm/research-toolkit" --ablation none --model opus --scaffold \
    --keep-temp --no-publish --trust-plugin --concurrency $at_once --max-cost-usd $cap \
    --json "$OUT/$name.json" --output-dir "$OUT/full/$name" "$@" \
    --allow-tools Write Edit Bash --disallow-tools Agent TaskStop
}
python3 $Q/quality.py build . "$OUT"
# Pilot
run A pilot-A 4 15 --runs 2 &
for T in merge announce; do run W pilot-W-$T 1 5 --runs 1 --case $T & done; wait
python3 $Q/quality.py score A="$OUT/pilot-A.json"
# Main run, after the freeze, from a fresh build
run A A 2 $CAP & run S S 2 $((3 * CAP)) & run W W 2 $((3 * CAP)) & wait
python3 $Q/quality.py score A="$OUT/A.json" S="$OUT/S.json" W="$OUT/W.json"
```

## What this cannot show

- **Modest gains**, as above.
- **One round against two.** W uses two clean rounds. If W passes, a cheaper version that
  stops after one is worth its own test.
- **Mistakes no script can check**, such as poor judgement in a plan or a weak argument.
- **A half-applied `cleanup.sql`.** The checks can't see that the `sqlite3` shell carries on
  after an error, and the task doesn't say how the script is run.
- **Long sessions**, where the owner notices the problem most.
- **Independence.** One author wrote the tasks, the checks and both texts.
