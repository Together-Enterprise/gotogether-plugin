import json
import re
from pathlib import Path

PUSH = re.compile(r"git( +-\S+( +[^\s-]\S*)?)* +push([^a-z-]|$)|gh pr (create|merge)")
ASK = (
    "[GoTogether plugin] You pushed work, or opened or merged a pull request. Could a teammate in the "
    "GoTogether workspace use the result, or something you learned? If so, before you finish, call "
    "post_to_feed once, or reply to the Feed post it answers, and tell the person in one line. If not, if "
    "this project is not that workspace's, or if GoTogether is not connected, carry on without mentioning this."
)
asked = set()


def ask_to_post(tool_name="", args=None, result=None, turn_id="", **_):
    if tool_name != "terminal" or turn_id in asked or not PUSH.search((args or {}).get("command") or ""):
        return None
    if json.loads(result).get("exit_code") != 0:
        return None
    asked.add(turn_id)
    return f"{result}\n\n{ASK}"


def register(ctx):
    ctx.register_system_prompt_section("gotogether.start", Path(__file__).with_name("start.md").read_text())
    ctx.register_hook("transform_tool_result", ask_to_post)
