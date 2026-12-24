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
    """Return fixed status and bilingual guidance; never echo raw probe fields."""
    status = report["http_status"]
    proxy = report["probe_scope"] == "proxy"
    message = _https_message(report)
    if status == 401:
        return "OK", "已收到 HTTPS 响应（401）。本工具未发送密钥，属于预期；若应用也失败，请在应用中核对登录或密钥。", "HTTPS answered (401). Expected without a key; if your app fails, check its sign-in or key in the app."
    if status is not None and 200 <= status < 300:
        return "OK", "已收到 HTTPS 响应；未验证账户或模型调用。", "HTTPS answered; account and model access remain unverified."
    if status == 407 or message == "Proxy connection or CONNECT tunnel failed.":
        return "FAIL", "代理连接未确认。打开代理软件，确认 HTTP/Mixed 端口与 --proxy 一致，并检查代理认证。", "Proxy connection unconfirmed. Open your proxy app, match its HTTP/Mixed port to --proxy, and check proxy authentication."
    if status == 429:
        return "CHECK", "服务返回 429，可能已限流。稍后重试，检查服务用量/额度；不要连续重试。", "HTTP 429: possible throttling. Wait and check usage/quota; avoid repeated retries."
    if status == 403:
        return "CHECK", "服务拒绝请求（403）。检查账户权限、网络及服务适用地区；不要绕过访问限制。", "HTTP 403: request refused. Check account permissions, network, and supported regions; do not bypass restrictions."
    if status is not None and status >= 500:
        return "CHECK", f"服务或网关返回 {status}。先查看服务状态，稍后重试。", f"Service or gateway returned {status}. Check service status and retry later."
    if status is not None:
        return "CHECK", f"已收到 HTTP {status}；请求未确认成功。检查应用服务地址和连接设置。", f"HTTP {status} received; request success unconfirmed. Check the app's service URL and connection settings."
    if message == "TLS verification or handshake failed.":
        return "FAIL", "安全连接失败。确认电脑日期和时间正确、系统证书已更新；不要关闭证书验证。", "Secure connection failed. Check system date/time and root certificate updates; do not disable certificate verification."
    if can_retry(report):
        return "FAIL", "网络连接超时或中断。确认网络正常，可用 --repair 在同一路径自动重试一次。", "Connection timed out or was interrupted. Check your network; --repair retries once on the same route."
    if not next((s["ok"] for s in report["steps"] if s["stage"] == "dns"), False):
        return "FAIL", ("代理地址无法确认。检查代理软件及填写的地址，然后重试。" if proxy else "域名解析未成功。检查 Wi-Fi/网络连接，然后重试；若持续失败，请联系网络管理员。"), ("Proxy address unconfirmed. Check your proxy app and address, then retry." if proxy else "Name lookup failed. Check Wi-Fi/network and retry; contact your network administrator if it persists.")
    return "FAIL", ("未能连接目标。确认代理软件运行，填写正确 HTTP/Mixed 端口，然后重试。" if proxy else "未能连接目标。检查网络连接、应用的代理设置及服务状态。"), ("Could not connect. Check that your proxy is running and uses the correct HTTP/Mixed port, then retry." if proxy else "Could not connect. Check network, app proxy settings, and service status.")


def run_doctor(args):
    zh = language(args.lang) == "zh"
    def say(chinese, english):
        print(chinese if zh else english, flush=True)

    def row(status, chinese, english):
        labels = {"OK": "正常", "CHECK": "需检查", "FAIL": "未通过", "INFO": "说明"}
        text = labels[status] if zh else status
        say(f"[{text}] {chinese}", f"[{text}] {english}")

    say(f"AI NetDoctor {__version__} | 一键诊断", f"AI NetDoctor {__version__} | Quick diagnosis")
    say("只读诊断；不会修改系统设置、终止现有进程或发送 API 密钥。",
        "Read-only diagnostics; no system changes, existing process termination, or API keys.")
    failed = False
    try:
        if not args.offline:
            say("网络：使用明确指定的代理。" if args.proxy else "网络：使用直连（忽略系统/环境代理），不代表应用自身的网络路径。",
                "Network: explicitly supplied proxy." if args.proxy else "Network: direct (ignores system/environment proxies); the app may use a different route.")
            for provider in (args.provider,) if args.provider else TARGETS:
                report = diagnose(provider, args.proxy, args.timeout)
                name = TARGETS[provider][0]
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
            say("网络结果仅证明无凭证探测的响应情况，不验证网页/App 登录、账户额度、应用权限或实际模型调用。",
                "Network results cover key-free endpoint probes only, not web/app login, account quota, app permissions, or model invocation.")
        else:
            say("离线模式：不访问网络。", "Offline mode: no network access.")

        try:
            found, skipped = candidates()
            if found:
                row("INFO", f"发现 {len(found)} 个已知名称的 AI 进程候选；不是异常或 MCP 服务的证明。",
                    f"Found {len(found)} recognized AI process candidates; not proof of a fault or MCP server.")
            else:
                row("INFO", "未找到已知名称的 AI 进程；可能未运行或无法识别，并不代表故障。",
                    "No recognized AI process names found; possibly closed or unrecognized, not a fault.")
            if skipped:
                row("INFO", "部分进程不可观察，结果可能不完整。", "Some processes were not observable; results may be incomplete.")
        except (OSError, ValueError):
            row("CHECK", "本机进程列表不可读取；可以在任务管理器中查看，无需关闭进程。",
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
                row("OK", f"内置 MCP 模拟：{passed}/{count} 项通过（正常、超时、退出等）。",
                    f"Built-in MCP simulations: {passed}/{count} passed (normal, timeout, exit, etc.).")
            else:
                row("FAIL", f"内置 MCP 模拟：{passed}/{count} 项通过。请重试离线诊断，仍失败则反馈项目问题。",
                    f"Built-in MCP simulations: {passed}/{count} passed. Retry offline diagnosis; report a tool issue if it persists.")
                failed = True
            say("模拟仅验证本工具的测试场景，不代表真实 Codex/Claude MCP 连接正常。",
                "Simulations validate only built-in fixtures, not real Codex/Claude MCP connectivity.")
        say("若 AI 应用仍卡顿，请先保存工作，正常关闭并重开应用。需要深入进程排查时运行 mcp list / mcp compare。",
            "If your AI app still hangs, save your work and close/reopen it normally. For process evidence use mcp list / mcp compare.")
        say("未修改系统；若需技术报告，可手动运行 check 或 mcp 的 --json 命令并在分享前审查。",
            "No system changes made. For a technical report use check or mcp --json and review it before sharing.")
    except KeyboardInterrupt:
        return 130
    return 1 if failed else 0
