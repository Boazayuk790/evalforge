// Runs the dashboard's real UI code under Node with a tiny React stand-in and a mocked API.
// Usage: node tests/js/dashboard_smoke.js app/static/dashboard.html
const fs = require("fs");

const html = fs.readFileSync(process.argv[2], "utf8");
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]);
if (!scripts.length) throw new Error("no inline script found");
const code = scripts[scripts.length - 1];

// ------------------------------------------------------------------ mini React
const store = new Map(), depsStore = new Map(), cleanups = new Map();
let path = "", hookIndex = 0, dirty = false, pendingEffects = [], rootElement = null, last = null;
let seen = new Set();

function createElement(type, props, ...children) {
  const p = Object.assign({}, props || {});
  if (children.length === 1) p.children = children[0];
  else if (children.length > 1) p.children = children;
  return { type, props: p };
}
function useState(initial) {
  const key = path + ":s" + hookIndex++;
  if (!store.has(key)) store.set(key, typeof initial === "function" ? initial() : initial);
  const set = (v) => {
    const next = typeof v === "function" ? v(store.get(key)) : v;
    if (next !== store.get(key)) { store.set(key, next); dirty = true; }
  };
  return [store.get(key), set];
}
function useEffect(fn, deps) {
  pendingEffects.push({ key: path + ":e" + hookIndex++, fn, deps });
}
const React = { createElement, useState, useEffect };

function expand(node, base, nodes) {
  if (node === null || node === undefined || typeof node === "boolean") return "";
  if (Array.isArray(node)) return node.map((n, i) => expand(n, base + (n && n.props && n.props.key !== undefined ? "{" + n.props.key + "}" : "[" + i + "]"), nodes)).join(" ");
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (typeof node.type === "function") {
    const saved = [path, hookIndex];
    path = base + "/" + node.type.name + (node.props.key !== undefined ? "#" + node.props.key : ""); hookIndex = 0;
    const mine = path;
    seen.add(mine);
    const out = node.type(node.props);
    [path, hookIndex] = saved;
    return expand(out, mine, nodes);
  }
  nodes.push(node);
  return expand(node.props.children, base + "/" + node.type, nodes);
}
function unmountMissing() {
  for (const map of [store, depsStore, cleanups]) {
    for (const key of [...map.keys()]) {
      const component = key.slice(0, key.lastIndexOf(":"));
      if (seen.has(component)) continue;
      if (map === cleanups && typeof map.get(key) === "function") map.get(key)();
      map.delete(key);
    }
  }
}
function runEffects() {
  const effects = pendingEffects; pendingEffects = [];
  for (const { key, fn, deps } of effects) {
    const prev = depsStore.get(key);
    const changed = !prev || !deps || deps.length !== prev.length || deps.some((d, i) => d !== prev[i]);
    if (!changed) continue;
    if (typeof cleanups.get(key) === "function") cleanups.get(key)();
    cleanups.set(key, fn());
    depsStore.set(key, deps);
  }
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function settle() {
  for (let i = 0; i < 40; i++) {
    dirty = false; pendingEffects = []; seen = new Set();
    const nodes = [];
    const text = expand(rootElement, "root", nodes);
    last = { text, nodes };
    unmountMissing();
    runEffects();
    await sleep(2); await sleep(2);
    if (!dirty) return last;
  }
  throw new Error("UI never settled (render loop?)");
}

// ------------------------------------------------------------------ mocked browser + API
let unauthorized = false;
let labelStep = 0;
const session = new Map();
const calls = [];
const fixtures = {
  "/dashboard/summary": { counts: { tasks: 4, responses: 12, rubrics: 2, human_scores: 9, evaluations: 4, code_runs: 2 },
    evaluations_by_status: { done: 3, failed: 1 }, code_runs_by_status: { done: 2 }, mean_normalized_score: 0.7312, recent_evaluations: [] },
  "/stats/usage?days=30": { days: 30, n_calls: 12, n_ok: 10, success_rate: 0.8333, latency_p50_ms: 850, latency_p95_ms: 2100,
    prompt_tokens: 12345, completion_tokens: 2345, total_cost_usd: null, cost_note: "Set JUDGE_PRICE_INPUT_PER_M and JUDGE_PRICE_OUTPUT_PER_M to estimate cost",
    by_model: [{ model: "gemini:test", calls: 12, success_rate: 0.8333, avg_latency_ms: 900 }],
    daily: [{ date: "2026-12-29", calls: 3, failures: 0, avg_latency_ms: 800 }, { date: "2026-12-30", calls: 4, failures: 1, avg_latency_ms: 900 },
            { date: "2026-12-31", calls: 5, failures: 1, avg_latency_ms: 950 }] },
  "/rubrics": [{ id: 1, name: "Quality", criteria: [] }, { id: 2, name: "Code", criteria: [] }],
  "/rubrics/1/calibration": { rubric_id: 1, n_pairs: 5, mae: 0.0667, bias: 0.01, pearson: 0.97, spearman: 0.9, within_0_1: 1, weighted_kappa: 0.9464,
    per_criterion_mae: { Accuracy: 0.07 }, per_criterion_kappa: { Accuracy: 0.95 } },
  "/rubrics/2/calibration": { rubric_id: 2, n_pairs: 0, mae: null, bias: null, pearson: null, spearman: null, within_0_1: null, weighted_kappa: null,
    per_criterion_mae: {}, per_criterion_kappa: {} },
  "/rubrics/1/reliability": { rubric_id: 1, n_scorers: 3, n_multi_scored: 6, alpha: -0.237, alpha_label: "unreliable", alpha_per_criterion: { Accuracy: -0.2 },
    scorers: [{ scorer_id: 7, n_items: 6, mae_vs_consensus: 0.433, bias_vs_consensus: 0.1, flagged: true, reason: "x" },
              { scorer_id: 8, n_items: 6, mae_vs_consensus: 0.033, bias_vs_consensus: 0, flagged: false, reason: null }], note: null },
  "/rubrics/1/drift?window=10": { rubric_id: 1, window: 30, status: "drift", baseline_n: 30, recent_n: 10, mean_baseline: 0.5, mean_recent: 0.8, shift: 0.3, effect_size: 6,
    z: 18.9, score_drift: true, judge_model_changed: true, baseline_failure_rate: 0, recent_failure_rate: 0.5, alerts: ["Judge scores are 0.30 higher than its historical average"] },
  "/rubrics/1/benchmark": { rubric_id: 1, rubric_name: "Quality", generated_at: "2026-12-31", n_items: 37, n_scorers: 4,
    judge_models: ["demo-judge (synthetic)"], human_alpha: 0.821,
    metrics: { mae: { estimate: 0.1355, ci_low: 0.0989, ci_high: 0.1702 }, bias: { estimate: 0.1154, ci_low: 0.0698, ci_high: 0.155 },
               pearson: { estimate: 0.8419, ci_low: 0.7492, ci_high: 0.9173 }, spearman: { estimate: 0.8013, ci_low: 0.6455, ci_high: 0.8956 },
               within_0_1: { estimate: 0.5676, ci_low: 0.4324, ci_high: 0.7297 }, weighted_kappa: { estimate: 0.7452, ci_low: 0.6091, ci_high: 0.8515 } },
    bands: [{ band: "low (human < 0.4)", n: 11, mae: 0.1492, bias: 0.1242 }],
    worst_cases: [{ response_id: 41, human: 0.3, judge: 0.9, diff: 0.6, excerpt: "DNS maps names to addresses" }],
    caveats: ["n=37 is below the 100+ items recommended for a benchmark; treat the intervals as rough."], method: "m" },
  "/rubrics/2/benchmark": { rubric_id: 2, rubric_name: "Code", generated_at: "2026-12-31", n_items: 0, n_scorers: 0, judge_models: [], human_alpha: null,
    metrics: { mae: { estimate: null, ci_low: null, ci_high: null }, bias: { estimate: null, ci_low: null, ci_high: null },
               pearson: { estimate: null, ci_low: null, ci_high: null }, spearman: { estimate: null, ci_low: null, ci_high: null },
               within_0_1: { estimate: null, ci_low: null, ci_high: null }, weighted_kappa: { estimate: null, ci_low: null, ci_high: null } },
    bands: [], worst_cases: [], caveats: ["No items have both a human score and a finished judge evaluation yet."], method: "m" },
  "/rubrics/1/benchmark.md": "# Judge benchmark: Quality\n\n| Metric | Estimate | 95% CI |",
  "/tasks": [{ id: 1, title: "Explain DNS", prompt: "p", task_type: "text" }, { id: 2, title: "Sum", prompt: "p", task_type: "code" }],
  "/tasks/1/integrity": { task_id: 1, kind: "text", n_responses: 5, truncated: false, threshold: 0.8,
    duplicate_pairs: [{ response_a: 1, response_b: 2, similarity: 0.9545, exact: false, author_a: "human:alice", author_b: "human:bob" }],
    n_ai_analyzed: 4, ai_flags: [{ response_id: 3, label: "likely", score: 1, signals: [{ name: "llm_boilerplate", detail: "contains assistant-style phrase: 'Certainly! Here is'" }] }],
    fairness: { overall_flag_rate: 0.2, groups: [{ group: "cohort-a", n: 15, flag_rate: 0.6, ratio_to_overall: 3, warning: true }], note: null },
    notes: ["Heuristic signals are weak evidence."] },
  "/evaluations": [{ id: 1, status: "done", normalized_score: 0.8, judge_model: "gemini:test", attempts: 2, created_at: "2026-12-31T10:00:00", scores: null },
                   { id: 2, status: "failed", normalized_score: null, judge_model: "gemini:test", attempts: 3, created_at: "2026-12-31T11:00:00", scores: null }],
  "/evaluations/2/trace": [{ id: 1, attempt: 1, status: "invalid_output", latency_ms: 900, prompt_tokens: 100, completion_tokens: 20, cost_usd: null, error: "Missing criteria: Clarity" },
                           { id: 2, attempt: 2, status: "error", latency_ms: 300, prompt_tokens: null, completion_tokens: null, cost_usd: null, error: "Gemini returned HTTP 429" }],
};
async function fetchMock(url, opts) {
  calls.push({ url, method: (opts && opts.method) || "GET", auth: opts && opts.headers && opts.headers.Authorization, body: opts && opts.body });
  const reply = (status, data) => ({ ok: status < 400, status, statusText: String(status), json: async () => data,
    text: async () => (typeof data === "string" ? data : JSON.stringify(data)) });
  if (url === "/auth/login") {
    const body = JSON.parse(opts.body);
    return body.password === "correct-horse-battery" ? reply(200, { access_token: "tok123", token_type: "bearer" })
                                                     : reply(401, { detail: "Invalid credentials" });
  }
  if (url === "/auth/register") return reply(422, { detail: [{ msg: "String should have at least 10 characters" }] });
  if (unauthorized) return reply(401, { detail: "Invalid or expired token" });
  if (!(opts && opts.headers && opts.headers.Authorization === "Bearer tok123")) return reply(401, { detail: "Not authenticated" });
  if (url.startsWith("/rubrics/1/label-queue")) {
    const criteria = [{ name: "Accuracy", description: "Is it correct?", max_score: 10 }, { name: "Clarity", description: "", max_score: 5 }];
    const items = [{ response_id: 101, task_id: 1, task_title: "Explain DNS", task_prompt: "Explain how DNS works.", content: "DNS maps names to IPs." },
                   { response_id: 102, task_id: 1, task_title: "Explain DNS", task_prompt: "Explain how DNS works.", content: "Second answer about resolvers." }];
    return reply(200, { rubric_id: 1, criteria, progress: { labeled: labelStep, total: 3 }, item: items[labelStep] || null });
  }
  if (url.startsWith("/responses/") && url.endsWith("/human-scores")) { labelStep += 1; return reply(201, { id: labelStep }); }
  if (url in fixtures) return reply(200, fixtures[url]);
  return reply(404, { detail: "no fixture for " + url });
}

const rootEl = { textContent: "" };
const documentStub = { getElementById: () => rootEl };
const sessionStub = { getItem: (k) => (session.has(k) ? session.get(k) : null), setItem: (k, v) => session.set(k, String(v)), removeItem: (k) => session.delete(k) };
const ReactDOM = { createRoot: () => ({ render: (el) => { rootElement = el; } }) };
const errors = [];
console.error = (...a) => errors.push(a.join(" "));

// ------------------------------------------------------------------ helpers
function fail(msg) { console.log("FAIL: " + msg + "\n--- page text ---\n" + (last ? last.text : "(none)")); process.exit(1); }
function expect(text, ...needles) { for (const n of needles) if (!text.includes(n)) fail(`expected page to contain "${n}"`); }
function expectNot(text, ...needles) { for (const n of needles) if (text.includes(n)) fail(`expected page NOT to contain "${n}"`); }
const textOf = (n) => (n === undefined || n === null || typeof n === "boolean" ? "" : Array.isArray(n) ? n.map(textOf).join("") : typeof n === "object" ? textOf(n.props.children) : String(n));
const find = (type, pred) => last.nodes.find((n) => n.type === type && (!pred || pred(n)));
async function click(label) {
  const b = find("button", (n) => textOf(n.props.children) === label);
  if (!b) fail(`no button labelled "${label}"`);
  b.props.onClick(); return settle();
}
async function type(inputType, value) {
  const i = find("input", (n) => n.props.type === inputType);
  if (!i) fail(`no ${inputType} input`);
  i.props.onChange({ target: { value } }); return settle();
}

(async () => {
  new Function("React", "ReactDOM", "document", "sessionStorage", "fetch", code)(React, ReactDOM, documentStub, sessionStub, fetchMock);
  if (!rootElement) fail("the script never rendered an app");

  // sign-in screen, wrong password, then success
  await settle();
  expect(last.text, "Sign in", "Create organization");
  expectNot(last.text, "Overview");
  await type("email", "me@acme.com");
  await type("password", "wrong-password");
  find("form").props.onSubmit({ preventDefault() {} }); await settle();
  expect(last.text, "Invalid credentials");
  await type("password", "correct-horse-battery");
  find("form").props.onSubmit({ preventDefault() {} }); await settle();
  expect(last.text, "Overview", "Tasks", "Mean judge score", "0.73", "done 3", "failed 1");
  expect(last.text, "LLM calls", "83.3%", "850 ms", "2100 ms", "12,345", "n/a", "Set JUDGE_PRICE_INPUT_PER_M", "gemini:test", "12-31");
  if (session.get("ef_token") !== "tok123") fail("token was not kept in sessionStorage");
  if (!calls.some((c) => c.url === "/dashboard/summary" && c.auth === "Bearer tok123")) fail("API calls must send the bearer token");

  // quality tab
  await click("Quality");
  expect(last.text, "Calibration", "Paired responses", "0.067", "0.946", "Accuracy", "Scorer reliability", "unreliable", "-0.237", "flagged", "Judge drift", "drift", "judge model changed", "Judge scores are 0.30 higher");
  expect(last.text, "Benchmark: judge vs human labels", "demo-judge (synthetic)", "0.821", "0.136", "0.099 to 0.170", "low (human < 0.4)", "#41", "+0.60", "below the 100+ items");
  expectNot(last.text, "Copy this into BENCHMARK.md");
  await click("Show markdown report");
  expect(last.text, "Copy this into BENCHMARK.md", "# Judge benchmark: Quality");
  if (!calls.some((c) => c.url === "/rubrics/1/drift?window=10")) fail("drift should compare the latest 10 evaluations");
  find("select").props.onChange({ target: { value: "2" } }); await settle();
  expect(last.text, "No overlap yet", "No items have both a human score");
  expectNot(last.text, "0.946", "Copy this into BENCHMARK.md");

  // blind labeling: validation, two successful labels, then an empty queue
  await click("Label");
  expect(last.text, "Blind labeling", "no author and no judge score", "Labeled 0 of 3", "Explain DNS", "DNS maps names to IPs.", "Accuracy (0 to 10)", "Clarity (0 to 5)");
  expectNot(last.text, "model-a", "demo-judge", "cohort");
  find("form").props.onSubmit({ preventDefault() {} }); await settle();
  expect(last.text, "Enter a score from 0 to 10 for Accuracy");
  const numberInputs = () => last.nodes.filter((n) => n.type === "input" && n.props.type === "number");
  if (numberInputs().length !== 2) fail("expected one number input per criterion");
  numberInputs()[0].props.onChange({ target: { value: "11" } }); await settle();
  find("form").props.onSubmit({ preventDefault() {} }); await settle();
  expect(last.text, "Enter a score from 0 to 10 for Accuracy");
  numberInputs()[0].props.onChange({ target: { value: "8" } }); await settle();
  numberInputs()[1].props.onChange({ target: { value: "4" } }); await settle();
  find("form").props.onSubmit({ preventDefault() {} }); await settle();
  const posted = calls.find((c) => c.method === "POST" && c.url === "/responses/101/human-scores");
  if (!posted || posted.body !== JSON.stringify({ rubric_id: 1, scores: [{ name: "Accuracy", score: 8 }, { name: "Clarity", score: 4 }] })) fail("label was not posted correctly: " + JSON.stringify(posted));
  expect(last.text, "Labeled 1 of 3", "Second answer about resolvers.");
  expectNot(last.text, "DNS maps names to IPs.", "Enter a score");
  if (numberInputs().some((i) => i.props.value !== "")) fail("the score inputs must be empty for the next answer (stale scores would corrupt labels)");
  numberInputs()[0].props.onChange({ target: { value: "6" } }); await settle();
  numberInputs()[1].props.onChange({ target: { value: "2.5" } }); await settle();
  find("form").props.onSubmit({ preventDefault() {} }); await settle();
  expect(last.text, "Labeled 2 of 3", "All done");

  // integrity tab
  await click("Integrity");
  expect(last.text, "Integrity report", "Near-duplicates", "human:alice / human:bob", "95.5%", "likely", "Certainly! Here is", "cohort-a", "3x", "warning", "weak evidence");

  // evaluations tab with a trace
  await click("Evaluations");
  expect(last.text, "Recent evaluations", "#1", "#2", "failed", "gemini:test");
  const rows = last.nodes.filter((n) => n.type === "tr" && n.props.onClick);
  if (rows.length !== 2) fail("expected 2 clickable evaluation rows, got " + rows.length);
  rows[0].props.onClick(); await settle();  // newest first => evaluation #2
  expect(last.text, "Trace of evaluation #2", "invalid_output", "Missing criteria: Clarity", "Gemini returned HTTP 429", "900 ms");

  // a 401 from the API signs the user out
  unauthorized = true;
  await click("Overview");
  expect(last.text, "Sign in");
  expectNot(last.text, "Mean judge score");
  if (session.has("ef_token")) fail("token should be cleared after a 401");

  // register mode shows the organisation field and surfaces validation errors
  await click("Create organization");
  expect(last.text, "Create account");
  await type("email", "new@acme.com"); await type("password", "short");
  find("form").props.onSubmit({ preventDefault() {} }); await settle();
  expect(last.text, "at least 10 characters");

  if (errors.length) fail("console.error was called: " + errors.join(" | "));
  console.log("dashboard smoke test: all checks passed (" + calls.length + " mocked API calls)");
})().catch((e) => { console.log("FAIL (exception): " + (e && e.stack || e)); process.exit(1); });
