from app.sandbox.docker_sandbox import SandboxResult
from app.sandbox.grading import grade_case, normalize_output, summary_text


def test_normalization_ignores_only_harmless_whitespace():
    assert normalize_output("a  \r\nb\n\n\n") == normalize_output("a\nb")
    assert normalize_output("a b") != normalize_output("a  b")  # inner spacing matters
    assert normalize_output(" a") != normalize_output("a")  # leading spacing matters


def test_grade_passed_and_wrong_output():
    ok = SandboxResult("ok", stdout="42\n", exit_code=0, runtime_ms=7)
    assert grade_case(ok, "42") == {"passed": True, "status": "passed", "runtime_ms": 7}
    wrong = grade_case(SandboxResult("ok", stdout="41\n", exit_code=0), "42")
    assert wrong["passed"] is False and wrong["status"] == "wrong_output"


def test_failure_statuses_pass_through_and_never_leak_expected_output():
    for status in ("timeout", "killed", "output_limit"):
        g = grade_case(SandboxResult(status), "SECRET-EXPECTED")
        assert g["passed"] is False and g["status"] == status
        assert "SECRET-EXPECTED" not in str(g)
    err = grade_case(SandboxResult("runtime_error", stderr="x" * 900 + "Traceback end"), "1")
    assert err["status"] == "runtime_error" and err["stderr_tail"].endswith("Traceback end")
    assert len(err["stderr_tail"]) == 500


def test_summary_text():
    results = [{"passed": True, "status": "passed"}, {"passed": False, "status": "timeout"},
               {"passed": False, "status": "wrong_output"}, {"passed": False, "status": "timeout"}]
    assert summary_text(1, 4, results) == "1 of 4 hidden tests passed (failures: 2 timeout, 1 wrong_output)"
    assert summary_text(2, 2, [{"passed": True, "status": "passed"}] * 2) == "2 of 2 hidden tests passed"
