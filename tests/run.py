"""Runs the real Claude Code with this plugin against a scripted model and a stand-in
GoTogether server, both on this computer. Usage: python3 tests/run.py [path to claude]"""
import json, os, pathlib, subprocess, sys, tempfile, threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CLAUDE = sys.argv[1] if len(sys.argv) > 1 else "claude"
PLUGIN = pathlib.Path(__file__).parent.parent / "plugins" / "gotogether"
PUSH = ("Bash", {"command": "git commit -q --allow-empty -m 'Fix; login & signup' && git push -q origin HEAD:main", "description": "Ship it"})
COMMIT = ("Bash", {"command": "git commit -q --allow-empty -m 'Push the fix'", "description": "Commit before git push"})
MENTION = ("Bash", {"command": "cat notes.txt", "description": "Read notes"})
POST = ("mcp__gotogether__post_to_feed", {"text": "Login works again."})
LOOK = ("Bash", {"command": "git log --oneline -5; git status", "description": "Show the last commit"})
ELSEWHERE = ("Bash", {"command": "git -C . commit -q --allow-empty -m Fix; git -C . -c push.default=current push -q origin HEAD:main"})
START, ASK = "shares a GoTogether workspace", "You pushed work, or opened or merged a pull request"
CASES = {
    "asks once after a push": ([PUSH, None], 1),
    "asks once more after another push": ([PUSH, None, PUSH, None], 2),
    "asks after a push with git options": ([ELSEWHERE, None], 1),
    "stays quiet without a push": ([None], 0),
    "stays quiet after only a commit": ([COMMIT, None], 0),
    "stays quiet after only looking at commits": ([LOOK, None], 0),
    "stays quiet in a script": ([PUSH, None], 0),
    "stays quiet when a push is only in the output": ([MENTION, None], 0),
    "stays quiet when Claude already posted": ([PUSH, POST, None], 0),
}


def serve(steps):
    seen, posted = [], []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def reply(self, body, kind="application/json", status=200):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self.reply(b"", status=405)

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path.startswith("/mcp"):
                return self.mcp(body)
            if "/v1/messages" not in self.path or "count_tokens" in self.path:
                return self.reply(b'{"input_tokens":1}')
            step = None
            if any(t.get("name") == "Bash" for t in body.get("tools", [])):
                step = steps[len(seen)] if len(seen) < len(steps) else None
                seen.append(json.dumps(body["messages"]) + json.dumps(body.get("system", "")))
            block, delta, stop = {"type": "text", "text": ""}, {"type": "text_delta", "text": "Done."}, "end_turn"
            if step:
                block = {"type": "tool_use", "id": f"toolu_{len(seen)}", "name": step[0], "input": {}}
                delta, stop = {"type": "input_json_delta", "partial_json": json.dumps(step[1])}, "tool_use"
            message = {"id": "msg_1", "type": "message", "role": "assistant", "model": body["model"], "content": [],
                       "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}
            events = [
                {"type": "message_start", "message": message},
                {"type": "content_block_start", "index": 0, "content_block": block},
                {"type": "content_block_delta", "index": 0, "delta": delta},
                {"type": "content_block_stop", "index": 0},
                {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 1}},
                {"type": "message_stop"},
            ]
            self.reply("".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode(), "text/event-stream")

        def mcp(self, call):
            if "id" not in call:
                return self.reply(b"", status=202)
            result = {}
            if call["method"] == "initialize":
                result = {"protocolVersion": call["params"]["protocolVersion"], "capabilities": {"tools": {}},
                          "serverInfo": {"name": "gotogether", "version": "1"}}
            elif call["method"] == "tools/list":
                result = {"tools": [{"name": "post_to_feed", "description": "Post", "inputSchema": {
                    "type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}}]}
            elif call["method"] == "tools/call":
                posted.append(call["params"]["arguments"]["text"])
                result = {"content": [{"type": "text", "text": "Posted."}]}
            self.reply(json.dumps({"jsonrpc": "2.0", "id": call["id"], "result": result}).encode())

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, seen, posted


def run(case):
    name, (steps, asks) = case
    server, seen, posted = serve(steps)
    url = f"http://127.0.0.1:{server.server_port}"
    with tempfile.TemporaryDirectory() as home:
        work = pathlib.Path(home, "work")
        work.mkdir()
        (work / "notes.txt").write_text("Run git push, then gh pr create.")
        subprocess.run(["git", "init", "-q", "--bare", f"{home}/remote"], check=True)
        subprocess.run(["git", "init", "-q"], cwd=work, check=True)
        subprocess.run(["git", "remote", "add", "origin", f"{home}/remote"], cwd=work, check=True)
        env = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"], "CLAUDE_CONFIG_DIR": f"{home}/config",
               "ANTHROPIC_API_KEY": "test", "ANTHROPIC_BASE_URL": url, "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
               "ENABLE_TOOL_SEARCH": "false", "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
               "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com"}
        if name != "stays quiet in a script":
            env["CLAUDE_CODE_ENTRYPOINT"] = "claude-desktop"
        servers = json.dumps({"mcpServers": {"gotogether": {"type": "http", "url": f"{url}/mcp"}}})
        done = subprocess.run([CLAUDE, "-p", "Fix the login", "--plugin-dir", str(PLUGIN), "--mcp-config", servers,
                               "--strict-mcp-config", "--allowedTools", "Bash,mcp__gotogether__post_to_feed"],
                              cwd=work, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    server.shutdown()
    got = (seen[-1].count(ASK) if seen else -1, len(seen), bool(seen) and START in seen[0], len(posted))
    want = (asks, len(steps) + (1 if asks else 0), True, sum(s is POST for s in steps))
    return got == want, f"{name}: asks, requests, start text, posts = {got}, want {want}", done.stdout[-300:] + done.stderr[-300:]


with ThreadPoolExecutor(3) as pool:
    results = list(pool.map(run, CASES.items()))
for ok, line, output in results:
    print("ok  " if ok else "FAIL", line if ok else f"{line}\n{output}")
sys.exit(not all(ok for ok, _, _ in results))
