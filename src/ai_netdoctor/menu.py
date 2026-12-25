"""Lightweight, bilingual interactive console. Existing CLI remains available."""
from types import SimpleNamespace

from . import __version__
from .doctor import language, run_doctor
from .lifecycle import candidates, compare, watch


def run_menu(lang=None):
    zh = language(lang) == "zh"

    def tr(cn, en):
        return cn if zh else en

    def say(cn, en):
        print(tr(cn, en), flush=True)

    def choice(cn, en, allowed, default=None):
        while True:
            value = input(tr(cn, en)).strip()
            if not value and default is not None:
                value = default
            if value in allowed:
                return value
            say("请输入菜单中有效的编号。", "Enter a valid menu number.")

    def provider():
        say("1. OpenAI   2. Claude   3. Gemini   4. 全部   0. 返回",
            "1. OpenAI   2. Claude   3. Gemini   4. All   0. Back")
        selected = choice("选择服务：", "Select a provider: ", {"0", "1", "2", "3", "4"})
        return selected, {"1": "openai", "2": "claude", "3": "gemini", "4": None}.get(selected)

    def diagnosis(target=None, proxy=None, repair=False, offline=False):
        code = run_doctor(SimpleNamespace(
            provider=target, proxy=proxy, repair=repair, offline=offline,
            timeout=5.0, lang="zh" if zh else "en"))
        if code == 130:
            raise KeyboardInterrupt
        if code:
            say("部分检查未通过，请查看上面的处理建议。", "Some checks did not pass; see the suggested actions above.")
        else:
            say("本轮检查完成；如有“需检查”项目，请按提示处理。",
                "Check completed; follow guidance for any CHECK items.")

    def select_process():
        try:
            rows, skipped = candidates()
        except (OSError, ValueError):
            say("无法读取本机进程列表，请检查权限后重试。", "Cannot read local process list; check permissions and retry.")
            return None
        if not rows:
            say("没有识别到 AI 进程。请打开 Codex/Claude 后重试。",
                "No recognized AI processes. Open Codex/Claude and retry.")
            return None
        say("本地进程候选（仅本机查看，不是异常判定）：",
            "Local process candidates (local only, not evidence of a fault):")
        for i, (pid, kind) in enumerate(rows, 1):
            print(f" {i:>2}. {kind} (PID {pid})")
        if skipped:
            say("部分进程无法观察。", "Some processes were not observable.")
        say("0. 返回", "0. Back")
        value = choice("请选择编号：", "Select number: ", {str(i) for i in range(len(rows) + 1)})
        return rows[int(value) - 1][0] if value != "0" else None

    def observe(guided):
        pid = select_process()
        if pid is None:
            return
        say("仅观察所选进程；不结束任何现有进程，也不验证真实 MCP 连接。",
            "Observe the selected process only; no existing processes stopped or actual MCP connectivity verified.")
        try:
            if guided:
                say("约 90 秒：基线、切换、切换后各约 30 秒，不发送模型请求。",
                    "About 90 s: baseline, switch, and after, about 30 s each. Do not send model requests.")
                prompts = {
                    "baseline": ("[1/3] 保持 AI 应用空闲。", "[1/3] Leave the AI app idle."),
                    "switch_prompt": ("[2/3] 在两个不重要的会话间切换，不发送新消息。", "[2/3] Switch between two noncritical sessions; do not send messages."),
                    "after": ("[3/3] 保持空闲，等待结果。", "[3/3] Leave it idle and wait for results."),
                }
                result = compare(pid, 30, 5, announce=lambda phase: say(*prompts[phase]))
            else:
                say("正在观察约 30 秒，请稍候……", "Observing for about 30 seconds; please wait...")
                result = watch(pid, 30, 5)
        except (OSError, ValueError):
            say("该进程已退出或无法观察，请重新选择。", "Process exited or cannot be observed; select again.")
            return
        first, last = result["samples"][0], result["samples"][-1]
        seconds = last["elapsed_seconds"]
        start, end = first["descendants"], last["descendants"]
        peak = result["peak_descendants"]
        say(f"观察 {seconds:.1f} 秒：子进程数量 {start} → {end}，最高 {peak}。",
            f"Observed {seconds:.1f} s: descendants {start} -> {end}, peak {peak}.")
        say(f"子进程 RSS 内存总和（已观察）最高 {result['peak_summed_rss_bytes']/1048576:.1f} MiB。",
            f"Peak observed summed descendant RSS: {result['peak_summed_rss_bytes']/1048576:.1f} MiB.")
        if last["root_state"] != "observed" or any(s["snapshot_unavailable"] or s["rss_unavailable"] for s in result["samples"]):
            say("部分进程或内存不可观察，结果可能不完整。", "Some processes or memory were not observable; results may be incomplete.")
        if end > start:
            say("本次窗口内额外子进程仍存在，原因未确认。", "Extra descendants remained in this window; cause unconfirmed.")
        elif peak > start and end <= start:
            say("子进程数量已回落至基线或更低。", "Observed descendant count returned to baseline or below.")
        else:
            say("本次窗口内未观察到子进程数量增加。", "No increase in observed descendant count in this window.")
        if guided:
            passed = result["eof_control"]["passed"]
            say("独立内置 EOF 模拟：" + ("通过" if passed else "未通过"),
                "Independent built-in EOF simulation: " + ("PASS" if passed else "FAIL"))
            say("阶段仅为操作提示，未验证实际切换、订阅释放或清理延迟。", "Phases are prompts only; actual switches, subscription release and cleanup timing are unverified.")
        say("子进程不一定是 MCP；内存总和可能重复计算，短时间观察不能判定泄漏。",
            "Descendants are not necessarily MCP servers; RSS may double-count and short observations cannot diagnose leaks.")

    try:
        while True:
            say(f"\n=== AI NetDoctor {__version__} | 一键诊断菜单 ===",
                f"\n=== AI NetDoctor {__version__} | Quick diagnosis menu ===")
            say(" 1. 一键诊断（全部服务，直连）", " 1. Quick diagnosis (all providers, direct)")
            say(" 2. 单独检查 AI 服务", " 2. Check one AI provider")
            say(" 3. 安全重试 / 本地代理检查", " 3. Safe retry / local proxy check")
            say(" 4. 纯离线自检", " 4. Offline checks only")
            say(" 5. AI 进程观察", " 5. Observe AI processes")
            say(" 6. 会话切换前后对比", " 6. Compare before/after session switches")
            say(" 7. Language / 切换语言", " 7. Switch language (Chinese/English)")
            say(" 0. 退出", " 0. Exit")
            action = choice("请输入编号并按回车：", "Enter a number and press Enter: ", set("01234567"))
            if action == "0":
                return 0
            if action == "7":
                zh = not zh
                continue
            if action == "1":
                diagnosis()
            elif action in {"2", "3"}:
                selected, target = provider()
                if selected == "0":
                    continue
                if action == "2":
                    diagnosis(target=target)
                else:
                    say("1. 直连（不使用环境代理）  2. 本机 HTTP/Mixed 代理  0. 返回",
                        "1. Direct (ignores environment proxies)  2. Local HTTP/Mixed proxy  0. Back")
                    route = choice("选择连接方式：", "Choose a route: ", {"0", "1", "2"})
                    if route == "0":
                        continue
                    proxy = None
                    if route == "2":
                        while True:
                            port = input(tr("输入本机 HTTP/Mixed 端口（0 返回）：", "Enter local HTTP/Mixed port (0 to go back): ")).strip()
                            if port == "0":
                                break
                            if port.isascii() and port.isdecimal() and len(port) <= 5 and 1 <= int(port) <= 65535:
                                proxy = f"http://127.0.0.1:{int(port)}"
                                break
                            say("请输入 1 到 65535 的端口号。", "Enter a port from 1 to 65535.")
                        if proxy is None:
                            continue
                    say("只在暂时性超时或连接中断时原路重试一次，不修改系统或绕过证书验证。",
                        "Retry selected transient timeouts or interruptions once on the same route; no settings changes or TLS bypass.")
                    diagnosis(target=target, proxy=proxy, repair=True)
            elif action == "4":
                diagnosis(offline=True)
            elif action in {"5", "6"}:
                observe(guided=action == "6")
            input(tr("\n按回车键返回菜单……", "\nPress Enter to return to the menu..."))
    except EOFError:
        return 0
    except KeyboardInterrupt:
        say("\n已退出，没有修改系统设置。", "\nExited without modifying system settings.")
        return 130
