# Advisor review, checkpoint 2b: precision lane J4 score (claude/precision-6in 4e2562e)

Checked 2026-12-09. The advisor reran the lane's scorer on the GPU run's 24 Blender houses (`gpu-results` ccb1c2f, `rj-e72a46/j4.zip`),
recounted the result with separate code, and ran 12 houses on seeds the lane never used.

## Verdict

**The reported numbers are real and reproduce, and they are a fail against the gate (74% within 6 in, target 95%).
The scoring arithmetic is honest. The test set-up is not a holdout and the fit starts from the answer key, so the 74% is an upper
bound on what a real roof would get.**

## Reproduction

| | Reported | Advisor rerun, J4 Blender, 24 houses | Advisor, unseen seeds 100 to 111, numpy sensors |
|---|---|---|---|
| Lines within 6 in | 74.3% | 74.3% (300 lines, 0 missing, 0 failed houses) | 73.6% (148 lines, 2 missing) |
| 95th percentile of error | 0.67 m | 0.666 m (26.2 in) | 0.69 m (27.2 in) |
| "Claimed within 6 in" that really are | 89% | 89.2% (124 of 139) | 82.0% (50 of 61) |
| Errors inside the printed 95% range | | 84.3% | 75.7% |
| Plan dimensions within 6 in | | 56.9% | 61.1% |
| Area error, 95th percentile | | 4.7% | 7.9% |
| Pitch error, 95th percentile | | 2.2 deg | 1.3 deg |

Per line type on J4: eave 72%, rake 76%, ridge 65%, valley 75%, hip 100% (16 lines). By house kind: L 52%, gable 64%, office-like 76%, T 82%, hip 100%.

## Is the scoring honest?

- **Arithmetic: yes.** My own recount of the per-line rows gives the same 74.3%, 0.666 m and 89.2%. Missing lines are reported separately
  and there were none on J4.
- **Same code for both house sets: yes.** `gate.run_house` (numpy) and `gate.run_dir` (Blender) call the same `pipeline.measure` with the same
  defaults, the same `perturbed_init` seed and the same `summarize`. Small gaps: `run_dir` has no tape option, and its area sigma defaults to 0.
- **Holdout: no.** The 24 Blender houses are the same 24 houses as the numpy development set: geometry identical for 24 of 24 seeds (checked line by
  line against `synth.random_house`). `SIGMA_SYS_M` and the provisional calibration factor were set from these answer keys. Only the renderer is new.
  My unseen seeds give 73.6%, so the method is **not overfitted** to the 24; but the printed ranges are worse on unseen seeds (82% and 76% against 89% and 84%).
- **Answer-key leakage: yes, by design, and stated in the spec.** The fit starts from the truth moved by 0.30 m per edge, 0.15 m eave height,
  0.03 slope and 2 degrees; the topology (which wings, gable or hip) and the list of hidden lines are taken from the truth; lines are matched by the
  truth's ids. No real roof gives a start that good. The houses have no trees, chimneys, gutters or stepped walls.

## Two things the summary hides

- **"Calibrated to 89%" is not a coverage figure.** 89.2% is the share of lines *claimed* within 6 in that really are. The printed 95% range covers 84.3%.
- **No single multiplier fixes it.** Multiplying every sigma by 2 gives 90% coverage, by 4.9 gives 92%, by 10 gives 94%; 95% needs about 18.
  The misses are gross errors with small sigmas: seed 4 (L house) has a rake 4.07 m off with sigma 0.022 m and an eave 3.77 m off with sigma 0.044 m.
  That is why `kFor95` is not finite or is in the thousands for eave, ridge and rake (one rake also has a NaN sigma). These are wrong edges picked
  with confidence, not noise. They need a detector (for example chi-square per line, or a disagreement test between the image edge and the DSM edge), not a scale factor.

## Verdict on the 6-inch goal from this evidence

Not met, and not close: 1 line in 4 misses 6 in even with a near-truth start and clean synthetic houses. This agrees with checkpoint 2:
±6 in on every line is not reachable without a tape.

## Asked of the precision lane

1. Report on unseen seeds (for example 100 upward) and keep seeds 0 to 23 for development only.
2. Add a run that starts from what a real job has (state footprint and a raw DSM plane fit, topology not given).
3. Report coverage (84%) and the claim share (89%) as two separate numbers.
4. Flag gross misfits per line instead of scaling sigma; show how many of the 26% misses the flag catches.
5. Commit the J4 `gate.json` summary so the reported numbers have a file behind them (none is in 4e2562e).
