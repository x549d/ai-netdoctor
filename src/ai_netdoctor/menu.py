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
            say("请输入菜单中显示的对应编号。", "Please enter a valid menu number.")

    def provider():
        say("1. ChatGPT / OpenAI   2. Claude   3. Gemini   4. 全部服务   0. 返回上一级",
            "1. ChatGPT / OpenAI   2. Claude   3. Gemini   4. All services   0. Back")
        selected = choice("请选择需要检测的 AI 服务编号：", "Select the AI service to check: ", {"0", "1", "2", "3", "4"})
        return selected, {"1": "openai", "2": "claude", "3": "gemini", "4": None}.get(selected)

    def diagnosis(target=None, proxy=None, repair=False, offline=False):
        code = run_doctor(SimpleNamespace(
            provider=target, proxy=proxy, repair=repair, offline=offline,
            timeout=5.0, lang="zh" if zh else "en"))
        if code == 130:
            raise KeyboardInterrupt
        if code:
            say("检测已完成，请优先处理上方标注为“未通过”的项目。",
                "Check completed. Please address the items marked as failed above.")
        else:
            say("检测已完成，请查阅上方的诊断小结与处理建议。",
                "Check completed. Please review the summary and recommendations above.")

    def select_process():
        try:
            rows, skipped = candidates()
        except (OSError, ValueError):
            say("暂时无法读取本机运行程序列表，请稍后重试。",
                "Unable to read the local process list. Please try again later.")
            return None
        if not rows:
            say("暂未发现已知名称的 AI 进程（如 Codex、Claude、ChatGPT）。请确认应用已启动；也可能是本工具无法识别。",
                "No recognized AI process names were found. Check whether the app is running; it may also be unrecognized.")
            return None
        say("发现以下可能与 AI 应用有关的进程（同名记录不代表多个应用或故障）：",
            "Found the following candidate processes (multiple or repeated names do not prove a fault):")
        for i, (pid, kind) in enumerate(rows, 1):
            print(tr(f" {i:>2}. {kind}（进程编号 {pid}）", f" {i:>2}. {kind} (Process ID {pid})"))
        if skipped:
            say("提示：部分系统受限程序无法读取，未计入列表。",
                "Note: Some system-restricted programs could not be inspected.")
        say("如果无法确定哪个进程对应你的问题，请选 0 返回；本工具无法确认对话归属。", "If unsure which process is relevant, choose 0 to go back; chat ownership is not verified.")
        say("0. 返回上一级", "0. Back")
        value = choice("请输入需要观察的列表编号：", "Select a list number: ", {str(i) for i in range(len(rows) + 1)})
        return rows[int(value) - 1][0] if value != "0" else None

    def observe(guided):
        pid = select_process()
        if pid is None:
            return
        say("说明：本次仅记录所选应用的后台组件数量与内存占用变化，不会关闭任何程序，也不涉及账号或对话状态检查。",
            "Note: This only records background component counts and memory usage for the selected app. No app will be closed, and account or chat health is not checked.")
        try:
            if guided:
                say("本次对比约需 90 秒，分为“静置记录—切换对话—再次静置”三个阶段，期间无需发送新消息。",
                    "This guided check takes about 90 seconds across three stages (idle, switch chats, idle again). Do not send new messages.")
                prompts = {
                    "baseline": ("[第 1/3 阶段] 请暂时不要操作该 AI 应用，正在记录初始状态。", "[Stage 1/3] Please leave the AI app idle while the baseline is recorded."),
                    "switch_prompt": ("[第 2/3 阶段] 请在两个普通对话窗口之间切换，期间无需发送新消息。", "[Stage 2/3] Please switch between two ordinary chat sessions without sending new messages."),
                    "after": ("[第 3/3 阶段] 请再次保持静置，等待记录最终变化。", "[Stage 3/3] Please leave the app idle again while final changes are recorded."),
                }
                result = compare(pid, 30, 5, announce=lambda phase: say(*prompts[phase]))
            else:
                say("正在记录所选应用的后台组件数量与内存变化，约需 30 秒，请稍候……",
                    "Recording background components and memory usage for about 30 seconds; please wait...")
                result = watch(pid, 30, 5)
        except (OSError, ValueError):
            say("所选应用已退出或无法继续读取状态，请重新选择。",
                "The selected app has closed or can no longer be inspected. Please select again.")
            return
        first, last = result["samples"][0], result["samples"][-1]
        seconds = last["elapsed_seconds"]
        start, end = first["descendants"], last["descendants"]
        peak = result["peak_descendants"]
        say(f"记录时长约 {seconds:.1f} 秒：关联后台组件初始 {start} 个，结束 {end} 个，期间峰值 {peak} 个。",
            f"Recorded for {seconds:.1f} s: background components started at {start}, ended at {end}, with a peak of {peak}.")
        say(f"关联后台组件累计内存占用峰值约为 {result['peak_summed_rss_bytes']/1048576:.1f} MiB。",
            f"Peak combined memory usage of background components: {result['peak_summed_rss_bytes']/1048576:.1f} MiB.")
        if last["root_state"] != "observed" or any(s["snapshot_unavailable"] or s["rss_unavailable"] for s in result["samples"]):
            say("提示：部分后台组件或内存数据因系统权限受限未能读取，统计结果可能不完全。",
                "Note: Some background components or memory readings were inaccessible, so results may be incomplete.")
        say("\n【观察结论】", "\n[Observation Summary]")
        if last["root_state"] != "observed":
            say("观察结束时未能确认所选应用仍在运行，信息不足，暂无法判断是否存在异常。",
                "The selected app was no longer confirmed running at the end; there is insufficient information to assess anomalies.")
        elif end > start:
            say("观察结束时后台组件数量高于初始值，但具体原因尚无法确认。建议稍后再次观察，请勿直接强制关闭程序。",
                "Background component count remained higher than at the start, though the cause is unconfirmed. Consider checking again later rather than force-closing programs.")
        elif peak > start and end <= start:
            say("后台组件数量在上升后已回落至初始水平或更低。",
                "Background component count rose temporarily and has returned to or below the starting level.")
        else:
            say("本次观察期间，后台组件数量未出现明显增长。",
                "No noticeable increase in background component count was observed during this period.")
        if guided:
            passed = result["eof_control"]["passed"]
            say("工具内置关闭响应自检：" + ("通过" if passed else "未通过"),
                "Built-in exit-handling self-check: " + ("PASS" if passed else "FAIL"))
            say("说明：上述阶段仅为操作引导，工具不会验证您是否实际切换了对话或具体的资源释放时机。",
                "Note: Stage prompts are guidance only; actual chat switches, session release, and cleanup timing are not verified.")
        say("提示：统计结果仅包含观察到的相关子进程，并不一定是 MCP 服务，内存数值可能存在重复计入，短时间观察不足以直接判定内存泄漏。",
            "Note: Counts include observed descendant processes, not necessarily MCP servers. Combined memory may be double-counted, and a short observation cannot confirm a memory leak.")

    try:
        while True:
            say(f"\n=== AI NetDoctor {__version__} | 诊断向导 ===",
                f"\n=== AI NetDoctor {__version__} | Diagnostic Menu ===")
            say("请根据遇到的问题选择对应编号。本工具仅执行只读检测，不会更改电脑设置。",
                "Select the option that best matches your issue. All checks are read-only and do not change system settings.")
            say(" 1. 不知道哪里出了问题（检查 OpenAI、Claude、Gemini 服务地址，直连）", " 1. Not sure what is wrong (check OpenAI, Claude, Gemini endpoints directly)")
            say(" 2. 只有一个 AI 连不上（检测单个服务地址，直连）", " 2. Check network connectivity for one AI service (online)")
            say(" 3. 网络经常断开，或我在使用代理（安全重试）", " 3. Unstable network or proxy check (with safe retry)")
            say(" 4. 不想联网，只检查本工具是否正常", " 4. Check this tool offline (no network access)")
            say(" 5. AI 卡顿、内存占用高（观察后台进程和内存）", " 5. Check AI app slowdowns or high memory usage (monitor app)")
            say(" 6. 切换对话后变卡（对比切换前后状态）", " 6. Check slowdowns after switching chats (before/after comparison)")
            say(" 7. 切换界面语言（中文 / English）", " 7. Switch language (Chinese / English)")
            say(" 0. 退出程序", " 0. Exit")
            action = choice("请输入对应编号并按回车键：", "Enter a number and press Enter: ", set("01234567"))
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
                    say("1. 直接连接网络（不使用系统代理）  2. 通过本机代理软件连接（HTTP / 混合端口）  0. 返回上一级",
                        "1. Direct connection (ignores system proxies)  2. Local proxy app (HTTP / Mixed port)  0. Back")
                    route = choice("请选择当前的网络连接方式：", "Select your connection method: ", {"0", "1", "2"})
                    if route == "0":
                        continue
                    proxy = None
                    if route == "2":
                        while True:
                            port = input(tr("请查看代理软件设置中的本地端口（通常标为 HTTP 或混合端口），输入数字（输入 0 返回）：",
                                            "Find the local HTTP or Mixed port in your proxy app settings and enter the number (0 to go back): ")).strip()
                            if port == "0":
                                break
                            if port.isascii() and port.isdecimal() and len(port) <= 5 and 1 <= int(port) <= 65535:
                                proxy = f"http://127.0.0.1:{int(port)}"
                                break
                            say("端口号无效，请输入 1 到 65535 之间的整数。", "Invalid port. Please enter a number between 1 and 65535.")
                        if proxy is None:
                            continue
                    say("若遇临时连接超时或中断，工具将在保持当前连接方式不变的前提下，延长等待时间并重试一次，不会更改系统设置。",
                        "If a temporary timeout or interruption occurs, this tool will wait longer and retry once on the same route without changing system settings or security checks.")
                    diagnosis(target=target, proxy=proxy, repair=True)
            elif action == "4":
                diagnosis(offline=True)
            elif action in {"5", "6"}:
                observe(guided=action == "6")
            input(tr("\n按回车键返回主菜单……", "\nPress Enter to return to the menu..."))
    except EOFError:
        return 0
    except KeyboardInterrupt:
        say("\n已退出程序，未对系统设置做任何修改。", "\nExited without modifying any system settings.")
        return 130
