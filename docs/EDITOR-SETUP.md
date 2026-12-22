# Using `geniex serve` from VS Code, with a logging proxy

How to serve a local model with `geniex serve`, put a logging proxy in front of it, and point VS Code
(GitHub Copilot Chat) at the proxy, so that when the editor and the server disagree about a request you can read
what was actually sent.

Everything runs from the repository root on the Snapdragon X2 Elite machine, in PowerShell 7.

> **Status (2026-12-16): what has actually been run.**
>
> - **Run, scripted:** `geniex serve` with `unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF:Q4_0` on the CPU (v0.13.0),
>   called directly: tool calls (single, dependent chain, `tool_choice: required`, streamed) work and a repeated
>   prompt prefix is reused. The logging proxy against that server and a small model, and its offline tests
>   (`src/setup/test_openai_logging_proxy.py`).
> - **Run, in VS Code:** one real Agent-mode session through the proxy. The Custom Endpoint entry in section 4 was
>   accepted (it had no `apiKey` line), VS Code sent chat requests with 97 tools, and the server answered with
>   structured tool calls (`run_in_terminal`). The figures in [section 7](#7-what-to-expect) come from that session.
> - **Run, scripted, on the NPU (2026-12-21):** the same model with `--compute npu` on AC power: a cold start, a
>   short-context decode, a 28,470-token prompt with two tools, and a follow-up that shares the prompt
>   ([section 7](#the-same-model-on-the-npu-scripted-2026-12-21)). Not run through an editor.
> - **Not run:** Visual Studio 2026 (whether it accepts an arbitrary OpenAI-compatible URL was not confirmed); the
>   NPU server behind VS Code; any model other than the 30B coder model.
> - **Measurements below** are single sessions, not in the benchmark history. The CPU figures come from a
>   session that was probably on battery (the proxy does not record power state); the NPU figures were taken on AC.

**Contents**

1. [What you need](#1-what-you-need)
2. [Start the server](#2-start-the-server)
3. [Start the logging proxy](#3-start-the-logging-proxy)
4. [Configure VS Code](#4-configure-vs-code)
5. [Read the log](#5-read-the-log)
6. [Stop everything](#6-stop-everything)
7. [What to expect](#7-what-to-expect)
8. [Privacy](#8-privacy)
9. [When something goes wrong](#9-when-something-goes-wrong)
10. [Tests](#10-tests)

---

## 1. What you need

- GenieX v0.13.0 or later on the PATH (`geniex --version`). See the [README](../README.md) for installing it.
- A model that supports tool calls, already pulled. Agent mode in an editor needs tool calling. The coder model
  below is a 16 GB download:

  ```powershell
  geniex pull unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF:Q4_0 --model-hub hf
  ```

- Python 3.14 (the proxy uses only the standard library, so no `uv sync` is needed to run it).
- VS Code with GitHub Copilot Chat. If your Copilot plan is Business or Enterprise, an administrator must have
  enabled the "Bring Your Own Language Model Key in VS Code" policy, or the custom endpoint will not appear.

The server and the proxy listen on `127.0.0.1` only. The proxy refuses any other address.

## 2. Start the server

Open one terminal and leave it running:

```powershell
geniex serve --compute cpu --model "unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF:Q4_0" --nctx 32768 --think=false --keepalive 3600 --skip-update
```

| Flag | Why |
| --- | --- |
| `--compute cpu` or `npu` | The NPU was much faster than the CPU in the scripted test, see [section 7](#the-same-model-on-the-npu-scripted-2026-12-21). `gpu` works again on Adreno 32.0.187.1 ([it was slow on 32.0.181.0](ADRENO-DRIVER-32.0.181.0.md)) but has not been tried behind an editor; its prefill was 284 tok/s against the NPU's 917 at 512 tokens. The flag applies to every model the server loads. |
| `--nctx 32768` | The default is 4096, far too small for an editor: an agent's first request carries the system prompt and the tool definitions, thousands of tokens before your question. |
| `--think=false` | No reasoning block in replies, which editors do not expect. |
| `--keepalive 3600` | Keeps the model loaded for an hour of idle time, so only the first request pays the load (about 30 s for this model). |
| `--skip-update` | Do not check for a newer GenieX at start. |

That is the command the VS Code session in [section 7](#7-what-to-expect) used. **On the NPU the same model was far
faster in a scripted test** (about 1 minute for a 28k-token prompt against 20 minutes); to use it, change only
`--compute`:

```powershell
geniex serve --compute npu --model "unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF:Q4_0" --nctx 32768 --think=false --keepalive 3600 --skip-update
```

The VS Code entry does not change. This NPU server has not yet been tried behind VS Code. Stop any other `geniex serve`
first: two copies of the 30B do not both fit comfortably (the CPU server's working set was 37 GB).

It listens on `127.0.0.1:18181`. Check it:

```powershell
curl.exe http://127.0.0.1:18181/v1/models
```

Do not run an NPU benchmark while `geniex serve` is up (and an NPU server holds the NPU for as long as it runs): a running
server holds QNN graphs, even with no model loaded, and the NPU run fails with `QNN_GRAPH_ERROR_INVALID_HANDLE` ([troubleshooting](../README.md#12-troubleshooting)).

## 3. Start the logging proxy

Open a second terminal:

```powershell
python src\setup\openai_logging_proxy.py
```

It listens on `127.0.0.1:18182`, forwards every request to `127.0.0.1:18181` and streams the reply back unchanged.
It prints a line when each request arrives (`-> POST ...`, with the model, the number of messages and tools, and the size) and another when the reply is finished (`<- POST ...`), so a slow reply is visible while it is still being generated. It writes one JSON record per request to
`.atlas-local\proxy-logs\proxy-<start time>.jsonl` (git ignores `.atlas-local`).

| Option | Default | Meaning |
| --- | --- | --- |
| `--listen` | `127.0.0.1:18182` | Where the editor connects. Localhost only. |
| `--upstream` | `127.0.0.1:18181` | The `geniex serve` address. |
| `--log-dir` | `.atlas-local\proxy-logs` | Where the log goes. |
| `--max-content` | `300` | Characters kept of each message. |
| `--full` | off | Also log the complete request bodies and raw replies. This writes your source code to disk, see [Privacy](#8-privacy). |

Check it, through the proxy this time:

```powershell
curl.exe http://127.0.0.1:18182/v1/models
```

## 4. Configure VS Code

1. Open the Command Palette and run **Chat: Manage Language Models** (or use the gear icon in the model picker).
2. Choose **Add Models**, then **Custom Endpoint**.
3. Enter a group name, a display name, and an API key. The server does not check keys, so any placeholder works,
   such as `local`. (Whether VS Code accepts an empty key was not established.)
4. Choose the API type **Chat Completions**. That is the API `geniex serve` implements.
5. VS Code opens `chatLanguageModels.json`. Set the model entry to point at the **proxy**, not the server:

   ```json
   [
     {
       "name": "GenieX local",
       "vendor": "customendpoint",
       "apiType": "chat-completions",
       "models": [
         {
           "id": "unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF:Q4_0",
           "name": "Qwen3-Coder 30B (local)",
           "url": "http://127.0.0.1:18182/v1/chat/completions",
           "toolCalling": true,
           "vision": false,
           "maxInputTokens": 30000,
           "maxOutputTokens": 2048
         }
       ]
     }
   ]
   ```

   The file is an array of providers; the wizard in steps 1 to 4 creates the entry and leaves `id` and `name` empty, so fill
   them in. `id` must be the model id exactly as `/v1/models` lists it, and `vision` is `false` because this model reads
   text only. This entry, without an `apiKey` line, was accepted and answered in the 2026-12-16 session. The wizard may keep the
   key in VS Code's own secret storage; if requests ever fail with an authentication error, add `"apiKey": "local"` to
   the provider. The field names are taken from the VS Code documentation's example, which is for another provider; the
   documentation says to give the full URL including the API path. `maxInputTokens` stays under the server's
   `--nctx` of 32768 so that the prompt and the reply fit.
6. Save, restart VS Code if the model does not appear, and pick it in the chat model picker. Use **Agent** mode for
   tool calls.

To connect without the proxy, change the port in `url` to `18181`.

Settings that may have changed in your VS Code version: the older `github.copilot.chat.customOAIModels` setting is
deprecated in favor of the Custom Endpoint provider, and the built-in Ollama provider is deprecated. Check the
[current documentation](https://code.visualstudio.com/docs/agent-customization/model-providers) if a menu or field
is not where this guide says.

**A system prompt helps.** `geniex serve` ignores `parallel_tool_calls: false`, and the models can call a tool
again after they already have its result. A custom instruction such as "Call one tool at a time. Once a tool
result answers the question, stop and answer" reduced this in testing (see [What to expect](#7-what-to-expect)).

## 5. Read the log

The console line printed when a reply finishes shows the path, the status, the number of messages and tools, the time to first
byte, the finish reason and the tool calls the model made. For the detail, read the JSONL:

```powershell
Get-Content (Get-ChildItem .atlas-local\proxy-logs\*.jsonl | Sort-Object LastWriteTime | Select-Object -Last 1) |
  ForEach-Object { $r = $_ | ConvertFrom-Json; [pscustomobject]@{ n = $r.n; path = $r.path; status = $r.status; total_s = $r.total_s; tools = $r.request.tools.count; finish = $r.response.finish_reason } } |
  Format-Table
```

Each record has:

- **`request`**: the field names the editor sent, `model`, `stream`, `stream_options`, `tool_choice`,
  `parallel_tool_calls`, the tools' names and schema size, and for every message its role, the size of its content
  and a preview. Look here for a field the server does not know, or a `tool_choice` it handles differently.
- **`status`, `time_to_first_byte_s`, `total_s`, `error`**: whether the server answered and how long it took.
- **`response`**: for chat requests the finish reason (`stop`, `tool_calls`, `length`), the assembled text and tool
  calls (streamed replies are put back together) and the token usage.
- **`client_headers`**: the headers the editor sent, with `Authorization`, `api-key`, `x-api-key` and cookies shown
  as "(present, not logged)".

A request the editor sent but the server rejected has a non-200 `status` and the server's error in `response`. A
request that never appears was not sent to the proxy: check the `url` in `chatLanguageModels.json`.

## 6. Stop everything

Stop each of the two processes by its process id, so that nothing else is touched:

```powershell
Get-NetTCPConnection -State Listen -LocalPort 18181,18182 | Select-Object LocalPort, OwningProcess
Stop-Process -Id <the OwningProcess of port 18182>
Stop-Process -Id <the OwningProcess of port 18181>
```

Or press Ctrl+C in each terminal. The model unloads with the server.

## 7. What to expect

### From scripted requests

Measured on this machine with the 30B coder model on the CPU, on battery (one session, not in the benchmark
history, so read the figures as indicative):

| | Result |
| --- | --- |
| First request | About 30 s extra to load the model. |
| Prompt processing | A 7,403-token prompt took 113 s, about 65 tok/s. |
| The same prefix again | A follow-up that shared the prefix took 7.1 s: the server reuses the cached prefix. |
| Text replies | Stream as they are generated; the first token arrived in 0.6 s on a short prompt. |
| Tool calls | Arrive as structured `tool_calls` with `finish_reason: tool_calls`, in two chunks once generation ends (not token by token). `tool_choice: required` works. |
| Dependent tool chains | The 30B chained correctly (look up the city, then call the weather tool for it) but, without a "stop once you have the answer" instruction, re-called a tool 3 to 4 times in the same reply. The 4B model guessed the second call's argument instead of waiting for the first result. |

### From a real Agent-mode session in VS Code

The same model and server, the prompt "create a hello world sample in .net c#", with every tool VS Code offered
enabled (97 tools, including those from MCP servers), recorded by the proxy:

| Request | Prompt tokens | Time | Result |
| --- | --- | --- | --- |
| 1: the prompt | **28,895** (97 tools, 116,308 characters of schema; the messages were 1,632 characters) | 1,327 s: 1,195 s before the first byte, then 132 s for 105 generated tokens | tool call `run_in_terminal` |
| 2: after the command was approved | 29,023, of which 28,928 came from the cache | 118 s for 90 generated tokens | tool call `run_in_terminal` |
| 3: a request without tools, apparently VS Code's own | 1,419 | 70 s for 953 generated tokens | text |

What this shows:

- **The tool definitions are almost the whole prompt.** About 28,000 of the 28,895 tokens were the 97 tools. Your
  words were a few hundred.
- **Reading a prompt this large ran at about 24 tok/s** (28,895 tokens in 1,195 s), against about 65 tok/s at 7,400 tokens.
- **Writing is slow at this depth.** About 0.8 tok/s with 29k tokens of context (105 tokens in 132 s; 90 in 106 s on the
  next request), against about 17 tok/s on request 3 at 1.4k tokens. So a cached prefix saves the reading but each
  agent step still took about two minutes.
- **Context depth, not the model, is the cost on the CPU.** Fewer tools is the first thing to try, see below.

### The same model on the NPU (scripted, 2026-12-21)

The same model and context (`--nctx 32768`) with `--compute npu`, on AC power (80 % charge, Windows "Balanced" power
scheme), GenieX v0.13.0, alone on the machine. A separate server on port 18183, called directly with streamed
requests at temperature 0, not through VS Code. The long prompt was a synthetic document (20 files, 136,524 characters,
a seeded filler with one access code hidden in it) plus two tools, asking for a `record_answer` call:

| | CPU, VS Code session (battery) | NPU, scripted (AC) |
| --- | --- | --- |
| Cold start: the first request, including the model load | about 30 s | **27 s** |
| Writing speed on a short prompt | about 17 tok/s (1.4k context) | **35.5 tok/s** |
| A prompt of about 28.5k tokens: time to the first byte | 1,195 s (about 24 tok/s) | **62 s (about 459 tok/s)** |
| Writing speed at about 28.5k tokens of context | about 0.8 tok/s | **7.2 tok/s** |
| A follow-up sharing the prompt (28,606 of 28,640 tokens cached) | 118 s | **3.7 s** |

- **The NPU did the work.** The server log names the device `HTP0` with `n_ctx=32768`, `n_batch=2048` and `n_ubatch=1024`.
  The engine counters showed the NPU adapter's compute engine busy and the Adreno 3D engine at 5 % at most. The
  sampler caught only 3 NPU samples, so read this as confirmation, not a utilization figure.
- **Prefill falls with depth, by about half.** 459 tok/s at 28.5k tokens here, against 917 tok/s on a 512-token prompt
  (`geniex-bench`, the same model and GenieX version, 2026-12-22,
  [data sheet](data/adreno-driver-32.0.181.0.md#adreno-3201871-2026-12-22)). The two runs differ in context size and NPU
  driver, so read the ratio as approximate. The 4B model's NPU prefill fell further, from 2,021 to 590 tok/s between 8k
  and 32k.
- **The answers were right.** The tool call carried the hidden code (`KESTREL-58`) and the follow-up restated it.
- **The server's own log agrees:** `prompt_tok_s=458.9`, `decode_tok_s=7.26` for the long request.

Caveats: one run, one prompt. The prompt had two tools, not VS Code's 97, so the token count matches but the tool-schema
text does not. The CPU column is from a different session, probably on battery, so the ratios mix power states (the gap is
far larger than that effect, but the exact ratios are not clean). The writing speed is `(completion tokens - 1) /
(total time - time to first byte)`. The test script is not in the repository. Not measured: the NPU behind VS Code, a
longer context than 32k, memory use, or this server with the real 97-tool request.

Not measured on the CPU: the same VS Code session with fewer tools, or another model. A QAIRT bundle's context is fixed
at 4096 tokens in its `genie_config.json`, less than an agent's first prompt; the GGUF models on the NPU use the llama.cpp
path, where `--nctx` applies.

### Send fewer tools

On the CPU this matters most. On the NPU the same 28.5k-token prompt took about a minute, so it matters less, but it
has not been measured with the real tool list. In the chat input, VS Code has a tools picker (look for the tools or sliders icon beside the model picker; its name
may differ by version) where MCP servers and extension tools can be switched off. At the measured average of about
300 tokens per tool, keeping about ten tools should bring the prompt to a few thousand tokens. That is an estimate: after
changing the selection, send a prompt and read `tools=` and `bytes=` on the proxy's arrival line, or `usage.prompt_tokens`
in the log, to see what it became.

## 8. Privacy

The log contains fragments of what the editor sent: your source files and prompts, up to `--max-content`
characters per message, and everything with `--full`.

- `.atlas-local` is ignored by Git. Keep the log out of commits, issues and uploads. Delete old logs when finished.
- API keys and cookies are never written.
- The proxy sends nothing anywhere but the local server. It listens on localhost only.
- It sees only the traffic you point at it: VS Code's other connections do not pass through it.

## 9. When something goes wrong

| Symptom | Likely cause |
| --- | --- |
| The model is not in the picker | Business/Enterprise policy for custom models is off, or the entry in `chatLanguageModels.json` has a mistake. Restart VS Code. |
| Nothing appears in the proxy log | The editor is not using the proxy's URL, or the model entry was not picked. Or two proxies are running: an older one (started before the 2026-12-16 fix, which let a second proxy share the port on Windows) answers and logs to its own file. Check with the `Get-NetTCPConnection` command in [section 6](#6-stop-everything) and stop the older one. |
| `geniex serve` fails with "bind: Only one usage of each socket address" | Port 18181 is already in use, usually by a `geniex serve` you started earlier. Find it with the `Get-NetTCPConnection` command in [section 6](#6-stop-everything), and either use that server or stop it first. |
| "SoX is not installed, some features may not work" at server start | Harmless for a text server: SoX is only for audio features. |
| `502` with "proxy could not reach the server" | `geniex serve` is not running on the `--upstream` address. |
| `404` | The `url` is missing the API path. It must end in `/chat/completions`. |
| The first reply takes minutes (or tens of minutes) | Prompt processing of the editor's first, large request on the CPU. Watch the proxy console for the `->` line: `tools=` and `bytes=` show how large it is. 97 tools made a 28,895-token prompt that took 22 minutes ([section 7](#7-what-to-expect)). Switch off tools you do not need. Later requests reuse the cached prefix, but writing stays slow while the context is large. |
| The reply is empty | An identical request sent twice may return an empty reply on some GenieX versions ([qualcomm/GenieX#1554](https://github.com/qualcomm/GenieX/issues/1554)); change the prompt. |
| Agent mode does not call tools | `toolCalling` is not `true`, or the model chosen cannot call tools. The record's `request.tools.count` shows whether tools were sent. |
| The model keeps calling the same tool | See the system-prompt note in [section 4](#4-configure-vs-code). |

## 10. Tests

The proxy has offline tests (a fake upstream on localhost, no model): pass-through, streaming, tool-call
assembly, key redaction and the 502 reply.

```powershell
python src\setup\test_openai_logging_proxy.py
```
