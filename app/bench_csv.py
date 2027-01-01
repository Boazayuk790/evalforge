"""Parsing and validation of the response-import CSV (pure Python)."""
import csv
import io

MAX_ROWS = 1000
MAX_CONTENT = 50_000
REQUIRED = ("task_title", "response")
COLUMNS_HELP = "Columns: task_title, response (required); prompt, task_type (text|code), author_type (human|llm), author_label (optional)"


def parse_import_csv(text: str) -> tuple[list[dict], list[str]]:
    """Returns (rows, errors). Import only when errors is empty: a bad file is rejected as a whole."""
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    headers = [(h or "").strip() for h in (reader.fieldnames or [])]
    missing = [c for c in REQUIRED if c not in headers]
    if missing:
        return [], [f"Missing column(s): {', '.join(missing)}. {COLUMNS_HELP}"]

    rows, errors, prompts, types = [], [], {}, {}
    for line_no, raw in enumerate(reader, start=2):
        row = {k.strip(): (v or "").strip() for k, v in raw.items() if isinstance(k, str) and (v is None or isinstance(v, str))}
        if not any(row.values()):
            continue  # blank line
        if len(rows) >= MAX_ROWS:
            errors.append(f"More than {MAX_ROWS} rows: split the file")
            break
        title, content = row.get("task_title", ""), row.get("response", "")
        author_type = (row.get("author_type") or "llm").lower()
        task_type = (row.get("task_type") or "text").lower()
        prompt, label = row.get("prompt", ""), row.get("author_label", "")
        problems = []
        if not 1 <= len(title) <= 200:
            problems.append("task_title must be 1-200 characters")
        if not 1 <= len(content) <= MAX_CONTENT:
            problems.append(f"response must be 1-{MAX_CONTENT} characters")
        if author_type not in ("human", "llm"):
            problems.append("author_type must be human or llm")
        if task_type not in ("text", "code"):
            problems.append("task_type must be text or code")
        if len(label) > 120:
            problems.append("author_label is longer than 120 characters")
        if len(prompt) > 20_000:
            problems.append("prompt is longer than 20000 characters")
        if problems:
            errors.extend(f"Row {line_no}: {p}" for p in problems)
            continue
        if prompt and title not in prompts:
            prompts[title] = prompt
        types.setdefault(title, task_type)
        rows.append({"task_title": title, "content": content, "author_type": author_type, "author_label": label})

    for title in sorted({r["task_title"] for r in rows}):
        if title not in prompts:
            errors.append(f"Task '{title}' needs a prompt on at least one of its rows")
    if not rows and not errors:
        errors.append("The file has no data rows")
    for r in rows:
        r["prompt"], r["task_type"] = prompts.get(r["task_title"], ""), types[r["task_title"]]
    return rows, errors
