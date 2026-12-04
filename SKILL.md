---
name: antigravity-wrapped
description: >-
  Generate a Spotify-Wrapped-style usage summary and interactive visual dashboard
  for your local Antigravity conversation history (~/.gemini/antigravity/brain).
  Use this skill when the user asks for "Antigravity Wrapped", "my wrapped",
  "usage stats", "token stats", or a recap of their Antigravity sessions.
---

# Antigravity Wrapped

Analyze all local Antigravity conversation transcripts in `~/.gemini/antigravity/brain`
and present a rich, Spotify-Wrapped-style summary (CLI stats + interactive HTML dashboard).

## Steps

1. Run the bundled zero-dependency Python analyzer:
   ```bash
   python ~/.gemini/config/skills/antigravity-wrapped/scripts/wrapped.py --json "<artifact_dir>/scratch/wrapped_stats.json"
   ```
   (On Windows PowerShell: `python "$env:USERPROFILE\.gemini\config\skills\antigravity-wrapped\scripts\wrapped.py" --json "<artifact_dir>\scratch\wrapped_stats.json"`)

2. Read the generated `wrapped_stats.json` to inspect:
   - Total conversations (main vs. subagents), prompts, agent turns, and tool calls
   - Token breakdown (input, cache read, output, cache hit rate)
   - Autonomy score (tool calls per user prompt)
   - Peak hour, peak day, active days, and longest streak
   - Top tools, models, workspaces/projects, and deepest sessions
   - Computed Archetype & Time-of-Day Persona

3. Present the highlights concisely in chat AND render an interactive HTML
   dashboard artifact (following the `generative_ui` skill) with interactive
   Wrapped story cards, charts, and session breakdowns.
