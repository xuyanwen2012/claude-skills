# hmz reference

Checked against hmz 0.4.5 on 2026-12-19 (`--help`, the installed package and small live runs). It
changes often: trust `hmz COMMAND --help` over this file. The docs site
(https://docs.humanfia.ai/humanize/) tracks `main`, which can be ahead of the release you have.

The official `hmz` skill is the catalogue of commands. This file keeps what neither it nor `--help`
says, and covers `hmz exec`, which the catalogue leaves out.

## `hmz exec`

`hmz exec -f FLOW -a ROLE=SPEC [-e ROLE=SPEC] -p KEY=VALUE [--resume] [--json] task`

- `-f`: a bare `NAME` is looked up in the user's flows (`~/.local/share/hmz/flows/`), then the
  `official` flowverse, then the others, so a user flow shadows an official one. A workspace's own
  flow (`.hmz/flows/`) needs `@local/NAME` or a path. Explicit: `@user/NAME`, `@official/NAME`,
  `@VERSE/NAME`, a path starting with `./`, `/` or `~`, `git+URL[@REV][#SUBDIR]`. `NAME:OTHER` is
  another flow of the same module. Loading a flow runs its Python, checking it included.
- `-a`: `ROLE=CLI[@ACCOUNT]/MODEL[:EFFORT]`, or `ROLE=NOUS` (no `/`) for a virtual nous
  (`hmz nous list`), which `exec --help` does not mention.
- `-p`: every run needs a budget: at least one of `budget.duration` (`1d`, `2h30m`, `PT1H`),
  `budget.cost` (USD) and `budget.output_tokens`. `budget.graceful=true` lets the last turn finish.
- `-e`: for flows with environment roles; `rlar` has none. The flow decides where a harness runs.
- `--json`: events to stdout and nothing else there. The flow's own lines (such as the review `rlar`
  ends on), notices and errors go to stderr, so keep the two in separate files.
- `--backup NAME`: a backup target from settings. Without it the epic goes to the default targets;
  `--backup none` turns backups off, so pass it where the directory's saved set-up has none.
- `--profile-flow`, `--profile-environment`: only when diagnosing a slow run.
- Nobody answers questions in an `exec` run: an agent or flow that asks is told so and carries on.
- A failed turn ends the run in every official loop flow.

`hmz epic start` takes the same roles and params, returns at once, and lets questions wait for
`hmz epic answer`. Use it when the user wants to take part; add `--slot exec:` to run beside another
epic of the directory.

## Exit status

| Status | Means |
|---|---|
| `0` | The flow returned, **or its budget stopped it**. Not proof of success: read the epic's `how`. |
| `1` | The flow or a turn failed, the daemon cannot be reached, or `hmz epic stop` stopped it (`CancelledError`); the reason is on stderr. |
| `2` | Refused before any agent started (no budget, unfilled role, unknown or uninstalled flow, a user flow that fails to import). Costs nothing. `hmz flows check` makes the same checks without any risk of starting. |
| `130` | Stopped by one SIGINT / ctrl+c, after letting go of what it started. A second one ends it at once. |
| `143`, `129` | Stopped by SIGTERM, SIGHUP (per upstream docs; not observed here). |

If the client process ends any other way, the epic continues in the daemon.

## Flows

| Flow | Roles | Use when |
|---|---|---|
| `rlar` | `actor`, `reviewer` | Default. Work that needs a separate check. The actor works in one session, a fresh reviewer (carrying the flow's `review-notes` skill) checks the repo against the actor's claims each round, and it ends when the reviewer says done. Newest: `rlar-v0.2.0` (2026-12-19). |
| `goal` | `worker` | One `/goal <task>` session that runs until the model says it's met. Self-checking work with clear criteria. |
| `continue_loop` | `agent` | Sends the task once, then keeps sending "continue". Long grinds in one context. |
| `ralph_loop` | `agent` | Fresh session every round with the same task. Progress lives in the repo, not the context. |
| `stateful_ralph` | `agent` | One session, task re-sent every round. |
| `flame_chase` | `first_chaser`, `second_chaser` | Two agents take turns in fresh sessions. |

The official flowverse also lists `flame_chasoid` and `humanize1`. Only `rlar` was checked on 0.4.5;
`hmz flows show NAME` prints the roles of the others once installed. Installing or switching a flow is
refused while an epic is running. Installed flows live in
`~/.local/share/hmz/flowverses/official/installed/<name>/` (`hmz.toml`, `__init__.py`, `skills/`); read
`README.md` there for what ends the flow and what `--resume` hands over.

The user uses only official flows: the old hand-written ones (`rlar_wide`, `gpu_campaign`) are
retired (2026-12-15).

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
- Enforced by `coganchor` (Landlock or bubblewrap, Seatbelt on a Mac) on the agent and every program it starts.
  A denied write is a plain `Permission denied` with nothing wrong in `ls -l`; agents
  routinely blame SELinux or seccomp for it. If the machine cannot hold the permission the
  session is refused (`HarnessSandboxed`); hmz never runs a session wider than its permission.
- The agent's own scratch (its `$TMPDIR`) is removed when the agent is done.
  A job the agent left running detached then fails on its next `mktemp` (seen 2026-11-22).
- `ssh` to another machine is not fenced there: with the network on, the agent can change
  anything its login can on a remote host. Only the task text bounds that.
- Changing a grant means copying the flow and setting `_permission` on the role; the user does
  not keep such copies any more, so narrow the task or do the step outside the run instead.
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

Every run is an epic under `~/.local/share/hmz/epics/<start-dir>/<stamp>-<hex6>/`, where every
character of the directory but ASCII letters and digits is a dash. `epic.jsonl` holds `began` (flow,
task, budget), `opened` (each agent session, by the id the event stream calls `session`), `usage`
(written once, as the run ends) and `ended` with `how`. Read it with `hmz runs list|show|trace`;
`hmz runs show NAME --json` has `agents` (name and role), `sessions[].ident`, `held`, `slot` and
`spent`. While it runs, live spend is `.usage` of `hmz epic status -w DIR --slot SLOT --json`.

| `how` | Means |
|---|---|
| `done` | The flow's own stop condition was met. |
| `stopped` | Stopped by hand, **or the budget ran out**. The live host says `budget`, the record does not; `exec` says it on stderr. |
| `failed` | A turn or the flow failed. |
| `running` | Still going. |
| `unfinished` | No end was written: the process holding it was killed. |

## Files and settings

- Settings `~/.config/hmz/settings.toml`; epics, chats, flows, flowverses and identity
  `~/.local/share/hmz/`; history `~/.local/state/hmz/`. `~/.hmz/` is from before 0.4.0, and
  `hmz migrate` copies it over.
- A directory's saved set-up is `[workspaces."<abs path>"]` in the settings file: `flow`, and
  `flows.<flow>.agents`, `.envs` and `.budget`. Write it with `hmz flows setup`.
- Since 0.4.0 a flow is a directory with an `hmz.toml` that declares its entry points; one without it
  is not found. Runtime settings no longer place harnesses. After a migration check `hmz flows list`.
