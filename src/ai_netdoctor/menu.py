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
        say("1. ChatGPT / OpenAI   2. Claude   3. Gemini   4. 全部   0. 返回",
            "1. OpenAI   2. Claude   3. Gemini   4. All   0. Back")
        selected = choice("你使用的是哪一个 AI 服务？请输入编号：", "Which AI service do you use? Enter a number: ", {"0", "1", "2", "3", "4"})
        return selected, {"1": "openai", "2": "claude", "3": "gemini", "4": None}.get(selected)

    def diagnosis(target=None, proxy=None, repair=False, offline=False):
        code = run_doctor(SimpleNamespace(
            provider=target, proxy=proxy, repair=repair, offline=offline,
            timeout=5.0, lang="zh" if zh else "en"))
        if code == 130:
            raise KeyboardInterrupt
        if code:
            say("检查完成，请先处理上方标记为“未通过”的问题。", "Some checks did not pass; see the suggested actions above.")
        else:
            say("检查完成，请看上方小结和建议。",
                "Check completed; see the summary and suggestions above.")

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
        say("识别到以下可能与 AI 应用有关的进程。请选择你要观察的应用（数量不代表故障）：",
            "Local process candidates (local only, not evidence of a fault):")
        for i, (pid, kind) in enumerate(rows, 1):
            print(f" {i:>2}. {kind} (PID {pid})")
        if skipped:
            say("部分进程无法观察。", "Some processes were not observable.")
        say("0. 返回", "0. Back")
        value = choice("请选择列表编号：", "Select number: ", {str(i) for i in range(len(rows) + 1)})
        return rows[int(value) - 1][0] if value != "0" else None

    def observe(guided):
        pid = select_process()
        if pid is None:
            return
        say("只查看所选应用的进程和内存变化，不关闭应用，不检查账号或聊天是否正常。",
            "Only observe the selected process and memory; no app is stopped and account/chat health is not checked.")
        try:
            if guided:
                say("约 90 秒：先保持空闲、再切换聊天、最后等待。无需发送新消息。",
                    "About 90 s: baseline, switch, and after, about 30 s each. Do not send model requests.")
                prompts = {
                    "baseline": ("[1/3] 暂时不要操作 AI 应用，记录初始情况。", "[1/3] Leave the AI app idle."),
                    "switch_prompt": ("[2/3] 在两个不重要的会话间切换，不发送新消息。", "[2/3] Switch between two noncritical sessions; do not send messages."),
                    "after": ("[3/3] 暂时不要操作，等待查看变化。", "[3/3] Leave it idle and wait for results."),
                }
                result = compare(pid, 30, 5, announce=lambda phase: say(*prompts[phase]))
            else:
                say("正在观察应用的进程数量和内存，约 30 秒，请稍候……", "Observing for about 30 seconds; please wait...")
                result = watch(pid, 30, 5)
        except (OSError, ValueError):
            say("该进程已退出或无法观察，请重新选择。", "Process exited or cannot be observed; select again.")
            return
        first, last = result["samples"][0], result["samples"][-1]
        seconds = last["elapsed_seconds"]
        start, end = first["descendants"], last["descendants"]
        peak = result["peak_descendants"]
        say(f"实际观察 {seconds:.1f} 秒：相关子进程开始 {start} 个，结束 {end} 个，最多 {peak} 个。",
            f"Observed {seconds:.1f} s: descendants {start} -> {end}, peak {peak}.")
        say(f"相关子进程内存占用总和最高 {result['peak_summed_rss_bytes']/1048576:.1f} MiB。",
            f"Peak observed summed descendant RSS: {result['peak_summed_rss_bytes']/1048576:.1f} MiB.")
        if last["root_state"] != "observed" or any(s["snapshot_unavailable"] or s["rss_unavailable"] for s in result["samples"]):
            say("部分进程或内存不可观察，结果可能不完整。", "Some processes or memory were not observable; results may be incomplete.")
        say("\n【本次观察结论】", "\n[What was observed]")
        if last["root_state"] != "observed":
            say("观察结束时没有确认所选应用仍在运行，信息不足，不能判断是否有异常。", "The selected root was no longer confirmed at the end; insufficient evidence.")
        elif end > start:
            say("观察结束时进程比开始多，原因还不能确认。建议稍等再观察，不要直接关闭进程。", "Extra descendants remained in this window; cause unconfirmed.")
        elif peak > start and end <= start:
            say("进程数量已回落到开始时的数量或更少。", "Observed descendant count returned to baseline or below.")
        else:
            say("这段时间进程数量没有明显增加。", "No increase in observed descendant count in this window.")
        if guided:
            passed = result["eof_control"]["passed"]
            say("本工具独立退出模拟自检：" + ("通过" if passed else "未通过"),
                "Independent built-in EOF simulation: " + ("PASS" if passed else "FAIL"))
            say("步骤是操作提示，未验证实际切换或退出时机。", "Phases are prompts only; actual switches, subscription release and cleanup timing are unverified.")
        say("注意：这些进程未必都是 AI 工具进程；内存可能重复计算，短时间观察不能判定内存泄漏。",
            "Descendants are not necessarily MCP servers; RSS may double-count and short observations cannot diagnose leaks.")

    try:
        while True:
            say(f"\n=== AI NetDoctor {__version__} | 一键诊断菜单 ===",
                f"\n=== AI NetDoctor {__version__} | Quick diagnosis menu ===")
            say("请选择你遇到的情况。工具只检查，不会擅自改变电脑设置。", "Choose the problem that best matches yours. Checks do not change your system settings.")
            say(" 1. 不知道哪里出了问题 / 检查全部 AI（直接联网）", " 1. Not sure what is wrong / check all AI services (online)")
            say(" 2. 只有某一个 AI 连不上（直接联网）", " 2. Only one AI service will not connect (online)")
            say(" 3. 网络经常断开，或者我正在使用代理（安全重试）", " 3. Connection drops or I use a proxy (safe retry)")
            say(" 4. 不想联网，只检查本工具能否正常使用", " 4. Check this tool without going online")
            say(" 5. AI 卡顿、电脑内存占用高（查看进程和内存）", " 5. AI freezes or high memory use (observe processes)")
            say(" 6. 切换聊天后变卡（对比切换前后）", " 6. AI slows down after switching chats (compare)")
            say(" 7. 切换中文 / English", " 7. Switch language (Chinese/English)")
            say(" 0. 退出", " 0. Exit")
            action = choice("请选择最符合你情况的编号：", "Enter a number and press Enter: ", set("01234567"))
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
                    route = choice("你是否使用了代理软件？请选择连接方式：", "Choose a route: ", {"0", "1", "2"})
                    if route == "0":
                        continue
                    proxy = None
                    if route == "2":
                        while True:
                            port = input(tr("在代理软件设置中查找 HTTP/Mixed 端口，输入数字（0 返回）：", "Enter local HTTP/Mixed port (0 to go back): ")).strip()
                            if port == "0":
                                break
                            if port.isascii() and port.isdecimal() and len(port) <= 5 and 1 <= int(port) <= 65535:
                                proxy = f"http://127.0.0.1:{int(port)}"
                                break
                            say("请输入 1 到 65535 的端口号。", "Enter a port from 1 to 65535.")
                        if proxy is None:
                            continue
                    say("如果网络暂时中断，工具会在同一连接方式下多等一会儿并重试一次，不改变电脑设置。",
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
