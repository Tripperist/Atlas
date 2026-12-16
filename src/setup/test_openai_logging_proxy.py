"""Offline tests for openai_logging_proxy.py: a fake upstream on localhost, no geniex, no model. Run from the repository root:

    python src/setup/test_openai_logging_proxy.py
"""
import contextlib
import http.client
import http.server
import io
import json
import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import openai_logging_proxy as p  # noqa: E402

SECRET = "sk-test-SECRET-VALUE"


class Upstream(http.server.BaseHTTPRequestHandler):
    """Answers like `geniex serve`: a model list, a JSON chat reply, an SSE chat reply with a tool call, and a 404."""
    protocol_version = "HTTP/1.0"
    seen = []

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/v1/models":
            self.reply(200, "application/json", json.dumps({"data": [{"id": "m1"}]}).encode())
        else:
            self.reply(404, "application/json", b'{"error":{"message":"nope"}}')

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        Upstream.seen.append({"path": self.path, "body": body, "auth": self.headers.get("Authorization")})
        req = json.loads(body)
        if req.get("stream"):
            chunks = [{"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"name": "get_weather", "arguments": '{"city":'}}]}}]},
                      {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": '"Porto"}'}}]}, "finish_reason": "tool_calls"}],
                       "usage": {"prompt_tokens": 9, "completion_tokens": 4}}]
            text = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
            self.reply(200, "text/event-stream", text.encode())
        else:
            out = {"choices": [{"message": {"content": "hello"}, "finish_reason": "stop"}], "usage": {"total_tokens": 7}}
            self.reply(200, "application/json", json.dumps(out).encode())

    def reply(self, status, ctype, data):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def serve(handler, port=0):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


class ProxyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.up = serve(Upstream)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.log_path = os.path.join(cls.tmp.name, "log.jsonl")
        proxy = p.Server(("127.0.0.1", 0), p.Proxy)
        proxy.up_host, proxy.up_port = "127.0.0.1", cls.up.server_address[1]
        proxy.full, proxy.max_content = False, 40
        proxy.lock, proxy.count, proxy.log_f = threading.Lock(), 0, open(cls.log_path, "a", encoding="utf-8")
        cls.proxy = proxy
        threading.Thread(target=proxy.serve_forever, daemon=True).start()
        cls.port = proxy.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.proxy.shutdown()
        cls.up.shutdown()
        cls.proxy.server_close()
        cls.up.server_close()
        cls.proxy.log_f.close()
        cls.tmp.cleanup()

    def call(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request(method, path, body=json.dumps(body) if body is not None else None, headers={"Content-Type": "application/json", **(headers or {})})
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, data

    def records(self):
        self.proxy.log_f.flush()
        with open(self.log_path, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def test_models_pass_through(self):
        status, data = self.call("GET", "/v1/models")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data)["data"][0]["id"], "m1")

    def test_unknown_path_keeps_the_upstream_status(self):
        status, _ = self.call("GET", "/v1/nothing")
        self.assertEqual(status, 404)

    def test_chat_reply_is_forwarded_and_summarised(self):
        req = {"model": "m1", "messages": [{"role": "system", "content": "s" * 100}, {"role": "user", "content": "hi"}],
               "tools": [{"type": "function", "function": {"name": "get_weather", "parameters": {}}}], "parallel_tool_calls": False}
        status, data = self.call("POST", "/v1/chat/completions", req)
        self.assertEqual((status, json.loads(data)["choices"][0]["message"]["content"]), (200, "hello"))
        self.assertEqual(json.loads(Upstream.seen[-1]["body"]), req)  # forwarded unchanged
        rec = self.records()[-1]["request"]
        self.assertEqual(rec["tools"]["names"], ["get_weather"])
        self.assertIs(rec["parallel_tool_calls"], False)
        self.assertEqual([m["role"] for m in rec["messages"]], ["system", "user"])
        self.assertEqual(rec["messages"][0]["content"]["chars"], 100)
        self.assertTrue(rec["messages"][0]["content"]["text"].endswith("..."))  # cut to --max-content
        self.assertEqual(self.records()[-1]["response"]["finish_reason"], "stop")

    def test_streamed_tool_call_is_assembled(self):
        status, data = self.call("POST", "/v1/chat/completions", {"model": "m1", "stream": True, "messages": [{"role": "user", "content": "x"}]})
        self.assertEqual(status, 200)
        self.assertIn(b"[DONE]", data)  # the editor still gets the raw stream
        resp = self.records()[-1]["response"]
        self.assertEqual(resp["finish_reason"], "tool_calls")
        self.assertEqual(resp["tool_calls"], [{"name": "get_weather", "arguments": '{"city":"Porto"}'}])
        self.assertEqual(resp["usage"]["completion_tokens"], 4)

    def test_api_key_is_forwarded_but_never_logged(self):
        self.call("POST", "/v1/chat/completions", {"model": "m1", "messages": []}, {"Authorization": f"Bearer {SECRET}"})
        self.assertEqual(Upstream.seen[-1]["auth"], f"Bearer {SECRET}")
        self.proxy.log_f.flush()
        with open(self.log_path, encoding="utf-8") as f:
            self.assertNotIn(SECRET, f.read())

    def test_unreachable_upstream_gives_502(self):
        proxy = p.Server(("127.0.0.1", 0), p.Proxy)
        dead = serve(Upstream)
        dead_port = dead.server_address[1]
        dead.shutdown()
        dead.server_close()
        proxy.up_host, proxy.up_port, proxy.full, proxy.max_content = "127.0.0.1", dead_port, False, 40
        proxy.lock, proxy.count = threading.Lock(), 0
        proxy.log_f = open(os.devnull, "w", encoding="utf-8")
        threading.Thread(target=proxy.serve_forever, daemon=True).start()
        try:
            c = http.client.HTTPConnection("127.0.0.1", proxy.server_address[1], timeout=10)
            c.request("GET", "/v1/models")
            r = c.getresponse()
            self.assertEqual(r.status, 502)
            self.assertIn("could not reach", r.read().decode())
            c.close()
        finally:
            proxy.shutdown()
            proxy.server_close()
            proxy.log_f.close()

    def test_a_line_is_printed_when_the_request_arrives_and_another_when_it_ends(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.call("POST", "/v1/chat/completions", {"model": "m1", "messages": [{"role": "user", "content": "x"}], "tools": [{"function": {"name": "t"}}]})
        lines = out.getvalue().splitlines()
        arrived = [x for x in lines if " -> POST" in x]
        done = [x for x in lines if " <- POST" in x]
        self.assertEqual((len(arrived), len(done)), (1, 1))
        self.assertIn("model=m1", arrived[0])
        self.assertIn("msgs=1 tools=1", arrived[0])
        self.assertLess(lines.index(arrived[0]), lines.index(done[0]))
        self.assertIn("200", done[0])

    def test_a_second_proxy_cannot_take_a_port_that_is_in_use(self):
        with self.assertRaises(OSError):
            p.Server(("127.0.0.1", self.port), p.Proxy)


if __name__ == "__main__":
    unittest.main()
