"""Regression tests: the isolation flags must never be removed from the docker command."""
import base64

from app.sandbox.docker_sandbox import SandboxLimits, build_command, run_python

CODE = "print('SECRET_MARKER')"


def _cmd(**kw):
    return build_command("ef-test", CODE, SandboxLimits(**kw))


def test_isolation_flags_present():
    cmd = _cmd()
    assert cmd[cmd.index("--network") + 1] == "none"
    assert cmd[cmd.index("--cap-drop") + 1] == "ALL"
    assert cmd[cmd.index("--security-opt") + 1] == "no-new-privileges"
    assert cmd[cmd.index("--user") + 1] == "65534:65534"
    for flag in ("--rm", "--read-only", "--pids-limit", "--memory", "--memory-swap", "--cpus", "--pull=never"):
        assert flag in cmd
    assert cmd[cmd.index("--memory") + 1] == cmd[cmd.index("--memory-swap") + 1] == "128m"


def test_no_host_access_or_privileges():
    cmd = _cmd()
    for bad in ("-v", "--volume", "--mount", "--privileged", "host", "--pid", "--ipc"):
        assert bad not in cmd
    assert "docker.sock" not in " ".join(cmd)


def test_code_travels_as_base64_in_env_not_plain_text():
    cmd = _cmd()
    assert "SECRET_MARKER" not in " ".join(cmd)
    env = next(a for a in cmd if a.startswith("EF_CODE="))
    assert base64.b64decode(env.split("=", 1)[1]).decode() == CODE


def test_runtime_flag_only_when_configured():
    assert "--runtime" not in _cmd()
    cmd = _cmd(runtime="runsc")
    assert cmd[cmd.index("--runtime") + 1] == "runsc"


def test_oversized_code_is_rejected_before_docker_is_touched():
    r = run_python("x" * 20_000, "", SandboxLimits(max_code_chars=100))
    assert r.status == "code_too_large"
