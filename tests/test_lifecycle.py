import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from ai_netdoctor.cli import main
from ai_netdoctor.lifecycle import Proc, Tracker, compare, process_kind, run_scenario, watch


def p(pid, parent, born, kind="python", rss=10):
    return Proc(pid, parent, born, kind, rss)


def records(*procs):
    return {proc.pid: proc for proc in procs}


class TrackerTests(unittest.TestCase):
    def test_tracks_descendants_not_unrelated_same_kind(self):
        root = p(10, 1, 100, "codex")
        tracker = Tracker(root)
        child = p(11, 10, 101, "node", 40)
        grandchild = p(12, 11, 102, "python", 50)
        unrelated = p(13, 1, 103, "node", 999)
        sample = tracker.sample(records(root, child, grandchild, unrelated), 0, 0)
        self.assertEqual(sample["descendants"], 2)
        self.assertEqual(sample["summed_rss_bytes"], 90)
        self.assertEqual(sample["by_kind"], {"node": 1, "python": 1})
        self.assertIsNone(sample["surviving_observed_descendants"])

    def test_observed_child_survives_root_not_observed(self):
        root = p(10, 1, 100, "codex")
        child = p(11, 10, 101)
        tracker = Tracker(root)
        tracker.sample(records(root, child), 0, 0)
        sample = tracker.sample(records(p(11, 1, 101)), 1, 1)
        self.assertEqual(sample["root_state"], "not_observed")
        self.assertEqual(sample["surviving_observed_descendants"], 1)
        self.assertEqual(sample["snapshot_unavailable"], 1)
        self.assertEqual(tracker.sample({}, 0, 2)["descendants"], 0)

    def test_root_and_child_pid_reuse_are_not_followed(self):
        root = p(10, 1, 100, "codex")
        tracker = Tracker(root)
        tracker.sample(records(root, p(11, 10, 101)), 0, 0)
        sample = tracker.sample(records(p(10, 1, 200), p(11, 10, 201)), 0, 3)
        self.assertEqual(sample["root_state"], "pid_reused")
        self.assertEqual(sample["descendants"], 0)

    def test_reused_parent_cannot_own_older_process(self):
        root = p(10, 1, 100, "codex")
        tracker = Tracker(root)
        sample = tracker.sample(records(root, p(11, 10, 99)), 0, 0)
        self.assertEqual(sample["descendants"], 0)

    def test_missing_memory_is_not_reported_as_known(self):
        root = p(10, 1, 100, "codex")
        tracker = Tracker(root)
        sample = tracker.sample(records(root, p(11, 10, 101, rss=None)), 2, 0)
        self.assertEqual(sample["descendants"], 1)
        self.assertEqual(sample["rss_unavailable"], 1)
        self.assertEqual(sample["summed_rss_bytes"], 0)

    def test_allowlisted_process_labels(self):
        self.assertEqual(process_kind("CoDEX.EXE"), "codex")
        self.assertEqual(process_kind("python3.12"), "python")
        self.assertEqual(process_kind("secret-token-marker.exe"), "other")

    def test_report_contains_no_raw_pid_or_names(self):
        root = p(73821, 1, 100, "codex")
        child = p(73822, 73821, 101, "node")
        with patch("ai_netdoctor.lifecycle.process_snapshot", return_value=(records(root, child), 0)):
            report = watch(73821, 0, 1)
        serialized = json.dumps(report)
        self.assertNotIn("73821", serialized)
        self.assertNotIn("73822", serialized)
        self.assertEqual(report["peak_descendants"], 1)

    def test_guided_compare_labels_and_independent_control(self):
        root = p(10, 1, 100, "codex")
        phases = []
        now = [0.0]

        def sleep(seconds):
            now[0] += seconds

        with patch("ai_netdoctor.lifecycle.process_snapshot", return_value=(records(root), 0)), \
             patch("ai_netdoctor.lifecycle.run_scenario", return_value={"passed": True}) as fixture, \
             patch("ai_netdoctor.lifecycle.time.monotonic", side_effect=lambda: now[0]), \
             patch("ai_netdoctor.lifecycle.time.sleep", side_effect=sleep):
            report = compare(10, 2.0, 1.0, phases.append)
        self.assertEqual(phases, ["baseline", "switch_prompt", "after"])
        self.assertEqual(report["mode"], "guided_lifecycle_comparison")
        self.assertTrue(report["passed"])
        fixture.assert_called_once_with("eof-control")

    def test_missing_root_errors(self):
        with patch("ai_netdoctor.lifecycle.process_snapshot", return_value=({}, 1)):
            with self.assertRaises(ValueError):
                watch(10, 0, 1)


class CliTests(unittest.TestCase):
    def test_mcp_watch_entrypoint_json(self):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["mcp", "watch", "--pid", str(os.getpid()), "--duration", "0.05",
                                   "--interval", "0.2", "--json"]), 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["mode"], "process_observation")
        self.assertEqual(report["schema_version"], 1)
        self.assertGreaterEqual(len(report["samples"]), 2)

    def test_pid_validation(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            main(["mcp", "watch", "--pid", "0"])
        self.assertEqual(raised.exception.code, 2)

    def test_duration_bounds(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["mcp", "watch", "--pid", "1", "--duration", "601"])

    def test_selftest_exit_code_fails_on_unexpected_result(self):
        with patch("ai_netdoctor.lifecycle.selftest", return_value={
            "mode": "synthetic_stdio_selftest", "checks": [], "passed": False, "limitations": []
        }), redirect_stdout(io.StringIO()):
            self.assertEqual(main(["mcp", "selftest", "--json"]), 1)


class FixtureTests(unittest.TestCase):
    def test_all_real_offline_stdio_scenarios(self):
        for scenario in ("normal", "timeout", "early-exit", "retained-child", "eof-control"):
            with self.subTest(scenario=scenario):
                result = run_scenario(scenario)
                self.assertTrue(result["passed"], result)
                self.assertTrue(result["fixture_cleanup_observed"], result)


if __name__ == "__main__":
    unittest.main()
