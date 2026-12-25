# AI NetDoctor

[简体中文](https://github.com/x549d/ai-netdoctor/blob/main/README.md) | [English](https://github.com/x549d/ai-netdoctor/blob/main/README_EN.md)

AI NetDoctor is a lightweight Python CLI for AI API connectivity and local AI-agent process diagnostics. It checks DNS resolution, TCP ports, and HTTPS responses, using a direct connection or an explicitly configured HTTP(S) proxy. It displays explanations and suggested actions in the terminal and can output JSON reports.

> No API key is required. The network check tests connectivity and HTTP responses only; it does not validate keys, account quotas, permissions, or successful model requests.

## Features and Check Scope

- Check one service or all three services sequentially.
- View independent DNS, TCP, and HTTPS results and timings, with possible causes and suggested actions for problems.
- Check HTTP(S) proxy connections and HTTPS CONNECT tunnels; proxy usernames and passwords are hidden in reports.
- Read terminal reports or structured JSON for saving and scripting.

| Service name in commands | Fixed HTTPS probe URL |
| --- | --- |
| `openai` | `https://api.openai.com/v1/models` |
| `claude` | `https://api.anthropic.com/v1/models` |
| `gemini` | `https://generativelanguage.googleapis.com/v1beta/models` |

In direct mode, DNS/TCP checks target the API hostname and port 443. With a proxy, DNS/TCP checks target the proxy host and port, and HTTPS then requests the API through that proxy. HTTPS uses GET without an API key, verifies certificates, does not follow redirects, and does not read response bodies.

## Installation and Quick Start

This page describes v0.2.0. The `doctor` and `mcp` commands require v0.2.0 or later; v0.1.x supports network checks only. Check the installed version before running the new commands.

### PyPI / pipx (published versions)

Install from [PyPI](https://pypi.org/project/ai-netdoctor/) with Python 3.10 or later, then run the CLI.

```bash
python -m pip install --upgrade ai-netdoctor
ai-netdoctor --version
ai-netdoctor doctor --offline --lang en
```

If you already use pipx, `pipx install ai-netdoctor` (or `pipx upgrade ai-netdoctor` for an existing installation) installs the CLI in its own environment. Run `doctor` only if `--version` reports 0.2.0 or later. Wheels are also available on [GitHub Releases](https://github.com/x549d/ai-netdoctor/releases/latest).

### Install from source

You need **Python 3.10 or later**. Download and extract the source ZIP from the reviewed [v0.2.0 release tag](https://github.com/x549d/ai-netdoctor/releases/tag/v0.2.0), once available; before release, use the exact reviewed preview commit linked in [PR #6](https://github.com/x549d/ai-netdoctor/pull/6). Open a terminal in the directory containing `pyproject.toml`. Installation requires internet access for build and runtime dependencies; the installed offline check requires no network.

#### Windows / PowerShell

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\ai-netdoctor.exe --version
.\.venv\Scripts\ai-netdoctor.exe doctor --offline --lang en
```

You do not need to activate the virtual environment. You can also run the module:

```powershell
.\.venv\Scripts\python.exe -m ai_netdoctor doctor --offline --lang en
```

#### macOS / Linux

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/ai-netdoctor --version
.venv/bin/ai-netdoctor doctor --offline --lang en
```

Expect `AI NetDoctor 0.2.0` and `5/5` built-in simulations passed. This confirms installation and the offline simulations, **not real AI applications, models or account health**. If you see v0.1.2 or an unknown `doctor` command, check the source snapshot and virtual environment; the stable version lacks these features. If your system reports that venv or pip is missing, install the corresponding Python components through your system's package manager first.

## One-click interactive console

After installing 0.2.0, run `ai-netdoctor` in an interactive terminal to open the menu, or explicitly run:

```sh
ai-netdoctor menu --lang en
```

On Windows, after installing into the source folder's `.venv`, **double-click `start-ai-netdoctor.cmd`**. For a PyPI install, double-click the environment's Scripts/ai-netdoctor.exe or run the command above. The launcher never installs software automatically.

Choose the symptom: 1 not sure what is wrong (all services, direct), 2 one AI will not connect, 3 connection drops or proxy (safe retry), 4 check this tool offline, 5 freezes/high memory, 6 slows down after switching chats, 7 toggle Chinese/English, 0 exit. Findings, next steps and a summary are shown separately; a server response does not establish account or chat health. Pick a candidate by its number instead of typing a PID; results are in plain language. No system settings are changed or existing processes stopped; only selecting a network check sends key-free fixed HTTPS probes. Existing CLI commands and JSON stay compatible; a noninteractive invocation without arguments remains a usage error.

## Quick diagnosis for everyday users (v0.2.0)

No log-reading skills required:

```sh
ai-netdoctor doctor --lang en
ai-netdoctor doctor openai --lang en --repair
ai-netdoctor doctor --offline --lang en
```

- The first command checks three fixed API endpoints and summarizes local agent process candidates and five offline simulations in plain language. Specify one provider to check only that target. Language defaults to the system locale for Chinese/English; use `--lang zh` for Chinese.
- The second retries selected OpenAI transport timeouts or interrupted/invalid HTTP responses once, on the same route with a longer wait. Reports if an HTTP response is recovered. Never automatically retries HTTP throttling, access refusals, TLS errors, or proxy authentication errors.
- The third runs entirely offline. Successful simulations do not prove the installed client or real MCP servers work.

Explicitly use `--proxy http://127.0.0.1:7897` (example port) for proxy checks; otherwise the probe uses direct connectivity, ignoring system/environment proxies. No system settings are modified, existing processes are never killed, TLS verification and access controls are not bypassed, and no API key is sent. Plain-language steps guide manual fixes. Automatic retries can resolve transient connection interruptions but do not guarantee an app repair. An OK label applies only to that check; HTTP 401 is expected without credentials, not proof of app login, model access, or quota. Exit 1 means target reachability was not confirmed or built-in simulations failed; 0 means selected targets answered with non-407 HTTP responses and simulations passed (warnings may still need attention); 2 means invalid arguments; 130 means interrupted.

## Experimental: MCP Lifecycle Diagnostics (v0.2.0)

One CLI, no API key, no background service. The new process mode adds only the cross-platform `psutil` dependency.
These commands are available in v0.2.0 or later; v0.1.x does not include them.

```sh
ai-netdoctor mcp list
ai-netdoctor mcp watch --pid 1234 --duration 30 --interval 1
ai-netdoctor mcp watch --pid 1234 --duration 30 --json > lifecycle.json
ai-netdoctor mcp compare --pid 1234 --json > comparison.json
ai-netdoctor mcp selftest
```

1. Use `mcp list` or your OS Task Manager to find the actual Codex/Claude root PID (replace 1234).
   The list is local-only; generic Node-hosted agents may require manual PID selection.
2. Start a bounded observation, then open/close or resume a normal agent session while the tool runs.
3. Compare descendant counts and summed RSS across samples. If the root is no longer observed, previously observed descendants can still be tracked.
4. Review the JSON locally and attach only relevant, reviewed data to an existing issue or a field feedback report.

For a guided comparison, `mcp compare` prompts for a baseline, session switches and a final observation window (10 seconds each by default). Its JSON includes a separate built-in EOF control, checking whether a synthetic server stays alive with stdin open then exits when stdin is closed. Prompted phases are not verified user actions or measured EOF in the host.

The watch report excludes real PIDs, arbitrary names, command lines, paths, environment variables, credentials and conversation data; it shows allowlisted process families and relative sample times. **It does not identify individual MCP servers or infer that a process is unused**, and never stops existing processes. Counts include all observed descendants, not only MCP. Sampling can miss processes and summed RSS can double-count shared memory. Actual sample intervals may be longer because process scanning takes time. A surviving or growing process tree is an observation, not a leak verdict.

`mcp selftest` runs five small, offline synthetic stdio fixtures: normal response, timeout, early exit, a helper alive after tool discovery which the fixture then reaps, and an explicit EOF control. It exercises only the built-in fixtures, not an installed agent, a real MCP connection, or complete protocol conformance. The timeout kills only the directly owned test subprocess. No external commands or model requests are run.

Exit codes: 0 for a completed observation or all expected fixture outcomes, 1 for an unexpected fixture result, 2 for invalid arguments/unobservable root, 130 if interrupted. Observation exit 0 does not mean the observed agent is healthy.

## Commands and Common Tasks

In the examples below, replace `ai-netdoctor` with the virtual-environment executable path for your system shown above. If the environment is activated, use the command name directly.

```text
ai-netdoctor --help
ai-netdoctor --version
ai-netdoctor check --help
ai-netdoctor check {openai,claude,gemini} [--proxy URL] [--timeout SECONDS] [--json]
ai-netdoctor check --all [--proxy URL] [--timeout SECONDS] [--json]
```

Choose either one service or `--all`; they cannot be used together.

| Option | Usage |
| --- | --- |
| `--all` | Check OpenAI, Claude, and Gemini one at a time, in that order. |
| `--proxy URL` | Explicitly use an `http://` or `https://` proxy URL. Use your proxy's actual host and HTTP/Mixed port; SOCKS is not supported. |
| `--timeout SECONDS` | Set the timeout for DNS waiting, the TCP stage, and individual HTTP operations. Default: 5 seconds; must be a finite positive number. |
| `--json` | Output one JSON object instead of the terminal text report. |

```sh
ai-netdoctor check claude
ai-netdoctor check openai --proxy http://127.0.0.1:7897
ai-netdoctor check --all --proxy http://127.0.0.1:7897 --timeout 15
ai-netdoctor check gemini --json
ai-netdoctor check --all --json > report.json
```

`7897` is only an example; replace it with the proxy application's actual HTTP/Mixed port. HTTP/Mixed listeners in applications such as Clash typically use `http://127.0.0.1:<port>`, even when the target API uses HTTPS.

### JSON Reports and Exit Codes

The JSON object contains `version` and a `results` array, using the same structure even for a single service. Each result includes:

- Target and check scope: `provider`, `target`, `url`, `proxy`, `probe_scope`, `probe_host`, `probe_port`.
- UTC timestamp: `timestamp`.
- Stage results: `steps`, each with `stage`, `ok`, `message`, `elapsed_ms`, `explanation`, `possible_causes`, `recommended_actions`.
- `http_response_received` indicates whether the HTTPS probe obtained an HTTP response, including a 407 returned by the HTTP client. Without a response, `http_status` is `null`. The client may report a proxy error if a proxy refuses to establish the CONNECT tunnel.
- `network_reachable` is `true` when the HTTPS probe obtains a response other than 407. An intermediary gateway can also produce that response. The legacy `reachable` field keeps the same meaning and value.
- `api_access_verified` is always `false` for this unauthenticated probe, including on 2xx. Verifying API access requires an authenticated request from your application.
- `result`, `advice`, and `recommended_actions` provide the overall assessment and guidance.
- HTTP 429 and 503 can include a `retry_after` string. The report shows it only for a single valid value, either a delay in seconds with 1 to 10 ASCII digits (such as `"120"`) or an HTTP date.

| Exit code | Meaning |
| --- | --- |
| 0 | All targets returned an HTTP response other than 407; this includes 4xx and 5xx and does not mean API requests succeeded. |
| 1 | At least one target returned no HTTP response or returned 407; target reachability is not confirmed. |
| 2 | Invalid arguments; follow the error message to check the service name, proxy URL, timeout, or other arguments. |
| 130 | The user interrupted the operation. |

## Diagnostic Results and Step-by-Step Remedies

The terminal report displays **Explanation**, **Possible cause**, and **Suggested action** where applicable; successful stages may have no causes or suggested actions.

DNS/TCP and HTTPS are independent observations. The tool attempts HTTPS separately even when the first two stages fail. Transient failures can produce different results, so also read the final `Result` or the JSON `network_reachable` field.

### DNS: Hostname Resolution

| Result | Explanation and possible causes | What to do |
| --- | --- | --- |
| **PASS — Resolved** | The checked hostname resolved to one or more IP addresses; in proxy mode, this is the proxy host. | Continue to the TCP and HTTPS results. |
| **FAIL — No addresses returned** | The resolver finished but returned no usable IP addresses, possibly because records are missing or the result is empty. | Verify the hostname and run `nslookup <hostname>` to inspect resolution. |
| **FAIL — DNS lookup timed out** | The resolver did not answer within the waiting period; DNS may be slow or unreachable, or a VPN/firewall may interfere. | Check the network and DNS. On Windows, try `ipconfig /flushdns`, then `nslookup <hostname>`; retry with `--timeout 15`. |
| **FAIL — DNS lookup failed** | The hostname may not exist, resolution may have failed temporarily, or DNS filtering/local resolver settings may interfere. | Check the hostname and proxy URL spelling; review DNS/VPN settings, retry later, and compare resolution on another permitted network if needed. |

Replace `<hostname>` with `probe_host` from the report; in proxy mode, check the proxy hostname.

### TCP: Port Connectivity

| Result | Explanation and possible causes | What to do |
| --- | --- | --- |
| **PASS — TCP connection established** | The TCP handshake completed with the checked host and port; this does not prove HTTPS or API authentication works. | Continue to HTTPS. |
| **FAIL — TCP connection failed or timed out** | DNS returned addresses, but TCP failed; a firewall/route may block it, the destination may be unreachable, or the proxy may be stopped or use a different port. | In direct mode, check the firewall, VPN/TUN, routing, and port 443. In proxy mode, confirm the proxy is running on the correct HTTP/Mixed port, then check the local firewall and proxy upstream. |
| **FAIL — TCP not attempted** | DNS provided no IP address, so TCP could not be checked. | Follow the DNS stage's suggested actions first, then retry. |

On Windows, check a port by replacing the host and port with the values from the report:

```powershell
Test-NetConnection api.openai.com -Port 443
Test-NetConnection 127.0.0.1 -Port 7897
```

### HTTPS: HTTP Status Codes

**PASS for the HTTPS stage only means that an HTTP response was received.** Even 407 may show PASS for that stage, while the overall result still marks target reachability as unconfirmed and returns exit code 1.

| Status | Explanation and possible causes | What to do |
| --- | --- | --- |
| **2xx** | A successful HTTP response was received; this unauthenticated probe does not verify keys, permissions, quotas, or model availability. | If your application still fails, check its API key, authentication headers, project permissions, model, and request format. |
| **3xx (including 301/302)** | A redirect was returned and is not followed; the path may have changed, a gateway may rewrite it, or a captive portal may intervene. | Compare the fixed probe URL above with provider documentation and check proxy/gateway rewrite rules. If redirected to a login page, complete network access authentication. |
| **400** | The endpoint rejected the probe, possibly because it does not accept unauthenticated GET or requires other parameters/headers. | Check the method, path, version, and parameters against provider documentation. If your application also fails, inspect its request. A rejected probe does not mean all API requests are unavailable. |
| **401** | Commonly expected because the tool sends no API key. | If only the probe returns 401, an HTTPS endpoint has responded. If your application also returns 401, check its key validity and authentication headers. Never share keys publicly. |
| **403** | The server or gateway refused access, possibly because of IP, regional, account/project permission, or firewall policies. | Check provider access policies, application permissions, and the proxy/VPN egress IP; compare other network paths where policies permit. |
| **404** | The server responded, but the probe path was not found; the API version may have changed or a proxy may have rewritten the path. | Compare the fixed probe URL with current provider documentation and check gateway rewrites. If application requests work, only the probe path may be unsupported; this is not a DNS failure. |
| **407** | The proxy requires authentication; target API reachability is unconfirmed. | Check proxy credentials, scheme, host, and port, and verify the listener and upstream. Supply credentials through the `--proxy` URL if needed, taking care with command-history exposure; do not use a SOCKS-only port. |
| **429** | The service or gateway applied a rate-limit or quota policy. | Follow `Retry-After` in the terminal report when shown. Otherwise, reduce request frequency or concurrency and retry later. Check the provider dashboard for rate limits, quota, and billing, or check the gateway policy. If your application also receives 429, check its own response for retry timing. |
| **Other 4xx** | The endpoint rejected the request and may require different methods, parameters, headers, or access policies. | Consult provider documentation. If your application also fails, check its method, path, authentication, and parameters. |
| **503** | The service or gateway is temporarily unable to handle the request. | Follow `Retry-After` when shown. Otherwise, check the service-status page and retry later. |
| **Other 5xx** | The service or an intermediary gateway returned an error. | Check the service-status page and retry later. If only the proxy route fails, inspect its upstream and gateway. |
| **Other HTTP status** | An HTTP endpoint responded; the status may have a provider-specific meaning. | Consult the status documentation and use your application's response to check authentication, permissions, and request format. |

Probe URLs are fixed; the current command cannot change the API base URL, request method, or headers. These comparisons help locate problems and guide checks of application or proxy configuration.

### HTTPS: Connection and Protocol Errors

| Result | Explanation and possible causes | What to do |
| --- | --- | --- |
| **HTTPS request timed out** | An HTTP operation timed out; the target/proxy may be slow or unreachable, or network devices may drop/delay traffic. | Review DNS/TCP, the network, the proxy listener, and upstream. Try `--timeout 15` and compare direct/proxy routes where policies permit. |
| **Proxy connection or CONNECT tunnel failed** | The proxy connection or HTTPS tunnel failed, possibly because of incorrect ports, schemes, credentials, or upstream configuration. | Confirm the proxy is running on its HTTP/Mixed port, verify the URL scheme and authentication, and check routing/upstream. Use a port check to verify the listener. |
| **TLS verification or handshake failed** | TLS negotiation or certificate verification failed, possibly because of an incorrect clock, an untrusted certificate chain, or corporate HTTPS inspection. | Check date, time, time zone, and the certificate chain. On corporate networks, ask the administrator whether the organization's CA is supported by the current Python/HTTPX trust configuration, or use a permitted compatible network path. This tool has no custom CA option and ignores certificate environment variables; do not disable certificate verification. |
| **HTTPS connection could not be established** | The HTTPS client could not connect to the target or proxy, possibly because of blocked routing, proxy unavailability, or a refused connection. | Review DNS/TCP and check the firewall, VPN/TUN, proxy listener port, and upstream routing. |
| **Remote server or gateway returned an invalid response** | The remote server or an intermediary closed the connection or returned an invalid HTTP response. | Retry once to rule out a transient failure, inspect proxy/gateway logs and routing mode, and compare another network where permitted. |
| **HTTPS connection failed** | The request failed before a usable HTTP response arrived, possibly involving the network, DNS, TLS, firewall, or proxy. | Use the earlier stages to locate the problem and check the relevant settings. Try `--timeout 15` and compare direct/proxy routes where permitted. |

## Privacy and Security

- The tool does not read API keys, send model inference requests, or read HTTPS response bodies. Probes still connect to a target service or proxy, which can see the connection IP and request metadata.
- Reports show a validated `Retry-After` only for HTTP 429 and 503. They omit missing, duplicate, or invalid values and all other response headers.
- Proxy URLs can include usernames and passwords; these are removed from terminal and JSON reports, and exceptions are not copied verbatim into reports. Command-line credentials may still appear in terminal history or local process arguments.
- Reports contain hostnames, resolved IPs, proxy addresses, and timestamps. Review and redact them before saving or sharing; do not add keys or proxy credentials.
- HTTPS certificate verification stays enabled. For TLS problems, check trust configuration or contact your network administrator; do not bypass them by disabling verification.

## Limitations and Notes

- An HTTP response only proves that an endpoint responded. It does not establish provider identity, API health, keys, permissions, quotas, or model access; an intermediary gateway may respond.
- Environment proxy variables and HTTPX certificate environment variables are ignored by default (`trust_env=False`), including `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `NO_PROXY`. Pass `--proxy` explicitly when needed. VPN/TUN, system routing, and transparent proxies can still affect connections.
- Only the three fixed service URLs and HTTP(S) proxies are supported. SOCKS, custom target URLs, and custom CA command options are not supported.
- Timeouts apply separately to DNS waiting, the TCP stage, and individual HTTP operations; they are not an absolute runtime limit for the entire command. `--all` runs sequentially, so durations add up.
- The DNS stage runs the system resolver in a child process and terminates and reaps it on timeout. Starting and cleaning up that process can add a small delay. The independent HTTPS connection can still exceed the configured timeout while performing its own system DNS lookup.
- Results reflect network conditions at the time of the check. For intermittent problems, retry and compare permitted network paths.

## Contributing and feedback

- Read the [contributing guide](https://github.com/x549d/ai-netdoctor/blob/main/CONTRIBUTING.md) for local tests and the PR process.
- Read the [code of conduct](https://github.com/x549d/ai-netdoctor/blob/main/CODE_OF_CONDUCT.md) for community standards and conduct reporting.
- Read the [security policy](https://github.com/x549d/ai-netdoctor/blob/main/SECURITY.md) for private vulnerability reporting.
- File a [bug report](https://github.com/x549d/ai-netdoctor/issues/new?template=bug.yml) for a reproducible problem.
- Open a [feature request](https://github.com/x549d/ai-netdoctor/issues/new?template=feature_request.yml) to explain a need, use case, and expected outcome.
- Share [trial feedback](https://github.com/x549d/ai-netdoctor/issues/new?template=field-feedback.yml) about whether the tool helped narrow down a real connection problem.

## License

This tool is available under the [MIT License](https://github.com/x549d/ai-netdoctor/blob/main/LICENSE) and is provided "as is", without warranty.
