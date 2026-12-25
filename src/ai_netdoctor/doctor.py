"""Plain-language diagnostics; no settings changes or third-party process control."""
import locale

from . import __version__
from .core import TARGETS, diagnose
from .lifecycle import candidates, selftest

# Only these uncredentialed, same-route transport failures warrant one retry.
_TRANSIENT = {"HTTPS request timed out.", "Remote server or gateway returned an invalid response."}


def language(requested):
    return requested or ("zh" if (locale.getlocale()[0] or "").lower().startswith("zh") else "en")


def _https_message(report):
    return next((s["message"] for s in report["steps"] if s["stage"] == "https"), "")


def can_retry(report):
    return report["http_status"] is None and _https_message(report) in _TRANSIENT


def network_message(report):
    """Return fixed user-facing observations and next steps, not raw logs."""
    status = report["http_status"]
    proxy = report["probe_scope"] == "proxy"
    message = _https_message(report)

    def result(label, cn, cn_action, en, en_action):
        return label, f"{cn}\n    建议：{cn_action}", f"{en}\n    Next: {en_action}"

    if status == 401:
        return result("OK", "可以连接到服务，服务器已回应（401）。本次检查没有账号密钥，这是预期情况。",
                      "如果你的 AI 应用仍无法使用，请在应用里检查登录状态或密钥。",
                      "Service answered (401). Expected without a key.",
                      "If your AI app still fails, check its sign-in or key in the app.")
    if status is not None and 200 <= status < 300:
        return result("OK", "可以连接到服务，服务器已回应。",
                      "若应用仍失败，请检查应用登录状态、额度或设置；本检查未验证账号。",
                      "Service answered over HTTPS.",
                      "If the app still fails, check sign-in, quota or settings; account access is unverified.")
    if status == 407 or message == "Proxy connection or CONNECT tunnel failed.":
        return result("FAIL", "代理没有成功连接到目标服务。",
                      "打开代理软件，确认已启动，并核对软件里的 HTTP/Mixed 端口或代理登录。",
                      "Proxy could not confirm a connection to the service.",
                      "Open your proxy app; check its HTTP/Mixed port and proxy sign-in.")
    if status == 429:
        return result("CHECK", "服务限制了本次请求（429），可能是请求过多或额度不足。",
                      "先等待一会儿。仍失败时检查账户用量、额度，不要反复快速重试。",
                      "Service limited the request (429): possible throttling or quota limit.",
                      "Wait, then check usage/quota. Avoid repeated retries.")
    if status == 403:
        return result("CHECK", "服务器拒绝本次访问（403）。",
                      "检查账户权限、所处网络和服务支持的地区，不要绕过访问限制。",
                      "Service refused this request (403).",
                      "Check account permissions, network and supported regions; do not bypass restrictions.")
    if status is not None and status >= 500:
        return result("CHECK", f"服务或中间网络返回错误（{status}）。",
                      "查看服务状态，稍后再试；不一定是你的电脑故障。",
                      f"Service or gateway returned {status}.",
                      "Check service status and retry later; it may not be a problem on your computer.")
    if status is not None:
        return result("CHECK", f"服务器有回应（{status}），但未确认请求成功。",
                      "在 AI 应用中检查服务地址和连接设置。",
                      f"HTTP {status} received; request success unconfirmed.",
                      "Check the app's service address and connection settings.")
    if message == "TLS verification or handshake failed.":
        return result("FAIL", "安全连接验证没有通过，无法确认服务器身份。",
                      "确认电脑日期和时间正确、系统证书已更新；不要关闭安全验证。",
                      "Secure connection verification failed.",
                      "Check system date/time and root certificate updates; do not disable certificate verification.")
    if can_retry(report):
        return result("FAIL", "连接等待太久或中途断开。",
                      "确认网络可用，选择菜单 3 或 --repair 安全重试一次。",
                      "Connection timed out or was interrupted.",
                      "Check the network; choose menu 3 or --repair to retry once on the same route.")
    if not next((s["ok"] for s in report["steps"] if s["stage"] == "dns"), False):
        if proxy:
            return result("FAIL", "电脑无法找到代理地址。", "打开代理软件，核对代理地址及端口后再次检查。",
                          "Proxy address could not be resolved.", "Check the proxy app, address and port, then retry.")
        return result("FAIL", "电脑无法找到 AI 服务的网络地址。", "先确认能打开普通网页，重连网络后再次检查；持续失败请联系网络管理员。",
                      "The service address could not be found.", "Check that ordinary websites open, reconnect and retry; contact your network administrator if it persists.")
    if proxy:
        return result("FAIL", "电脑未能通过代理连上服务。", "确认代理软件已运行，填写正确的 HTTP/Mixed 端口后重试。",
                      "Could not connect through the proxy.", "Check the proxy app and its HTTP/Mixed port, then retry.")
    return result("FAIL", "电脑未能直接连上服务。", "确认普通网页能打开，检查 AI 应用的代理设置及服务状态。",
                  "Could not connect directly.", "Check ordinary websites, app proxy settings and service status.")


def run_doctor(args):
    zh = language(args.lang) == "zh"
    def say(chinese, english):
        print(chinese if zh else english, flush=True)

    def row(status, chinese, english):
        labels = {"OK": "通过", "CHECK": "需处理", "FAIL": "未通过", "INFO": "提示"}
        text = labels[status] if zh else status
        say(f"[{text}] {chinese}", f"[{text}] {english}")

    say(f"\n=== AI NetDoctor {__version__} | 检查结果 ===", f"\n=== AI NetDoctor {__version__} | Results ===")
    say("安全检查：不会修改电脑设置、强制关闭应用或发送账户密钥。",
        "Safe checks: no system changes, existing process termination, or API keys.")
    failed = False
    needs_attention = 0
    try:
        if not args.offline:
            say("\n【第一部分：能不能连上 AI 服务】", "\n[Part 1: Can the AI services be reached?]")
            say("本次通过你指定的代理检查。" if args.proxy else "本次直接联网，不使用电脑或环境中的代理；AI 应用可能使用不同的连接方式。",
                "Network: explicitly supplied proxy." if args.proxy else "Network: direct (ignores system/environment proxies); the app may use a different route.")
            for provider in (args.provider,) if args.provider else TARGETS:
                name = ({"openai": "OpenAI 服务地址", "claude": "Claude 服务地址", "gemini": "Gemini 服务地址"}[provider] if zh else TARGETS[provider][0])
                say(f"\n正在检查 {name}，请稍候……", f"\nChecking {name}; please wait...")
                report = diagnose(provider, args.proxy, args.timeout)
                if args.repair and can_retry(report):
                    row("INFO", f"{name}：临时网络异常，延长等待时间并原路重试一次。",
                        f"{name}: transient transport failure; retrying once with a longer wait on the same route.")
                    report = diagnose(provider, args.proxy, min(30, max(15, args.timeout * 2)))
                    if report["network_reachable"]:
                        row("INFO", f"{name}：重试后已收到 HTTP 响应，不代表根因已解决。",
                            f"{name}: HTTP now responded after retry; root cause not verified as fixed.")
                status, chinese, english = network_message(report)
                row(status, f"{name}：{chinese}", f"{name}: {english}")
                failed |= not report["network_reachable"]
                needs_attention += status != "OK"
            say("说明：能连接服务器不等于账号、额度或 AI 对话一定正常。",
                "Network results cover key-free endpoint probes only, not web/app login, account quota, app permissions, or model invocation.")
        else:
            say("离线模式：不访问网络。", "Offline mode: no network access.")

        say("\n【第二部分：本工具能不能正常工作】" if not args.offline else "\n【本工具能不能正常工作】",
            "\n[Part 2: Is this diagnostic tool working?]" if not args.offline else "\n[Is this diagnostic tool working?]")
        try:
            found, skipped = candidates()
            if found:
                row("INFO", f"识别到 {len(found)} 个可能与 AI 应用有关的进程。数量多不代表故障。",
                    f"Found {len(found)} recognized AI process candidates; a higher count does not prove a fault.")
            else:
                row("INFO", "未找到已知名称的 AI 进程；可能未运行或无法识别，并不代表故障。",
                    "No recognized AI process names found; possibly closed or unrecognized, not a fault.")
            if skipped:
                row("INFO", "部分进程不可观察，结果可能不完整。", "Some processes were not observable; results may be incomplete.")
        except (OSError, ValueError):
            needs_attention += 1
            row("CHECK", "无法读取本机进程列表。可在任务管理器查看，无需关闭进程。",
                "Local process list unavailable; inspect your task manager without terminating processes.")

        try:
            result = selftest("all")
        except (OSError, ValueError):
            row("FAIL", "无法启动内置模拟；重新安装本工具后重试离线诊断。", "Could not start built-in fixtures; reinstall this tool and retry offline diagnosis.")
            failed = True
        else:
            passed = sum(bool(item["passed"]) for item in result["checks"])
            count = len(result["checks"])
            if result["passed"]:
                row("OK", f"工具自检：{passed}/{count} 项通过，可以正常运行内置测试。",
                    f"Built-in simulations: {passed}/{count} passed; the diagnostic tool can run its own checks.")
            else:
                row("FAIL", f"工具自检：{passed}/{count} 项通过。请重试离线诊断，仍失败则反馈项目问题。",
                    f"Built-in simulations: {passed}/{count} passed. Retry offline diagnosis; report a tool issue if it persists.")
                failed = True
            say("说明：自检只测试本工具，不代表真实 AI 应用连接、聊天或模型运行正常。",
                "The self-test checks only this tool, not real AI app connections, chats or models.")
        say("\n【检查小结】", "\n[Summary]")
        if failed:
            say("有检查未通过。先按上面的建议操作，然后重新检查。", "Some checks did not pass. Follow the suggestions above and run again.")
        elif needs_attention:
            say("检查已完成，但有项目需要处理。请按对应建议操作。", "Checks completed, but some items need attention. Follow their suggestions.")
        elif args.offline:
            say("本工具离线自检已通过。要排查 AI 联网问题，请选择菜单 1 或 2。", "Offline self-test passed. Choose menu 1 or 2 to check AI service connectivity.")
        else:
            say("本次网络探测和工具自检通过；若应用仍异常，需要检查应用自身设置。", "The connectivity probes and tool self-test passed; if the app still fails, check its own settings.")
        say("若 AI 应用卡顿：先保存工作，再正常关闭并重新打开；也可选择菜单 5 查看进程数量和内存。",
            "If an AI app hangs: save your work and close/reopen it normally, or choose menu 5 to observe processes.")
        say("没有修改电脑设置。详细技术报告可通过原有 check / mcp --json 命令生成，分享前请检查隐私。",
            "No system changes made. For technical reports use check or mcp --json and review before sharing.")
    except KeyboardInterrupt:
        return 130
    return 1 if failed else 0
