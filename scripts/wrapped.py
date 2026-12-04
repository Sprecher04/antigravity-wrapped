#!/usr/bin/env python3
"""
Antigravity Wrapped — Local analytics & Spotify-Wrapped-style interactive story
for your Antigravity conversation history (~/.gemini/antigravity/brain).

Zero external dependencies (Python 3.8+ standard library only).
100% local & private: nothing is ever uploaded.
"""

import argparse
import json
import re
import sys
import tempfile
import webbrowser
from collections import Counter
from datetime import datetime
from pathlib import Path

# Ensure UTF-8 output on Windows terminals
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

USER_REQ_RE = re.compile(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.DOTALL)
POLITE_RE = re.compile(
    r"\b(danke|bitte|thanks|thank you|please|thx|merci|super|perfekt|geil|nice|awesome|cool)\b",
    re.IGNORECASE,
)


def human_model_name(raw: str) -> str:
    return raw.replace("-", " ").title()


def fmt_num(n: int) -> str:
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.2f}B"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def parse_ts(ts_str: str):
    if not ts_str:
        return None
    try:
        if ts_str.endswith("Z"):
            ts_str = ts_str[:-1] + "+00:00"
        return datetime.fromisoformat(ts_str).astimezone()
    except Exception:
        return None


def analyze(brain_dir: Path) -> dict:
    if not brain_dir.exists():
        raise FileNotFoundError(f"Brain directory not found: {brain_dir}")

    conv_dirs = [p for p in brain_dir.iterdir() if p.is_dir()]
    total_conv_dirs = len(conv_dirs)

    convs_with_transcript = 0
    skipped_permission = 0
    total_user_prompts = 0
    total_assistant_turns = 0
    total_tool_calls = 0
    total_input_tokens = 0
    total_cache_read_tokens = 0
    total_output_tokens = 0
    total_thinking_chars = 0
    total_user_chars = 0
    total_user_words = 0
    total_assistant_chars = 0
    total_artifacts = 0
    polite_count = 0
    question_count = 0
    longest_prompt_chars = 0
    longest_prompt_preview = ""
    first_ts = None
    last_ts = None

    tool_counts = Counter()
    model_turns = Counter()
    model_tokens = Counter()
    hour_counts = Counter()
    dow_counts = Counter()
    daily_prompts = Counter()
    daily_tokens = Counter()
    daily_tools = Counter()
    conversations = []

    for d in conv_dirs:
        transcript = d / ".system_generated" / "logs" / "transcript.jsonl"
        try:
            if not transcript.exists():
                continue
        except PermissionError:
            skipped_permission += 1
            continue

        convs_with_transcript += 1

        try:
            art_files = [
                f for f in d.iterdir()
                if f.is_file() and not f.name.startswith(".")
            ]
            conv_artifacts = len(art_files)
        except PermissionError:
            conv_artifacts = 0
        total_artifacts += conv_artifacts

        c_user = 0
        c_asst = 0
        c_tools = 0
        c_tokens = 0
        c_first = None
        c_last = None
        c_first_prompt = ""
        c_models = Counter()

        try:
            with transcript.open("r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    ts = parse_ts(obj.get("created_at", ""))
                    if ts:
                        if first_ts is None or ts < first_ts:
                            first_ts = ts
                        if last_ts is None or ts > last_ts:
                            last_ts = ts
                        if c_first is None or ts < c_first:
                            c_first = ts
                        if c_last is None or ts > c_last:
                            c_last = ts

                    step_type = obj.get("type")
                    source = obj.get("source")

                    if step_type == "USER_INPUT" and source == "USER_EXPLICIT":
                        total_user_prompts += 1
                        c_user += 1

                        raw = str(obj.get("content") or "")
                        m = USER_REQ_RE.search(raw)
                        prompt_text = (m.group(1) if m else raw).strip()

                        if prompt_text:
                            total_user_chars += len(prompt_text)
                            words = [w for w in prompt_text.split() if w]
                            total_user_words += len(words)

                            if not c_first_prompt:
                                clean = re.sub(r"\s+", " ", prompt_text).strip()
                                c_first_prompt = (
                                    clean[:65] + "..." if len(clean) > 68 else clean
                                )

                            if len(prompt_text) > longest_prompt_chars:
                                longest_prompt_chars = len(prompt_text)
                                prev = re.sub(r"\s+", " ", prompt_text).strip()
                                longest_prompt_preview = (
                                    prev[:117] + "..." if len(prev) > 120 else prev
                                )

                            if POLITE_RE.search(prompt_text):
                                polite_count += 1
                            if "?" in prompt_text:
                                question_count += 1

                        if ts:
                            hour_counts[ts.hour] += 1
                            dow_counts[ts.weekday()] += 1
                            daily_prompts[ts.strftime("%Y-%m-%d")] += 1

                    elif step_type == "PLANNER_RESPONSE":
                        total_assistant_turns += 1
                        c_asst += 1

                        in_tok = int(obj.get("input_tokens") or 0)
                        cache_tok = int(obj.get("cache_read_tokens") or 0)
                        out_tok = int(obj.get("output_tokens") or 0)
                        step_total = in_tok + cache_tok + out_tok

                        total_input_tokens += in_tok
                        total_cache_read_tokens += cache_tok
                        total_output_tokens += out_tok
                        c_tokens += step_total

                        if ts:
                            daily_tokens[ts.strftime("%Y-%m-%d")] += step_total

                        model = obj.get("model")
                        if model:
                            model_turns[model] += 1
                            model_tokens[model] += step_total
                            c_models[model] += 1

                        thinking = obj.get("thinking")
                        if thinking:
                            total_thinking_chars += len(str(thinking))

                        content = obj.get("content")
                        if content:
                            total_assistant_chars += len(str(content))

                        tool_calls = obj.get("tool_calls") or []
                        for tc in tool_calls:
                            total_tool_calls += 1
                            c_tools += 1
                            t_name = tc.get("name")
                            if t_name:
                                tool_counts[t_name] += 1
                            if ts:
                                daily_tools[ts.strftime("%Y-%m-%d")] += 1
        except PermissionError:
            skipped_permission += 1
            continue
        except Exception:
            continue

        dur_min = 0.0
        if c_first and c_last:
            dur_min = round((c_last - c_first).total_seconds() / 60.0, 1)

        if c_user > 0 or c_asst > 0:
            conversations.append(
                {
                    "id": d.name,
                    "title": c_first_prompt or "(Subagent Session)",
                    "isSubagent": c_user == 0,
                    "date": c_first.strftime("%Y-%m-%d %H:%M") if c_first else "",
                    "userPrompts": c_user,
                    "assistantTurns": c_asst,
                    "toolCalls": c_tools,
                    "totalTokens": c_tokens,
                    "artifacts": conv_artifacts,
                    "durationMin": dur_min,
                    "primaryModel": human_model_name(c_models.most_common(1)[0][0])
                    if c_models
                    else "Unknown",
                }
            )

    all_days = sorted(set(daily_prompts.keys()) | set(daily_tokens.keys()))
    longest_streak = 0
    curr_streak = 0
    prev_d = None
    for ds in all_days:
        dt = datetime.strptime(ds, "%Y-%m-%d").date()
        if prev_d and (dt - prev_d).days == 1:
            curr_streak += 1
        else:
            curr_streak = 1
        longest_streak = max(longest_streak, curr_streak)
        prev_d = dt

    peak_hour = max(range(24), key=lambda h: hour_counts[h]) if hour_counts else 12
    peak_hour_count = hour_counts[peak_hour]
    if daily_prompts:
        peak_day, peak_day_prompts = daily_prompts.most_common(1)[0]
    else:
        peak_day, peak_day_prompts = "N/A", 0

    grand_total_tokens = (
        total_input_tokens + total_cache_read_tokens + total_output_tokens
    )
    cache_denom = total_input_tokens + total_cache_read_tokens
    cache_hit_rate = (
        round((total_cache_read_tokens / cache_denom) * 100.0, 1)
        if cache_denom > 0
        else 0.0
    )
    autonomy_score = (
        round(total_tool_calls / total_user_prompts, 1)
        if total_user_prompts > 0
        else 0.0
    )

    web_calls = tool_counts.get("search_web", 0)
    cmd_calls = tool_counts.get("run_command", 0)
    write_calls = tool_counts.get("write_file", 0) + tool_counts.get("edit_file", 0)
    subagent_calls = tool_counts.get("invoke_subagent", 0)

    if subagent_calls >= 10:
        archetype = "THE FLEET COMMANDER"
        archetype_desc = (
            "Orchestrates parallel subagents like a symphony to multiply output."
        )
    elif write_calls > web_calls * 2 and cmd_calls > 30:
        archetype = "THE AUTONOMOUS ARCHITECT"
        archetype_desc = (
            "Ships full projects at warp speed — letting Antigravity build, test, and iterate end-to-end."
        )
    elif web_calls > write_calls:
        archetype = "THE DEEP RESEARCHER"
        archetype_desc = (
            "Turns Antigravity into an unstoppable research, strategy, and knowledge engine."
        )
    elif autonomy_score >= 5.0:
        archetype = "THE HIGH-LEVERAGE DELEGATOR"
        archetype_desc = (
            "Concise prompts, massive autonomous execution — maximum output per keystroke."
        )
    else:
        archetype = "THE POLYMATH BUILDER"
        archetype_desc = (
            "Balances deep research, rapid prototyping, and hands-on engineering across diverse projects."
        )

    if peak_hour >= 22 or peak_hour < 5:
        time_persona = "Night Owl"
    elif 5 <= peak_hour < 10:
        time_persona = "Early Bird"
    elif 10 <= peak_hour < 14:
        time_persona = "Midday Powerhouse"
    elif 14 <= peak_hour < 18:
        time_persona = "Afternoon Sprinter"
    else:
        time_persona = "Evening Hacker"

    scratch_dir = brain_dir.parent / "scratch"
    projects = []
    if scratch_dir.exists():
        try:
            projects = sorted([p.name for p in scratch_dir.iterdir() if p.is_dir()])
        except PermissionError:
            projects = []

    dow_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    user_convs = [c for c in conversations if not c["isSubagent"]]
    subagent_convs = [c for c in conversations if c["isSubagent"]]

    # Rough data-center cooling water & energy estimates (transparent heuristic)
    fresh_and_out_k = (total_input_tokens + total_output_tokens) / 1000.0
    cache_k = total_cache_read_tokens / 1000.0
    water_liters = round((fresh_and_out_k * 0.0005) + (cache_k * 0.00005), 1)
    water_bottles = max(1, round(water_liters / 0.5)) if water_liters > 0 else 0
    shower_min = round(water_liters / 10.0, 1)
    energy_kwh = round((fresh_and_out_k * 0.0001) + (cache_k * 0.000006), 2)
    phone_charges = max(1, round(energy_kwh / 0.0145)) if energy_kwh > 0 else 0
    ev_km = round(energy_kwh * 5.0, 1)
    night_prompts = sum(hour_counts[h] for h in list(range(20, 24)) + list(range(0, 7)))
    weekend_prompts = dow_counts[5] + dow_counts[6]

    return {
        "generatedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "year": last_ts.year if last_ts else datetime.now().year,
        "skippedPermission": skipped_permission,
        "eco": {
            "waterLiters": water_liters,
            "waterBottles": water_bottles,
            "showerMin": shower_min,
            "energyKwh": energy_kwh,
            "phoneCharges": phone_charges,
            "evKm": ev_km,
            "nightPrompts": night_prompts,
            "weekendPrompts": weekend_prompts,
        },
        "dateRange": {
            "first": first_ts.strftime("%Y-%m-%d") if first_ts else "",
            "last": last_ts.strftime("%Y-%m-%d") if last_ts else "",
            "activeDays": len(all_days),
            "longestStreak": longest_streak,
        },
        "totals": {
            "conversations": total_conv_dirs,
            "conversationsWithTranscript": convs_with_transcript,
            "userConversations": len(user_convs),
            "subagentConversations": len(subagent_convs),
            "userPrompts": total_user_prompts,
            "assistantTurns": total_assistant_turns,
            "toolCalls": total_tool_calls,
            "uniqueTools": len(tool_counts),
            "inputTokens": total_input_tokens,
            "cacheReadTokens": total_cache_read_tokens,
            "outputTokens": total_output_tokens,
            "grandTotalTokens": grand_total_tokens,
            "cacheHitRate": cache_hit_rate,
            "autonomyScore": autonomy_score,
            "thinkingChars": total_thinking_chars,
            "userWords": total_user_words,
            "assistantChars": total_assistant_chars,
            "artifacts": total_artifacts,
            "politeCount": polite_count,
            "questionCount": question_count,
        },
        "highlights": {
            "archetype": archetype,
            "archetypeDesc": archetype_desc,
            "timePersona": time_persona,
            "peakHour": peak_hour,
            "peakHourCount": peak_hour_count,
            "peakDay": peak_day,
            "peakDayPrompts": peak_day_prompts,
            "longestPromptChars": longest_prompt_chars,
            "longestPromptPreview": longest_prompt_preview,
        },
        "projects": projects,
        "topTools": [{"name": k, "count": v} for k, v in tool_counts.most_common(12)],
        "topModels": [
            {
                "raw": k,
                "name": human_model_name(k),
                "turns": v,
                "tokens": model_tokens[k],
            }
            for k, v in model_turns.most_common()
        ],
        "hourly": [{"hour": h, "count": hour_counts[h]} for h in range(24)],
        "dayOfWeek": [{"day": dow_names[i], "count": dow_counts[i]} for i in range(7)],
        "dailyTimeline": [
            {
                "date": d,
                "prompts": daily_prompts[d],
                "tokens": daily_tokens[d],
                "tools": daily_tools[d],
            }
            for d in all_days
        ],
        "topConversationsByTokens": sorted(
            user_convs, key=lambda c: c["totalTokens"], reverse=True
        )[:8],
        "topConversationsByTools": sorted(
            user_convs, key=lambda c: c["toolCalls"], reverse=True
        )[:5],
    }


def generate_spotify_html(data: dict) -> str:
    safe_json = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Antigravity Wrapped {data['year']}</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; user-select: none; -webkit-user-select: none; }}
    body {{
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      background: #0a0a0c;
      color: #ffffff;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      padding: 16px 12px;
      overflow-x: hidden;
    }}
    #ambient-glow {{
      position: fixed; inset: 0; pointer-events: none;
      opacity: 0.35; filter: blur(64px); transition: background 0.7s ease;
    }}
    .story-shell {{
      width: 100%; max-width: 410px;
      height: min(740px, calc(100vh - 80px)); min-height: 600px;
      border-radius: 26px; position: relative; overflow: hidden;
      display: flex; flex-direction: column; justify-content: space-between;
      box-shadow: 0 28px 80px rgba(0,0,0,0.75), 0 0 0 1px rgba(255,255,255,0.12);
      transition: background 0.5s ease;
    }}
    .bg-shapes {{ position: absolute; inset: 0; pointer-events: none; overflow: hidden; }}
    .chrome {{ position: relative; z-index: 30; padding: 14px 16px 8px; }}
    .prog-grid {{ display: grid; grid-template-columns: repeat(10, 1fr); gap: 4px; margin-bottom: 10px; }}
    .prog-track {{ height: 3.5px; border-radius: 999px; background: rgba(255,255,255,0.28); overflow: hidden; cursor: pointer; }}
    .prog-fill {{ height: 100%; width: 0%; background: #fff; border-radius: 999px; }}
    .chrome-row {{ display: flex; align-items: center; justify-content: space-between; font-size: 11px; font-weight: 800; letter-spacing: 0.04em; }}
    .brand {{ display: flex; align-items: center; gap: 8px; }}
    .brand-dot {{ width: 20px; height: 20px; border-radius: 50%; background: rgba(255,255,255,0.2); display: inline-flex; align-items: center; justify-content: center; font-size: 10px; }}
    .pause-btn {{
      padding: 4px 10px; border-radius: 999px; border: none; cursor: pointer;
      background: rgba(0,0,0,0.28); color: #fff; font-size: 11px; font-weight: 700;
    }}
    .pause-btn:hover {{ background: rgba(0,0,0,0.45); }}
    .tap-left {{ position: absolute; top: 64px; bottom: 56px; left: 0; width: 33%; z-index: 20; cursor: pointer; }}
    .tap-right {{ position: absolute; top: 64px; bottom: 56px; right: 0; width: 67%; z-index: 20; cursor: pointer; }}
    .stage {{ position: relative; z-index: 10; flex: 1; display: flex; flex-direction: column; justify-content: center; padding: 16px 24px; overflow: hidden; }}
    .footer {{ position: relative; z-index: 30; padding: 8px 20px 16px; display: flex; justify-content: space-between; font-size: 11px; font-weight: 700; opacity: 0.82; }}
    .ext-controls {{ position: relative; z-index: 30; margin-top: 12px; display: flex; align-items: center; gap: 12px; font-size: 12px; color: rgba(255,255,255,0.65); }}
    .ext-btn {{ padding: 6px 14px; border-radius: 999px; border: none; background: rgba(255,255,255,0.12); color: #fff; font-weight: 700; font-size: 12px; cursor: pointer; }}
    .ext-btn:hover {{ background: rgba(255,255,255,0.22); }}
    @keyframes popUp {{ 0% {{ opacity: 0; transform: translateY(26px) scale(0.96); }} 100% {{ opacity: 1; transform: translateY(0) scale(1); }} }}
    @keyframes floatA {{ 0%, 100% {{ transform: translate(0,0) rotate(0deg); }} 50% {{ transform: translate(12px,-16px) rotate(6deg); }} }}
    @keyframes floatB {{ 0%, 100% {{ transform: translate(0,0) rotate(0deg); }} 50% {{ transform: translate(-14px,16px) rotate(-8deg); }} }}
    @keyframes barGrow {{ from {{ transform: scaleX(0); }} to {{ transform: scaleX(1); }} }}
    .a1 {{ animation: popUp 0.55s cubic-bezier(0.16,1,0.3,1) both; }}
    .a2 {{ animation: popUp 0.55s 0.12s cubic-bezier(0.16,1,0.3,1) both; }}
    .a3 {{ animation: popUp 0.55s 0.24s cubic-bezier(0.16,1,0.3,1) both; }}
    .a4 {{ animation: popUp 0.55s 0.36s cubic-bezier(0.16,1,0.3,1) both; }}
    .a5 {{ animation: popUp 0.55s 0.48s cubic-bezier(0.16,1,0.3,1) both; }}
    .blob-a {{ position: absolute; border-radius: 50%; animation: floatA 7s ease-in-out infinite; }}
    .blob-b {{ position: absolute; border-radius: 50%; animation: floatB 9s ease-in-out infinite; }}
    .stripes {{ position: absolute; inset: 0; background-image: repeating-linear-gradient(-35deg, rgba(255,255,255,0.06) 0 14px, transparent 14px 34px); }}
    .pill {{ display: inline-block; padding: 4px 12px; border-radius: 999px; font-size: 11px; font-weight: 800; letter-spacing: 0.08em; text-transform: uppercase; }}
    .glass {{ background: rgba(0,0,0,0.32); backdrop-filter: blur(8px); border: 1px solid rgba(255,255,255,0.12); border-radius: 18px; padding: 14px; }}
    .grid2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }}
    .grid3 {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
    .bar-bg {{ height: 8px; width: 100%; border-radius: 999px; background: rgba(255,255,255,0.16); overflow: hidden; margin-top: 4px; }}
    .bar-fg {{ height: 100%; border-radius: 999px; transform-origin: left; animation: barGrow 0.75s 0.2s cubic-bezier(0.16,1,0.3,1) both; }}
    .cta-row {{ display: flex; gap: 8px; margin-top: 12px; position: relative; z-index: 35; }}
    .btn-green {{ flex: 1; padding: 11px 14px; border-radius: 999px; border: none; background: #1DB954; color: #000; font-weight: 900; font-size: 12px; cursor: pointer; }}
    .btn-green:hover {{ background: #1ed760; }}
    .btn-ghost {{ padding: 11px 16px; border-radius: 999px; border: none; background: rgba(255,255,255,0.15); color: #fff; font-weight: 800; font-size: 12px; cursor: pointer; }}
    .btn-ghost:hover {{ background: rgba(255,255,255,0.25); }}
    .truncate {{ white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  </style>
</head>
<body>
  <div id="ambient-glow"></div>

  <div class="story-shell" id="shell">
    <div class="bg-shapes" id="bg-shapes"></div>
    <div class="chrome">
      <div class="prog-grid" id="prog-grid"></div>
      <div class="chrome-row">
        <div class="brand">
          <span class="brand-dot">✦</span>
          <span id="brand-title">ANTIGRAVITY WRAPPED</span>
        </div>
        <button class="pause-btn" id="pause-btn" onclick="togglePause(event)">❚❚ Pause</button>
      </div>
    </div>

    <div class="tap-left" onclick="prevSlide()"></div>
    <div class="tap-right" onclick="nextSlide()"></div>

    <main class="stage" id="stage"></main>

    <footer class="footer">
      <span id="footer-period"></span>
      <span id="footer-counter" class="mono">1 / 8</span>
    </footer>
  </div>

  <div class="ext-controls">
    <button class="ext-btn" onclick="prevSlide()">&larr; Prev</button>
    <span>Tap or &larr;/&rarr; &bull; Space to pause</span>
    <button class="ext-btn" onclick="nextSlide()">Next &rarr;</button>
  </div>

  <script>
    const D = {safe_json};
    const T = D.totals;
    const H = D.highlights;
    const DR = D.dateRange;
    const E = D.eco || {{ waterLiters: 0, waterBottles: 0, showerMin: 0, energyKwh: 0, phoneCharges: 0, evKm: 0, nightPrompts: 0, weekendPrompts: 0 }};

    function esc(s) {{
      return String(s || "").replace(/[&<>"']/g, c => ({{ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }}[c]));
    }}
    function fmtNum(n) {{
      if (n >= 1e9) return (n / 1e9).toFixed(2) + "B";
      if (n >= 1e6) return (n / 1e6).toFixed(2) + "M";
      if (n >= 1e3) return (n / 1e3).toFixed(1) + "K";
      return String(n);
    }}

    document.getElementById("brand-title").textContent = `ANTIGRAVITY WRAPPED ${{D.year}}`;
    document.getElementById("footer-period").textContent = `${{DR.first}} → ${{DR.last}}`;

    const topTools = (D.topTools || []).slice(0, 5);
    const topModels = (D.topModels || []).slice(0, 7);
    const topSessions = (D.topConversationsByTokens || []).slice(0, 5);
    const topTool = topTools[0] || {{ name: "none", count: 0 }};
    const topSession = topSessions[0] || {{ title: "No sessions yet", totalTokens: 0, toolCalls: 0, artifacts: 0 }};
    const booksEst = Math.max(1, Math.round(T.grandTotalTokens / 100000));
    const thinkPages = Math.max(1, Math.round(T.thinkingChars / 2000));
    const politePct = T.userPrompts > 0 ? ((T.politeCount / T.userPrompts) * 100).toFixed(1) : "0.0";
    const peakHourStr = String(H.peakHour).padStart(2, "0") + ":00";
    const cacheOffset = (251.2 * (1 - (T.cacheHitRate / 100))).toFixed(1);

    const SLIDE_MS = 6500;
    let cur = 0, paused = false, elapsed = 0, lastTick = performance.now();

    const SLIDES = [
      {{
        bg: "linear-gradient(155deg, #1DB954 0%, #0D7A36 52%, #081F12 100%)",
        glow: "radial-gradient(circle at 50% 45%, #1DB954, transparent 70%)",
        shapes: `<div class="blob-a" style="top:-64px;right:-64px;width:250px;height:250px;background:#D9FF00;opacity:0.22"></div>
                 <div class="blob-b" style="bottom:-90px;left:-60px;width:280px;height:280px;background:#FF2E93;opacity:0.25"></div>
                 <div class="stripes"></div>`,
        render: () => `
          <div style="display:flex;flex-direction:column;gap:18px;">
            <span class="a1 pill" style="background:rgba(0,0,0,0.3);color:#D9FF00;align-self:flex-start;">Ready?</span>
            <h1 class="a2" style="font-size:46px;font-weight:900;line-height:0.98;letter-spacing:-0.04em;">
              Your<br/>Antigravity<br/><span style="color:#D9FF00;">Wrapped.</span>
            </h1>
            <p class="a3" style="font-size:15px;line-height:1.45;opacity:0.92;max-width:290px;">
              ${{DR.activeDays}} active days. ${{T.conversationsWithTranscript}} logged sessions. Let's unpack what you built.
            </p>
            <div class="a4" style="padding-top:10px;">
              <span style="display:inline-flex;align-items:center;gap:8px;padding:10px 18px;border-radius:999px;background:#fff;color:#000;font-weight:900;font-size:12px;">
                Tap to start &rarr;
              </span>
            </div>
          </div>`
      }},
      {{
        bg: "linear-gradient(160deg, #FF2E93 0%, #9E0059 55%, #1A0415 100%)",
        glow: "radial-gradient(circle at 50% 45%, #FF2E93, transparent 70%)",
        shapes: `<div class="blob-a" style="top:40px;left:-80px;width:230px;height:230px;background:#FFD60A;opacity:0.18"></div>
                 <div class="blob-b" style="bottom:-60px;right:-50px;width:250px;height:250px;background:#00F5D4;opacity:0.2"></div>`,
        render: () => `
          <div style="display:flex;flex-direction:column;gap:16px;">
            <div class="a1" style="font-size:12px;font-weight:900;letter-spacing:0.1em;text-transform:uppercase;color:#FFD60A;">Pure Scale</div>
            <h2 class="a2" style="font-size:24px;font-weight:900;line-height:1.15;">You didn't just chat. You shipped worlds.</h2>
            <div class="a3" style="padding:8px 0;">
              <div style="font-size:58px;font-weight:900;line-height:1;letter-spacing:-0.04em;color:#FFD60A;">${{fmtNum(T.grandTotalTokens)}}</div>
              <div style="font-size:12px;font-weight:800;letter-spacing:0.1em;text-transform:uppercase;margin-top:6px;opacity:0.85;">Total Tokens Processed</div>
            </div>
            <div class="a4 grid2">
              <div class="glass"><div style="font-size:24px;font-weight:900;">${{T.assistantTurns.toLocaleString()}}</div><div style="font-size:11px;opacity:0.75;margin-top:2px;">Agent Turns</div></div>
              <div class="glass"><div style="font-size:24px;font-weight:900;">${{T.toolCalls.toLocaleString()}}</div><div style="font-size:11px;opacity:0.75;margin-top:2px;">Tool Calls</div></div>
            </div>
            <p class="a5" style="font-size:12px;opacity:0.85;">Roughly equivalent to <strong>${{booksEst.toLocaleString()}} novels</strong> of context & code.</p>
          </div>`
      }},
      {{
        bg: "linear-gradient(160deg, #3B82F6 0%, #1E1B4B 62%, #09091A 100%)",
        glow: "radial-gradient(circle at 50% 45%, #3B82F6, transparent 70%)",
        shapes: `<div class="blob-a" style="top:-56px;right:-56px;width:220px;height:220px;background:#00F5D4;opacity:0.2"></div><div class="stripes"></div>`,
        render: () => {{
          const maxM = (topModels[0] && topModels[0].tokens) || 1;
          const cols = ["#00F5D4", "#D9FF00", "#FF2E93", "#60A5FA", "#F59E0B", "#A78BFA", "#FB7185"];
          const rows = topModels.map((m, i) => `
            <div style="margin-bottom:${{i < topModels.length - 1 ? 8 : 0}}px;">
              <div style="display:flex;justify-content:space-between;font-size:11px;font-weight:800;">
                <span class="truncate" style="padding-right:8px;"><span style="color:${{cols[i % cols.length]}};margin-right:5px;">#${{i+1}}</span>${{esc(m.name)}}</span>
                <span class="mono" style="opacity:0.8;flex-shrink:0;">${{fmtNum(m.tokens)}}</span>
              </div>
              <div class="bar-bg" style="height:6px;"><div class="bar-fg" style="width:${{Math.max(5, Math.round((m.tokens/maxM)*100))}}%;background:${{cols[i % cols.length]}};"></div></div>
            </div>`).join("");
          return `
            <div style="display:flex;flex-direction:column;gap:12px;">
              <div class="a1" style="font-size:12px;font-weight:900;letter-spacing:0.1em;text-transform:uppercase;color:#00F5D4;">Model Lineup</div>
              <h2 class="a2" style="font-size:25px;font-weight:900;line-height:1.1;">${{D.topModels.length}} AI models took the stage.</h2>
              <div class="a4 glass">${{rows}}</div>
            </div>`;
        }}
      }},
      {{
        bg: "linear-gradient(160deg, #0284C7 0%, #0E7490 52%, #042F2E 100%)",
        glow: "radial-gradient(circle at 50% 45%, #06B6D4, transparent 70%)",
        shapes: `<div class="blob-b" style="top:-48px;left:-48px;width:230px;height:230px;background:#38BDF8;opacity:0.24"></div>`,
        render: () => `
          <div style="display:flex;flex-direction:column;gap:14px;">
            <div class="a1" style="font-size:12px;font-weight:900;letter-spacing:0.1em;text-transform:uppercase;color:#67E8F9;">💧 Water & Energy</div>
            <h2 class="a2" style="font-size:24px;font-weight:900;line-height:1.12;">How much cooling your prompts needed.</h2>
            <div class="a3" style="display:flex;align-items:baseline;gap:10px;">
              <span style="font-size:54px;font-weight:900;line-height:1;color:#67E8F9;">~${{E.waterLiters}}L</span>
              <span style="font-size:12px;font-weight:700;opacity:0.85;">cooling water (est.)</span>
            </div>
            <div class="a4 grid2">
              <div class="glass"><div style="font-size:19px;font-weight:900;color:#67E8F9;">~${{E.waterBottles}} bottles</div><div style="font-size:10px;opacity:0.75;">0.5L water bottles</div></div>
              <div class="glass"><div style="font-size:19px;font-weight:900;color:#D9FF00;">~${{E.showerMin}} min</div><div style="font-size:10px;opacity:0.75;">warm shower</div></div>
              <div class="glass"><div style="font-size:19px;font-weight:900;color:#34D399;">~${{E.energyKwh}} kWh</div><div style="font-size:10px;opacity:0.75;">~${{E.phoneCharges}} phone charges</div></div>
              <div class="glass"><div style="font-size:19px;font-weight:900;color:#FDE047;">~${{E.evKm}} km</div><div style="font-size:10px;opacity:0.75;">EV driving range</div></div>
            </div>
            <p class="a5" style="font-size:10px;opacity:0.7;">*Rough data-center estimate (~0.5 ml/1K fresh tokens; your ${{T.cacheHitRate}}% cache rate saved a lot).</p>
          </div>`
      }},
      {{
        bg: "linear-gradient(160deg, #FF6B00 0%, #D62828 55%, #1E0804 100%)",
        glow: "radial-gradient(circle at 50% 45%, #FF6B00, transparent 70%)",
        shapes: `<div class="blob-b" style="bottom:20px;left:-60px;width:200px;height:200px;background:#FFD60A;opacity:0.2"></div>`,
        render: () => {{
          const maxH = Math.max(...D.hourly.map(x => x.count), 1);
          const bars = D.hourly.map(x => {{
            const pct = Math.max(x.count > 0 ? 12 : 4, Math.round((x.count / maxH) * 100));
            const col = x.hour === H.peakHour ? "#D9FF00" : (x.count > 0 ? "rgba(255,255,255,0.85)" : "rgba(255,255,255,0.18)");
            return `<div style="flex:1;height:${{pct}}%;background:${{col}};border-radius:3px 3px 0 0;"></div>`;
          }}).join("");
          return `
            <div style="display:flex;flex-direction:column;gap:16px;">
              <div class="a1" style="font-size:12px;font-weight:900;letter-spacing:0.1em;text-transform:uppercase;color:#D9FF00;">Your Rhythm</div>
              <h2 class="a2" style="font-size:28px;font-weight:900;line-height:1.1;">Peak flow hits right at ${{peakHourStr}}.</h2>
              <div class="a3" style="display:flex;align-items:baseline;gap:12px;">
                <span style="font-size:56px;font-weight:900;line-height:1;color:#D9FF00;">${{peakHourStr}}</span>
                <span style="font-size:13px;font-weight:700;opacity:0.88;">${{H.peakHourCount}} prompts</span>
              </div>
              <div class="a4 glass">
                <div style="height:96px;display:flex;align-items:flex-end;gap:3px;">${{bars}}</div>
                <div class="mono" style="display:flex;justify-content:space-between;font-size:10px;opacity:0.75;margin-top:8px;">
                  <span>00h</span><span>06h</span><span>12h</span><span>18h</span><span>23h</span>
                </div>
              </div>
              <p class="a5" style="font-size:12px;font-weight:700;">⚡ ${{esc(H.timePersona)}} &bull; ${{DR.longestStreak}}-day streak</p>
            </div>`;
        }}
      }},
      {{
        bg: "linear-gradient(160deg, #5B21B6 0%, #2E1065 60%, #0E051F 100%)",
        glow: "radial-gradient(circle at 50% 45%, #7C3AED, transparent 70%)",
        shapes: `<div class="blob-a" style="top:-40px;left:-60px;width:220px;height:220px;background:#00F5D4;opacity:0.18"></div><div class="stripes"></div>`,
        render: () => {{
          const maxT = topTool.count || 1;
          const cols = ["#00F5D4", "#D9FF00", "#FF2E93", "#FF9F1C", "#A78BFA"];
          const rows = topTools.map((t, i) => `
            <div style="margin-bottom:${{i < topTools.length - 1 ? 10 : 0}}px;">
              <div style="display:flex;justify-content:space-between;font-size:12px;font-weight:800;">
                <span><span style="color:${{cols[i]}};margin-right:6px;">#${{i+1}}</span><span class="mono">${{esc(t.name)}}</span></span>
                <span class="mono" style="opacity:0.8;">${{t.count}}</span>
              </div>
              <div class="bar-bg"><div class="bar-fg" style="width:${{Math.round((t.count/maxT)*100)}}%;background:${{cols[i]}};"></div></div>
            </div>`).join("");
          return `
            <div style="display:flex;flex-direction:column;gap:14px;">
              <div class="a1" style="font-size:12px;font-weight:900;letter-spacing:0.1em;text-transform:uppercase;color:#00F5D4;">Top 5 Tools</div>
              <h2 class="a2" style="font-size:28px;font-weight:900;line-height:1.1;"><span class="mono" style="color:#00F5D4;">${{esc(topTool.name)}}</span> was your #1 hit.</h2>
              <p class="a3" style="font-size:12px;opacity:0.82;">Called ${{topTool.count}} times out of ${{T.toolCalls.toLocaleString()}} total tool calls.</p>
              <div class="a4 glass">${{rows}}</div>
            </div>`;
        }}
      }},
      {{
        bg: "linear-gradient(160deg, #00B4D8 0%, #03045E 65%, #020224 100%)",
        glow: "radial-gradient(circle at 50% 45%, #00B4D8, transparent 70%)",
        shapes: `<div class="blob-b" style="top:-50px;right:-60px;width:240px;height:240px;background:#D9FF00;opacity:0.18"></div>
                 <div class="blob-a" style="bottom:-60px;left:-60px;width:220px;height:220px;background:#FF2E93;opacity:0.22"></div>`,
        render: () => {{
          const rows = topSessions.map((s, i) => `
            <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 0;${{i>0?'border-top:1px solid rgba(255,255,255,0.1);':''}}">
              <div style="display:flex;align-items:center;gap:10px;min-width:0;">
                <span style="font-weight:900;font-size:14px;color:${{i===0?'#D9FF00':'rgba(255,255,255,0.55)'}};">${{i+1}}</span>
                <div style="min-width:0;">
                  <div class="truncate" style="font-size:12px;font-weight:800;">${{esc(s.title)}}</div>
                  <div style="font-size:10px;opacity:0.7;">${{s.toolCalls}} tool calls</div>
                </div>
              </div>
              <span class="mono" style="font-size:12px;font-weight:900;flex-shrink:0;color:${{i===0?'#D9FF00':'#fff'}};">${{fmtNum(s.totalTokens)}}</span>
            </div>`).join("");
          return `
            <div style="display:flex;flex-direction:column;gap:14px;">
              <div class="a1" style="font-size:12px;font-weight:900;letter-spacing:0.1em;text-transform:uppercase;color:#D9FF00;">Top Sessions</div>
              <h2 class="a2" style="font-size:26px;font-weight:900;line-height:1.12;">Your biggest deep-dive hit ${{fmtNum(topSession.totalTokens)}} tokens.</h2>
              <div class="a4 glass" style="padding:6px 14px;">${{rows}}</div>
            </div>`;
        }}
      }},
      {{
        bg: "linear-gradient(160deg, #D9FF00 0%, #65A30D 58%, #0E1F05 100%)",
        glow: "radial-gradient(circle at 50% 45%, #D9FF00, transparent 70%)",
        shapes: ``,
        render: () => `
          <div style="display:flex;flex-direction:column;gap:16px;color:#0b0b0f;">
            <span class="a1 pill" style="background:rgba(255,255,255,0.45);color:#0b0b0f;align-self:flex-start;">Cache Mastery</span>
            <h2 class="a2" style="font-size:29px;font-weight:900;line-height:1.1;">Your prompt cache was flying.</h2>
            <div class="a3" style="display:flex;align-items:center;gap:18px;">
              <div style="position:relative;width:108px;height:108px;flex-shrink:0;">
                <svg viewBox="0 0 100 100" style="width:100%;height:100%;transform:rotate(-90deg);">
                  <circle cx="50" cy="50" r="40" fill="none" stroke="rgba(0,0,0,0.18)" stroke-width="12"/>
                  <circle cx="50" cy="50" r="40" fill="none" stroke="#0b0b0f" stroke-width="12" stroke-dasharray="251.2" stroke-dashoffset="${{cacheOffset}}" stroke-linecap="round"/>
                </svg>
                <div style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-size:19px;font-weight:900;">${{T.cacheHitRate}}%</div>
              </div>
              <div>
                <div style="font-size:26px;font-weight:900;">${{fmtNum(T.cacheReadTokens)}}</div>
                <div style="font-size:12px;font-weight:700;opacity:0.8;margin-top:2px;">Tokens served straight from cache.</div>
              </div>
            </div>
            <div class="a4 grid2">
              <div style="background:rgba(0,0,0,0.82);color:#fff;border-radius:14px;padding:12px;">
                <div style="font-size:11px;opacity:0.65;">Fresh Input</div>
                <div class="mono" style="font-size:18px;font-weight:900;margin-top:2px;">${{fmtNum(T.inputTokens)}}</div>
              </div>
              <div style="background:rgba(0,0,0,0.82);color:#fff;border-radius:14px;padding:12px;">
                <div style="font-size:11px;opacity:0.65;">Output</div>
                <div class="mono" style="font-size:18px;font-weight:900;margin-top:2px;">${{fmtNum(T.outputTokens)}}</div>
              </div>
            </div>
          </div>`
      }},
      {{
        bg: "linear-gradient(160deg, #F59E0B 0%, #B45309 52%, #291002 100%)",
        glow: "radial-gradient(circle at 50% 45%, #F59E0B, transparent 70%)",
        shapes: `<div class="blob-a" style="top:-56px;right:-56px;width:220px;height:220px;background:#FDE047;opacity:0.24"></div><div class="stripes"></div>`,
        render: () => `
          <div style="display:flex;flex-direction:column;gap:12px;">
            <div class="a1" style="font-size:12px;font-weight:900;letter-spacing:0.1em;text-transform:uppercase;color:#FEF08A;">🎲 Fun Facts</div>
            <h2 class="a2" style="font-size:24px;font-weight:900;line-height:1.12;">Stuff you probably didn't know...</h2>
            <div class="a3" style="display:flex;flex-direction:column;gap:8px;font-size:12px;">
              <div class="glass">🧠 <strong>${{thinkPages.toLocaleString()}} pages of thoughts:</strong> Antigravity silently thought ${{fmtNum(T.thinkingChars)}} chars for you.</div>
              <div class="glass">🫡 <strong>Politeness score:</strong> ${{T.politeCount}} polite prompts out of ${{T.userPrompts}} (${{politePct}}%).</div>
              <div class="glass">📜 <strong>Longest prompt:</strong> ${{H.longestPromptChars.toLocaleString()}} characters in a single message.</div>
              <div class="glass">😴 <strong>Work-life balance:</strong> ${{E.nightPrompts}} late-night prompts & ${{E.weekendPrompts}} weekend prompts.</div>
            </div>
          </div>`
      }},
      {{
        bg: "linear-gradient(155deg, #111118 0%, #1F103F 50%, #FF2E93 100%)",
        glow: "radial-gradient(circle at 50% 45%, #FF2E93, transparent 70%)",
        shapes: `<div class="blob-a" style="top:-48px;right:-48px;width:230px;height:230px;background:#1DB954;opacity:0.25"></div>
                 <div class="blob-b" style="bottom:-64px;left:-64px;width:250px;height:250px;background:#00F5D4;opacity:0.2"></div>
                 <div class="stripes"></div>`,
        render: () => `
          <div style="display:flex;flex-direction:column;align-items:center;text-align:center;gap:16px;">
            <div class="a1" style="font-size:12px;font-weight:900;letter-spacing:0.1em;text-transform:uppercase;color:#1DB954;">Your Agent Archetype</div>
            <div class="a2" style="width:92px;height:92px;border-radius:26px;padding:3px;background:linear-gradient(135deg,#1DB954,#00F5D4,#FF2E93);">
              <div style="width:100%;height:100%;border-radius:23px;background:#0F0F16;display:flex;align-items:center;justify-content:center;font-size:38px;">🚀</div>
            </div>
            <h2 class="a3" style="font-size:30px;font-weight:900;line-height:1.05;letter-spacing:-0.02em;color:#00F5D4;">${{esc(H.archetype)}}</h2>
            <p class="a4" style="font-size:13px;line-height:1.45;opacity:0.88;max-width:290px;">${{esc(H.archetypeDesc)}}</p>
            <div class="a5" style="display:flex;gap:8px;flex-wrap:wrap;justify-content:center;">
              <span class="pill" style="background:rgba(255,255,255,0.14);color:#fff;">${{T.subagentConversations}} Subagents</span>
              <span class="pill" style="background:rgba(255,255,255,0.14);color:#fff;">${{T.autonomyScore}}x Autonomy</span>
              <span class="pill" style="background:rgba(255,255,255,0.14);color:#fff;">${{T.artifacts}} Artifacts</span>
            </div>
          </div>`
      }},
      {{
        bg: "linear-gradient(160deg, #121212 0%, #1A1A24 100%)",
        glow: "radial-gradient(circle at 50% 45%, #1DB954, transparent 70%)",
        shapes: `<div style="position:absolute;top:-90px;right:-80px;width:250px;height:250px;border-radius:50%;background:#1DB954;opacity:0.22"></div>
                 <div style="position:absolute;bottom:-90px;left:-80px;width:250px;height:250px;border-radius:50%;background:#FF2E93;opacity:0.22"></div>`,
        render: () => `
          <div style="display:flex;flex-direction:column;gap:12px;position:relative;z-index:30;">
            <div class="a1" style="display:flex;justify-content:space-between;align-items:flex-end;">
              <div>
                <div style="font-size:10px;font-weight:900;letter-spacing:0.1em;text-transform:uppercase;color:#1DB954;">Antigravity Wrapped ${{D.year}}</div>
                <div style="font-size:17px;font-weight:900;">${{esc(H.archetype)}}</div>
              </div>
              <div style="text-align:right;">
                <div class="mono" style="font-size:20px;font-weight:900;color:#D9FF00;">${{fmtNum(T.grandTotalTokens)}}</div>
                <div style="font-size:10px;opacity:0.6;font-weight:800;">TOKENS</div>
              </div>
            </div>
            <div class="a2 glass grid2" style="font-size:11px;">
              <div>
                <div style="font-size:10px;font-weight:900;color:#00F5D4;margin-bottom:6px;">TOP TOOLS</div>
                ${{topTools.map((t, i) => `<div class="mono truncate" style="margin-bottom:4px;"><span style="opacity:0.5;">${{i+1}}.</span> ${{esc(t.name)}}</div>`).join("")}}
              </div>
              <div>
                <div style="font-size:10px;font-weight:900;color:#FF2E93;margin-bottom:6px;">TOP SESSIONS</div>
                ${{topSessions.map((s, i) => `<div class="truncate" style="margin-bottom:4px;"><span class="mono" style="opacity:0.5;">${{i+1}}.</span> ${{esc(s.title)}}</div>`).join("")}}
              </div>
            </div>
            <div class="a3 grid3" style="text-align:center;">
              <div class="glass" style="padding:10px 6px;"><div style="font-size:16px;font-weight:900;color:#1DB954;">${{T.toolCalls.toLocaleString()}}</div><div style="font-size:10px;opacity:0.65;">Tool Calls</div></div>
              <div class="glass" style="padding:10px 6px;"><div style="font-size:16px;font-weight:900;color:#D9FF00;">${{T.cacheHitRate}}%</div><div style="font-size:10px;opacity:0.65;">Cache Hit</div></div>
              <div class="glass" style="padding:10px 6px;"><div style="font-size:16px;font-weight:900;color:#FF2E93;">${{peakHourStr}}</div><div style="font-size:10px;opacity:0.65;">Peak Hour</div></div>
            </div>
            <div class="a4 cta-row">
              <button class="btn-green" onclick="downloadPNG(event)">⬇ Save Share Card (PNG)</button>
              <button class="btn-ghost" onclick="restart(event)">↻ Replay</button>
            </div>
          </div>`
      }}
    ];

    function buildProg() {{
      const grid = document.getElementById("prog-grid");
      grid.style.gridTemplateColumns = `repeat(${{SLIDES.length}}, 1fr)`;
      grid.innerHTML = SLIDES.map((_, i) =>
        `<div class="prog-track" onclick="goSlide(${{i}}, event)"><div class="prog-fill" id="p-${{i}}"></div></div>`
      ).join("");
    }}

    function render() {{
      const s = SLIDES[cur];
      document.getElementById("shell").style.background = s.bg;
      document.getElementById("ambient-glow").style.background = s.glow;
      document.getElementById("bg-shapes").innerHTML = s.shapes;
      document.getElementById("stage").innerHTML = s.render();
      document.getElementById("footer-counter").textContent = `${{cur + 1}} / ${{SLIDES.length}}`;
      SLIDES.forEach((_, i) => {{
        const el = document.getElementById(`p-${{i}}`);
        if (el) el.style.width = i < cur ? "100%" : "0%";
      }});
      elapsed = 0;
      lastTick = performance.now();
    }}

    function tick(now) {{
      const dt = now - lastTick;
      lastTick = now;
      if (!paused) {{
        elapsed += dt;
        const el = document.getElementById(`p-${{cur}}`);
        if (el) el.style.width = Math.min(100, (elapsed / SLIDE_MS) * 100) + "%";
        if (elapsed >= SLIDE_MS) {{
          if (cur < SLIDES.length - 1) {{ cur++; render(); }}
          else {{ paused = true; document.getElementById("pause-btn").textContent = "▶ Play"; }}
        }}
      }}
      requestAnimationFrame(tick);
    }}

    function togglePause(e) {{
      if (e) e.stopPropagation();
      paused = !paused;
      lastTick = performance.now();
      document.getElementById("pause-btn").textContent = paused ? "▶ Play" : "❚❚ Pause";
    }}
    function nextSlide() {{ if (cur < SLIDES.length - 1) {{ cur++; render(); }} }}
    function prevSlide() {{ if (cur > 0) {{ cur--; render(); }} else {{ elapsed = 0; render(); }} }}
    function goSlide(i, e) {{ if (e) e.stopPropagation(); cur = i; paused = false; document.getElementById("pause-btn").textContent = "❚❚ Pause"; render(); }}
    function restart(e) {{ goSlide(0, e); }}

    function downloadPNG(e) {{
      if (e) e.stopPropagation();
      const c = document.createElement("canvas");
      c.width = 1080; c.height = 1350;
      const ctx = c.getContext("2d");
      const g = ctx.createLinearGradient(0, 0, 1080, 1350);
      g.addColorStop(0, "#101016"); g.addColorStop(0.55, "#19132B"); g.addColorStop(1, "#0B1F14");
      ctx.fillStyle = g; ctx.fillRect(0, 0, 1080, 1350);

      ctx.fillStyle = "rgba(29,185,84,0.25)"; ctx.beginPath(); ctx.arc(930, 180, 260, 0, Math.PI*2); ctx.fill();
      ctx.fillStyle = "rgba(255,46,147,0.22)"; ctx.beginPath(); ctx.arc(140, 1180, 280, 0, Math.PI*2); ctx.fill();

      ctx.fillStyle = "#1DB954"; ctx.font = "900 30px sans-serif";
      ctx.fillText(`ANTIGRAVITY WRAPPED ${{D.year}}`, 76, 110);
      ctx.fillStyle = "#FFFFFF"; ctx.font = "900 62px sans-serif";
      ctx.fillText(H.archetype, 76, 192);
      ctx.fillStyle = "rgba(255,255,255,0.65)"; ctx.font = "600 26px sans-serif";
      ctx.fillText(`${{DR.first}} → ${{DR.last}}  •  ${{H.timePersona}} (Peak ${{peakHourStr}})`, 76, 242);

      ctx.fillStyle = "rgba(255,255,255,0.07)"; ctx.beginPath(); ctx.roundRect(76, 295, 928, 190, 28); ctx.fill();
      ctx.fillStyle = "#D9FF00"; ctx.font = "900 94px sans-serif";
      ctx.fillText(fmtNum(T.grandTotalTokens), 116, 405);
      ctx.fillStyle = "#FFFFFF"; ctx.font = "700 28px sans-serif";
      ctx.fillText(`TOTAL TOKENS  •  ${{T.cacheHitRate}}% CACHE HIT RATE`, 116, 455);

      ctx.fillStyle = "#00F5D4"; ctx.font = "900 28px sans-serif"; ctx.fillText("TOP TOOLS", 76, 565);
      topTools.forEach((t, i) => {{
        ctx.fillStyle = "#FFFFFF"; ctx.font = "700 30px monospace";
        ctx.fillText(`${{i+1}}. ${{t.name}}`, 76, 625 + i*56);
        ctx.fillStyle = "rgba(255,255,255,0.6)"; ctx.fillText(String(t.count), 460, 625 + i*56);
      }});

      ctx.fillStyle = "#FF2E93"; ctx.font = "900 28px sans-serif"; ctx.fillText("TOP SESSIONS", 560, 565);
      topSessions.forEach((s, i) => {{
        ctx.fillStyle = "#FFFFFF"; ctx.font = "700 26px sans-serif";
        const lbl = s.title.length > 22 ? s.title.slice(0, 21) + "…" : s.title;
        ctx.fillText(`${{i+1}}. ${{lbl}}`, 560, 625 + i*56);
      }});

      const kpis = [
        {{ val: T.toolCalls.toLocaleString(), lbl: "TOOL CALLS", col: "#1DB954" }},
        {{ val: String(T.subagentConversations), lbl: "SUBAGENTS", col: "#00F5D4" }},
        {{ val: T.autonomyScore + "x", lbl: "AUTONOMY", col: "#FF2E93" }}
      ];
      kpis.forEach((k, i) => {{
        const x = 76 + i * 316;
        ctx.fillStyle = "rgba(255,255,255,0.08)"; ctx.beginPath(); ctx.roundRect(x, 960, 296, 175, 24); ctx.fill();
        ctx.fillStyle = k.col; ctx.font = "900 58px sans-serif"; ctx.fillText(k.val, x + 30, 1052);
        ctx.fillStyle = "rgba(255,255,255,0.75)"; ctx.font = "700 22px sans-serif"; ctx.fillText(k.lbl, x + 30, 1100);
      }});

      ctx.fillStyle = "rgba(255,255,255,0.45)"; ctx.font = "600 24px sans-serif";
      ctx.fillText("Generated locally with antigravity-wrapped", 76, 1275);

      const a = document.createElement("a");
      a.download = `antigravity-wrapped-${{D.year}}.png`;
      a.href = c.toDataURL("image/png");
      a.click();
    }}

    document.addEventListener("keydown", e => {{
      if (e.key === "ArrowRight") nextSlide();
      else if (e.key === "ArrowLeft") prevSlide();
      else if (e.key === " ") {{ e.preventDefault(); togglePause(); }}
    }});

    buildProg();
    render();
    requestAnimationFrame(tick);
  </script>
</body>
</html>"""


def print_terminal_report(data: dict):
    t = data["totals"]
    h = data["highlights"]
    dr = data["dateRange"]

    print()
    print("  ==============================================================")
    print(f"             ANTIGRAVITY WRAPPED {data['year']}  //  YOUR STATS")
    print("  ==============================================================")
    print(f"  Period:         {dr['first']} -> {dr['last']} ({dr['activeDays']} active days, {dr['longestStreak']}-day streak)")
    print(f"  Archetype:      {h['archetype']}  [{h['timePersona']}]")
    print(f"  Vibe:           {h['archetypeDesc']}")
    print("  --------------------------------------------------------------")
    print(f"  Sessions:       {t['userConversations']} main + {t['subagentConversations']} subagents ({t['conversationsWithTranscript']} logged)")
    print(f"  Prompts:        {t['userPrompts']} user prompts  |  {t['assistantTurns']} agent turns")
    print(f"  Tool Calls:     {t['toolCalls']} calls ({t['uniqueTools']} unique)  |  Autonomy: {t['autonomyScore']} tools/prompt")
    print(f"  Total Tokens:   {fmt_num(t['grandTotalTokens'])}  (In: {fmt_num(t['inputTokens'])} | Cache: {fmt_num(t['cacheReadTokens'])} [{t['cacheHitRate']}%] | Out: {fmt_num(t['outputTokens'])})")
    print(f"  Artifacts:      {t['artifacts']} files created  |  Thinking: {fmt_num(t['thinkingChars'])} chars")
    print(f"  Peak Hour:      {h['peakHour']:02d}:00 ({h['peakHourCount']} prompts)  |  Peak Day: {h['peakDay']} ({h['peakDayPrompts']} prompts)")
    print("  --------------------------------------------------------------")
    print("  Top 6 Tools:")
    max_c = data["topTools"][0]["count"] if data["topTools"] else 1
    for item in data["topTools"][:6]:
        bar_len = max(1, int((item["count"] / max_c) * 24))
        print(f"    {item['name']:<22} {'#' * bar_len:<24} {item['count']:>4}")
    print("  ==============================================================")
    print()


def main():
    parser = argparse.ArgumentParser(description="Antigravity Wrapped CLI & Spotify-Style Story Generator")
    parser.add_argument(
        "--brain-dir",
        default=str(Path.home() / ".gemini" / "antigravity" / "brain"),
        help="Path to Antigravity brain directory",
    )
    parser.add_argument("--json", dest="json_out", help="Write full stats JSON to file")
    parser.add_argument("--html", dest="html_out", help="Write Spotify-style HTML story to file")
    parser.add_argument("--no-html", action="store_true", help="Skip generating the HTML story")
    parser.add_argument("--no-open", action="store_true", help="Do not automatically open HTML in browser")
    parser.add_argument("--quiet", action="store_true", help="Suppress terminal report")
    args = parser.parse_args()

    data = analyze(Path(args.brain_dir))

    if args.json_out:
        out_path = Path(args.json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    if not args.quiet:
        print_terminal_report(data)

    if not args.no_html:
        html_path = (
            Path(args.html_out)
            if args.html_out
            else Path(tempfile.gettempdir()) / f"antigravity-wrapped-{data['year']}.html"
        )
        html_path.parent.mkdir(parents=True, exist_ok=True)
        html_path.write_text(generate_spotify_html(data), encoding="utf-8")
        if not args.quiet:
            print(f"  Spotify-style Wrapped saved to: {html_path}")
        if not args.no_open:
            try:
                webbrowser.open(html_path.resolve().as_uri())
            except Exception:
                pass


if __name__ == "__main__":
    main()
