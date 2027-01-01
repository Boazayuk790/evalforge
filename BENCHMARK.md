# Running a real benchmark

The seeded demo data is synthetic. **The benchmark you publish must come from your own labels.**
A trustworthy result needs 100+ items, labels made *before* seeing the judge's scores, and honest reporting of where the judge fails.

## 1. Build the item set (1-2 hours)

Aim for 100-200 responses across at least 3 tasks, with a realistic range of quality (some good, some mediocre, some bad).
Any source works: answers from an LLM, answers you wrote deliberately, or real submissions.

Create a CSV (Excel can save one):

| task_title | prompt | response | author_type | author_label |
|---|---|---|---|---|
| Explain DNS | Explain how DNS works. | DNS maps names to IPs... | llm | model-a |
| Explain DNS | | A phonebook for the internet... | human | cohort-a |

Only `task_title` and `response` are required; `prompt` is needed on at least one row per task.
`author_type` is `human` or `llm` (default `llm`); `author_label` (a model name, a cohort) feeds the fairness audit.

```powershell
python -m app.bench_tools import --email you@example.com --file responses.csv
```

## 2. Create the rubric

Use the API docs page (`/docs`) -> `POST /rubrics`, for example Accuracy (0-10, weight 2), Clarity (0-5), Completeness (0-5).
Write down what each score means *before* labeling and keep to it.

## 3. Label blind

Open the dashboard -> **Label**. You see the task and the answer only: no author, no judge score.
Label every item in one or two sittings so your standard does not drift.

**Have a second person label at least 30 items.** That gives you human-human agreement (Krippendorff alpha), which is the realistic ceiling for any judge, and it exposes how subjective your rubric is.

## 4. Run the judge

```powershell
$env:JUDGE_PROVIDER="gemini"; $env:GEMINI_API_KEY="..."; $env:GEMINI_MODEL="<model you want to test>"
python -m app.bench_tools evaluate --email you@example.com --rubric 1
```

Record the exact model name. Do not change the model, the rubric or the prompt in `app/judge/prompt.py` halfway through.
The tool warns you if `JUDGE_PROVIDER` is not `gemini`: the `fake` judge's scores are meaningless.

## 5. Read and publish the report

Dashboard -> **Quality** -> Benchmark card -> *Show markdown report*, or `GET /rubrics/{id}/benchmark.md`.
Save it as `BENCHMARK.md` in the repository root and link it from the README.

## How to read the numbers

| Metric | What it tells you | Rough guide |
|---|---|---|
| MAE | Average gap between judge and humans on a 0-1 scale | 0.05 good, 0.15 weak |
| Bias | Is the judge systematically more generous (+) or harsh (-)? | near 0 is good |
| Pearson / Spearman | Does the judge rank answers the way humans do? | 0.8+ is strong |
| Weighted kappa | Agreement on whole-point scores beyond chance | 0.6+ substantial |
| Human alpha | How much humans agree with each other | judge should not be expected to beat it |

Always read the confidence interval, not just the estimate. With n=40 the interval is wide; with n=150 it is much tighter.

## What you can and cannot claim

Can say: "On 150 items I labeled blind, judge model X agreed with my scores with MAE 0.09 (95% CI 0.07-0.11) and Spearman 0.86."
Cannot say: "The judge is accurate." It is accurate *on these tasks, for this rubric, for this model version, against these labels*.
Describe at least two failure cases from the *Largest disagreements* table: that is the part interviewers remember.
