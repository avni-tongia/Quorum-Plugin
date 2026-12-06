---
name: metrics
description: Show how Quorum is doing — research quality, usage per helper, server errors and what needs attention.
argument-hint: [project]
disable-model-invocation: true
allowed-tools: mcp__plugin_quorum_research__metrics
---

Arguments: `$ARGUMENTS` — optionally a project name.

Call `metrics` (with the project if one was given). Post its **Needs attention** list and tables **exactly as returned**: never recompute, round or estimate a number. Then add at most two sentences on what to do first. Say whether the page opened.
