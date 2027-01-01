# Interview notes: EvalForge

**Be upfront that you built this with an AI coding assistant.** Interviewers ask, and the honest answer is a strength if you can back it up:
you chose the project, ran and debugged everything locally, and you understand each part. Before any interview, read every file you will mention,
run the test suite, and break something on purpose to see the tests fail. Only say what you have personally checked.

## 30-second pitch
"EvalForge is an open-source platform for evaluating AI outputs. It runs an LLM judge, calibrates it against human labels with confidence intervals, measures agreement between human scorers, detects judge drift and fraud, and grades code in a Docker sandbox. I built it because AI data quality decides whether models are trustworthy, and it is rarely measured."

## Decisions I can defend
1. **Modular monolith** (FastAPI + Postgres + Celery): one deployable, clear module boundaries, simple to test. Microservices would add operational cost with no benefit at this size.
2. **Application-level tenant isolation**: every query is scoped by `org_id` and covered by tests that try cross-tenant access. (StockPilot, my other project, uses Postgres row-level security; here I chose simplicity and testability. Row-level security is the stronger defense and the next step.)
3. **Idempotent workers**: an evaluation is claimed with an atomic `UPDATE ... WHERE status='pending'`, so a retried queue message cannot run the judge twice.
4. **Validate model output strictly, retry with error feedback, trace every call.** LLMs return malformed JSON; the system expects that.
5. **Statistics validated against published values** (Krippendorff's worked example 0.743 / 0.849; the textbook Cohen's kappa 0.4) rather than trusted by eye.
6. **Tests that can fail.** The suite includes checks that were validated by deliberately breaking the code (for example removing the form reset in the labeling UI) and confirming a test goes red. Do this yourself once on one file, then you can say so truthfully.

## Weaknesses I should volunteer
- **Drift detection compares score distributions of different items.** If the item mix changes, the mean changes without the judge changing. A fixed canary set re-scored periodically is the clean fix.
- **AI-text detection is weak.** Only assistant boilerplate reaches "likely"; everything else is a review signal. That is why the fairness audit exists.
- **Docker containers share the host kernel.** Fine for a portfolio and trusted users; public hostile traffic needs gVisor or a VM.
- **Benchmark quality is label quality.** A single labeler measures their own taste; I report that as a caveat.
- **Synthetic demo data** shows the product, not real results. Real results are in BENCHMARK.md.
- Tests run on SQLite, production on Postgres; a CI job against Postgres would close that gap.

## Questions to expect
- *How do you know the judge is good?* Blind human labels, confidence intervals, and a list of failures. Not a single accuracy number.
- *What if humans disagree with each other?* Then alpha is low and that is the ceiling; I report it next to the judge's numbers.
- *How would this scale?* Workers scale horizontally (claims are atomic); the pairwise duplicate check is O(n^2) and capped at 300 per task, so it would move to MinHash/LSH.
- *What was the hardest bug?* Pick one real one: the robust outlier rule failing with three scorers because the outlier distorted the mean consensus.
