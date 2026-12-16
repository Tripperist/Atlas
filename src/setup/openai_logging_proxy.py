"""A logging reverse proxy for an OpenAI-compatible server (here: `geniex serve`).

    python src/setup/openai_logging_proxy.py [--listen 127.0.0.1:18182] [--upstream 127.0.0.1:18181] [--full]

Point the editor at http://127.0.0.1:18182/v1 instead of the server. Every request is forwarded unchanged and the
reply is streamed back as it arrives. A console line is printed when each request arrives and another when its reply is finished. One JSON line per exchange goes to <log-dir>/proxy-<start time>.jsonl and a one-line
summary to the console, so a request the server rejects, or that the editor sends in a shape the server does not
expect, can be read afterwards.

What is logged: the request's fields (model, stream, stream_options, tools, tool_choice, parallel_tool_calls, ...),
the roles and sizes of the messages with a short preview of each, and for the reply the status, time to first byte,
total time and, for chat replies, the finish reason, the assembled text and tool calls, and the token usage. API keys
and cookies are never written. Message text is cut to --max-content characters unless --full is given: the requests of a
coding assistant contain your source code, so keep the log folder out of git and do not share it.

Listens on localhost only. Standard library only. Setup, with VS Code: docs/EDITOR-SETUP.md.
"""
import argparse
import datetime
import http.client
import http.server
import json
import os
import socketserver
import sys
import threading
import time

HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers", "transfer-encoding", "upgrade", "host"}
SECRET = {"authorization", "x-api-key", "api-key", "openai-api-key", "cookie", "proxy-authorization"}
SHOWN_REQUEST_KEYS = ("model", "stream", "stream_options", "temperature", "top_p", "top_k", "max_tokens", "max_completion_tokens", "tool_choice",
                      "parallel_tool_calls", "response_format", "stop", "n", "seed", "reasoning_effort", "user", "store", "metadata")


def preview(value, limit):
    if isinstance(value, str):
        return {"chars": len(value), "text": value if len(value) <= limit else value[:limit] + "..."}
    text = json.dumps(value, ensure_ascii=False)
    return {"chars": len(text), "text": text if len(text) <= limit else text[:limit] + "..."}


def summarize_message(m, limit):
    if not isinstance(m, dict):
        return preview(m, limit)
    out = {"keys": sorted(m.keys())}
    for k in ("role", "type", "name", "tool_call_id", "id"):
        if k in m:
            out[k] = m[k]
    if "content" in m and m["content"] is not None:
        c = m["content"]
        if isinstance(c, list):
            out["content_parts"] = [{"type": p.get("type") if isinstance(p, dict) else type(p).__name__,
                                     **preview((p.get("text") if isinstance(p, dict) and "text" in p else p), limit)} for p in c][:12]
        else:
            out["content"] = preview(c, limit)
    if m.get("tool_calls"):
        out["tool_calls"] = [{"name": (t.get("function") or {}).get("name"), "arguments": preview((t.get("function") or {}).get("arguments", ""), limit)}
                             for t in m["tool_calls"] if isinstance(t, dict)]
    return out


def summarize_request(body, full, limit):
    if not body:
        return None
    try:
        j = json.loads(body)
    except ValueError:
        return {"not_json_bytes": len(body), "start": body[:200].decode("utf-8", "replace")}
    if not isinstance(j, dict):
        return {"json": preview(j, limit)}
    s = {"keys": sorted(j.keys()), "bytes": len(body)}
    for k in SHOWN_REQUEST_KEYS:
        if k in j:
            s[k] = j[k]
    tools = j.get("tools")
    if isinstance(tools, list):
        s["tools"] = {"count": len(tools), "schema_chars": len(json.dumps(tools)),
                      "names": [((t.get("function") or t).get("name") if isinstance(t, dict) else None) for t in tools][:60]}
    msgs = j.get("messages") if isinstance(j.get("messages"), list) else j.get("input") if isinstance(j.get("input"), list) else None
    if msgs is not None:
        s["messages"] = [summarize_message(m, limit) for m in msgs]
        s["message_chars"] = sum(len(json.dumps(m, ensure_ascii=False)) for m in msgs)
    elif "prompt" in j:
        s["prompt"] = preview(j["prompt"], limit)
    if full:
        s["body"] = j
    return s


def summarize_sse(text, limit):
    content, calls, finish, usage, chunks, done = [], {}, None, None, 0, False
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            done = True
            continue
        try:
            j = json.loads(data)
        except ValueError:
            continue
        chunks += 1
        if j.get("usage"):
            usage = j["usage"]
        for ch in j.get("choices", []):
            d = ch.get("delta", {})
            if d.get("content"):
                content.append(d["content"])
            for tc in d.get("tool_calls") or []:
                slot = calls.setdefault(tc.get("index", 0), {"name": "", "arguments": ""})
                f = tc.get("function") or {}
                slot["name"] += f.get("name") or ""
                slot["arguments"] += f.get("arguments") or ""
            if ch.get("finish_reason"):
                finish = ch["finish_reason"]
    return {"sse_chunks": chunks, "done_marker": done, "finish_reason": finish, "usage": usage,
            "content": preview("".join(content), limit), "tool_calls": [calls[k] for k in sorted(calls)]}


def summarize_response(body, ctype, limit):
    if not body:
        return None
    text = body.decode("utf-8", "replace")
    if "event-stream" in (ctype or ""):
        return summarize_sse(text, limit)
    try:
        j = json.loads(text)
    except ValueError:
        return {"not_json_start": text[:300]}
    if not isinstance(j, dict):
        return {"json": preview(j, limit)}
    if "error" in j:
        return {"error": j["error"]}
    if isinstance(j.get("data"), list):
        return {"data_items": len(j["data"]), "ids": [d.get("id") for d in j["data"] if isinstance(d, dict)][:20]}
    out = {"keys": sorted(j.keys())}
    ch = (j.get("choices") or [{}])[0] if isinstance(j.get("choices"), list) and j.get("choices") else None
    if ch:
        m = ch.get("message") or {}
        out.update({"finish_reason": ch.get("finish_reason"), "content": preview(m.get("content") or "", limit),
                    "tool_calls": [{"name": (t.get("function") or {}).get("name"), "arguments": (t.get("function") or {}).get("arguments")} for t in (m.get("tool_calls") or [])]})
    if j.get("usage"):
        out["usage"] = j["usage"]
    return out


class Proxy(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"  # the reply ends when the connection closes, so streaming needs no chunking here

    def log_message(self, *a):  # silence the default access log
        pass

    def read_body(self):
        if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
            data = b""
            while True:
                n = int(self.rfile.readline().strip().split(b";")[0] or b"0", 16)
                if n == 0:
                    while self.rfile.readline().strip():
                        pass
                    return data
                data += self.rfile.read(n)
                self.rfile.readline()
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def handle_any(self):
        srv = self.server
        t0 = time.time()
        body = self.read_body()
        with srv.lock:
            srv.count += 1
            number = srv.count
        rec = {"n": number, "ts": datetime.datetime.now().astimezone().isoformat(timespec="milliseconds"), "method": self.command, "path": self.path,
               "client_headers": {k: ("(present, not logged)" if k.lower() in SECRET else v) for k, v in self.headers.items()
                                  if k.lower() not in {"host", "content-length", "connection", "accept-encoding"}},
               "request": summarize_request(body, srv.full, srv.max_content)}
        q = rec["request"] if isinstance(rec["request"], dict) else {}
        print(f"{datetime.datetime.now():%H:%M:%S} #{number} -> {self.command} {self.path} "
              f"model={q.get('model')} stream={q.get('stream')} msgs={len(q['messages']) if 'messages' in q else None} "
              f"tools={(q.get('tools') or {}).get('count')} bytes={len(body)}", flush=True)  # on arrival: a slow reply is otherwise silent
        captured = bytearray()
        ctype = None
        status = None
        ttfb = None
        error = None
        try:
            conn = http.client.HTTPConnection(srv.up_host, srv.up_port, timeout=3600)
            headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP and k.lower() != "content-length"}
            headers["Host"] = f"{srv.up_host}:{srv.up_port}"
            if body:
                headers["Content-Length"] = str(len(body))
            conn.request(self.command, self.path, body=body or None, headers=headers)
            resp = conn.getresponse()
            ttfb = time.time() - t0
            status = resp.status
            ctype = resp.getheader("Content-Type")
            self.send_response(resp.status, resp.reason)
            for k, v in resp.getheaders():
                if k.lower() in HOP or k.lower() in {"date", "server"}:
                    continue
                self.send_header(k, v)
            self.send_header("Connection", "close")
            self.end_headers()
            while True:
                chunk = resp.read1(65536)
                if not chunk:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
                if len(captured) < 50_000_000:
                    captured += chunk
            conn.close()
        except (BrokenPipeError, ConnectionResetError):
            error = "client disconnected before the reply was finished"
        except Exception as e:  # upstream down, timeout...
            error = repr(e)
            if status is None:
                try:
                    self.send_response(502)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps({"error": {"message": f"proxy could not reach the server: {e!r}"}}).encode())
                except OSError:
                    pass
        total = time.time() - t0
        rec.update({"status": status, "content_type": ctype, "time_to_first_byte_s": round(ttfb, 2) if ttfb is not None else None,
                    "total_s": round(total, 2), "response_bytes": len(captured), "error": error,
                    "response": summarize_response(bytes(captured), ctype, srv.max_content)})
        if srv.full and captured:
            rec["response_raw"] = captured.decode("utf-8", "replace")
        with srv.lock:
            srv.log_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            srv.log_f.flush()
        r = rec["request"] or {}
        tools = (r.get("tools") or {}).get("count") if isinstance(r, dict) else None
        msgs = len(r["messages"]) if isinstance(r, dict) and "messages" in r else None
        resp_s = rec["response"] or {}
        print(f"{datetime.datetime.now():%H:%M:%S} #{number} <- {self.command} {self.path} {status} "
              f"{'stream ' if 'event-stream' in (ctype or '') else ''}msgs={msgs} tools={tools} "
              f"ttfb={rec['time_to_first_byte_s']}s total={rec['total_s']}s finish={resp_s.get('finish_reason')} "
              f"calls={[c.get('name') for c in resp_s.get('tool_calls', [])] if isinstance(resp_s, dict) else None}"
              f"{' ERROR ' + error if error else ''}", flush=True)

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_HEAD = handle_any


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    # On Windows SO_REUSEADDR lets a second process bind a port that is already in use, and connections then go to either
    # one, so a restarted proxy could sit silent beside the old one. Only POSIX gets the option (for quick restarts).
    allow_reuse_address = os.name != "nt"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--listen", default="127.0.0.1:18182")
    ap.add_argument("--upstream", default="127.0.0.1:18181")
    ap.add_argument("--log-dir", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".atlas-local", "proxy-logs"),
                    help="where the log goes (default: .atlas-local/proxy-logs in the repository, which git ignores)")
    ap.add_argument("--full", action="store_true", help="also log full request bodies and raw replies (contains your code)")
    ap.add_argument("--max-content", type=int, default=300, help="characters of each message to keep in the log")
    a = ap.parse_args()
    lh, lp = a.listen.rsplit(":", 1)
    if lh not in ("127.0.0.1", "localhost", "::1"):
        sys.exit("refusing to listen on anything but localhost")
    uh, up = a.upstream.rsplit(":", 1)
    os.makedirs(a.log_dir, exist_ok=True)
    path = os.path.join(a.log_dir, f"proxy-{datetime.datetime.now():%Y%m%d-%H%M%S}.jsonl")
    srv = Server((lh, int(lp)), Proxy)
    srv.up_host, srv.up_port, srv.full, srv.max_content = uh, int(up), a.full, a.max_content
    srv.lock, srv.count, srv.log_f = threading.Lock(), 0, open(path, "a", encoding="utf-8")
    print(f"logging proxy on http://{a.listen}/v1 -> http://{a.upstream}/v1; log {os.path.abspath(path)}"
          f"{' (FULL bodies)' if a.full else ''}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
