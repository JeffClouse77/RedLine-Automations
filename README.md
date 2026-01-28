# Workstation Automation Assistant

A **local-first**, **permissioned**, **safe-by-default** workstation automation bot.
It runs entirely on your machine, never phones home, and only takes actions you explicitly approve.

## Security Model

### Capability-Based Authorization

Every action requires one or more **capabilities** (e.g. `FILE_READ`, `SHELL_RUN`).
The bot operates on **default-deny**: nothing runs unless a capability is granted.

| Capability | Description |
|---|---|
| `FILE_READ` | Read files and list directories |
| `FILE_WRITE` | Create or modify files/directories |
| `FILE_DELETE` | Delete or move files to trash |
| `SHELL_RUN` | Execute shell commands |
| `BROWSER_AUTOMATE` | Automate browser actions (Playwright) |
| `APP_LAUNCH` | Launch applications and manage windows |
| `WORKFLOW_RUN` | Execute saved multi-step workflows |
| `SCHEDULER_RUN` | Schedule tasks for future execution |

### Risk Levels

Each action is scored **LOW**, **MED**, or **HIGH**:

- **HIGH** — always requires explicit confirmation (e.g., file deletion, unknown shell commands, scheduling).
- **MED** — requires confirmation, but you can "approve for this session" to skip future prompts for that capability.
- **LOW** — auto-approved when `--yes-low-risk` is passed, or pre-approved in config.

### Safety Guarantees

- **No stealth behaviour.** The bot always shows its plan before executing.
- **No exfiltration.** Files and secrets are never sent anywhere.
- **No plaintext secrets.** Secrets storage (if needed) uses the OS keyring.
- **Append-only audit log.** Every action is logged to `~/.assistant_bot/ledger.jsonl`.
- **Kill switch.** Type `panic` to immediately halt all tasks.
- **Dangerous patterns blocked.** Commands like `rm -rf /`, `mkfs`, fork bombs, etc. are hard-denied regardless of approval.

## Quick Start

```bash
# 1. Install
cd RedLine-Automations
pip install -e ".[dev]"

# 2. Run interactive mode
assistant-bot

# 3. Or run with auto-approve for low-risk actions
assistant-bot --yes-low-risk

# 4. One-shot command
assistant-bot "list files in ~/Downloads"

# 5. Dry-run mode (plan only, no execution)
assistant-bot --dry-run "organize my Downloads by file type"
```

### Alternative: Run as Module

```bash
python -m assistant_bot
```

## Example Commands

```
# File operations
Organize my Downloads folder by file type
List files in ~/Documents
Create folder ~/Projects/new-project
Read ~/.bashrc

# Search
Find all TODOs in this repo
Search for "error" in ./src

# Shell
Run git status
Run python -m pytest

# Browser (requires: pip install playwright && python -m playwright install chromium)
Open https://example.com and extract headings
Open https://news.ycombinator.com, extract headings, and save to notes.txt

# App/Window management
Launch firefox
List windows
Focus terminal

# Workflows
Save workflow daily-standup     (saves the last plan)
List workflows
Run workflow daily-standup

# Scheduling
Schedule task in 5 minutes
List schedules
Cancel schedule my-task

# Meta
help        — show all commands
skills      — list registered skills
caps        — show capability registry
ledger      — show recent audit log
dry-run     — toggle dry-run mode
panic       — stop all tasks
```

## Configuration

Copy and customize the default config:

```bash
mkdir -p ~/.assistant_bot
cp config/default_config.yaml ~/.assistant_bot/config.yaml
```

Key settings in `config.yaml`:

```yaml
allowed_directories:
  - "~"                     # Where the bot can write/delete

allowed_shell_commands:
  - ls
  - git
  - python                  # Commands that don't require HIGH approval

denied_shell_patterns:
  - "rm -rf /"              # Always blocked

capability_defaults:
  FILE_READ: session        # Ask once per session
  FILE_DELETE: always_ask   # Always ask
```

## Project Structure

```
src/assistant_bot/
├── __init__.py
├── __main__.py              # python -m entry point
├── main.py                  # CLI entry + interactive loop
├── core/
│   ├── config.py            # YAML config loader
│   ├── policy.py            # Capability + risk engine
│   ├── planner.py           # Plan generation
│   ├── approvals.py         # Interactive approval prompts
│   ├── ledger.py            # Append-only audit log
│   └── os_adapters/
│       └── adapter.py       # macOS/Windows/Linux adapters
└── skills/
    ├── base.py              # Skill interface
    ├── file_skill.py        # File operations
    ├── shell_skill.py       # Shell commands
    ├── search_skill.py      # File content search
    ├── browser_skill.py     # Playwright browser automation
    ├── app_window_skill.py  # App/window management
    ├── workflow_skill.py    # Workflow save/replay
    └── scheduler_skill.py   # Task scheduling

config/
└── default_config.yaml      # Default configuration

tests/
├── test_policy.py           # Policy engine tests
├── test_planner.py          # Planner tests
├── test_config.py           # Config loading tests
├── test_ledger.py           # Audit log tests
└── test_skills.py           # Skill execution tests
```

## How to Add a New Skill

1. Create `src/assistant_bot/skills/my_skill.py`:

```python
from assistant_bot.skills.base import BaseSkill
from assistant_bot.core.policy import Action, Capability
from assistant_bot.core.planner import make_action

class MySkill(BaseSkill):
    name = "my_skill"
    description = "Does something useful"
    required_capabilities = [Capability.SHELL_RUN]

    def matches(self, user_input: str) -> bool:
        return "my keyword" in user_input.lower()

    def plan(self, user_input: str) -> list[Action]:
        return [make_action(
            skill=self.name,
            description="Do the thing",
            command_or_params={"op": "do_it"},
            capabilities=self.required_capabilities,
        )]

    def execute(self, action: Action) -> str:
        # Your logic here
        return "Done!"
```

2. Register it in `main.py`:

```python
from assistant_bot.skills.my_skill import MySkill
self.planner.register_skill(MySkill())
```

## Assumptions

- Python 3.11+ is required.
- Only `pyyaml` is a required dependency. Playwright is optional (for browser automation).
- File deletion prefers "move to trash" (via `gio trash` on Linux, Finder on macOS, Recycle Bin on Windows). If trash is unavailable, deletion is refused.
- The bot uses simple keyword matching (not NLP) for request parsing. For complex queries, be explicit.
- Scheduled tasks require the bot to be running at execution time (no OS-level cron integration by default).

## Running Tests

```bash
pip install -e ".[dev]"
pytest
```

## License

MIT
