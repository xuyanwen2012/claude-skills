#!/usr/bin/env python3
"""Summarise an `hmz exec --json` log: rounds, review verdicts, latest activity, spend.

    python3 hmz_status.py RUN.ndjson [--cwd DIR] [--full]

RUN.ndjson is the stdout of `hmz exec --json`. `--cwd DIR` (the directory hmz was started in)
also finds the run's epic, by the session ids in the log, and prints how it stands, what it has
spent and the commands that reach it. Two runs can share a directory, so where no epic or more
than one matches it says so and names none. `--full` prints review notes whole.

Checked against hmz 0.4.5. Agents carry generated names, not role names, so a review is recognised
by its result being a JSON object with a `done` key (rlar and flows shaped like it).
"""

import argparse
import json
import os
import pathlib
import re
import shlex
import subprocess
import time

STUCK = re.compile(
    r"permission denied|cannot write|can't write|read-only|not delivered|no access|"
    r"unreachable|cannot reach|not reachable|unable to",
    re.I,
)


def clock(at):
    return time.strftime("%m-%d %H:%M", time.localtime(at))


def span(seconds):
    seconds = int(seconds)
    hours, rest = divmod(seconds, 3600)
    return f"{hours}h{rest // 60:02d}m" if hours else f"{rest // 60}m{rest % 60:02d}s"


def one_line(text, limit):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def review_of(text):
    try:
        said = json.loads(text)
    except (TypeError, ValueError):
        return None
    return said if isinstance(said, dict) and "done" in said else None


def records(path):
    """The records of a journal; a line still being written, or blank, is skipped."""
    for line in path.read_text(errors="replace").split("\n"):
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if isinstance(record, dict):
            yield record


def asked(*command):
    """What an `hmz ... --json` command answers, or None where it cannot."""
    try:
        done = subprocess.run(
            ["hmz", *command, "--json"], capture_output=True, text=True, timeout=30, check=False
        )
        said = json.loads(done.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    return said if done.returncode == 0 and isinstance(said, dict) else None


def epics_of(cwd, sessions):
    """The epics started in `cwd` that opened one of `sessions`."""
    # Every character but ASCII letters and digits becomes a dash, as hmz names the folder.
    slug = re.sub(r"[^A-Za-z0-9]", "-", str(pathlib.Path(cwd).resolve()))
    data = pathlib.Path(os.environ.get("XDG_DATA_HOME") or pathlib.Path.home() / ".local" / "share")
    roots = (data / "hmz" / "epics", pathlib.Path.home() / ".hmz" / "epics")
    found = {}
    for journal in (p for root in roots for p in (root / slug).glob("*/epic.jsonl")):
        opened = {r.get("session") for r in records(journal) if r.get("event") == "opened"}
        if opened & sessions:
            found[journal.parent.name] = journal  # a migrated epic is under both roots
    return found


def spend_of(usage):
    cost = (usage or {}).get("cost")
    return "cost unknown" if cost is None else f"cost ${float(cost):.2f}"


def print_epic(cwd, sessions):
    found = epics_of(cwd, sessions)
    if len(found) != 1:
        why = "no epic" if not found else f"{len(found)} epics ({', '.join(sorted(found))})"
        print(f"\nepic: {why} in {cwd} matches this log's sessions; do not steer or stop by guess")
        return
    ((name, journal),) = found.items()
    shown = asked("runs", "show", name)
    if shown and not (
        pathlib.Path(shown["workspace"]).resolve() == pathlib.Path(cwd).resolve()
        and sessions & {s.get("ident") for s in shown.get("sessions", [])}
    ):
        print(f"\nepic {name}: the daemon knows another run by this name; do not steer or stop")
        return
    if shown is None:  # no daemon to ask: the journal alone cannot tell running from killed
        usage = how = None
        for record in records(journal):
            if record.get("event") == "usage":
                usage = record
            elif record.get("event") == "ended":
                how = record.get("how")
        state = f"ended: {how}" if how else "no end recorded (running, or killed)"
        print(f"\nepic {name}: {state}; {spend_of(usage)}")
        return

    how, slot = shown.get("how"), shown.get("slot")
    usage = shown.get("spent")
    status = None
    if shown.get("held") and (slot or "").startswith("exec:"):
        status = asked("epic", "status", "-w", shown["workspace"], "--slot", slot)
        if status and status.get("epic") == name:
            usage = status.get("usage") or usage
        else:
            status = None
    print(f"\nepic {name}: {how}; {spend_of(usage)}")
    if how == "stopped":
        print("  by hand, or its budget ran out: then stderr says `hmz exec: stopped -- ...`")
    if status is None:
        return
    where = f"-w {shlex.quote(shown['workspace'])} --slot {slot}"
    actors = [a["name"] for a in shown.get("agents", []) if a.get("role") == "actor"]
    print(f"  status: hmz epic status {where}")
    if len(actors) == 1:
        print(f"  tell the actor: hmz epic say --to {actors[0]} {where} 'TEXT'")
    print(f"  stop: hmz epic stop {where}")


def main():
    parser = argparse.ArgumentParser(description="Summarise an hmz exec --json log.")
    parser.add_argument("log")
    parser.add_argument("--cwd")
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()

    events, junk = [], 0
    for line in pathlib.Path(args.log).read_text(errors="replace").split("\n"):
        try:
            event = json.loads(line)
        except ValueError:
            junk += bool(line.strip())
            continue
        if isinstance(event, dict) and "kind" in event:
            events.append(event)
    if not events:
        print(f"no events yet in {args.log} ({junk} non-JSON lines: read the stderr file)")
        return

    now, first, last = time.time(), events[0], events[-1]
    print(
        f"started {clock(first['at'])}, running {span(last['at'] - first['at'])}, "
        f"{len(events)} events, last event {span(now - last['at'])} ago"
    )
    if junk:
        print(f"  {junk} non-JSON lines in the log (stderr mixed in?)")

    agents = {}
    for event in events:
        agents.setdefault(event["agent"], f"{event['cli']}/{event['model']}")
    output = sum(e.get("spent", {}).get("output", 0) for e in events if e["kind"] == "result")
    print("agents: " + ", ".join(f"{n} ({m})" for n, m in agents.items()))
    print(f"output tokens so far: {int(output):,}")

    # Turns: begins .. result/failed, per agent.
    turns, opened = [], {}
    for event in events:
        kind = event["kind"]
        if kind == "begins":
            opened[event["agent"]] = event["at"]
        elif kind == "ends":  # also after a turn that was cut off, which gives no result
            opened.pop(event["agent"], None)
        elif kind in ("result", "failed"):
            began = opened.pop(event["agent"], event["at"])
            turns.append(
                {
                    "agent": event["agent"],
                    "began": began,
                    "took": event["at"] - began,
                    "failed": kind == "failed",
                    "text": event["text"],
                    "review": review_of(event["text"]) if kind == "result" else None,
                }
            )

    reviews = [t for t in turns if t["review"]]
    print(f"\nturns finished: {len(turns)}, reviews: {len(reviews)}")
    shown = turns if args.full else turns[-8:]
    if len(shown) < len(turns):
        print(f"  (last {len(shown)}; --full for all)")
    for turn in shown:
        if turn["review"]:
            verdict = "DONE" if turn["review"]["done"] else "not done"
            notes = turn["review"].get("notes", "")
            body = notes if args.full else one_line(notes, 300)
            print(f"  {clock(turn['began'])} review  {span(turn['took']):>7}  {verdict}: {body}")
        else:
            label = "FAILED" if turn["failed"] else "work  "
            body = turn["text"] if args.full else one_line(turn["text"], 300)
            print(f"  {clock(turn['began'])} {label}  {span(turn['took']):>7}  {body}")

    # Stuck: the last reviews all reject, and the work between them is short or says it is blocked.
    tail = reviews[-3:]
    if len(tail) >= 2 and not any(t["review"]["done"] for t in tail):
        between = [t for t in turns if not t["review"] and t["began"] >= tail[0]["began"]]
        short = between and all(t["took"] < 600 for t in between)
        blocked = [t for t in between if STUCK.search(t["text"])]
        notes = [t for t in tail if STUCK.search(t["review"].get("notes", ""))]
        if (short and len(notes) >= 2) or len(blocked) >= 2:
            print(
                "\n!! LIKELY STUCK: the last reviews reject and the actor's turns between them "
                "are short or say it is blocked.\n   Read the last review and the last work "
                "turn with --full. If the blocker is something the actor cannot change (a "
                "denied write, missing access), stop the run and do that step yourself."
            )

    for kind, label in (("failed", "failed turns"), ("notice", "notices"), ("asks", "questions")):
        found = [e for e in events if e["kind"] == kind]
        if found:
            print(f"\n{label}: {len(found)}; last: {one_line(found[-1]['text'], 300)}")

    working = [a for a in opened]
    said = [e for e in events if e["kind"] in ("text", "tool") and e["agent"] in opened]
    if working and said:
        latest = said[-1]
        print(f"\nnow: {', '.join(working)} working; latest ({latest['kind']}): {one_line(latest['text'], 240)}")
    elif not working:
        print("\nnow: no turn in progress (between turns, or the run has ended)")

    if args.cwd:
        print_epic(args.cwd, {e.get("session") for e in events} - {None, ""})


if __name__ == "__main__":
    main()
