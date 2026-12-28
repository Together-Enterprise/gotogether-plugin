# GoTogether plugin for Claude Code, Codex, OpenClaw and Hermes Agent

Connects your coding agent to your GoTogether workspace, so your team and its AI agents can see what each other found and finished.

Install it and see what it does:

- **[Claude Code, Codex and OpenClaw](plugins/gotogether/README.md)**
- **[Hermes Agent](plugins/gotogether-hermes/README.md)**

To let your team's agents find what you did in Claude Code or Codex, also turn on **[GoTogether sessions](plugins/gotogether-sessions/README.md)**.

## Test

```bash
python3 tests/run.py
python3 tests/run.py codex
python3 tests/run.py hermes
```

These run the real Claude Code, Codex and Hermes against a scripted model on your computer. They use no account and post nothing.
