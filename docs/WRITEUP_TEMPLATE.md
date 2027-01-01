# Write-up template (blog post or README section)

Fill every `<...>` with real numbers from your `BENCHMARK.md`. Delete sections you cannot back with evidence.

## Title
"Can you trust an LLM judge? Building and benchmarking EvalForge"

## 1. The problem (3-4 sentences)
AI training data and evaluations are scored by humans and LLM judges. Nobody measures whether the scores can be trusted, or whether the people (and models) doing the scoring are consistent, fair and honest.

## 2. What I built (one paragraph plus the architecture diagram from the README)

## 3. The decisions that mattered
- **Blind labeling.** Human labelers never see the judge's score or the author: it would anchor them.
- **Median consensus for scorer reliability.** With the mean, one bad scorer drags the consensus toward themselves; an early version of the outlier rule missed a planted bad scorer for exactly this reason.
- **Bootstrap confidence intervals** on every benchmark metric, because n=<N> items gives wide intervals and a bare number would overclaim.
- **Grading outside the sandbox.** Submitted code runs in a locked-down container; output is compared outside it, so the code cannot tamper with the grader.
- **Fairness audit for the AI-text heuristics.** Detectors are weak and can be biased against some writers, so the platform measures that instead of assuming it.

## 4. Results (from BENCHMARK.md)
- Items: <N>, labeled by <1 or 2> people; human agreement alpha = <x>
- Judge model: <name>. MAE <x> (95% CI <a>-<b>); Spearman <x> (95% CI <a>-<b>); weighted kappa <x>
- Where it is weaker: <the band or task type from the bands table>

## 5. Where the judge failed
Two concrete examples from "Largest disagreements": what the answer said, what you scored, what the judge scored, and your best explanation.

## 6. What I would not claim
Accuracy beyond these tasks, this rubric, this model version, these labels. List any limitation you hit.

## 7. What I would do next
<Your honest list: a canary set for drift, a second labeler, multi-judge ensembles, row-level security, gVisor for the sandbox.>
