"""Internal test subprocess. Never executes user-supplied commands."""
import json
import subprocess
import sys
import time


def main():
    scenario = sys.argv[1]
    if scenario == "timeout":
        time.sleep(8)
        return 0
    if scenario == "early-exit":
        sys.stdin.readline()  # Exit during startup after consuming the first request.
        return 3
    if scenario not in ("normal", "retained-child", "eof-control"):
        return 2
    child = None
    for line in sys.stdin:
        request = json.loads(line)
        if request["method"] == "initialize":
            result = {"protocolVersion": "2025-11-25", "capabilities": {"tools": {}},
                      "serverInfo": {"name": "synthetic", "version": "1"}}
        elif request["method"] == "tools/list":
            result = {"tools": []}
            if scenario == "retained-child":
                child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(3)"],
                                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL)
                result["_fixture_child_pid"] = child.pid
        else:
            continue
        print(json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result}), flush=True)
    if child is not None:
        child.wait(timeout=5)  # Reap our bounded helper before exiting.
    return 0


if __name__ == "__main__":
    sys.exit(main())
