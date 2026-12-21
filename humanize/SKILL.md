---
name: humanize
description: Run a coding or research task through humanize (hmz), an agent-flow orchestrator that drives Claude Code, Codex and other agent CLIs in loops such as actor + reviewer (rlar). Use when the user says "use humanize", "use hmz", "run it in hmz", "rlar this", or wants a task done by an implementer agent checked by a separate reviewer agent, a long unattended agent loop (hours to days), or Claude implementing while Codex reviews. Covers launching, supervising and judging such a run; for other hmz commands (accounts, settings, backups, chats, environments) use the official hmz skill. Not for rewriting text to sound more human.
---

# humanize (hmz)

humanize (`hmz`, https://github.com/humanfia/humanize, docs https://docs.humanfia.ai/humanize/)
runs coding-agent CLIs (`claude`, `codex`, `agy`, …) inside **flows**: loops that decide who
works, who reviews, and when the run stops. It is a uv tool from PyPI (`uv tool install hmz`).

## Two skills

| Skill | Covers |
|---|---|
| this one | Handing a task to a flow: when, with which defaults, pre-flight, writing the task, watching, stopping and judging the run. |
| official **`hmz`** | The catalogue of commands. `hmz skills add` writes it from the installed release, so it matches `--help`. Load it before using a command that is not spelled out here. |

When both are loaded:

- The official catalogue **leaves out `exec`, `web`, `update`, `migrate` and `daemon`**. They exist
  (`hmz --help` lists them), and `hmz exec` is how this skill launches. Their help is
  `hmz COMMAND --help`.
- Its rule that `--json` prints one document does not hold for `exec`, whose `--json` is NDJSON.
- The defaults and workflow here decide how a run is started; the catalogue decides how a command
  is spelled.
- If it is missing or older than `hmz --version` (`hmz skills list`), read `hmz skills show`, and
  offer `hmz skills add`, which writes to every installed harness.

Files here: `reference.md` (what `--help` does not say about `exec`, exit statuses, flows,
permissions, the event stream) and `scripts/hmz_status.py` (summarises a run; use it at every
check-in).

Checked against hmz 0.4.5 on 2026-12-19. It changes often: trust `hmz COMMAND --help` over
these files.

## The user's defaults (edit for your setup)

| Setting | Default |
|---|---|
| Flow | `rlar`: Claude implements, Codex reviews |
| Actor | `claude/claude-opus-5-6:high` |
| Reviewer | `codex/gpt-6.3-astra:low` (raise to `:high` for hard reviews) |
| Budget | `budget.duration=1d`, with no cost or token cap |

Use these unless the user says otherwise, or the workspace has saved defaults (below).
Don't ask about the budget.

```sh
cd "$START" && exec hmz exec -f @official/rlar \
  -a actor=claude/claude-opus-5-6:high \
  -a reviewer=codex/gpt-6.3-astra:low \
  -p budget.duration=1d \
  --json "$(cat "$TASK")" > "$LOG" 2> "$ERR"
```

`exec` makes the background task's PID the hmz client itself, so it can be signalled directly.
stdout is pure NDJSON; the flow's closing lines, notices and errors go to stderr. The epic runs in a
daemon, in a slot of its own (`exec:<hex>`): if the client dies any other way than by a signal, the
epic keeps running.

## Workflow

### 1. Pre-flight

- **The run would start.** In the start directory, give `hmz flows check` the same flow, `-a`, `-e`,
  `-p` and `--resume` as the launch. It starts nothing and costs nothing:
  `hmz flows check @official/rlar -a actor=... -a reviewer=... -p budget.duration=1d`. It catches a flow
  that is not installed (`hmz flowverses install rlar`), an unfilled role, a bad effort and a
  missing budget. It does **not** catch a model that does not exist (see Models) or an
  environment that cannot be reached. Read its output too: it names any budget limit that cannot
  be enforced. Name flows as `@official/NAME`: for a bare name a flow of the user's wins over the
  official one, and checking a flow already runs its Python.
- **Newer release.** The user prefers to stay on the newest hmz. Before every launch, and
  when reporting a finished run, compare `hmz --version` with
  `curl -s https://pypi.org/pypi/hmz/json | python3 -c "import json,sys;print(json.load(sys.stdin)['info']['version'])"`,
  and look at `hmz flowverses list` for newer flows. If either is behind, say which release is out
  and what its notes say breaks (https://github.com/humanfia/humanize/releases), and offer to
  upgrade. Do not upgrade silently, and do not start a long run on an old release without having
  said so. See "Upgrading".
- **Newer models.** Before every launch, run `hmz accounts models claude` and
  `hmz accounts models codex`. If either lists a newer model of the same family than the defaults
  above (a later Opus, for example), tell the user, and offer to update the defaults in this file.
  Do not switch models silently.
- **Do not upgrade hmz while a run is going.** `hmz update`, `uv tool install hmz@latest` and
  **topgrade's uv step** (`uv tool upgrade --all`) replace the files under the running process,
  and the run dies when it next loads code (seen 2026-11-22 and 2026-12-15).
- **Saved defaults.** A directory can have a saved set-up (from the TUI, `hmz flows setup` or
  `hmz epic start --remember`; `exec` saves none). `hmz settings get flow -w "$START"` names its flow;
  if that is an official one, `hmz flows show FLOW -w "$START"` prints its agents, envs, params, budget
  and backups. Prefer them, and pass them all to both the check and the launch.
- **Models.** Nothing checks a model name up front: `rlar` with a wrong reviewer model fails only
  after the actor's whole first turn. `hmz accounts models CLI [ACCOUNT]` asks the harness what it
  runs; `hmz flows backends` adds the efforts. For a model neither lists, ask the CLI itself with a
  one-word prompt, for example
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
  2. **Redirect the writes into the start directory** in the task: `CARGO_HOME=$PWD/.cargo-home`,
     a `TMPDIR` and build directory inside the workdir, and so on (gitignored).
  3. If neither works, the step does not suit a fenced flow: do it yourself, before or after
     the run. Use only the official flows; the user's old hand-written flows (`rlar_wide`,
     `gpu_campaign`) are retired (2026-12-15), so do not revive or port them.

  Never leave it to the agent to work around: it will produce the work somewhere private and
  the reviewer will reject it as undelivered, round after round.
- **Skills behind symlinks.** Since 0.4.5 a fenced agent cannot read a skill through a symlink that
  sits where it may write, unless its permission also reads the target. If the task relies on such
  a skill, name the real path of its files in the task.
- **Untrusted content.** The fence is not a sandbox for hostile input: GHSA-9m5h-rwfw-m4f9 (a fenced
  agent can open its user's other terminals) listed no fixed release on 2026-12-19. Say so before
  running a task that reads content the user does not trust.
- **Remote hosts.** `ssh` from inside a turn is not fenced on the far side. If the task uses
  remote machines, say in the task which directory on each it may write. A flow with an
  environment role can instead run that role on the host: `-e ROLE=ssh@[user@host]/abs/dir`;
  `rlar` has no such role, its only environment is the start directory.

### 2. Write the task file

Put it in the scratchpad (or the project's artifacts directory if the user will want it
kept). Show it to the user first if the task is non-trivial or was given loosely. See
"Writing the task" below.

### 3. Launch in the background

Use `run_in_background` with the command above. Runs last hours to days. Report the command,
the task file, the log path, and how to watch it: `hmz web`, or `hmz epic attach` with the `-w` and
`--slot` the status script prints (bare `hmz` opens the directory's own slot, not this run).

A minute after launch, confirm it started: the log has a `begins` event. `$ERR` may hold notices.
Exit status 2 means hmz refused the command line before spending anything; `$ERR` says why.
Start parallel runs one after another, each once the last has its `begins` event: started in the
same second, the second fails with `the run could not be held: [Errno 11]` (seen again on 0.4.5).

### 4. While it runs

"Still running, no output" notices are normal: hmz writes to the log file, not the terminal.
At every check-in, run:

```sh
python3 ~/.claude/skills/humanize/scripts/hmz_status.py "$LOG" --cwd "$START"
```

(`scripts/` is beside this file, if the skill is installed elsewhere.) It prints each finished
turn, every review verdict, what the agents are doing now, and the run's own epic: how it stands,
what it has spent, and the `hmz epic status`, `say` and `stop` commands that reach it. It finds the
epic by the session ids in the log. If it says none or several match, do not steer or stop by guess.

`hmz epic status -w "$START"` **without `--slot` does not see an `exec` run**; use the printed
commands. Read the **latest review**, not just whether events are flowing:

- If the reviewer's open items are shrinking, leave it running.
- `LIKELY STUCK` from the script is a guess from short rounds and wording: read the last two reviews with
  `--full` before acting on it.
- If two reviews in a row reject for the same reason, one the actor
  says it cannot fix (a denied write, missing access, an unreachable device), the loop will
  not converge. If a fact or a narrower goal would unblock it, tell the actor with the printed
  `hmz epic say --to ACTOR` command (always with `--to`, or the line goes to whoever is working; it may
  wait for the actor's next turn). Otherwise stop the run and do that step yourself. Rounds like
  this take two minutes each and keep spending until the budget ends.
- Tell the user the round count and cost when you report progress.

### 5. Stopping

Send one SIGINT to the PID of the run you started (`kill -INT <pid>`); hmz finishes cleanly and
exits 130. A second SIGINT ends it at once. Check that it ended: a shell can start a background job
with SIGINT ignored, and hmz leaves it ignored. If the client is still there, or is gone while the
epic runs on, use the `hmz epic stop` command the status script prints; it only asks,
so check again that the epic has ended. The client then exits 1 with `CancelledError`, which is not a
failed turn.

Never bare `pkill hmz`, and never kill the `hmz.daemon.detached` processes: the user often has other
runs going, and the daemon holds every one of them.

### 6. Reading the result

- Exit status 0 means the flow returned **or the budget ran out**. The epic's `how` tells them apart
  (the status script with `--cwd`, or `hmz runs show NAME`): `done` only when the reviewer said done,
  `stopped` for a spent budget as well as for a stop by hand. For a spent budget `$ERR` has a line
  `hmz exec: stopped -- ... budget's ... is spent`. `hmz runs trace NAME` prints every session's turns.
- Then check for yourself: read the diff, and run the project's checks from a clean build.
  The reviewer's "done" is evidence, not proof. Say which results you reran and which are
  the agent's own.
- The agent's temporary directory (its `$TMPDIR`) is removed when the agent is done, at the latest
  when the run ends: builds there cannot be reused for your check, and a job the agent left running
  detached dies on its next `mktemp`. Tell the agent in the task to give detached jobs a
  `TMPDIR` inside the workdir.
- Exit status 1 with `how` `failed` means a turn failed (`$ERR` says how), and one failed turn ends
  the whole run. A reviewer turn refused by its provider (seen twice with Codex: "flagged for
  possible cybersecurity risk") loses the review, not the actor's work:
  the commits and files are there. Review them yourself, or rerun with another reviewer.
  A usage limit can end a run the same way (2026-12-15, "You've hit your 5-hour limit"): resume once
  it has reset.
- Report the outcome, the cost and duration, and your own check. The cost may leave out a turn that
  was cut off.

### 7. Resuming

`--resume` with the same `-f` in the same start directory, and the task given again. It picks up the
**newest** resumable epic of that flow there, whatever its task was; to name one, use
`hmz epic start FLOW TASK --resume-from EPIC`. For `rlar` a fresh actor gets the task and the last
rejecting review, so it suits "carry on from the reviewer's list", not "continue your train of
thought". A run that ended before its first review, or that was `done`, has no review to hand over:
check `picks_up` and the last review in `hmz runs show NAME --json` and the run's log first.

## Upgrading

Only when nothing runs: `hmz hosts list --running` is empty (it covers chats and every directory) and
`pgrep -af 'hmz exec'` finds nothing. Read the release notes of every version in between.

1. `hmz update`, then check `hmz --version`. It keeps the Python the tool was installed with, so when a
   release needs a newer one, hmz stays behind (an install on 3.12 sat at 0.3.0 because 0.4 needs
   3.13): `uv tool upgrade hmz --python 3.14`.
2. Restart a running daemon, and check that an old `coganchor controller` process has exited; the
   notes say what each release needs, remote machines included.
3. If it asks for `hmz migrate`, the user runs that in a terminal: it is interactive. Then check
   `hmz flows list`.
4. `hmz skills add`, and bring this skill's files up to the new release in the same sitting.
5. Repeat on the user's other machines.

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

`rlar` unless the user asks for another or the work has no need for a second reader. `hmz chat start`
for a one-shot question, `goal` for self-checking work, `ralph_loop` / `stateful_ralph` /
`continue_loop` for single-agent grinds; each flow has to be installed first. The table with roles is
in `reference.md`; `hmz flows show NAME` prints a flow's roles and params.
