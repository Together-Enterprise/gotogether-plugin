#!/bin/sh
# After a commit or a pull request, asks Claude once, when it stops, whether to post.
# A file named after the session marks work that Claude hasn't been asked about yet.
# In scripts and SDK runs the last message is the result, so asking would replace it.
case "$CLAUDE_CODE_ENTRYPOINT" in sdk*) exit 0 ;; esac
input=$(cat)
session=$(printf '%s' "$input" | sed -n 's/.*"session_id" *: *"\([A-Za-z0-9-]*\)".*/\1/p')
[ -n "$session" ] && [ -n "$CLAUDE_PLUGIN_DATA" ] || exit 0
mark="$CLAUDE_PLUGIN_DATA/$session"

case "$input" in
*'"hook_event_name":"Stop"'*)
  rm "$mark" 2>/dev/null || exit 0
  printf '%s' '{"hookSpecificOutput":{"hookEventName":"Stop","additionalContext":"You committed, or opened or merged a pull request. Could a teammate in the GoTogether workspace use the result, or something you learned? If so, call post_to_feed once, or reply to the Feed post it answers, and tell the person in one line. If not, if this project is not that workspace'"'"'s, or if GoTogether is not connected, reply only: Nothing to post to the Feed."}}'
  ;;
*'"tool_name":"mcp__'*) rm -f "$mark" ;;
*)
  # The command only: its description and output can mention commits too.
  printf '%s' "${input%%\"tool_response\"*}" |
    grep -Eo '"command" *: *"([^"\\]|\\.)*"' |
    grep -Eq 'git( +-[^ ]+( +[^ -][^ ]*)?)* +commit([^a-z-]|$)|gh pr (create|merge)' || exit 0
  mkdir -p "$CLAUDE_PLUGIN_DATA" && : >"$mark"
  ;;
esac
