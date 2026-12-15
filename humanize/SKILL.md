---
name: humanize
description: Run a coding or research task through humanize (hmz), an agent-flow orchestrator that drives Claude Code, Codex and other agent CLIs in loops such as actor + reviewer (rlar). Use when the user says "use humanize", "use hmz", "run it in hmz", "rlar this", or wants a task done by an implementer agent checked by a separate reviewer agent, a long unattended agent loop (hours to days), or Claude implementing while Codex reviews. Not for rewriting text to sound more human.
---

# humanize (hmz)

humanize (`hmz`, https://github.com/humanfia/humanize, docs https://docs.humanfia.ai/humanize/)
runs coding-agent CLIs (`claude`, `codex`, `agy`, …) inside **flows**: loops that decide who
works, who reviews, and when the run stops. It is a uv tool from PyPI (`uv tool install hmz`,
`~/.local/bin/hmz`); `hmz update` upgrades it. Bare `hmz` opens a TUI for the current
directory, `hmz exec` runs a flow headless, `hmz web` serves every workspace's runs in a
browser.

Files in this skill:
- `reference.md`: command flags, exit statuses, flows, permission scopes, the `--json` event
  kinds, epic files. Read it when you need a flag or a field; the workflow below does not
  repeat it.
- `scripts/hmz_status.py`: summarises a run's log. Use it at every check-in.

This skill is the workflow: when to use hmz, the user's defaults, pre-flight, writing the task,
watching and judging a run. For the command catalogue (every subcommand, `--json`, exit codes)
load the official **`hmz` skill**, which `hmz skills add` writes into each harness's skills folder
from the installed release, so it always matches `--help` (`hmz skills list` shows whether it is
current; re-run `hmz skills add` after an upgrade).

Written against hmz 0.4.0 (checked 2026-12-15). This alpha changes often, so trust
`hmz COMMAND --help` over these files. 0.4.0 moved every file and broke user flows;
`reference.md` has the list under "What changed in 0.4.0".

## The user's defaults (edit for your setup)

| Setting | Default |
|---|---|
| Flow | `rlar`: Claude implements, Codex reviews |
| Actor | `claude/claude-opus-5-5:high` |
| Reviewer | `codex/gpt-6.3-astra:low` (raise to `:high` for hard reviews) |
| Budget | `budget.duration=1d`, with no cost or token cap |

Use these unless the user says otherwise, or the workspace has saved defaults (below).
Don't ask about the budget.

```sh
cd "$START" && exec hmz exec -f rlar \
  -a actor=claude/claude-opus-5-5:high \
  -a reviewer=codex/gpt-6.3-astra:low \
  -p budget.duration=1d \
  --json "$(cat "$TASK")" > "$LOG" 2> "$ERR"
```

`exec` makes the background task's PID the hmz client itself, so it can be signalled directly.
stdout is pure NDJSON; the flow's closing lines and any error go to stderr. Since 0.3.0 the
epic runs in a daemon the client starts and talks to: the client's PID is what you signal, and
if the client dies any other way than a signal the epic keeps running in the daemon.

## Workflow

### 1. Pre-flight

- **The flow is installed.** hmz ships no flows: `rlar` and the other loops come from the
  official flowverse, and `hmz exec` refuses a flow that is not installed (exit 2,
  "not installed -- install it from /flow"). It never installs one itself. `hmz flows list`
  shows what is installed; `hmz flowverses install rlar` installs the newest release
  (`hmz flowverses show official` lists them). Then check with a refused command line, which
  costs nothing: `hmz exec -f rlar -p budget.duration=1m x` must complain about the missing
  roles, not about the flow. `hmz flows show rlar` prints its roles, permissions and params.
  `hmz migrate` does not carry installed flows over: after a migration, install them again.
- **Newer release.** The user prefers to stay on the newest hmz. Before every launch, and
  when reporting a finished run, compare the installed release with the newest one:
  `hmz --version` against
  `curl -s https://pypi.org/pypi/hmz/json | python3 -c "import json,sys;print(json.load(sys.stdin)['info']['version'])"`
  (or `gh release list -R humanfia/humanize -L 3`). `hmz flowverses list` shows installed
  flows with newer versions. If either is behind, tell the user which release is out and what
  its notes say breaks (`gh release view -R humanfia/humanize`), and offer to upgrade. Upgrade
  only when no run is going (next item), with `hmz update`; afterwards re-check that the flows
  are installed, that `@user` flows still load (`hmz flows list` lists them), re-run
  `hmz skills add`, and bring this skill's files up to the new release in the same sitting.
  A release that moves files asks for `hmz migrate`: it is interactive, so the user runs it in
  a terminal. Do not upgrade silently, and do not start a long run on an old release without
  having said so.
- **Do not upgrade hmz while a run is going.** `hmz update`, `uv tool install hmz@latest` and
  **topgrade's uv step** (`uv tool upgrade --all`) replace the files under the running process.
  The run keeps going until it next loads code: on 2026-11-22 it died with an import error; on
  2026-12-15 two `rlar` runs started on 0.3.0 died when their first reviewer started, because
  the 0.3 daemon called the 0.4 `coganchor` (`unrecognized subcommand 'cred'`). Check
  `pgrep -af 'hmz exec'` first; upgrade between runs.
- **Saved defaults.** `hmz flows show FLOW -w START` shows what the workspace last started the
  flow with, and `~/.config/hmz/settings.toml` holds it under `[workspaces."START"]`. If it has
  an entry, prefer its flow, agents, envs and budget.
- **Models.** Check every model and effort you pass exists: `hmz accounts models CLI` asks the
  harness, `hmz flows backends` lists every installed harness's models and efforts. hmz
  doesn't validate specs up front: a bad one fails only on the first turn that uses it, so a
  wrong reviewer model in `rlar` surfaces after the actor's whole first turn. For a model
  neither lists, ask the CLI itself with a one-word prompt before launching, for example
  `codex exec -m gpt-6.3-astra -c model_reasoning_effort=low --skip-git-repo-check "Reply with: ok" </dev/null`
  (close stdin: from a non-interactive shell `codex exec` otherwise waits on it).
- **Repo state.** Check `git status`. hmz agents run with approvals bypassed. If the repo has
  uncommitted work you didn't create, or the task can change live systems (infrastructure,
  deploy scripts, credentials), say so before starting.
- **Write fence.** A role that declares no permission of its own (both roles of `rlar`) may
  write only inside the directory hmz starts in (plus `/tmp`, `/var/tmp` and `$TMPDIR`); everything else is read-only, enforced by the kernel. List
  every path the task must write and check each is inside the start directory:
  - the repo's git directory: `git rev-parse --git-common-dir`. For a **git worktree** it is
    the main clone's `.git`, outside the worktree, so an agent started inside a worktree can
    edit files but cannot commit, fetch, rebase or tag;
  - artifact, log and build directories the task names;
  - caches and locks under `~` that the build or tools write.

  If something is outside, pick one, in this order:
  1. **Start from a common parent** that contains everything, and name the directory to work
     in at the top of the task. For a repo whose worktrees share one parent, start from that
     parent (it covers every worktree, the shared `.git` and any artifact directory).
  2. **Use `-f @user/rlar_wide`**, a local copy of `rlar` (not shipped here; see `reference.md`)
     whose actor may write anywhere in the home directory.
     Use it when no sensible parent exists (paths under `~/.cache`, another disk). The task's
     "Out of scope" is then the only thing bounding the actor, so make it explicit.

  Never leave it to the agent to work around: it will produce the work somewhere private and
  the reviewer will reject it as undelivered, round after round.
- **Remote hosts.** `ssh` from inside a turn is not fenced on the far side. If the task uses
  remote machines, say in the task which directory on each it may write. A flow with an
  environment role can instead run that role on the host: `-e box=ssh@[user@host]/abs/dir`
  (the sarc `gpu_campaign` workspaces do this); `rlar` has no such role, its only
  environment is the start directory.

### 2. Write the task file

Put it in the scratchpad (or the project's artifacts directory if the user will want it
kept). Show it to the user first if the task is non-trivial or was given loosely. See
"Writing the task" below.

### 3. Launch in the background

Use `run_in_background` with the command above. Runs last hours to days. Report the command,
the task file, the log path, and how to watch it: `hmz` in the start directory opens the TUI
on the run, or `hmz web`.

A minute after launch, confirm it started: the log has a `begins` event and `$ERR` is empty.
Exit status 2 means hmz refused the command line before spending anything; `$ERR` says why.

### 4. While it runs

"Still running, no output" notices are normal: hmz writes to the log file, not the terminal.
At every check-in, run:

```sh
python3 ~/.claude/skills/humanize/scripts/hmz_status.py "$LOG" --cwd "$START"
```

It prints each finished turn, every review verdict, what the agents are doing now, and the
cost of the run's own epic (matched by session, so two runs in one start directory are told
apart). `hmz epic status -w "$START"` says from the daemon whether the epic is running or
waits on a question. Read the **latest review**, not just whether events are flowing:

- If the reviewer's open items are shrinking, leave it running.
- If the script prints `LIKELY STUCK`, or two reviews in a row reject for a reason the actor
  says it cannot fix (a denied write, missing access, an unreachable device), the loop will
  not converge. Stop the run and do that step yourself. Rounds like this take two minutes
  each and keep spending until the budget ends.
- Tell the user the round count and cost when you report progress.

### 5. Stopping

Send one SIGINT to the PID of the run you started (`kill -INT <pid>`); hmz finishes cleanly and
exits 130. A second SIGINT ends it at once. Never bare `pkill hmz`: the user often has other
runs going, and never kill the `hmz.daemon.detached` processes: they hold every running epic.
Check `pgrep -af 'hmz exec'` and stop only yours.

### 6. Reading the result

- Exit status 0 means the flow returned **or the budget ran out**. The epic's `how`
  (printed by the status script with `--cwd`, or `hmz runs list` / `hmz runs show NAME`) is
  `done` only when the reviewer said done; `hmz runs trace NAME` prints every session's turns.
- Then check for yourself: read the diff, and run the project's checks from a clean build.
  The reviewer's "done" is evidence, not proof. Say which results you reran and which are
  the agent's own.
- The agent's temporary directory (`/tmp/hmz-home-*`, its `$TMPDIR`) is removed when the run
  ends: builds there cannot be reused for your check, and a job the agent left running
  detached dies on its next `mktemp`. Tell the agent in the task to give detached jobs a
  `TMPDIR` inside the workdir.
- Exit status 1 with a traceback in `$ERR` means a turn failed, and one failed turn ends the
  whole run. A reviewer turn refused by its provider (seen twice with Codex: "flagged for
  possible cybersecurity risk") loses the review, not the actor's work:
  the commits and files are there. Review them yourself, or rerun with another reviewer.
- Report the outcome, the cost and duration, and your own check.

### 7. Resuming

`--resume` with the same `-f` in the same start directory. For `rlar` a fresh actor gets
only the last review, so it suits "carry on from the reviewer's list", not "continue your
train of thought".

## Writing the task

The actor only sees the task, and in `rlar` the reviewer holds the repo to it line by line.
Vague tasks give endless review rounds or a premature "done". Include:

- **Where**: the directory to work in, when hmz starts from a parent of it.
- **Goal**: the outcome in one or two sentences, not the steps.
- **Read first**: the files, specs or docs that define the work (an OpenSpec change, an
  issue, a design note), so the agent doesn't rediscover them.
- **Done when**: concrete acceptance criteria the reviewer can check: commands that must
  pass, behavior that must hold, numbers to hit.
- **Out of scope**: what not to touch, and any action that needs a human (deploys, pushes,
  deletions, paid services, live-system changes).
- **Conventions**: commit policy (commit or leave uncommitted, message style), where to put
  logs and artifacts.

Two rules for "Done when", because the reviewer enforces every line literally:

- **Every criterion must be achievable from inside the run.** Anything that needs a write
  outside the fence, a device that may be offline, or a human action goes under "Out of
  scope" or is worded as "if reachable, else say so". One unreachable criterion means the
  run never ends.
- **Keepers go in the workdir.** Tell the agent to put build directories, logs and reports it
  wants kept under a named path inside the start directory, not in `/tmp`.

Write it to a file and pass `"$(cat "$TASK")"`. A task starting with `-` goes after `--`.

## Choosing a flow

`rlar` unless the user asks for another or the work has no need for a second reader. `hmz chat`
(a command of its own since 0.3.0, no longer a flow) for a one-shot question, `goal` for
self-checking work, `ralph_loop` / `stateful_ralph` / `continue_loop` for single-agent grinds;
each has to be installed first. The table with roles is in `reference.md`. For a user flow
(`hmz flows list`; files under `~/.local/share/hmz/flows/`), read `hmz flows show @user/NAME`
for roles and params first.
