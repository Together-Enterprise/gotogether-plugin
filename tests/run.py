"""Runs the real Claude Code, Codex or Hermes with this plugin against a scripted model and a stand-in
GoTogether server, both on this computer. Usage: python3 tests/run.py [path to claude, codex or hermes]"""
import contextlib, json, os, pathlib, shutil, signal, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOOL = sys.argv[1] if len(sys.argv) > 1 else "claude"
CODEX, HERMES = (name in pathlib.Path(TOOL).name for name in ("codex", "hermes"))
REPO = pathlib.Path(__file__).resolve().parent.parent
PLUGIN = REPO / "plugins" / "gotogether"
HERMES_PLUGIN = REPO / "plugins" / "gotogether-hermes"
PUSH = ("Bash", {"command": "git commit -q --allow-empty -m 'Fix; login & signup' && git push -q origin HEAD:main", "description": "Ship it"})
COMMIT = ("Bash", {"command": "git commit -q --allow-empty -m 'Push the fix'", "description": "Commit before git push"})
MENTION = ("Bash", {"command": "cat notes.txt", "description": "Read notes"})
POST = ("mcp__gotogether__post_to_feed", {"text": "Login works again."})
LOOK = ("Bash", {"command": "git log --oneline -5; git status", "description": "Show the last commit"})
ELSEWHERE = ("Bash", {"command": "git -C . commit -q --allow-empty -m Fix; git -C . -c push.default=current push -q origin HEAD:main"})
FAILED = ("Bash", {"command": "git push -q nowhere HEAD:main"})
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
    "stays quiet when the agent already posted": ([PUSH, POST, None], 0),
}
if HERMES:
    # Hermes asks in the push's own result, so the agent answers before its last message.
    CASES = {name: case for name, case in CASES.items() if name not in (
        "asks once more after another push", "stays quiet in a script", "stays quiet when the agent already posted")} | {
        "asks once when a turn pushes twice": ([PUSH, PUSH, None], 1),
        "lets the agent post after it asks": ([PUSH, POST, None], 1),
        "stays quiet after a push that failed": ([FAILED, None], 0),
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
            if self.path.endswith("/responses"):
                return self.codex(body)
            if self.path.endswith("/chat/completions"):
                return self.hermes(body)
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

        def codex(self, body):
            step = steps[len(seen)] if len(seen) < len(steps) else None
            seen.append(json.dumps(body["input"]))
            item = {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "Done."}]}
            if step:
                name, args = ("exec_command", {"cmd": step[1]["command"]}) if step[0] == "Bash" else ("post_to_feed", step[1])
                item = {"type": "function_call", "call_id": f"call_{len(seen)}", "name": name, "arguments": json.dumps(args)}
                if step[0] != "Bash":
                    item["namespace"] = "mcp__gotogether"
            events = [
                {"type": "response.created", "response": {"id": "r"}},
                {"type": "response.output_item.done", "output_index": 0, "item": item},
                {"type": "response.completed", "response": {"id": "r", "usage": {
                    "input_tokens": 1, "output_tokens": 1, "total_tokens": 2}}},
            ]
            self.reply("".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode(), "text/event-stream")

        def hermes(self, body):
            step = None
            if any(t["function"]["name"] == "terminal" for t in body.get("tools", [])):
                step = steps[len(seen)] if len(seen) < len(steps) else None
                seen.append(json.dumps(body["messages"]))
            delta, stop = {"role": "assistant", "content": "Done."}, "stop"
            if step:
                call = {"name": "terminal" if step[0] == "Bash" else step[0], "arguments": json.dumps(step[1])}
                delta = {"role": "assistant", "tool_calls": [{"index": 0, "id": f"call_{len(seen)}", "type": "function", "function": call}]}
                stop = "tool_calls"
            chunk = {"id": "c", "created": 1, "model": body["model"]}
            usage = {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
            if not body.get("stream"):
                return self.reply(json.dumps(chunk | {"object": "chat.completion", "usage": usage, "choices": [
                    {"index": 0, "message": delta, "finish_reason": stop}]}).encode())
            events = [{"choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
                      {"choices": [{"index": 0, "delta": {}, "finish_reason": stop}], "usage": usage}]
            self.reply(("".join(f"data: {json.dumps(chunk | {'object': 'chat.completion.chunk'} | e)}\n\n" for e in events)
                        + "data: [DONE]\n\n").encode(), "text/event-stream")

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


def run_claude(home, work, env, url, script):
    env |= {"HOME": os.environ["HOME"], "CLAUDE_CONFIG_DIR": f"{home}/config", "ANTHROPIC_API_KEY": "test",
            "ANTHROPIC_BASE_URL": url, "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "ENABLE_TOOL_SEARCH": "false"}
    if not script:
        env["CLAUDE_CODE_ENTRYPOINT"] = "claude-desktop"
    servers = json.dumps({"mcpServers": {"gotogether": {"type": "http", "url": f"{url}/mcp"}}})
    return subprocess.run([TOOL, "-p", "Fix the login", "--plugin-dir", str(PLUGIN), "--mcp-config", servers,
                           "--strict-mcp-config", "--allowedTools", "Bash,mcp__gotogether__post_to_feed"],
                          cwd=work, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)


def run_codex(home, work, env, url, script):
    copy = shutil.copytree(REPO, f"{home}/plugin", ignore=shutil.ignore_patterns(".git"))
    mcp = pathlib.Path(copy, "plugins/gotogether/.mcp.json")
    mcp.write_text(mcp.read_text().replace("https://api.gotogether.ai", url))
    config = pathlib.Path(home, "codex", "config.toml")
    config.parent.mkdir()
    env |= {"HOME": home, "CODEX_HOME": str(config.parent), "TEST_KEY": "test"}
    if not script:
        env["CODEX_INTERNAL_ORIGINATOR_OVERRIDE"] = "codex-tui"
    codex = lambda *args: subprocess.run([TOOL, *args], cwd=work, env=env, stdin=subprocess.DEVNULL,
                                         capture_output=True, text=True, timeout=60)
    codex("plugin", "marketplace", "add", copy)
    codex("plugin", "add", "gotogether@gotogether")
    config.write_text(f'''model = "gpt-test"
model_provider = "test"
[model_providers.test]
name = "test"
base_url = "{url}/v1"
env_key = "TEST_KEY"
wire_api = "responses"
''' + config.read_text())
    return codex("exec", "--dangerously-bypass-hook-trust", "--dangerously-bypass-approvals-and-sandbox", "Fix the login")


def stop_hermes(home):
    # Hermes leaves a background process running for each of its folders.
    with contextlib.suppress(FileNotFoundError, ProcessLookupError):
        pid = json.loads(pathlib.Path(home, "gateway.pid").read_text())["pid"]
        os.kill(pid, signal.SIGTERM)
        while True:
            os.kill(pid, 0)
            time.sleep(0.1)


def run_hermes(home, work, env, url, script):
    # Profiles share one Hermes runtime, which takes half a gigabyte.
    config = pathlib.Path(SHARED, ".hermes", "profiles", pathlib.Path(home).name)
    shutil.copytree(HERMES_PLUGIN, config / "plugins" / "gotogether")
    (config / ".env").write_text("OPENAI_API_KEY=test\n")
    (config / "config.yaml").write_text(f"""model: {{provider: custom, base_url: "{url}/v1", default: test, context_length: 128000}}
agent: {{api_max_retries: 1}}
telemetry: {{shared_metrics: {{enabled: false, send: false}}}}
updates: {{check: false}}
security: {{allow_lazy_installs: false}}
models_dev: {{url: "http://127.0.0.1:9/api.json"}}
plugins: {{enabled: [gotogether]}}
mcp_servers: {{gotogether: {{url: "{url}/mcp"}}}}
""")
    env |= {"HOME": SHARED, "HERMES_HOME": str(config)}
    try:
        return subprocess.run([TOOL, "chat", "--yolo", "-q", "Fix the login"], cwd=work, env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=120)
    finally:
        stop_hermes(config)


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
        env = {"PATH": os.environ["PATH"], "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
               "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com"}
        done = (run_codex if CODEX else run_hermes if HERMES else run_claude)(home, work, env, url, name == "stays quiet in a script")
    server.shutdown()
    got = (seen[-1].count(ASK) if seen else -1, len(seen), bool(seen) and START in seen[0], len(posted))
    want = (asks, len(steps) + (1 if asks and not HERMES else 0), True, sum(s is POST for s in steps))
    return got == want, f"{name}: asks, requests, start text, posts = {got}, want {want}", done.stdout[-300:] + done.stderr[-300:]


assert (HERMES_PLUGIN / "start.md").read_text() == (PLUGIN / "hooks" / "start.md").read_text(), "start.md differs"
with ThreadPoolExecutor(3) as pool, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as SHARED:
    if HERMES:
        subprocess.run([TOOL, "plugins", "list"], env={"PATH": os.environ["PATH"], "HOME": SHARED, "HERMES_HOME": f"{SHARED}/.hermes"},
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=300)
    results = list(pool.map(run, CASES.items()))
    stop_hermes(f"{SHARED}/.hermes")
for ok, line, output in results:
    print("ok  " if ok else "FAIL", line if ok else f"{line}\n{output}")
sys.exit(not all(ok for ok, _, _ in results))
