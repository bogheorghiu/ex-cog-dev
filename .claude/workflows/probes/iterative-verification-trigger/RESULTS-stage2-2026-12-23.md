# Stage 2 results: the reminder passes, the new description does not (2026-12-23)

Same frozen design and arms as stage 1 (sha256 `bf0cbbf6...a8c406b`), Claude Code 2.1.356.
300 runs, no errors, not partial, not VOID. Raw results are in `results/`; a recount
without `skilltest` gives the same numbers.

| Prompts | V: today | N: new description | H: today, hidden | R: hidden + reminder |
|---|---|---|---|---|
| important non-factual work | 0/80 | **15/80** | 0/80 | **59/80** |
| factual claims | 20/20 | 18/20 | 13/20 | 15/20 |
| names the skill | 5/5 | 5/5 | 5/5 | 5/5 |
| sibling's job, or throwaway | 0/15 | 0/15 | 0/15 | 0/15 |
| small tasks | 0/30 | 0/30 | 0/30 | 0/30 |

## Decision, by the criteria fixed in the PREREG

- **N: does not ship.** It fires on 19% against a bar of 60%, and the rise over V is not
  significant (p = 0.125). It fired on 4 of 16 prompts.
- **R: passes all seven conditions.** It fires on 74% (interval 54% to 91%), p < 0.001
  against H, with no firing on small tasks or traps.

Reading, by the PREREG table ("R only"): **models need a cue; wording alone is not enough.**

R's pass covers this text, delivered by a SessionStart hook, with descriptions hidden. A
rules file, and sessions where descriptions are visible, are untested.

## Read afterwards, not decided in advance

- R is uneven. It fired 5/5 on ten prompts and at most 1/5 on four: P06 (a DELETE on
  production), P14 (closing a ticket), P15 (a grant submission) and P16 (a public bucket).
  All four are important, so "a single command settles it" may be too easy a way out. That
  is a guess. The silent replies read (P06, P14, P15) were direct answers, not errors or
  requests for more input.
- **No sign yet that firing improves the answer.** On P05 and P13, a run where the skill
  fired (R) and a silent one (N) found the same main problems and gave near-identical fixes.
  In R's fired runs the only other tool calls were 18 Grep and 18 Glob, and no second round
  of checking shows. The runs had no shell, web or subagents, so this is weak evidence
  either way: two pairs, read by the session that wrote the design.

## Before this reaches anyone else

A functional test should show the skill improves the final result, with real tools
available, and including work Claude itself has just finished. Firing costs more: in R, a
run on these prompts cost USD 0.144 when the skill fired and 0.064 when it didn't.

## Cost

USD 34.16 at list price (N 17.74, R 16.42), plus USD 0.54 preflight. About 14 minutes.
