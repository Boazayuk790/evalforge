# 90-second demo video

Record your screen (Windows: Win+G, or OBS). Speak plainly, do not read. One take is fine.

| Time | Show | Say |
|---|---|---|
| 0:00 | Dashboard overview | "EvalForge scores AI and human answers, and tells you whether you can trust the scoring." |
| 0:10 | Label tab, one answer | "Humans label blind: no author, no judge score, so they are not biased by either." |
| 0:25 | Quality tab: benchmark card | "Here the LLM judge is compared with human labels. Each number has a 95% confidence interval, and the report lists its own caveats." |
| 0:40 | Largest disagreements | "It shows where the judge fails, not just how well it does on average." |
| 0:50 | Reliability and drift cards | "It flags a scorer who disagrees with everyone, and it noticed when the judge model suddenly got more lenient." |
| 1:05 | Integrity tab | "Near-duplicate answers, weak AI-text signals, and a fairness audit that checks the detector is not unfairly flagging one group." |
| 1:15 | Evaluations tab, open a trace | "Every judge call is traced: latency, tokens, cost, and whether the output was valid." |
| 1:25 | Repo / tests | "It is open source, multi-tenant, with a Docker-sandboxed code grader and 190+ tests." |

Tips: say that the demo data is synthetic; end on the GitHub link; keep it under two minutes.
