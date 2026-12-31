"""Run untrusted Python in a locked-down, throwaway Docker container.

Isolation: no network, read-only filesystem, tiny tmpfs, all capabilities dropped, non-root user,
memory / CPU / process limits, no host mounts, hard wall-clock timeout, capped output.
The program's stdout is compared with the expected output OUTSIDE the container, so submitted code can
never tamper with the grader.
"""
import base64
import shutil
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass

from app.config import settings


@dataclass(frozen=True)
class SandboxLimits:
    time_limit_s: float = settings.sandbox_time_limit
    startup_grace_s: float = 5.0  # container start-up is not charged to the submission
    memory_mb: int = 128
    cpus: float = 1.0
    pids: int = 64
    max_output_bytes: int = 64 * 1024
    max_code_chars: int = 16_000  # keeps the command line under the Windows limit
    image: str = settings.sandbox_image
    runtime: str = settings.sandbox_runtime


@dataclass
class SandboxResult:
    status: str  # ok | runtime_error | timeout | killed | output_limit | code_too_large | sandbox_error
    stdout: str = ""
    stderr: str = ""
    exit_code: int | None = None
    runtime_ms: int = 0


@dataclass
class ExecResult:
    exit_code: int | None
    stdout: str
    stderr: str
    timed_out: bool
    truncated: bool
    elapsed_s: float


# ------------------------------------------------------------------ process helper (testable without Docker)
def _exec(cmd: list[str], stdin_text: str, timeout: float, max_bytes: int, kill=None) -> ExecResult:
    """Run a command with stdin, a wall-clock timeout and a hard cap on captured output."""
    start = time.monotonic()
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    bufs = {"out": bytearray(), "err": bytearray()}
    truncated = threading.Event()

    def hard_kill() -> None:
        if kill:
            try:
                kill()
            except Exception:
                pass
        try:
            proc.kill()
        except OSError:
            pass

    def reader(stream, key: str) -> None:
        buf, seen = bufs[key], 0
        try:
            while True:
                chunk = stream.read1(4096)
                if not chunk:
                    break
                seen += len(chunk)
                room = max_bytes - len(buf)
                if room > 0:
                    buf.extend(chunk[:room])
                if seen > max_bytes and not truncated.is_set():
                    truncated.set()
                    hard_kill()
        except (OSError, ValueError):
            pass

    def writer() -> None:
        try:
            proc.stdin.write(stdin_text.encode("utf-8"))
            proc.stdin.close()
        except (BrokenPipeError, OSError, ValueError):
            try:
                proc.stdin.close()
            except Exception:
                pass

    threads = [
        threading.Thread(target=reader, args=(proc.stdout, "out"), daemon=True),
        threading.Thread(target=reader, args=(proc.stderr, "err"), daemon=True),
        threading.Thread(target=writer, daemon=True),
    ]
    for t in threads:
        t.start()

    timed_out = False
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        hard_kill()
        proc.wait()
    for t in threads:
        t.join(timeout=3)
    return ExecResult(
        exit_code=proc.returncode,
        stdout=bytes(bufs["out"]).decode("utf-8", errors="replace"),
        stderr=bytes(bufs["err"]).decode("utf-8", errors="replace"),
        timed_out=timed_out,
        truncated=truncated.is_set(),
        elapsed_s=time.monotonic() - start,
    )


# ------------------------------------------------------------------ docker command
# Writes the submission (passed as base64 in an env var) to the container's tmpfs, removes the variable,
# then replaces itself with the submission so stdin/stdout/exit code are the submission's own.
_RUNNER = (
    "import os,sys,base64;p='/tmp/s.py';"
    "open(p,'wb').write(base64.b64decode(os.environ.pop('EF_CODE')));"
    "os.execv(sys.executable,[sys.executable,'-I',p])"
)


def build_command(name: str, code: str, limits: SandboxLimits) -> list[str]:
    cmd = [
        "docker", "run", "--rm", "-i", "--name", name, "--pull=never",
        "--network", "none",
        "--memory", f"{limits.memory_mb}m", "--memory-swap", f"{limits.memory_mb}m",
        "--cpus", str(limits.cpus), "--pids-limit", str(limits.pids),
        "--read-only", "--tmpfs", "/tmp:rw,noexec,nosuid,size=16m",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--user", "65534:65534", "--ulimit", "nofile=64:64",
        "-e", "EF_CODE=" + base64.b64encode(code.encode("utf-8")).decode("ascii"),
    ]
    if limits.runtime:
        cmd += ["--runtime", limits.runtime]
    cmd += [limits.image, "python", "-I", "-c", _RUNNER]
    return cmd


_DOCKER_FAILURE_MARKERS = ("Cannot connect to the Docker daemon", "error during connect")


def sandbox_ready(image: str | None = None) -> tuple[bool, str]:
    """Is Docker installed, running, and does it have the sandbox image? Returns (ok, reason)."""
    image = image or settings.sandbox_image
    if shutil.which("docker") is None:
        return False, "Docker is not installed or not on PATH"
    try:
        p = subprocess.run(["docker", "image", "inspect", image], capture_output=True, timeout=20)
    except (subprocess.TimeoutExpired, OSError):
        return False, "Docker did not respond"
    if p.returncode == 0:
        return True, ""
    err = p.stderr.decode("utf-8", errors="replace")
    if any(m in err for m in _DOCKER_FAILURE_MARKERS) or "daemon" in err.lower():
        return False, "Docker is not running. Start Docker Desktop."
    return False, f"Sandbox image '{image}' not found. Run: docker pull {image}"


def run_python(code: str, stdin: str, limits: SandboxLimits | None = None) -> SandboxResult:
    limits = limits or SandboxLimits()
    if len(code) > limits.max_code_chars:
        return SandboxResult("code_too_large", stderr=f"Submission is longer than {limits.max_code_chars} characters")
    name = f"ef-sbx-{uuid.uuid4().hex[:12]}"

    def kill_container() -> None:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=15)

    try:
        ex = _exec(
            build_command(name, code, limits), stdin,
            timeout=limits.time_limit_s + limits.startup_grace_s,
            max_bytes=limits.max_output_bytes, kill=kill_container,
        )
    except FileNotFoundError:
        return SandboxResult("sandbox_error", stderr="Docker is not installed or not on PATH")

    runtime_ms = int(ex.elapsed_s * 1000)
    common = dict(stdout=ex.stdout, stderr=ex.stderr, exit_code=ex.exit_code, runtime_ms=runtime_ms)
    if ex.truncated:
        return SandboxResult("output_limit", **common)
    if ex.timed_out:
        return SandboxResult("timeout", **common)
    if ex.exit_code == 0:
        return SandboxResult("ok", **common)
    stderr_head = ex.stderr.lstrip()
    if stderr_head.startswith("docker:") or any(m in ex.stderr for m in _DOCKER_FAILURE_MARKERS):
        return SandboxResult("sandbox_error", **common)
    if ex.exit_code == 137:  # SIGKILL: almost always the memory limit
        return SandboxResult("killed", **common)
    return SandboxResult("runtime_error", **common)
