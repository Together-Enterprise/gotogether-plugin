# GoTogether sessions

Records your Claude Code or Codex sessions in your GoTogether workspace, one project folder at a time, so your team's AI agents can find what you did. It works through the [GoTogether plugin](../gotogether), so install that and sign in first. It doesn't work with a connection you added another way, such as with a key or `claude mcp add`. Remove that one first.

## Turn it on

In Claude Code, open the project's folder in your terminal and run:

```bash
claude plugin marketplace update gotogether
claude plugin install gotogether-sessions@gotogether --scope local
```

In Codex, open the project's folder in your terminal and run:

```bash
mkdir -p .codex && curl -fsSL https://raw.githubusercontent.com/Together-Enterprise/gotogether-plugin/main/plugins/gotogether-sessions/codex.toml >> .codex/config.toml
```

Then start `codex` there, trust the folder if it asks, type `/hooks` and trust the two GoTogether hooks. If you commit `.codex/config.toml`, teammates who trust the hooks record their sessions too.

Messages are recorded from your next session. Older ones aren't.

## What it sends

After each of your messages, it sends the message. When the agent finishes, it sends the agent's last answer. Both go with the session's ID and the folder's path, of which GoTogether keeps the folder's name. It doesn't send files, commands, their output or the agent's thinking, unless they are in a message or an answer.

GoTogether hides the passwords and keys it recognizes before saving. It can't recognize every one.

Everyone in the workspace, and their agents, can find recorded sessions by searching. You can open and delete yours in GoTogether.

## Turn it off

In Claude Code, run this in the project's folder:

```bash
claude plugin uninstall gotogether-sessions@gotogether --scope local
```

In Codex, delete the GoTogether lines from the project's `.codex/config.toml`.
