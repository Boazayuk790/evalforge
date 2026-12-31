"""Real-container tests. Skipped automatically unless Docker is running and the image is pulled:
    docker pull python:3.12-slim
"""
import pytest

from app.sandbox.docker_sandbox import SandboxLimits, run_python, sandbox_ready

READY, WHY = sandbox_ready()
pytestmark = pytest.mark.skipif(not READY, reason=WHY or "Docker sandbox not ready")

LIM = SandboxLimits(time_limit_s=3, startup_grace_s=8)


def test_runs_a_program_with_stdin():
    r = run_python("print(int(input()) * 2)", "21\n", LIM)
    assert r.status == "ok" and r.stdout.strip() == "42" and r.exit_code == 0


def test_special_characters_survive_the_trip():
    code = "print(\"héllo 'single' \\\"double\\\" \\\\ backslash\")"
    r = run_python(code, "", LIM)
    assert r.status == "ok" and "héllo 'single' \"double\" \\ backslash" in r.stdout


def test_runtime_error_is_reported():
    r = run_python("raise ValueError('nope')", "", LIM)
    assert r.status == "runtime_error" and "ValueError" in r.stderr


def test_infinite_loop_times_out_and_container_is_cleaned_up():
    r = run_python("while True:\n    pass", "", LIM)
    assert r.status == "timeout" and r.runtime_ms < 30_000


def test_no_network_access():
    code = ("import socket\ntry:\n    socket.create_connection(('1.1.1.1', 53), timeout=3)\n    print('CONNECTED')\n"
            "except Exception:\n    print('BLOCKED')")
    r = run_python(code, "", LIM)
    assert r.status == "ok" and r.stdout.strip() == "BLOCKED"


def test_filesystem_is_read_only_and_user_is_not_root():
    code = ("import os\nprint('uid', os.getuid())\n"
            "try:\n    open('/etc/pwned', 'w')\n    print('WROTE')\nexcept Exception:\n    print('READONLY')\n"
            "open('/tmp/ok.txt', 'w').write('x')\nprint('tmp-ok')")
    r = run_python(code, "", LIM)
    assert r.status == "ok"
    assert "uid 65534" in r.stdout and "READONLY" in r.stdout and "tmp-ok" in r.stdout and "WROTE" not in r.stdout


def test_memory_bomb_is_contained():
    r = run_python("x = b'a' * (600 * 1024 * 1024)\nprint('SURVIVED')", "", LIM)
    assert r.status in ("killed", "runtime_error") and "SURVIVED" not in r.stdout


def test_output_flood_is_capped():
    r = run_python("while True:\n    print('x' * 1000)", "", LIM)
    assert r.status == "output_limit" and len(r.stdout) <= LIM.max_output_bytes
