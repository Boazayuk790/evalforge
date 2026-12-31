"""Pure grading helpers: compare program output with the expected output."""


def normalize_output(text: str) -> str:
    """Ignore line-ending style, trailing spaces on a line, and trailing blank lines. Nothing else."""
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines)


def grade_case(result, expected_stdout: str) -> dict:
    """Turn a SandboxResult into a per-test record. Never includes the input or the expected output."""
    status = result.status
    if status == "ok":
        passed = normalize_output(result.stdout) == normalize_output(expected_stdout)
        status = "passed" if passed else "wrong_output"
    else:
        passed = False
    graded = {"passed": passed, "status": status, "runtime_ms": result.runtime_ms}
    if status == "runtime_error":
        graded["stderr_tail"] = result.stderr[-500:]
    return graded


def summary_text(passed: int, total: int, results: list[dict]) -> str:
    text = f"{passed} of {total} hidden tests passed"
    failures: dict[str, int] = {}
    for r in results:
        if not r["passed"]:
            failures[r["status"]] = failures.get(r["status"], 0) + 1
    if failures:
        text += " (failures: " + ", ".join(f"{n} {s}" for s, n in sorted(failures.items())) + ")"
    return text
