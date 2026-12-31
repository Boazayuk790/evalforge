"""The process helper behind the sandbox, tested with plain Python (no Docker needed)."""
import sys
import time

from app.sandbox.docker_sandbox import _exec

PY = sys.executable


def test_stdin_stdout_roundtrip():
    r = _exec([PY, "-c", "import sys;print(sys.stdin.read().upper())"], "abc", 15, 10_000)
    assert r.exit_code == 0 and r.stdout.strip() == "ABC" and not r.timed_out and not r.truncated


def test_timeout_kills_the_process():
    start = time.monotonic()
    r = _exec([PY, "-c", "import time;time.sleep(30)"], "", 1, 10_000)
    assert r.timed_out and time.monotonic() - start < 15


def test_kill_hook_runs_on_timeout():
    called = []
    _exec([PY, "-c", "import time;time.sleep(30)"], "", 1, 10_000, kill=lambda: called.append(1))
    assert called


def test_runaway_output_is_capped_and_killed():
    r = _exec([PY, "-c", "while True: print('x'*1000)"], "", 30, 5_000)
    assert r.truncated and len(r.stdout) <= 5_000 and r.exit_code != 0


def test_nonzero_exit_and_stderr_are_captured():
    r = _exec([PY, "-c", "import sys;sys.stderr.write('boom');sys.exit(3)"], "", 15, 10_000)
    assert r.exit_code == 3 and "boom" in r.stderr


def test_large_stdin_does_not_deadlock():
    r = _exec([PY, "-c", "import sys;print(len(sys.stdin.read()))"], "x" * 2_000_000, 30, 10_000)
    assert r.stdout.strip() == "2000000"


def test_child_that_never_reads_stdin_is_fine():
    r = _exec([PY, "-c", "print('ok')"], "x" * 2_000_000, 30, 10_000)
    assert r.exit_code == 0 and r.stdout.strip() == "ok"
