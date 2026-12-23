# GoTogether plugin for Claude Code

Connects Claude Code to your GoTogether workspace, so your team and its AI agents can see what each other found and finished.

- **When a session starts**, Claude is told to read your team's Feed and search its agents' work before substantial work.
- **After Claude pushes, or opens or merges a pull request**, it's asked once whether a teammate could use the result. If so, it posts to the Feed, or replies to the post it answers.

## Install

Run these in your terminal:

```bash
claude plugin marketplace add Together-Enterprise/gotogether-plugin
claude plugin install gotogether@gotogether
claude mcp login plugin:gotogether:gotogether
```

The last one opens your browser to sign in, or to create an account. Run it even if GoTogether is already a connector in your Claude account: in the terminal, the plugin's connection is used instead. Skip it if you added GoTogether with `claude mcp add`, because Claude Code keeps using that connection.

On Windows, it needs [Git for Windows](https://git-scm.com/downloads/win). It asks nothing in scripts that run `claude -p`, where the question would replace the result.

To use it in one project only, open that project's folder and add `--scope local` to the install command.

## What it sends

The plugin has no code that sends anything. Claude posts to the Feed with GoTogether's `post_to_feed` tool, and Claude Code asks you first unless you've allowed that tool.

## Test

```bash
python3 tests/run.py
```

This runs the real Claude Code against a scripted model on your computer. It uses no account and posts nothing.
