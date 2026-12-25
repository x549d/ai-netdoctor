import contextlib
import io
import unittest
from unittest.mock import patch

from ai_netdoctor.cli import main
from ai_netdoctor.doctor import network_message


def report(status=None, message="HTTPS request timed out.", dns=True, proxy=False):
    return {
        "http_status": status,
        "network_reachable": status is not None and status != 407,
        "probe_scope": "proxy" if proxy else "target",
        "steps": [{"stage": "dns", "ok": dns}, {"stage": "https", "message": message}],
        "probe_host": "private-test.invalid",
        "proxy": "http://redacted-example.invalid:1234",
    }


class DoctorTests(unittest.TestCase):
    def invoke(self, *args, reports=(), selftest_pass=True):
        cases = {"passed": selftest_pass, "checks": [{"passed": selftest_pass}] * 5}
        out = io.StringIO()
        with patch("ai_netdoctor.doctor.diagnose", side_effect=list(reports)) as probe, \
                patch("ai_netdoctor.doctor.candidates", return_value=([(123456, "codex")], 1)), \
                patch("ai_netdoctor.doctor.selftest", return_value=cases) as local, \
                contextlib.redirect_stdout(out):
            code = main(["doctor", *args])
        return code, out.getvalue(), probe, local

    def test_offline_no_network(self):
        code, output, probe, local = self.invoke("--offline", "--lang", "zh")
        self.assertEqual(code, 0)
        probe.assert_not_called()
        local.assert_called_once_with("all")
        self.assertIn("5/5", output)
        self.assertIn("不代表真实", output)
        self.assertNotIn("123456", output)

    def test_all_providers_expected_401(self):
        code, output, probe, _ = self.invoke("--lang", "en", reports=[report(401)] * 3)
        self.assertEqual(code, 0)
        self.assertEqual([c.args[0] for c in probe.call_args_list], ["openai", "claude", "gemini"])
        self.assertIn("expected because this check does not send account credentials", output)
        self.assertIn("not web/app login", output)
        self.assertIn("(401)", output)
        self.assertNotIn("private-test.invalid", output)

    def test_retry_explicit_same_route_and_no_secret(self):
        url = "http://user:synthetic-password@localhost:7897"
        code, output, probe, _ = self.invoke("openai", "--proxy", url, "--repair", "--lang", "en",
                                              reports=[report(proxy=True), report(401, proxy=True)])
        self.assertEqual(code, 0)
        self.assertEqual([c.args for c in probe.call_args_list], [("openai", url, 5.0), ("openai", url, 15)])
        self.assertIn("after retry", output)
        self.assertIn("not verified as resolved", output)
        self.assertNotIn("synthetic-password", output)

    def test_retry_only_once(self):
        code, _, probe, _ = self.invoke("openai", "--repair", reports=[report(), report()])
        self.assertEqual(code, 1)
        self.assertEqual(probe.call_count, 2)

    def test_no_implicit_retry(self):
        code, _, probe, _ = self.invoke("openai", reports=[report()])
        self.assertEqual(code, 1)
        self.assertEqual(probe.call_count, 1)

    def test_no_repair_for_http_or_security_errors(self):
        for status, message in [(429, ""), (503, ""), (403, ""), (407, ""),
                                (None, "TLS verification or handshake failed."),
                                (None, "Proxy connection or CONNECT tunnel failed.")]:
            with self.subTest(status=status, message=message):
                _, output, probe, _ = self.invoke("openai", "--repair", "--lang", "en",
                                                   reports=[report(status, message)])
                self.assertEqual(probe.call_count, 1)
                self.assertNotIn("retrying once", output)
                if message.startswith("TLS"):
                    self.assertIn("do not disable certificate verification", output)

    def test_guidance_classification(self):
        for st, code in [(200, "OK"), (401, "OK"), (403, "CHECK"), (429, "CHECK"), (503, "CHECK"), (407, "FAIL")]:
            with self.subTest(status=st):
                self.assertEqual(network_message(report(st))[0], code)
        self.assertEqual(network_message(report(message="HTTPS connection failed.", dns=False))[0], "FAIL")

    def test_warning_summary_is_not_all_clear(self):
        code, output, _, _ = self.invoke("openai", "--lang", "zh", reports=[report(429)])
        self.assertEqual(code, 0)  # An HTTP response was received, but app health is unknown.
        self.assertIn("需处理", output)
        self.assertIn("建议：", output)
        self.assertIn("有项目需要您进一步处理", output)
        self.assertIn("（429）", output)
        self.assertIn("未验证你的账号额度", output)
        self.assertNotIn("本次网络连接检测与工具自检均已通过", output)

    def test_selftest_failure_return(self):
        code, output, _, _ = self.invoke("--offline", "--lang", "en", selftest_pass=False)
        self.assertEqual(code, 1)
        self.assertIn("0/5 passed", output)

    def test_invalid_offline_flags_and_timeout(self):
        for args in [("--offline", "--repair"), ("openai", "--offline"), ("--timeout", "31"),
                     ("--offline", "--proxy", "http://localhost:7897")]:
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as exc:
                    main(["doctor", *args])
                self.assertEqual(exc.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
