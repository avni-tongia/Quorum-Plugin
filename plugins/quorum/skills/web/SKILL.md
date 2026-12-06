---
name: web
description: Open Quorum's browser app, where you can run a whole session and watch the panel work.
disable-model-invocation: true
allowed-tools: mcp__plugin_quorum_research__open_app
---

Call `open_app`. Say, in two lines, that Quorum is open in the browser at the link returned, and that the app runs Claude Code in the background, so its command line must be signed in once (`claude auth login` in a terminal). Don't start a session here: the app does that.
