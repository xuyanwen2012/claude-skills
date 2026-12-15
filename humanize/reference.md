# hmz reference

Checked against hmz 0.4.0 on 2026-12-15 (release notes, `--help` and the installed package). This
alpha changes often: trust `hmz COMMAND --help` over this file, and the docs site
(https://docs.humanfia.ai/humanize/) tracks `main`, which can be ahead of the release you have. The
official `hmz` skill (`hmz skills add`) is the generated command catalogue; this file keeps what it
does not say.

## What changed in 0.4.0 (from 0.3.0)

- **Security release**: GHSA-9qq3-jp98-jgr2 (rendezvous ticket in argv, remote harness hijack),
  GHSA-5ppw-q2f2-48gw (remote-workspace mirror escapes), GHSA-8wc5-r7q6-vmj4 (crafted `.hmzepic` or
  backup repo writes or deletes outside the epic), GHSA-g33x-vhph-3m66 (credential redirect skipped
  in a nested PID namespace). The first two only matter when the harness and the work are on
  different machines; the third when importing epics or backups others can write.
- **Files moved to XDG**, by `hmz migrate` (interactive; copies, verifies, then offers cleanup):
  settings `~/.config/hmz/settings.toml` (was `~/.hmz/settings.yaml`), epics, chats, user flows,
  flowverses and identity under `~/.local/share/hmz/`, history under `~/.local/state/hmz/`.
  `~/.hmz/models`, `prices.json` and `daemons` are left behind as unrecognised. Installed
  flowverse flows are **not** carried over: install them again.
- **Flows are directories with an `hmz.toml`** that declares their entry points
  (`[entries.NAME] function = "__init__:NAME"`). A 0.3 user flow without one is not found
  (`no flow is called '@user/NAME'`). Flowverses are described by `hmz.toml` too, versions from
  git tags; `hmz flowverses add|fetch|install|uninstall` replace the Python calls into
  `hmz.runtime.flowing` (`verses.split` is gone).
- **No environment variables of hmz's own**: settings for the user, arguments for children.
- **The flow decides where a harness runs** (`harness_runtime`); runtime `harness:` placement
  settings are gone. Env backends are now **env drivers** (`hmz env-drivers`, `hmz runtimes`), with
  built-in local, ssh, docker, swarm, slurm and apple-container packages.
- **The local LiteLLM gateway is removed.**
- **New commands**: `hmz skills`, `hmz epic start|attach|status|answer|stop`, `hmz runs
  list|show|trace|usage|export|import`, `hmz btw`, `hmz env` (files, git, terminals of an
  environment), `hmz notices`, `hmz ai`. `hmz update` upgrades with whatever installed it.
- Claude turns now start with auto-memory off, and a turn cut at the output-token maximum ends
  instead of failing. `exec` and the `--json` event shape are unchanged.
- Needs Python 3.13 or later (the uv tool runs on 3.14).

## Command shape

`hmz exec -f FLOW -a ROLE=SPEC[,...] [-e ROLE=SPEC[,...]] -p KEY=VALUE[,...] [opts] task`

- `-f`: a flow name. A bare `NAME` is looked up in the workspace's flows (`.hmz/flows/`),
  then the user's (`~/.local/share/hmz/flows/`), then the `official` flowverse, then other flowverses, so
  a project or user flow shadows an official one. Explicit forms: `@local/NAME`,
  `@user/NAME`, `@VERSE/[OWNER/]FLOW`, `OWNER/FLOW` (official). Also a path starting with
  `./`, `/` or `~`, `git+URL[@REV][#SUBDIR]`, or `NAME:OTHER` for another flow in the same
  module. Flowverse flows must be installed first (see Flows).
- `-a`: `ROLE=CLI[@PROVIDER]/MODEL[:EFFORT]`, one per agent role the flow defines. Repeat the
  flag or comma-separate.
- `-e`: `ROLE=DRIVER[@PROVIDER][/WORKDIR]` for flows with environment roles. `PROVIDER` is a
  runtime saved in settings or, for ssh only, a host in brackets:
  `box=ssh@[user@host:22]/abs/path`. Without a provider it is this machine.
- `-p`: flow params, parsed as the param's type or as JSON. Every run needs a budget, at
  least one of: `budget.duration` (`1d`, `2h30m`, `PT1H`), `budget.cost` (USD),
  `budget.output_tokens`. `budget.graceful=true` lets the last turn finish (or
  `budget.graceful.<limit>` for one limit).
- `--json`: NDJSON events to stdout and nothing else there. The flow's own lines (such as the
  review `rlar` ends on) and errors go to stderr, so keep the two in separate files.
- `--resume`: picks up the newest run of this flow here, if the flow can be resumed
  (`ralph_loop` and `continue_loop` can't). Resuming `rlar` hands a fresh actor only the last
  review, not the old actor session.
- `--backup NAME`: back the epic up to a backup target saved in settings (`none` turns it off).
- `--profile-flow` / `--profile-environment`: add sampling to the run's trace. Use them only
  when diagnosing a slow run.
- `-a ROLE=CLI[@ACCOUNT]/MODEL[:EFFORT]`, or `-a ROLE=NOUS` (no `/`) for a nous from settings.
- A failed turn ends the run in every official loop flow, so don't count on a loop retrying it.

## Exit status

| Status | Means |
|---|---|
| `0` | The flow returned, **or its budget stopped it**. Not proof of success: read `ended.how`. |
| `1` | The flow or a turn failed, or the daemon cannot be reached; the traceback or reason is on stderr. |
| `2` | Refused before any agent started (no budget, unfilled role, unknown or uninstalled flow, a user flow that fails to import). Costs nothing, so it is a free way to check a command line. |
| `130` | Stopped by one SIGINT / ctrl+c, after letting go of what it started. A second one ends it at once. |
| `143`, `129` | Stopped by SIGTERM, SIGHUP (per upstream docs; not observed here). |

If the client process ends any other way, the epic continues in the daemon.

Two runs may share a start directory. Started in the same second, the second one failed with
`the daemon cannot be reached: the run could not be held: [Errno 11]` (exit 1, no events,
seen 2026-11-23 on 0.3.0); started again after the first had its `begins` event, it ran. Start
parallel runs one after another.

## Flows

| Flow | Roles | Use when |
|---|---|---|
| `rlar` | `actor`, `reviewer` | Default. Work that needs a separate check. The actor works in one session, a fresh reviewer (carrying the flow's `review-notes` skill) checks the repo against the actor's claims each round, and it ends when the reviewer says done. Installed: `rlar-v0.2.0` (2026-12-15); `v0.1.0` also listed. |
| `@user/rlar_wide` | `actor`, `reviewer` | A local copy (not in this repo) of `rlar-v0.2.0` whose actor may also write anywhere in the home directory (`allow("~")`). For tasks that must write outside the start directory (see the write fence in SKILL.md). |
| `goal` | `worker` | One `/goal <task>` session that runs until the model says it's met. Self-checking work with clear criteria. |
| `continue_loop` | `agent` | Sends the task once, then keeps sending "continue". Long grinds in one context. |
| `ralph_loop` | `agent` | Fresh session every round with the same task. Progress lives in the repo, not the context. |
| `stateful_ralph` | `agent` | One session, task re-sent every round. |
| `flame_chase` | `first_chaser`, `second_chaser` | Two agents take turns in fresh sessions. |

The official flowverse also lists `flame_chasoid` and `humanize1` (v0.3.0). Roles of the flows other
than `rlar` were not re-checked on 0.4.0: `hmz flows show NAME` prints them once installed.

Installing: `hmz flowverses show official` lists every flow and version, `hmz flowverses install
NAME` installs the newest `v<semver>` (`--version TAG`, a tag as `hmz flowverses show` prints it, for another), `hmz flowverses list`
shows what is installed and what is newer, `hmz flows list` what `-f` can name. In the TUI:
`/flow`, **Install more…**. Installing or switching a flow is refused while an epic is running.
Installed flows live in `~/.local/share/hmz/flowverses/official/installed/<name>/` (`hmz.toml`,
`__init__.py`, `skills/`).

User flows live in `~/.local/share/hmz/flows/<name>/`, project flows in `.hmz/flows/`; each needs
an `hmz.toml` naming its entry function. To check that a flow loads and what roles it needs, give it
no `-a`: `hmz exec -f NAME -p budget.duration=1m x` (exit 2, costs nothing), or `hmz flows show NAME`.

`rlar_wide` was re-derived from `rlar-v0.2.0` on 2026-12-15 (the 0.1.0-based copy is kept in
`~/.local/share/hmz/flows-backup-2026-12-15/`): copy the installed `rlar` directory, add an `Actor`
class with `_permission = Permission(granular=(allow("~"),))`, use it for `actor`, rename the flow
function and write an `hmz.toml` with `id = "rlar_wide"` and `[entries.rlar_wide]`. Repeat after
each `rlar` update. `hmz flows show @user/rlar_wide` must show the actor as "writes ~".

## Permissions (the write fence)

What a role may touch is set by the flow, per role (`_permission` on the role's `Agent`
subclass). The person running the flow cannot change it: there is no `-a` or settings override.

`Permission(preset=..., network=True, granular=())`:

| Preset | Base rules |
|---|---|
| `read-only` | `read_only("/")` |
| `workspace-write` (default) | `read_only("/")`, `allow(".")` |
| `danger-full-access` | `allow("/")` |

- `granular` is a tuple of `allow(path)` (read and write), `read_only(path)`, `deny(path)`
  laid over the preset. For any path the last matching rule wins. Paths start with `/`, `~`
  (the agent's home) or `.` (the workdir of the turn's environment); no `..`, no globs.
- `network=False` cuts the network, web search and fetch included; the model stays reachable.
- A role with no `_permission` gets `Permission()`: write the workdir, read the rest of the
  machine, use the network. Both roles of `rlar` are like this.
- A role that may write its workdir may also write `/tmp`, `/var/tmp` and `$TMPDIR`. The
  CLI's own state, sign-in and temporary files are always writable.
- Enforced by `coganchor` (Landlock, or bubblewrap) on the agent and every program it starts.
  A denied write is a plain `Permission denied` with nothing wrong in `ls -l`; agents
  routinely blame SELinux or seccomp for it. If the machine cannot hold the permission the
  session is refused (`HarnessSandboxed`); hmz never runs a session wider than its permission.
- The agent's own scratch (`/tmp/hmz-home-*`, its `$TMPDIR`) is removed when the run ends.
  A job the agent left running detached then fails on its next `mktemp` (seen 2026-11-22).
- `ssh` to another machine is not fenced there: with the network on, the agent can change
  anything its login can on a remote host. Only the task text bounds that.
- To change a grant, copy the flow and set `_permission` on the role
  (`~/.local/share/hmz/flows/rlar_wide/__init__.py` is the worked example: `Permission(granular=(allow("~"),))`).
  After an update of the official flow, re-copy if its loop changed.
- `agent.derive(permission=...)` inside a flow only narrows; it never widens.

## The `--json` stream

One object per line, every object with every key: `at` (epoch seconds), `agent` (a generated
name such as `NeoSkopos996`, not the role), `cli`, `model`, `session`, `kind`, `text`, `whose`,
`tokens`, `spent`.

| `kind` | Meaning |
|---|---|
| `begins`, `ends` | A turn starts and finishes. `begins.text` is the prompt, so the reviewer's starts with "You are a meticulous reviewer". |
| `text`, `reasoning` | The agent says something, or thinks aloud. |
| `tool` | A tool call; `text` names it and its input. |
| `result` | The answer the turn ends on. Only this carries `tokens` and `spent`. An `rlar` review's `text` is JSON: `{"done": bool, "notes": "..."}`. |
| `failed` | The turn failed. |
| `notice` | hmz itself: waiting out a rate limit, moved account, turn cut off. |
| `asks` | The agent asked a question. Unattended, it is told nobody answered and carries on. |
| `subagent`, `subagent-ends`, `took` | Subagents, and a line steered into the turn. |

## Epics

Every run is an epic under `~/.local/share/hmz/epics/<start-dir-with-slashes-as-dashes>/<stamp>-<hex6>/`
(`~/.hmz/epics/` before 0.4.0). `epic.jsonl` holds `began` (flow, task), `opened` (each agent
session), `usage` (cost, output_tokens, seconds) and `ended` with `how`: `done` when the flow's own
stop condition was met, else `failed`, `stopped`, `crashed` or `gone` (`hmz runs list --status`
also has `running` and `unfinished`). A migrated epic ends with a `migrated` record after a blank
line. `resume.jsonl` and `sessions/` sit beside it. Read them through the daemon with
`hmz runs list|show|trace NAME` (`--json` for programs).

## Settings notes

- Settings are `~/.config/hmz/settings.toml`; per-workspace defaults sit under
  `[workspaces."<abs path>"]` with `flow`, and `flows.<flow>.agents`, `.envs`, `.budget`
  tables. Read and write them with `hmz settings get|set` and `hmz flows setup`.
- Where a harness runs is the flow's decision since 0.4.0 (`harness_runtime`); the runtime
  `harness:` setting is gone. Runtimes are per env driver: `hmz runtimes list|show|add|check`.
- Side questions go to Ai-chan (`/ai` in the terminal, a drawer on the page); `/btw` is for
  a session only. The `btw` setting is gone.
- `hmz web` run pages are under `#/epics/`.
