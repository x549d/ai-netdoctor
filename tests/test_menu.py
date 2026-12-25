import contextlib
import io
import unittest
from unittest.mock import patch

from ai_netdoctor.cli import main


def observation():
    samples = [{"elapsed_seconds": 0, "root_state": "observed", "descendants": 2, "snapshot_unavailable": 0, "rss_unavailable": 0},
               {"elapsed_seconds": 30.1, "root_state": "observed", "descendants": 2, "snapshot_unavailable": 0, "rss_unavailable": 0}]
    return {"samples": samples, "peak_descendants": 3, "peak_summed_rss_bytes": 1048576, "eof_control": {"passed": True}}


class MenuTests(unittest.TestCase):
    def invoke(self, values, lang="zh", args=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), patch("builtins.input", side_effect=values), \
                patch("ai_netdoctor.menu.run_doctor", return_value=0) as diagnose, \
                patch("ai_netdoctor.menu.candidates", return_value=([(1234, "codex"), (5678, "chatgpt")], 0)), \
                patch("ai_netdoctor.menu.watch", return_value=observation()) as watch, \
                patch("ai_netdoctor.menu.compare", return_value=observation()) as compare:
            code = main(args if args is not None else ["menu", "--lang", lang])
        return code, out.getvalue(), diagnose, watch, compare

    def test_exit_without_network_or_process_scan(self):
        code, out, diag, watch, compare = self.invoke(["0"])
        self.assertEqual(code, 0)
        self.assertIn("诊断向导", out)
        diag.assert_not_called()
        watch.assert_not_called()
        compare.assert_not_called()

    def test_offline_return_to_menu(self):
        code, out, diag, _, _ = self.invoke(["4", "", "0"])
        self.assertEqual(code, 0)
        self.assertEqual(out.count("诊断向导"), 2)
        self.assertTrue(diag.call_args.args[0].offline)
        self.assertEqual(diag.call_args.args[0].lang, "zh")

    def test_direct_quick_diagnosis(self):
        _, _, diag, _, _ = self.invoke(["1", "", "0"])
        args = diag.call_args.args[0]
        self.assertIsNone(args.provider)
        self.assertIsNone(args.proxy)
        self.assertFalse(args.repair)
        self.assertFalse(args.offline)

    def test_provider_cancel_then_select(self):
        _, _, diag, _, _ = self.invoke(["2", "0", "2", "3", "", "0"])
        diag.assert_called_once()
        self.assertEqual(diag.call_args.args[0].provider, "gemini")

    def test_safe_proxy_retry_validates_port(self):
        _, out, diag, _, _ = self.invoke(["3", "1", "2", "abc", "65536", "7897", "", "0"])
        args = diag.call_args.args[0]
        self.assertTrue(args.repair)
        self.assertEqual(args.provider, "openai")
        self.assertEqual(args.proxy, "http://127.0.0.1:7897")
        self.assertIn("65535", out)

    def test_cancel_proxy_does_not_probe(self):
        _, _, diag, _, _ = self.invoke(["3", "1", "2", "0", "0"])
        diag.assert_not_called()

    def test_process_choice_uses_index_not_pid(self):
        _, out, diag, watch, _ = self.invoke(["5", "8", "2", "", "0"])
        diag.assert_not_called()
        watch.assert_called_once_with(5678, 30, 5)
        self.assertIn("已回落", out)
        self.assertIn("不足以直接判定内存泄漏", out)
        self.assertIn("1.0 MiB", out)
        self.assertIn("无法确定哪个进程", out)

    def test_comparison_calls_independent_observer(self):
        _, out, _, _, compare = self.invoke(["6", "1", "", "0"])
        self.assertEqual(compare.call_args.args, (1234, 30, 5))
        self.assertIn("不会验证您是否实际切换", out)

    def test_menu_uses_user_symptoms(self):
        _, out, _, _, _ = self.invoke(["0"])
        self.assertIn("只有一个 AI 连不上", out)
        self.assertIn("AI 卡顿、内存占用高", out)
        self.assertIn("不想联网", out)

    def test_language_toggle(self):
        _, out, _, _, _ = self.invoke(["7", "0"])
        self.assertIn("Diagnostic Menu", out)

    def test_eof_graceful_and_interrupt(self):
        code, _, _, _, _ = self.invoke([EOFError()])
        self.assertEqual(code, 0)
        code, _, _, _, _ = self.invoke([KeyboardInterrupt()])
        self.assertEqual(code, 130)

    def test_empty_interactive_invocation_uses_menu(self):
        with patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True), \
                patch("ai_netdoctor.menu.run_menu", return_value=0) as menu:
            self.assertEqual(main([]), 0)
        menu.assert_called_once_with(None)

    def test_empty_noninteractive_preserves_usage_error(self):
        with patch("sys.stdin.isatty", return_value=False), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as exc:
                main([])
        self.assertEqual(exc.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
