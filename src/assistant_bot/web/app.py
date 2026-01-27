"""Flask web chat UI for the Workstation Automation Assistant."""

from __future__ import annotations

import json
import threading
import traceback
import uuid
from datetime import datetime
from pathlib import Path

from flask import Flask, render_template_string, request, jsonify

from assistant_bot.core.config import load_config
from assistant_bot.core.policy import PolicyEngine, RiskLevel
from assistant_bot.core.planner import Planner
from assistant_bot.core.ledger import Ledger
from assistant_bot.core.nlp import parse_intent, rewrite_for_planner
from assistant_bot.skills.file_skill import FileSkill
from assistant_bot.skills.shell_skill import ShellSkill
from assistant_bot.skills.search_skill import SearchSkill
from assistant_bot.skills.browser_skill import BrowserSkill
from assistant_bot.skills.app_window_skill import AppWindowSkill
from assistant_bot.skills.workflow_skill import WorkflowSkill
from assistant_bot.skills.scheduler_skill import SchedulerSkill

HTML_TEMPLATE = r"""
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Workstation Assistant</title>
<style>
  :root {
    --bg: #0f1117;
    --surface: #1a1d27;
    --surface2: #242736;
    --border: #2e3142;
    --text: #e4e4e7;
    --text-muted: #8b8fa3;
    --accent: #6366f1;
    --accent-hover: #818cf8;
    --green: #22c55e;
    --yellow: #eab308;
    --red: #ef4444;
    --blue: #3b82f6;
  }
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', system-ui, sans-serif;
    background: var(--bg);
    color: var(--text);
    height: 100vh;
    display: flex;
    flex-direction: column;
  }
  /* Header */
  .header {
    background: var(--surface);
    border-bottom: 1px solid var(--border);
    padding: 16px 24px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-shrink: 0;
  }
  .header h1 {
    font-size: 18px;
    font-weight: 600;
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .header .dot {
    width: 8px; height: 8px; border-radius: 50%;
    background: var(--green);
    display: inline-block;
  }
  .header-controls {
    display: flex;
    gap: 8px;
  }
  .header-controls button {
    background: var(--surface2);
    border: 1px solid var(--border);
    color: var(--text-muted);
    padding: 6px 14px;
    border-radius: 6px;
    cursor: pointer;
    font-size: 13px;
    transition: all 0.15s;
  }
  .header-controls button:hover {
    color: var(--text);
    border-color: var(--accent);
  }
  .header-controls button.danger:hover {
    border-color: var(--red);
    color: var(--red);
  }
  .header-controls button.active {
    background: var(--accent);
    color: white;
    border-color: var(--accent);
  }

  /* Chat area */
  .chat-container {
    flex: 1;
    overflow-y: auto;
    padding: 24px;
    display: flex;
    flex-direction: column;
    gap: 16px;
  }
  .message {
    max-width: 85%;
    animation: fadeIn 0.2s ease;
  }
  @keyframes fadeIn { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: translateY(0); } }
  .message.user {
    align-self: flex-end;
  }
  .message.assistant {
    align-self: flex-start;
  }
  .message .bubble {
    padding: 12px 16px;
    border-radius: 12px;
    font-size: 14px;
    line-height: 1.6;
    white-space: pre-wrap;
    word-wrap: break-word;
  }
  .message.user .bubble {
    background: var(--accent);
    color: white;
    border-bottom-right-radius: 4px;
  }
  .message.assistant .bubble {
    background: var(--surface);
    border: 1px solid var(--border);
    border-bottom-left-radius: 4px;
  }
  .message .meta {
    font-size: 11px;
    color: var(--text-muted);
    margin-top: 4px;
    padding: 0 4px;
  }
  .message.user .meta { text-align: right; }

  /* Plan card */
  .plan-card {
    background: var(--surface2);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 14px;
    margin: 8px 0;
  }
  .plan-card h3 {
    font-size: 13px;
    color: var(--accent);
    margin-bottom: 10px;
    text-transform: uppercase;
    letter-spacing: 0.5px;
  }
  .plan-step {
    display: flex;
    align-items: flex-start;
    gap: 10px;
    padding: 6px 0;
    font-size: 13px;
  }
  .risk-badge {
    font-size: 11px;
    font-weight: 600;
    padding: 2px 8px;
    border-radius: 4px;
    flex-shrink: 0;
  }
  .risk-LOW { background: rgba(34,197,94,0.15); color: var(--green); }
  .risk-MED { background: rgba(234,179,8,0.15); color: var(--yellow); }
  .risk-HIGH { background: rgba(239,68,68,0.15); color: var(--red); }

  /* Approval buttons */
  .approval-bar {
    display: flex;
    gap: 8px;
    margin-top: 12px;
    flex-wrap: wrap;
  }
  .approval-bar button {
    padding: 6px 16px;
    border-radius: 6px;
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--text);
    cursor: pointer;
    font-size: 13px;
    transition: all 0.15s;
  }
  .approval-bar button.approve { border-color: var(--green); color: var(--green); }
  .approval-bar button.approve:hover { background: var(--green); color: white; }
  .approval-bar button.deny { border-color: var(--red); color: var(--red); }
  .approval-bar button.deny:hover { background: var(--red); color: white; }
  .approval-bar button.skip { border-color: var(--yellow); color: var(--yellow); }

  /* Result block */
  .result-block {
    background: var(--surface2);
    border-left: 3px solid var(--green);
    padding: 10px 14px;
    border-radius: 4px;
    margin: 8px 0;
    font-family: 'Consolas', 'Monaco', monospace;
    font-size: 13px;
    max-height: 300px;
    overflow-y: auto;
  }
  .result-block.error { border-left-color: var(--red); }

  /* Input area */
  .input-area {
    background: var(--surface);
    border-top: 1px solid var(--border);
    padding: 16px 24px;
    flex-shrink: 0;
  }
  .input-row {
    display: flex;
    gap: 10px;
    max-width: 100%;
  }
  .input-row input {
    flex: 1;
    background: var(--surface2);
    border: 1px solid var(--border);
    color: var(--text);
    padding: 12px 16px;
    border-radius: 8px;
    font-size: 14px;
    outline: none;
    transition: border-color 0.15s;
  }
  .input-row input:focus { border-color: var(--accent); }
  .input-row input::placeholder { color: var(--text-muted); }
  .input-row button {
    background: var(--accent);
    color: white;
    border: none;
    padding: 12px 24px;
    border-radius: 8px;
    font-size: 14px;
    cursor: pointer;
    font-weight: 500;
    transition: background 0.15s;
  }
  .input-row button:hover { background: var(--accent-hover); }
  .input-row button:disabled { opacity: 0.5; cursor: not-allowed; }
  .typing-indicator {
    color: var(--text-muted);
    font-size: 12px;
    margin-top: 6px;
    height: 16px;
  }

  /* Scrollbar */
  ::-webkit-scrollbar { width: 6px; }
  ::-webkit-scrollbar-track { background: transparent; }
  ::-webkit-scrollbar-thumb { background: var(--border); border-radius: 3px; }
</style>
</head>
<body>

<div class="header">
  <h1><span class="dot"></span> Workstation Assistant</h1>
  <div class="header-controls">
    <button onclick="toggleDryRun()" id="dryRunBtn">Dry Run</button>
    <button onclick="showLedger()">Ledger</button>
    <button onclick="showSkills()">Skills</button>
    <button onclick="panic()" class="danger">Panic Stop</button>
  </div>
</div>

<div class="chat-container" id="chat"></div>

<div class="input-area">
  <div class="input-row">
    <input type="text" id="userInput"
           placeholder="Ask me anything... e.g. 'Show me what's in my Downloads folder'"
           autocomplete="off"
           onkeydown="if(event.key==='Enter')sendMessage()">
    <button onclick="sendMessage()" id="sendBtn">Send</button>
  </div>
  <div class="typing-indicator" id="typing"></div>
</div>

<script>
const chat = document.getElementById('chat');
const input = document.getElementById('userInput');
const typing = document.getElementById('typing');
const sendBtn = document.getElementById('sendBtn');
let dryRun = false;
let pendingApproval = null;

function addMessage(role, content, extra='') {
    const div = document.createElement('div');
    div.className = 'message ' + role;
    const time = new Date().toLocaleTimeString([], {hour:'2-digit', minute:'2-digit'});
    div.innerHTML = `<div class="bubble">${escapeHtml(content)}${extra}</div><div class="meta">${time}</div>`;
    chat.appendChild(div);
    chat.scrollTop = chat.scrollHeight;
    return div;
}

function addRawMessage(role, html) {
    const div = document.createElement('div');
    div.className = 'message ' + role;
    const time = new Date().toLocaleTimeString([], {hour:'2-digit', minute:'2-digit'});
    div.innerHTML = `<div class="bubble">${html}</div><div class="meta">${time}</div>`;
    chat.appendChild(div);
    chat.scrollTop = chat.scrollHeight;
    return div;
}

function escapeHtml(text) {
    const d = document.createElement('div');
    d.textContent = text;
    return d.innerHTML;
}

function buildPlanHtml(plan) {
    let html = `<div class="plan-card"><h3>Plan: ${escapeHtml(plan.intent)}</h3>`;
    plan.actions.forEach((a, i) => {
        html += `<div class="plan-step">
            <span class="risk-badge risk-${a.risk_level}">${a.risk_level}</span>
            <span>${i+1}. ${escapeHtml(a.description)}</span>
        </div>`;
    });
    if (!dryRun && plan.actions.length > 0) {
        html += `<div class="approval-bar">
            <button class="approve" onclick="approveAll()">Approve All</button>
            <button class="deny" onclick="denyAll()">Deny All</button>
        </div>`;
    } else if (dryRun) {
        html += '<div style="margin-top:10px;color:var(--yellow);font-size:12px;">[DRY RUN] Plan only — no execution</div>';
    }
    html += '</div>';
    return html;
}

function buildResultHtml(result) {
    const cls = result.status === 'ERROR' ? 'error' : '';
    return `<div class="result-block ${cls}">${escapeHtml(result.detail)}</div>`;
}

async function sendMessage() {
    const text = input.value.trim();
    if (!text) return;
    input.value = '';
    addMessage('user', text);
    sendBtn.disabled = true;
    typing.textContent = 'Assistant is thinking...';

    try {
        const resp = await fetch('/api/chat', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({message: text, dry_run: dryRun})
        });
        const data = await resp.json();

        if (data.type === 'conversational') {
            addMessage('assistant', data.message);
        } else if (data.type === 'plan') {
            addRawMessage('assistant', buildPlanHtml(data.plan));
            if (!dryRun) {
                pendingApproval = data.plan;
            }
        } else if (data.type === 'error') {
            addMessage('assistant', 'Error: ' + data.message);
        } else if (data.type === 'no_match') {
            addMessage('assistant', data.message);
        }
    } catch(e) {
        addMessage('assistant', 'Connection error: ' + e.message);
    }
    sendBtn.disabled = false;
    typing.textContent = '';
    input.focus();
}

async function approveAll() {
    if (!pendingApproval) return;
    typing.textContent = 'Executing...';
    try {
        const resp = await fetch('/api/execute', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({plan_id: pendingApproval.id, approval: 'all'})
        });
        const data = await resp.json();
        let html = '<strong>Execution Results:</strong>\n\n';
        if (data.results) {
            data.results.forEach(r => {
                html += buildResultHtml(r);
            });
        }
        addRawMessage('assistant', html);
    } catch(e) {
        addMessage('assistant', 'Execution error: ' + e.message);
    }
    pendingApproval = null;
    typing.textContent = '';
}

function denyAll() {
    addMessage('assistant', 'Plan denied. No actions executed.');
    pendingApproval = null;
}

function toggleDryRun() {
    dryRun = !dryRun;
    const btn = document.getElementById('dryRunBtn');
    btn.classList.toggle('active', dryRun);
    addMessage('assistant', 'Dry-run mode: ' + (dryRun ? 'ON (plans only)' : 'OFF (will execute)'));
}

async function showLedger() {
    const resp = await fetch('/api/ledger');
    const data = await resp.json();
    if (data.entries && data.entries.length > 0) {
        let text = 'Recent audit log:\n\n';
        data.entries.forEach(e => {
            text += `[${e.timestamp.substring(0,19)}] ${e.status.padEnd(10)} ${e.description}\n`;
        });
        addMessage('assistant', text);
    } else {
        addMessage('assistant', 'Audit ledger is empty. No actions have been logged yet.');
    }
}

async function showSkills() {
    const resp = await fetch('/api/skills');
    const data = await resp.json();
    let text = 'Registered skills:\n\n';
    data.skills.forEach(s => {
        text += `  ${s.name.padEnd(16)} ${s.description}\n`;
        text += `  ${''.padEnd(16)} Capabilities: ${s.capabilities}\n\n`;
    });
    addMessage('assistant', text);
}

async function panic() {
    await fetch('/api/panic', {method:'POST'});
    addMessage('assistant', 'PANIC: All tasks stopped immediately.');
}

// Welcome message
addMessage('assistant', "Hello! I'm your workstation assistant.\n\nTalk to me in plain language — I can help you manage files, run commands, search your code, automate browsers, and more.\n\nTry saying something like:\n  \"What's in my Downloads folder?\"\n  \"Find all TODO comments in this project\"\n  \"Run git status\"\n  \"Organize my files by type\"");
input.focus();
</script>
</body>
</html>
"""


def create_app(config_path: str | None = None) -> Flask:
    """Create and configure the Flask web app."""
    app = Flask(__name__)
    app.secret_key = uuid.uuid4().hex

    config = load_config(config_path)
    policy = PolicyEngine(config=config)
    ledger = Ledger(config.ledger_path)

    workflow_skill = WorkflowSkill(config.workflow_dir)
    scheduler_skill = SchedulerSkill(config.schedule_dir)
    browser_skill = BrowserSkill(
        headless=config.get("browser.headless", False),
        timeout_ms=config.get("browser.default_timeout_ms", 30000),
    )

    planner = Planner()
    planner.register_skill(FileSkill())
    planner.register_skill(ShellSkill(
        allowed_commands=config.allowed_shell_commands,
        denied_patterns=config.denied_shell_patterns,
    ))
    planner.register_skill(SearchSkill())
    planner.register_skill(browser_skill)
    planner.register_skill(AppWindowSkill())
    planner.register_skill(workflow_skill)
    planner.register_skill(scheduler_skill)

    # Store pending plans for approval
    pending_plans: dict[str, dict] = {}

    @app.route("/")
    def index():
        return render_template_string(HTML_TEMPLATE)

    @app.route("/api/chat", methods=["POST"])
    def chat():
        data = request.get_json()
        message = data.get("message", "").strip()
        dry_run = data.get("dry_run", False)

        if not message:
            return jsonify({"type": "error", "message": "Empty message"})

        # Parse with NLP
        intent = parse_intent(message)

        # Handle conversational responses
        if intent.is_meta:
            return jsonify({
                "type": "conversational",
                "message": intent.conversational_response,
            })

        # Convert to planner-friendly string
        planner_input = rewrite_for_planner(intent)
        if not planner_input:
            return jsonify({
                "type": "no_match",
                "message": (
                    "I'm not sure what you'd like me to do. Could you be more specific?\n\n"
                    "Try things like:\n"
                    "  - \"Show me the files in my Downloads folder\"\n"
                    "  - \"Find all errors in this project\"\n"
                    "  - \"Run git status\"\n"
                    "  - \"Open https://example.com and extract headings\""
                ),
            })

        # Generate plan
        plan = planner.create_plan(planner_input, dry_run=dry_run)

        if not plan.actions:
            # Try original text as fallback
            plan = planner.create_plan(message, dry_run=dry_run)

        if not plan.actions:
            return jsonify({
                "type": "no_match",
                "message": (
                    f"I understood you want something related to '{intent.skill or 'general'}', "
                    f"but I couldn't generate a specific plan.\n\n"
                    f"Try being more explicit, e.g.:\n"
                    f"  - \"List files in C:\\Users\\YourName\\Downloads\"\n"
                    f"  - \"Run git status\"\n"
                    f"  - \"Search for TODO in .\""
                ),
            })

        # Policy check each action
        for action in plan.actions:
            verdict = policy.check(action)
            action.risk_level = verdict.risk_level
            if not verdict.allowed:
                action.error = verdict.reason

        # Store plan for approval
        plan_id = uuid.uuid4().hex[:12]
        pending_plans[plan_id] = {
            "plan": plan,
            "planner": planner,
        }

        return jsonify({
            "type": "plan",
            "plan": {
                "id": plan_id,
                "intent": plan.intent,
                "dry_run": dry_run,
                "actions": [
                    {
                        "id": a.id,
                        "description": a.description,
                        "skill": a.skill,
                        "risk_level": a.risk_level.value,
                        "capabilities": [c.value for c in a.required_capabilities],
                        "blocked": a.error is not None,
                        "block_reason": a.error,
                    }
                    for a in plan.actions
                ],
            },
        })

    @app.route("/api/execute", methods=["POST"])
    def execute():
        data = request.get_json()
        plan_id = data.get("plan_id", "")
        approval = data.get("approval", "")

        if plan_id not in pending_plans:
            return jsonify({"type": "error", "message": "Plan not found or expired."})

        stored = pending_plans.pop(plan_id)
        plan = stored["plan"]

        results = []
        for action in plan.actions:
            if action.error:
                results.append({
                    "action_id": action.id,
                    "description": action.description,
                    "status": "BLOCKED",
                    "detail": f"Blocked: {action.error}",
                })
                ledger.log(action, "BLOCKED", action.error)
                continue

            if approval not in ("all",):
                results.append({
                    "action_id": action.id,
                    "description": action.description,
                    "status": "SKIPPED",
                    "detail": "Not approved",
                })
                continue

            action.approved = True
            skill = planner.skills.get(action.skill)
            if not skill:
                results.append({
                    "action_id": action.id,
                    "description": action.description,
                    "status": "ERROR",
                    "detail": f"Skill '{action.skill}' not found",
                })
                continue

            try:
                result = skill.execute(action)
                action.result = result
                ledger.log(action, "SUCCESS", result[:500])
                results.append({
                    "action_id": action.id,
                    "description": action.description,
                    "status": "SUCCESS",
                    "detail": result,
                })
            except Exception as e:
                msg = f"{type(e).__name__}: {e}"
                ledger.log(action, "ERROR", msg)
                results.append({
                    "action_id": action.id,
                    "description": action.description,
                    "status": "ERROR",
                    "detail": msg,
                })

        return jsonify({"type": "results", "results": results})

    @app.route("/api/ledger")
    def get_ledger():
        entries = ledger.tail(30)
        return jsonify({"entries": entries})

    @app.route("/api/skills")
    def get_skills():
        skills_list = []
        for name, skill in planner.skills.items():
            skills_list.append({
                "name": name,
                "description": skill.description,
                "capabilities": ", ".join(c.value for c in skill.required_capabilities),
            })
        return jsonify({"skills": skills_list})

    @app.route("/api/panic", methods=["POST"])
    def do_panic():
        scheduler_skill.stop_all()
        try:
            browser_skill.close()
        except Exception:
            pass
        return jsonify({"status": "stopped"})

    return app


def run_web(config_path: str | None = None, port: int = 5000, debug: bool = False):
    """Launch the web UI."""
    app = create_app(config_path)
    print(f"\n  Workstation Assistant Web UI")
    print(f"  Open your browser to: http://localhost:{port}")
    print(f"  Press Ctrl+C to stop\n")
    app.run(host="127.0.0.1", port=port, debug=debug)
