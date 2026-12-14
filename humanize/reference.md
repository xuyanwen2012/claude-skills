# hmz reference

Checked against hmz 0.3.0 on 2026-11-22 (release notes and `docs/` at tag `v0.3.0`). This alpha changes often: trust `hmz exec --help`
over this file, and the docs site (https://docs.humanfia.ai/humanize/) tracks `main`, which can
be ahead of the release you have.

## What changed in 0.3.0 (from 0.2.2)

- **No built-in flows.** `rlar`, `goal`, `ralph_loop`, `stateful_ralph`, `continue_loop`,
  `flame_chase` are installed from the official flowverse (`humanfia/flowverse`); `hmz exec`
  refuses an uninstalled one with exit 2 and never installs it. `hmz.flows.builtin` is gone.
- **`chat` is a command, not a flow**: `hmz chat [-a SPEC] "message"`, with `--resume`,
  `--list`, `--fork`, `--archive`, `--delete`. Chats live under `~/.hmz/chats/`.
- **Permissions**: `PermissionKind` and the `local/user/system/online` fields are gone. A role
  has `Permission(preset=..., network=..., granular=(...))`. A user flow written for 0.2.2
  that imports `PermissionKind` no longer loads.
- **Flow API**: `agent.spawn()` takes no `env`; the environment goes to
  `agent.run(..., session=..., env=workspace)`.
- **Daemon**: `hmz exec` is a client of a daemon that holds the epic (JSON-RPC). `hmz server`
  and `HUMANIZE_DAEMON` are removed. A 0.3.0 daemon or anchor does not talk to an earlier
  release, so remote machines need the same release.
- **Sandbox**: the fence is the bundled Rust program `coganchor` (Landlock, or bubblewrap
  where Landlock cannot hold the grant). The agent's scratch is `/tmp/hmz-home-*`.
- **Fallback chains are replaced by nous**: a `-a ROLE=NAME` value without `/` names a nous
  saved in settings.
- **Ai-chan** (`/ai`) replaces The Epic for side questions; `/btw` is for sessions only and
  the `btw` setting is gone.

## Command shape

`hmz exec -f FLOW -a ROLE=SPEC[,...] [-e ROLE=SPEC[,...]] -p KEY=VALUE[,...] [opts] task`

- `-f`: a flow name. A bare `NAME` is looked up in the workspace's flows (`.hmz/flows/`),
  then the user's (`~/.hmz/flows/`), then the `official` flowverse, then other flowverses, so
  a project or user flow shadows an official one. Explicit forms: `@local/NAME`,
  `@user/NAME`, `@VERSE/[OWNER/]FLOW`, `OWNER/FLOW` (official). Also a path starting with
  `./`, `/` or `~`, `git+URL[@REV][#SUBDIR]`, or `NAME:OTHER` for another flow in the same
  module. Flowverse flows must be installed first (see Flows).
- `-a`: `ROLE=CLI[@PROVIDER]/MODEL[:EFFORT]`, one per agent role the flow defines. Repeat the
  flag or comma-separate.
- `-e`: `ROLE=BACKEND[@PROVIDER][/WORKDIR]` for flows with environment roles. `PROVIDER` is a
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
| `rlar` | `actor`, `reviewer` | Default. Work that needs a separate check. The actor works in one session, a fresh reviewer (carrying the flow's `review-notes` skill) checks the repo against the actor's claims each round, and it ends when the reviewer says done. Official release 0.1.0 (`humanfia/rlar-flow` `v0.1.0`) is the only one listed as of 2026-11-22. |
| `@user/rlar_wide` | `actor`, `reviewer` | A local copy (not in this repo) of `rlar` 0.1.0 whose actor may also write anywhere in the home directory (`allow("~")`). For tasks that must write outside the start directory (see the write fence in SKILL.md). |
| `goal` | `worker` | One `/goal <task>` session that runs until the model says it's met. Self-checking work with clear criteria. |
| `continue_loop` | `agent` | Sends the task once, then keeps sending "continue". Long grinds in one context. |
| `ralph_loop` | `agent` | Fresh session every round with the same task. Progress lives in the repo, not the context. |
| `stateful_ralph` | `agent` | One session, task re-sent every round. |
| `flame_chase` | `first_chaser`, `second_chaser` | Two agents take turns in fresh sessions. |

Roles of the flows other than `rlar` are as in 0.2.2 and were not re-checked on 0.3.0: read
the installed flow's docstring.

Installing. In the TUI: `/flow`, **Install more…**, the official flowverse, the flow, a
release. In the app: **Flows › Flowverses › Install**. Without either, from the start
directory:

```sh
~/.local/share/uv/tools/hmz/bin/python -c "
from hmz.runtime.flowing import verses
from hmz.runtime.flowing.index import install, installed
verses.fetch('official'); print(install(*verses.split('rlar'), '')); print(installed())"
```

Installed flows are under `~/.hmz/flowverses/official/installed/<name>/`; read
`__init__.py` there for the contract. `~/.hmz/flowverses/official/flows/` is an old checkout,
not what runs. Installing or switching a flow is refused in the app while an epic is running.

User flows live in `~/.hmz/flows/<name>/__init__.py`, project flows in `.hmz/flows/`. List
them with `ls ~/.hmz/flows/` and read the docstring for roles and params before using one.
To check that a flow loads and what roles it needs, give it no `-a`:
`hmz exec -f NAME -p budget.duration=1m x` (exit 2, costs nothing).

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
  (`~/.hmz/flows/rlar_wide/__init__.py` is the worked example: `Permission(granular=(allow("~"),))`).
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

Every run is an epic under `~/.hmz/epics/<start-dir-with-slashes-as-dashes>/<timestamp>/`.
The directory is `<stamp>-<hex6>`. `epic.jsonl` holds `began` (flow, task), `opened` (each
agent session), `usage` (cost, output_tokens, seconds) and `ended` with `how`: `done` when the flow's own stop condition was
met, `stopped` otherwise (other values may exist). `resume.jsonl` and `sessions/` sit beside it.

## Settings notes

- Saved runtimes say where the agent CLI runs with `harness:` (`affinity:` is the old name
  and still read). A runtime on another machine with no harness set doesn't fall back to
  running the CLI here, so set `harness: local` when the remote host doesn't have the CLI.
- Side questions go to Ai-chan (`/ai` in the terminal, a drawer on the page); `/btw` is for
  a session only. The `btw` setting is gone.
- `hmz web` run pages are under `#/epics/`.
