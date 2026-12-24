"""Read-only process observations and bounded, offline synthetic MCP checks."""
from __future__ import annotations

import json
import queue
import threading
import subprocess
import sys
import time
from collections import Counter
from dataclasses import dataclass

import psutil

# Never print arbitrary process names, arguments, environment, paths or IDs in reports.
_KINDS = {
    "codex": "codex", "codex-app-server": "codex", "chatgpt": "chatgpt",
    "claude": "claude", "claude-code": "claude", "node": "node",
    "node_repl": "node", "npm": "node", "npx": "node",
    "python": "python", "python3": "python", "pythonw": "python",
    "uv": "uv", "uvx": "uv", "cmd": "shell", "powershell": "shell",
    "pwsh": "shell", "bash": "shell", "sh": "shell", "wsl": "shell",
}
AGENTS = {"codex", "chatgpt", "claude"}
SCENARIOS = ("normal", "timeout", "early-exit", "retained-child", "eof-control")


@dataclass(frozen=True)
class Proc:
    pid: int
    parent: int
    born: float
    kind: str
    rss: int | None

    @property
    def identity(self):
        return self.pid, self.born


def process_kind(name):
    name = name.casefold().removesuffix(".exe")
    if name.startswith("python3.") and name[8:].isdigit():
        return "python"
    return _KINDS.get(name, "other")


def process_snapshot():
    """Fresh Process objects avoid reused-PID cache confusion; no command-line reads."""
    records = {}
    unavailable = 0
    for pid in psutil.pids():
        try:
            proc = psutil.Process(pid)
            born = proc.create_time()
            parent = proc.ppid()
            name = process_kind(proc.name())
            if proc.status() == psutil.STATUS_ZOMBIE:
                continue
            try:
                rss = proc.memory_info().rss
            except (psutil.AccessDenied, psutil.ZombieProcess):
                rss = None
            if not proc.is_running():
                continue
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            unavailable += 1
            continue
        records[pid] = Proc(pid, parent, born, name, rss)
    return records, unavailable


def candidates():
    records, unavailable = process_snapshot()
    return [(p.pid, p.kind) for p in sorted(records.values(), key=lambda p: p.pid)
            if p.kind in AGENTS], unavailable


class Tracker:
    """Follow only identities actually observed under the chosen root."""
    def __init__(self, root):
        self.root = root.identity
        self.kind = root.kind
        self.known = set()

    def sample(self, records, unavailable, elapsed):
        root = records.get(self.root[0])
        state = ("observed" if root and root.identity == self.root else
                 "pid_reused" if root else "not_observed")
        active = {p.identity: p for p in records.values() if p.identity in self.known}
        if state == "observed":
            active[root.identity] = root

        # Track descendants of known live identities, not unrelated same-name processes.
        frontier = list(active.values())
        children = {}
        for proc in records.values():
            children.setdefault(proc.parent, []).append(proc)
        for parent in frontier:
            for child in children.get(parent.pid, ()):
                if child.born >= parent.born and child.identity not in active:
                    active[child.identity] = child
                    frontier.append(child)
        active.pop(self.root, None)
        self.known.update(active)
        observed = list(active.values())
        return {
            "elapsed_seconds": round(elapsed, 2),
            "root_state": state,
            "descendants": len(observed),
            "by_kind": dict(sorted(Counter(p.kind for p in observed).items())),
            "summed_rss_bytes": sum(p.rss for p in observed if p.rss is not None),
            "rss_unavailable": sum(p.rss is None for p in observed),
            "snapshot_unavailable": unavailable,
            "surviving_observed_descendants": len(observed) if state != "observed" else None,
        }


def watch(pid, duration, interval, phase_seconds=None, announce=None):
    records, unavailable = process_snapshot()
    if pid not in records:
        raise ValueError("Root PID is not observable; check the local process list and try again.")
    tracker = Tracker(records[pid])
    start = time.monotonic()
    timeline = []

    def capture(records, unavailable, elapsed):
        sample = tracker.sample(records, unavailable, elapsed)
        if phase_seconds is not None:
            # These are prompted observation windows, not inferred user actions.
            phase = ("baseline" if elapsed < phase_seconds else
                     "switch_prompt" if elapsed < 2 * phase_seconds else "after")
            if not timeline or timeline[-1]["phase"] != phase:
                if announce:
                    announce(phase)
            sample["phase"] = phase
        timeline.append(sample)

    capture(records, unavailable, 0)
    while time.monotonic() - start < duration:
        time.sleep(min(interval, max(0, duration - (time.monotonic() - start))))
        records, unavailable = process_snapshot()
        capture(records, unavailable, time.monotonic() - start)
    return {
        "schema_version": 1, "mode": "process_observation", "root_kind": tracker.kind,
        "peak_descendants": max(s["descendants"] for s in timeline),
        "peak_summed_rss_bytes": max(s["summed_rss_bytes"] for s in timeline),
        "observed_distinct_descendants": len(tracker.known),
        "samples": timeline,
        "limitations": [
            "All observed descendants, not verified MCP servers or thread ownership.",
            "Not observed does not prove exit; sampling can miss short-lived or inaccessible processes.",
            "Summed RSS can double-count shared pages. Survival or growth alone is not proof of a leak.",
            "No processes stopped; paths, command lines, credentials and real PIDs omitted.",
        ],
    }


def compare(pid, phase_seconds, interval, announce=None):
    """One observation report plus an independent fixture EOF control."""
    report = watch(pid, phase_seconds * 3, interval, phase_seconds, announce)
    control = run_scenario("eof-control")
    report["mode"] = "guided_lifecycle_comparison"
    report["eof_control"] = control
    report["passed"] = control["passed"]
    report["limitations"].append("Phase labels are prompts only, not verified switches. The local EOF control is independent of the observed host.")
    return report


def _running(pid):
    """Only inspect a synthetic fixture PID returned by our own child."""
    try:
        proc = psutil.Process(pid)
        return proc.status() != psutil.STATUS_ZOMBIE and proc.is_running()
    except psutil.NoSuchProcess:
        return False


def run_scenario(scenario):
    """Exercise a tiny legacy-style stdio fixture; not a full MCP conformance test."""
    if scenario not in SCENARIOS:
        raise ValueError("Unknown scenario")
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                    "clientInfo": {"name": "ai-netdoctor-fixture", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ]
    payload = "".join(json.dumps(req) + "\n" for req in requests)
    expected = {"normal": "complete", "timeout": "timeout", "early-exit": "early_exit",
                "retained-child": "child_alive_after_tools_list", "eof-control": "exit_after_eof"}[scenario]
    proc = subprocess.Popen([sys.executable, "-m", "ai_netdoctor._mcp_fixture", scenario],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
    events = queue.Queue()

    def read_fixture():
        try:
            for line in proc.stdout:
                events.put(line)
        finally:
            events.put(None)

    reader = threading.Thread(target=read_fixture, daemon=True)
    reader.start()
    outcome = "unexpected"
    cleanup = False
    child_pid = None
    try:
        proc.stdin.write(payload)
        proc.stdin.flush()
        if scenario != "eof-control":
            proc.stdin.close()
        deadline = time.monotonic() + (2.0 if scenario == "timeout" else 10.0)
        responses = []
        try:
            while len(responses) < 2:
                line = events.get(timeout=max(0.0, deadline - time.monotonic()))
                if line is None:
                    proc.wait(timeout=2)
                    outcome = "early_exit" if proc.returncode else "unexpected"
                    break
                responses.append(json.loads(line))
            if len(responses) == 2:
                valid = (responses[0].get("id") == 1
                         and responses[0]["result"]["protocolVersion"] == "2025-11-25"
                         and responses[1].get("id") == 2
                         and responses[1]["result"]["tools"] == [])
                if valid:
                    outcome = "complete"
                    if scenario == "eof-control":
                        # Demonstrate the fixture is alive with the transport open,
                        # then explicitly close stdin and require a clean exit.
                        if proc.poll() is None:
                            proc.stdin.close()
                            proc.wait(timeout=3)
                            outcome = "exit_after_eof" if proc.returncode == 0 else "unexpected"
                        else:
                            outcome = "unexpected"
                    if scenario == "retained-child":
                        child_pid = responses[1]["result"]["_fixture_child_pid"]
                        if _running(child_pid):
                            outcome = "child_alive_after_tools_list"
        except queue.Empty:
            outcome = "timeout"
            proc.kill()  # Direct, owned synthetic fixture only.
        except (ValueError, KeyError, TypeError, IndexError, psutil.Error):
            outcome = "unexpected"
        proc.wait(timeout=6)
        cleanup = child_pid is None or not _running(child_pid)
        if outcome in ("complete", "child_alive_after_tools_list", "exit_after_eof") and proc.returncode:
            outcome = "unexpected"
        # The built-in fixture emits exactly the two expected response frames.
        if outcome in ("complete", "child_alive_after_tools_list", "exit_after_eof"):
            reader.join(timeout=1)
            if reader.is_alive() or events.get_nowait() is not None:
                outcome = "unexpected"
    except (BrokenPipeError, subprocess.TimeoutExpired, queue.Empty, psutil.Error):
        outcome = "unexpected"
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
        if not proc.stdin.closed:
            proc.stdin.close()
        reader.join(timeout=1)
        if not reader.is_alive():
            proc.stdout.close()
    return {"scenario": scenario, "expected": expected, "observed": outcome,
            "fixture_cleanup_observed": cleanup, "passed": outcome == expected and cleanup}


def selftest(scenario):
    names = SCENARIOS if scenario == "all" else (scenario,)
    checks = [run_scenario(name) for name in names]
    return {"schema_version": 1, "mode": "synthetic_stdio_selftest",
            "checks": checks, "passed": all(c["passed"] for c in checks),
            "limitations": ["Built-in synthetic fixtures only; does not test installed Codex, Claude or third-party servers.",
                            "No API calls or external servers. Timeout cleanup affects only our own fixture."]}
