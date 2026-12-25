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
        return result("OK", "已连到检测的服务地址，服务器返回 401（需要登录或密钥）。本次未发送密钥，这是预期结果。",
                      "若 AI 应用仍无法正常使用，请在应用内核对账号登录状态或接口密钥配置。",
                      "The tested endpoint responded (401). Authentication is expected because this check does not send account credentials.",
                      "If your AI app still fails, check its sign-in status or key settings inside the app.")
    if status is not None and 200 <= status < 300:
        return result("OK", "已连到检测的服务地址，服务器返回成功状态。",
                      "若应用仍无法使用，请检查应用内的账号登录状态、可用额度及设置（本次检测不验证账号有效性）。",
                      "Connection succeeded over a secure channel.",
                      "If the app still fails, check your sign-in status, quota, or app settings; account access is not verified by this check.")
    if status == 407 or message == "Proxy connection or CONNECT tunnel failed.":
        return result("FAIL", "无法通过当前代理连接到目标服务。",
                      "请确认代理软件已正常运行，并核对软件中的本地端口（HTTP / 混合端口）及代理账号设置。",
                      "The proxy could not establish a connection to the target service.",
                      "Ensure your proxy app is running, and verify its local HTTP/Mixed port and proxy sign-in settings.")
    if status == 429:
        return result("CHECK", "服务器限制了本次请求（429），可能是请求太频繁或服务端限流。本次未验证你的账号额度。",
                      "请稍候片刻再试；若持续出现，请检查账号用量与剩余额度，避免短时间内反复重试。",
                      "The service limited this request (429), possibly due to request volume or server-side limits. Your account quota was not checked.",
                      "Wait briefly and check your account usage or quota. Avoid repeated rapid retries.")
    if status == 403:
        return result("CHECK", "服务器拒绝了此次访问请求（403）。",
                      "请核对账号访问权限、当前网络环境以及服务支持的国家或地区，切勿尝试绕过访问限制。",
                      "The server refused this access request (403).",
                      "Check your account permissions, current network, and supported regions; do not attempt to bypass access restrictions.")
    if status is not None and status >= 500:
        return result("CHECK", f"目标服务或中间网络暂时出现异常（错误代码 {status}）。",
                      "建议查询该服务的官方运行状态并稍后重试，不一定是你的电脑故障。",
                      f"The target service or an intermediate network reported a temporary error (code {status}).",
                      "Check the service status page and try again later; this is not necessarily an issue on your computer.")
    if status is not None:
        return result("CHECK", f"服务器已有响应，但未返回正常的成功状态（状态代码 {status}）。",
                      "请检查 AI 应用内的服务地址及网络连接设置是否正确。",
                      f"The server responded without confirming success (status code {status}).",
                      "Check the service address and connection settings inside your AI app.")
    if message == "TLS verification or handshake failed.":
        return result("FAIL", "加密安全连接验证失败，无法确认目标服务器身份。",
                      "请确认电脑的系统日期与时间准确、系统安全证书已更新；切勿关闭安全验证功能。",
                      "Secure connection verification failed; the server identity could not be confirmed.",
                      "Verify that your system date/time is accurate and system certificates are up to date; do not disable certificate verification.")
    if can_retry(report):
        return result("FAIL", "网络连接超时或传输中途断开。",
                      "请确认当前网络畅通，随后可选择菜单第 3 项（或使用 --repair 参数）在当前连接方式下安全重试一次。",
                      "The connection timed out or was interrupted.",
                      "Check your internet connection, then choose menu option 3 or --repair to retry once on the same route.")
    if not next((s["ok"] for s in report["steps"] if s["stage"] == "dns"), False):
        if proxy:
            return result("FAIL", "无法识别当前填写的代理地址。",
                          "请打开代理软件，核对代理地址及端口号后重新检测。",
                          "The specified proxy address could not be found.",
                          "Open your proxy app, verify the proxy address and port, and try again.")
        return result("FAIL", "无法获取该 AI 服务的网络地址。",
                      "请先确认普通网页能否正常打开，重新连接网络后再次检测；若持续失败，请联系网络管理员。",
                      "The network address for this AI service could not be found.",
                      "Verify that ordinary websites load normally, reconnect to your network, and try again; contact your network administrator if this persists.")
    if proxy:
        return result("FAIL", "未能通过所选代理连接到目标服务。",
                      "请确认代理软件处于运行状态，并核对本地端口（HTTP / 混合端口）填写无误后重试。",
                      "Could not connect to the service through the selected proxy.",
                      "Ensure your proxy app is running and verify its local HTTP/Mixed port before retrying.")
    return result("FAIL", "未能直接连接到目标服务。",
                  "请确认普通网页可以正常访问，并检查 AI 应用内的代理设置及官方服务状态。",
                  "Could not connect directly to the service.",
                  "Check that ordinary websites open normally, and review your AI app's proxy settings and the service status.")


def run_doctor(args):
    zh = language(args.lang) == "zh"
    def say(chinese, english):
        print(chinese if zh else english, flush=True)

    def row(status, chinese, english):
        labels = {"OK": "通过", "CHECK": "需处理", "FAIL": "未通过", "INFO": "提示"}
        text = labels[status] if zh else status
        say(f"[{text}] {chinese}", f"[{text}] {english}")

    say(f"\n=== AI NetDoctor {__version__} | 诊断结果 ===", f"\n=== AI NetDoctor {__version__} | Diagnostic Results ===")
    say("安全声明：本次检测为只读操作，不会修改系统设置、关闭正在运行的应用或上传任何账号信息。",
        "Safety notice: These checks are read-only and do not change system settings, close running apps, or send account credentials.")
    failed = False
    needs_attention = 0
    try:
        if not args.offline:
            say("\n【第一部分：AI 服务网络连接检测】", "\n[Part 1: AI Service Network Connectivity]")
            say("当前连接方式：通过您指定的代理进行检测。" if args.proxy else "当前连接方式：直接连接网络（不读取系统或环境中的代理配置；您使用的 AI 应用可能采用不同的连接方式）。",
                "Connection route: using the proxy you specified." if args.proxy else "Connection route: direct (ignores system/environment proxies; your AI app may use a different route).")
            for provider in (args.provider,) if args.provider else TARGETS:
                name = ({"openai": "OpenAI 服务", "claude": "Claude 服务", "gemini": "Gemini 服务"}[provider] if zh else TARGETS[provider][0])
                say(f"\n正在检测 {name}，请稍候……", f"\nChecking {name}; please wait...")
                report = diagnose(provider, args.proxy, args.timeout)
                if args.repair and can_retry(report):
                    row("INFO", f"{name}：检测到临时网络波动，正在保持当前连接方式延长等待并重试一次。",
                        f"{name}: temporary network interruption detected; retrying once with a longer wait on the same route.")
                    report = diagnose(provider, args.proxy, min(30, max(15, args.timeout * 2)))
                    if report["network_reachable"]:
                        row("INFO", f"{name}：重试后已收到服务器响应，但不代表原问题已经解决。",
                            f"{name}: server responded after retry; underlying cause is not verified as resolved.")
                status, chinese, english = network_message(report)
                row(status, f"{name}：{chinese}", f"{name}: {english}")
                failed |= not report["network_reachable"]
                needs_attention += status != "OK"
            say("说明：网络连接通过仅代表本机可抵达服务器，不包含账号登录状态、可用额度或实际对话功能的验证。",
                "Note: Connectivity results cover credential-free server reachability only, not web/app login, account quota, app permissions, or model responses.")
        else:
            say("当前模式：离线自检（不访问网络）。", "Mode: offline self-check (no network access).")

        say("\n【第二部分：本机环境与工具自检】" if not args.offline else "\n【本机环境与工具自检】",
            "\n[Part 2: Local Environment and Tool Self-Check]" if not args.offline else "\n[Local Environment and Tool Self-Check]")
        try:
            found, skipped = candidates()
            if found:
                row("INFO", f"发现 {len(found)} 个名称可能与 AI 应用有关的运行进程，数量多不代表故障。",
                    f"Found {len(found)} recognized AI process candidates; multiple entries do not prove a fault.")
            else:
                row("INFO", "暂未找到已知名称的 AI 进程，可能未启动或无法识别，并不代表故障。",
                    "No recognized AI process names found; the app may be closed or unrecognized, which does not prove a fault.")
            if skipped:
                row("INFO", "部分系统受限程序无法读取状态，统计结果可能不完全。",
                    "Some system-restricted programs could not be inspected; counts may be incomplete.")
        except (OSError, ValueError):
            needs_attention += 1
            row("CHECK", "当前权限无法读取本机运行程序列表。您可直接打开系统任务管理器查看，无需手动结束任何程序。",
                "Unable to read the list of running apps. You may inspect your system task manager without closing any apps.")

        try:
            result = selftest("all")
        except (OSError, ValueError):
            row("FAIL", "无法启动工具内置自检模块，建议重新安装本工具后再进行离线检测。",
                "Could not start the built-in self-check module; please reinstall this tool and retry offline diagnosis.")
            failed = True
        else:
            passed = sum(bool(item["passed"]) for item in result["checks"])
            count = len(result["checks"])
            if result["passed"]:
                row("OK", f"工具功能自检：{passed}/{count} 项通过，本工具运行正常。",
                    f"Built-in self-check: {passed}/{count} passed; this diagnostic tool is working properly.")
            else:
                row("FAIL", f"工具功能自检：{passed}/{count} 项通过。建议重新运行离线检测，若仍未通过可向项目维护者反馈。",
                    f"Built-in self-check: {passed}/{count} passed. Retry offline diagnosis, and report an issue if it persists.")
                failed = True
            say("说明：此项自检仅用于验证本工具自身功能正常，不代表真实 AI 应用的联网、对话或模型服务正常。",
                "Note: This self-check verifies only this tool itself, not live AI app connections, chats, or model services.")
        say("\n【诊断小结】", "\n[Summary]")
        if failed:
            say("部分检测项目未通过。请先参照上述建议进行排查，完成后重新运行检测。",
                "Some checks did not pass. Please follow the recommendations above and run the check again.")
        elif needs_attention:
            say("检测已完成，但有项目需要您进一步处理。请参照上方对应建议操作。",
                "Checks completed, but some items require your attention. Please follow the corresponding recommendations above.")
        elif args.offline:
            say("本工具离线自检已全部通过。如需排查 AI 服务的网络连接问题，请返回菜单选择第 1 或第 2 项。",
                "Offline self-check passed. To troubleshoot AI network connectivity, return to the menu and choose option 1 or 2.")
        else:
            say("本次网络连接检测与工具自检均已通过；若 AI 应用仍存在异常，请重点检查应用自身的账号与配置。",
                "Network connectivity checks and the tool self-check passed. If the AI app still has issues, please check its own account and settings.")
        say("若遇到 AI 应用运行卡顿，建议先保存当前工作，再正常关闭并重新启动应用；也可通过菜单第 5 项记录其后台组件与内存变化。",
            "If an AI app becomes unresponsive, save your work and restart it normally, or use menu option 5 to monitor its background components and memory.")
        say("本次检测未修改任何电脑设置。如需导出供技术人员分析的详细报告，可使用进阶命令（check 或 mcp --json），分享前请先确认隐私安全。",
            "No system settings were changed. For detailed technical reports, use check or mcp --json and review them for privacy before sharing.")
    except KeyboardInterrupt:
        return 130
    return 1 if failed else 0
