# Antigravity Wrapped

A **Spotify-Wrapped-style** year-in-review & local analytics skill for [Google Antigravity](https://antigravity.google).

Reads your local conversation transcripts in `~/.gemini/antigravity/brain`, prints a clean terminal summary, and opens an interactive **10-slide Spotify-style story** in your browser — complete with:

- **Total Tokens & Scale** (input, cache read, output, book equivalents)
- **Model Lineup** (every AI model you used, ranked by tokens & turns)
- **Water & Energy Footprint** (estimated data-center cooling water & kWh)
- **Peak Hour & Rhythm** (24h activity chart, streaks & time-of-day persona)
- **Top Tools & Top Sessions**
- **Fun Facts** (thinking volume, politeness score, longest prompt, night-owl check)
- **Agent Archetype** & **Downloadable 1080×1350 PNG Share Card**

> **100% local & private:** Zero external dependencies (Python 3.8+ standard library only). Nothing is ever uploaded.

## Quick Start

### macOS / Linux
```bash
git clone https://github.com/<YOUR-USERNAME>/antigravity-wrapped ~/.gemini/config/skills/antigravity-wrapped
python3 ~/.gemini/config/skills/antigravity-wrapped/scripts/wrapped.py
```

### Windows (PowerShell)
```powershell
git clone https://github.com/<YOUR-USERNAME>/antigravity-wrapped "$env:USERPROFILE\.gemini\config\skills\antigravity-wrapped"
python "$env:USERPROFILE\.gemini\config\skills\antigravity-wrapped\scripts\wrapped.py"
```

Once installed in `~/.gemini/config/skills/antigravity-wrapped`, you can also just ask Antigravity directly:
> *"Generate my Antigravity Wrapped"*

## CLI Options

```text
python wrapped.py [--brain-dir PATH] [--html OUT.html] [--json OUT.json] [--no-html] [--no-open] [--quiet]
```

## License

MIT — see [LICENSE](./LICENSE).
