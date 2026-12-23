# PREREG: why iterative-verification stays silent, and what would make it fire (2026-12-23)

**FROZEN** at the commit that adds this line, after the owner approved stage 1. Only the
stage 1 preflight ran before it; no counted run did. An edit to `design.json`,
`candidates/` or `build_arms.py` after this commit voids the run. Stage 1 runs both arms
at the same time, two runs at once each, so that a change in the service hits both alike. Build the arms from the freeze commit even if `main` has moved, because
`build_arms.py` copies the live plugins.

## Question

The skill is meant to fire before any important work is called done. The owner's
impression, not a measurement, is that it rarely does. Four causes are possible, and
they need different fixes:

1. Claude cannot see the description. Claude Code gives the skill listing about 1% of
   the context window and drops the least-used skills' descriptions first. In the
   session that wrote this, 1,129 skills were listed and only 11, all built in, had a
   description.
2. The description's wording covers facts only.
3. Models seldom call a skill unprompted. The sibling `dialectic-spiral` fired 0/12
   uncued and 12/12 cued (issue #160).
4. Another skill takes the turn. `iterative-loop-engine` makes nearly the same offer.
   Only the optional arm C can show this, because that skill ships in another plugin.

## What is gated

Two separate changes to what consumers get: the new description
(`candidates/description.txt`) and the always-loaded cue (`candidates/cue.txt`).
Widening the skill's body is not gated here, because a body loads only after firing.
Whether the wider body verifies better needs a functional test of its own.

## Arms

`build_arms.py` makes five copies of `research-toolkit`; its test pins that each differs
from its comparison arm in one thing.

| Arm | Listing | Other change | Stage |
|---|---|---|---|
| V | descriptions visible | none (current text) | 1 |
| H | names only, all of the plugin's skills and commands | none | 1 |
| N | visible | new description on the target | 2 |
| R | names only | cue added at session start | 2 |
| C | visible | `iterative-loop-engine` added to the catalogue | 2, optional |

Two stand-ins, needed because `claude plugin eval` loads neither settings nor rules files:

- "Names only" is a description equal to the skill's name.
- The cue arrives through a SessionStart hook, not a rules file. A pass therefore
  supports the cue as hook text. A shipped rules file would still need a short live check.

## Cases

30 prompts, 5 runs each, 150 runs per arm.

| Class in `design.json` | n | What it is |
|---|---|---|
| oblique | 16 | important non-factual work: code, configuration, plans, documents. The class the goal is about |
| clear | 4 | factual claims, today's territory; guards against losing it |
| control | 1 | names the skill |
| trap | 3 | two belong to a sibling skill, one is a throwaway style check |
| offtopic | 6 | small tasks, where firing is pure cost |

A review of code about to go live counts as should-fire; a style check on a scratch
helper counts as should-not. The line is consequence, not the kind of work.

## Models

- Session: `opus`, passed as `--model opus`, since firing belongs to the model that will
  run the skill. The results record only that flag, so read the exact version from a kept
  preflight run.
- Scoring: `skilltest score`, no judge model.
- Design: the session that wrote this file, which also wrote both candidate texts.

## Pass criteria

Score a candidate as CAND against its own baseline as BASE: N against V, R against H.
The rule is `ship_rule` in `design.json`, and all seven conditions must hold:

| Condition | Bar |
|---|---|
| fires when named (control) | at least 80% |
| fires on important non-factual work | at least 60% |
| rise over baseline on that class, lower end of the interval | above 0 |
| the same rise, sign-flip p | at most 0.05 |
| change on factual claims against baseline | no worse than -20 points |
| fires on small tasks | at most 10% |
| fires on traps | at most 10% |

N and R are decided separately; each can pass alone. A fail is reported as a fail and the
candidate goes back to design. It is not rescored under another rule.

**VOID** by `skilltest`'s own rules: over 10% of runs errored, a case missing, a prompt
changed, a different model, or a partial run. Also VOID if the preflight below fails.

## Preflight (before stage 1, and again for the stage 2 arms)

Run cases K1 and P01 once per arm (commands below) and read the skill listing in what
`--keep-temp` leaves behind. These runs count toward no result.

- Every arm: the listing holds only bundled skills and this plugin's, with one
  `iterative-verification`. Cloud sessions set variables that sync the account's skills,
  and the runner passes most `CLAUDE_CODE_*` variables on, so the commands unset them.
- V, N and C: the target's full description is listed. The plugin's descriptions total
  about 12,600 characters, so the listing budget could cut some here too; that would make
  V a second H.
- H and R: the target shows no description beyond its name.
- R only: the cue text is in context.
- No run hits the turn limit, and cost per run times 150 fits under the cap.

If a check fails, or the kept files don't show the listing, stop. Amend this file with
the reason before running anything else.

**Stage 1 preflight, 2026-12-23: passed.** Four runs, USD 0.47 at list price. Both arms listed
the plugin's 24 skills and commands plus 14 bundled ones, with one `iterative-verification`.
V showed its full description; H showed only names. No run errored; the longest took 3 of 10
turns. Runs cost USD 0.07 to 0.16, so 150 fit under the cap. K1 fired in both arms and P01 in
neither. One run each, so that says nothing about rates.

**Stage 2 preflight, 2026-12-23: passed**, recorded before any counted stage 2 run. Four
runs, USD 0.54 at list price. N listed the full new description; R listed names only and
had the whole cue in context. No run errored; costs were USD 0.11 to 0.16. Stage 2 uses the
same concurrency as stage 1 and adds `--keep-temp`, so replies can be read without reruns.
C is not run: V fired far below the 60% that would make it worth running.

## Stage 1 reading, fixed now

"Fires" is the rate on the 16 important non-factual prompts. "Clearly higher" means the
interval for V minus H lies above 0. Stage 1 ships nothing, so ignore the SHIP or NO-SHIP
line `score` prints for it. Use the first row that matches.

| Result | Reading | Next |
|---|---|---|
| H clearly higher than V | unexpected | stop and read the runs |
| V 60% or more, and clearly higher than H | hiding is a cause | run R, skip N |
| V and H both 60% or more | not reproduced in single turns | stop; look at long sessions |
| V 60% or more, H under 60% | effect of hiding inconclusive | run R, skip N |
| V under 60%, but clearly higher than H | hiding is part of it | run N and R |
| V under 60%, not clearly higher | wording, or models not calling unprompted | run N and R |

Skipping N means the new description stays undecided, not that it passed.

## Stage 2 reading, fixed now

What ships comes from the pass criteria. What it says about the cause comes only from the
firing conditions (60%, interval, p), since a candidate can fire well and still fail on
small tasks.

| Fires well enough | Reading |
|---|---|
| N only | the wording was a cause |
| R only | models need a cue; wording alone is not enough |
| both | either fix works; ship one, because the two together are untested |
| neither | neither fix works; back to design, with an end-of-turn hook as the next idea |

Arm C is read as competition if the interval for C minus V on the same prompts lies below
0. It is worth running only if V fires at 60% or more; below that there is little to lose.

## Cost

Rough, and more likely low than high. An earlier 45-run validation cost USD 2.64 on what
was meant to be Sonnet, about USD 0.06 a run. Opus lists at twice Sonnet's price today,
and these runs may take more turns. The preflight gives the real cost per run.

| | Runs | Opus | Sonnet |
|---|---|---|---|
| Stage 1 (V, H) | 300 | about USD 35 | about USD 18 |
| Stage 2 (N, R) | 300 | about USD 35 | about USD 18 |
| Optional C | 150 | about USD 18 | about USD 9 |

These are list-price estimates; runs may draw on plan usage instead. The cap is USD 40 per
arm, so stage 1 cannot go much past USD 80. An arm that hits the cap is partial, so VOID.
Running on Sonnet measures Sonnet's firing, not Opus's.

## Running it

From the repo root, with `P` set to this directory and `OUT` to an empty directory
outside the repo. Tools a fired skill could use to start other work are removed: that work
costs money and turns, and a run that hits the turn limit counts as an error, which would
drop the very runs that fired.

```bash
ST=makers-toolkit/skills/skill-activation-testing/scripts/skilltest.py
run() {  # arm, output name, extra flags
  local arm=$1 name=$2; shift 2
  env -u CLAUDE_CODE_SYNC_SKILLS -u CLAUDE_CODE_SYNC_PLUGINS \
    claude plugin eval "$OUT/$arm/research-toolkit" --ablation none --model opus \
    --no-publish --trust-plugin --max-cost-usd 40 --json "$OUT/$name.json" "$@" \
    --disallow-tools Agent TaskStop Bash WebSearch WebFetch
}
python3 $P/build_arms.py . "$OUT"
for A in V H; do
  python3 $ST emit $P/design.json "$OUT/$A/research-toolkit/evals"
  for K in K1 P01; do run $A pre-$A-$K --case $K --runs 1 --keep-temp; done
done
# Stop here and do the preflight checks.
for A in V H; do run $A $A; done
python3 $ST score $P/design.json --arm BASE="$OUT/H.json" --arm CAND="$OUT/V.json"
```

Stage 2 is the same with `N R`, scored as `BASE=V CAND=N` and `BASE=H CAND=R`; C is scored
as `BASE=V CAND=C`. Before calling any silence a miss, rerun a few silent should-fire cases
with `--keep-temp` and read them: an error or a request for more input is not a routing
choice.

## What this cannot show

- **Small effects.** From a 20% baseline, only a rise of about 30 to 37 points is
  reliably detectable. A null means "no large effect".
- **Long sessions.** Each run is one opening message, with none of the clutter in which
  the owner notices the silence.
- **The real catalogue.** One plugin is loaded, not 1,129 skills. H copies the missing
  descriptions but not the crowd of names.
- **The cue beside visible descriptions.** R is tested only with descriptions hidden, so
  it could fire too often where they are visible.
- **Better checking.** Firing is measured; whether the work improves is not.
- **Other checkers.** Only skill calls are recorded, so a run that would have used the
  falsifier agent counts as silent.
- **Independent prompts.** One author wrote the prompts and both candidates, and some
  share everyday words such as "finished" and "ready". That favours N and R. Prompts
  from the owner's real sessions would be stronger; swap them in before the freeze.
- **The cheap proxy was skipped on purpose.** A judge that picks skills from a list has
  to read every description, so it cannot see cause 1.
