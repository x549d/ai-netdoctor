"""Console entry point."""

import argparse
import json
import math
import sys

from . import __version__
from .core import TARGETS, diagnose, parse_proxy


def positive_timeout(value):
    try:
        number = float(value)
        if not math.isfinite(number) or number <= 0:
            raise ValueError
        return number
    except ValueError:
        raise argparse.ArgumentTypeError("timeout must be a finite positive number") from None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Diagnose AI API connectivity and observe local AI agent process lifecycles.")
    parser.add_argument("--version", action="version", version=f"AI NetDoctor {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    menu = commands.add_parser("menu", help="Interactive console menu for everyday users")
    menu.add_argument("--lang", choices=("zh", "en"), help="Menu language; defaults to system locale")
    check = commands.add_parser("check", help="Check one provider or all three")
    check.add_argument("provider", nargs="?", choices=tuple(TARGETS))
    check.add_argument("--all", action="store_true", help="Check all providers sequentially")
    check.add_argument("--proxy", help="Explicit HTTP(S) proxy, e.g. http://127.0.0.1:7897")
    check.add_argument("--timeout", type=positive_timeout, default=5.0, help="Per-stage/HTTP operation timeout in seconds (default: 5)")
    check.add_argument("--json", action="store_true", dest="as_json", help="Print one JSON object with a results array")
    quick = commands.add_parser("doctor", help="Plain-language network and local diagnostic summary")
    quick.add_argument("provider", nargs="?", choices=tuple(TARGETS), help="One provider; default checks all")
    quick.add_argument("--lang", choices=("zh", "en"), help="Output language; defaults to system locale")
    quick.add_argument("--offline", action="store_true", help="Run local checks and simulations only")
    quick.add_argument("--repair", action="store_true", help="Retry selected transient network failures once on the same route")
    quick.add_argument("--proxy", help="Explicit HTTP(S) proxy, e.g. http://127.0.0.1:7897")
    quick.add_argument("--timeout", type=positive_timeout, default=5.0, help="Per-stage timeout, maximum 30 seconds")
    mcp = commands.add_parser("mcp", help="Read-only local process observations and offline fixture checks")
    mcp_commands = mcp.add_subparsers(dest="mcp_command", required=True)
    mcp_commands.add_parser("list", help="List locally recognized agent root PID candidates")
    watch = mcp_commands.add_parser("watch", help="Observe a selected process tree; never stop processes")
    watch.add_argument("--pid", type=int, required=True, help="Local root PID from Task Manager or mcp list")
    watch.add_argument("--duration", type=positive_timeout, default=10.0, help="Seconds to observe (max 600)")
    watch.add_argument("--interval", type=positive_timeout, default=1.0, help="Sample interval (0.2 to 60 seconds)")
    compare = mcp_commands.add_parser("compare", help="Guided baseline/switch/after observation and independent EOF control")
    compare.add_argument("--pid", type=int, required=True)
    compare.add_argument("--phase-seconds", type=positive_timeout, default=10.0, help="Seconds per phase, 2 to 200")
    compare.add_argument("--interval", type=positive_timeout, default=1.0)
    fixture = mcp_commands.add_parser("selftest", help="Run built-in synthetic stdio scenarios without API credentials")
    fixture.add_argument("--scenario", choices=("all", "normal", "timeout", "early-exit", "retained-child", "eof-control"), default="all")
    for command in (watch, compare, fixture):
        command.add_argument("--json", action="store_true", dest="as_json", help="Structured shareable report")
    if argv is None:
        argv = sys.argv[1:]
    if not argv and sys.stdin.isatty() and sys.stdout.isatty():
        argv = ["menu"]
    args = parser.parse_args(argv)
    if args.command == "menu":
        from .menu import run_menu
        return run_menu(args.lang)
    if args.command == "doctor":
        if args.offline and (args.provider or args.proxy or args.repair):
            parser.error("offline mode cannot be combined with a provider, --proxy, or --repair")
        if args.timeout > 30:
            parser.error("doctor timeout must be <= 30 seconds")
        try:
            parse_proxy(args.proxy)
        except ValueError as exc:
            parser.error(str(exc))
        from .doctor import run_doctor
        return run_doctor(args)
    if args.command == "mcp":
        return run_mcp(args, parser)
    if args.all and args.provider:
        parser.error("choose a provider or --all, not both")
    if not args.all and not args.provider:
        parser.error("check requires a provider or --all")
    try:
        parse_proxy(args.proxy)
    except ValueError as exc:
        parser.error(str(exc))
    providers = tuple(TARGETS) if args.all else (args.provider,)
    try:
        reports = [diagnose(provider, args.proxy, args.timeout) for provider in providers]
    except KeyboardInterrupt:
        return 130
    if args.as_json:
        print(json.dumps({"version": __version__, "results": reports}, ensure_ascii=True, indent=2))
    else:
        print(f"AI NetDoctor v{__version__}")
        for report in reports:
            print(f"\nTarget: {report['target']}\nProxy: {report['proxy'] or 'direct (environment proxies disabled)'}")
            print(f"DNS/TCP scope: {report['probe_scope']} ({report['probe_host']}:{report['probe_port']})")
            for step in report["steps"]:
                label = "PASS" if step["ok"] else "FAIL"
                print(f"[{label}] {step['stage'].upper()}: {step['message']} ({step['elapsed_ms']} ms)")
                if step["stage"] == "https" and "retry_after" in report:
                    print(f"  Retry-After: {report['retry_after']}")
                if step.get("explanation"):
                    print(f"  Explanation: {step['explanation']}")
                for cause in step.get("possible_causes", []):
                    print(f"  Possible cause: {cause}")
                for index, action in enumerate(step.get("recommended_actions", []), start=1):
                    print(f"  Suggested action {index}: {action}")
            print("Result: " + report["result"])
    return 0 if all(report["reachable"] for report in reports) else 1


def run_mcp(args, parser):
    from .lifecycle import candidates, compare, selftest, watch

    try:
        if args.mcp_command == "list":
            rows, unavailable = candidates()
            print("Local PID candidates (not a shareable report):")
            for pid, kind in rows:
                print(f"{pid:>8}  {kind}")
            if not rows:
                print("No recognized agent names. Use Task Manager or your OS process viewer to select a root PID.")
            if unavailable:
                print(f"Snapshot skipped {unavailable} inaccessible or ended processes.")
            return 0
        if args.mcp_command == "watch":
            if args.pid <= 0 or args.duration > 600 or not 0.2 <= args.interval <= 60:
                parser.error("watch requires PID > 0, duration <= 600, and interval between 0.2 and 60")
            print_hint = not args.as_json
            if print_hint:
                print("Observing local process tree; no processes will be stopped.", flush=True)
            report = watch(args.pid, args.duration, args.interval)
        elif args.mcp_command == "compare":
            if args.pid <= 0 or not 2 <= args.phase_seconds <= 200 or not 0.2 <= args.interval <= args.phase_seconds:
                parser.error("compare requires PID > 0, phase-seconds between 2 and 200, interval between 0.2 and phase-seconds")
            prompts = {
                "baseline": "BASELINE: leave the observed agent idle.",
                "switch_prompt": "SWITCH: switch between two normal, empty/noncritical sessions now.",
                "after": "AFTER: leave the agent idle again.",
            }
            report = compare(args.pid, args.phase_seconds, args.interval,
                             announce=lambda phase: print(prompts[phase], file=sys.stderr, flush=True))
        else:
            report = selftest(args.scenario)
    except KeyboardInterrupt:
        return 130
    except (ValueError, OSError):
        # Do not print raw OS exceptions (paths, arguments, and local configuration).
        print("Lifecycle check could not start or observe the requested process; check the local PID and permissions.")
        return 2
    if args.as_json:
        print(json.dumps({"version": __version__, **report}, ensure_ascii=True, indent=2))
    else:
        if report["mode"] in ("process_observation", "guided_lifecycle_comparison"):
            print(f"Root kind: {report['root_kind']} | observed distinct descendants: {report['observed_distinct_descendants']}")
            print(" elapsed | root state       | descendants | summed RSS MiB | missing RSS | phase")
            for row in report["samples"]:
                print(f"{row['elapsed_seconds']:7.2f}s | {row['root_state']:16} | "
                      f"{row['descendants']:11} | {row['summed_rss_bytes']/1048576:14.1f} | {row['rss_unavailable']} | {row.get('phase', '-')}")
            if "eof_control" in report:
                control = report["eof_control"]
                print(f"Independent EOF control: {'PASS' if control['passed'] else 'FAIL'} ({control['observed']})")
            print(f"Peak descendants: {report['peak_descendants']} | peak summed RSS: {report['peak_summed_rss_bytes']/1048576:.1f} MiB")
        else:
            for row in report["checks"]:
                print(f"[{'PASS' if row['passed'] else 'FAIL'}] {row['scenario']}: expected {row['expected']}, observed {row['observed']}, cleanup={row['fixture_cleanup_observed']}")
        for limitation in report["limitations"]:
            print(f"- {limitation}")
    return 0 if report.get("passed", True) else 1
