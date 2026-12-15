#!/usr/bin/env python3
"""Summarise an `hmz exec --json` log: rounds, review verdicts, latest activity, spend.

    python3 hmz_status.py RUN.ndjson [--cwd DIR] [--full]

RUN.ndjson is the stdout of `hmz exec --json`. `--cwd DIR` (the directory hmz was started in)
also prints the epic's own summary (cost, how it ended). `--full` prints review notes whole.

Written against hmz 0.2.2; event and epic record shapes unchanged through 0.4.0 (checked against
`hmz/cli/output.py` of 0.4.0). While a run is going its cost reads $0.00, because `usage` is written
when a turn ends. Agents carry generated names, not role names, so a review is recognised by its
result being a JSON object with a `done` key (rlar and flows shaped like it). Epics live under
`$XDG_DATA_HOME/hmz/epics` since 0.4.0 (`~/.hmz/epics` before `hmz migrate`); both are searched.
"""

import argparse
import json
import os
import pathlib
import re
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


def main():
    parser = argparse.ArgumentParser(description="Summarise an hmz exec --json log.")
    parser.add_argument("log")
    parser.add_argument("--cwd")
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()

    events, junk = [], 0
    for line in pathlib.Path(args.log).read_text(errors="replace").splitlines():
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
    said = [e for e in events if e["kind"] in ("text", "tool")]
    if working and said:
        latest = said[-1]
        print(f"\nnow: {', '.join(working)} working; latest ({latest['kind']}): {one_line(latest['text'], 240)}")
    elif not working:
        print("\nnow: no turn in progress (between turns, or the run has ended)")

    if args.cwd:
        slug = str(pathlib.Path(args.cwd).resolve()).replace("/", "-")
        data = pathlib.Path(os.environ.get("XDG_DATA_HOME") or pathlib.Path.home() / ".local" / "share")
        roots = (data / "hmz" / "epics", pathlib.Path.home() / ".hmz" / "epics")
        runs = sorted(
            (p for root in roots for p in (root / slug).glob("*/epic.jsonl")),
            key=lambda p: p.parent.name,
        )
        if not runs:
            print(f"\nno epic found for {args.cwd}")
            return
        # Two runs can share a start directory: take the epic that opened this log's sessions.
        sessions = {e.get("session") for e in events} - {None, ""}
        mine = [r for r in runs if any(s in r.read_text(errors="replace") for s in sessions)]
        runs = mine or runs
        cost = seconds = 0.0
        ended = None
        for line in runs[-1].read_text().splitlines():
            if not line.strip():  # `hmz migrate` leaves a blank line before its `migrated` record
                continue
            record = json.loads(line)
            if record.get("event") == "usage":
                cost += record.get("cost") or 0
                seconds += record.get("seconds") or 0
            elif record.get("event") == "ended":
                ended = record.get("how")
        state = f"ended: {ended}" if ended else "still running"
        print(f"\nepic {runs[-1].parent.name}: {state}; cost ${cost:.2f}, agent time {span(seconds)}")


if __name__ == "__main__":
    main()
