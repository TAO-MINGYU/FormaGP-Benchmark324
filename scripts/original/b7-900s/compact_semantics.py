"""Publish one small vote ledger per node from the full local formula receipts."""
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import gzip
import json
import os
from pathlib import Path
import re
import socket
import sys

HEADER = re.compile(rb'^\{"fit_id":"([a-z0-9_-]+)","status":"([a-z_]+)"(?:,|\})')
STATES = {"recovered", "not_recovered", "unknown", "not_applicable", "no_truth"}


def read_compact(path):
    with gzip.open(path, "rb") as stream:
        for line in stream:
            match = HEADER.match(line)
            if match is None:
                raise ValueError(f"Malformed semantic receipt in {path}")
            key, state = (word.decode("ascii") for word in match.groups())
            if state not in STATES:
                raise ValueError(f"Invalid semantic state {state} in {path}")
            yield {"fit_id": key, "status": state}


def read_part(root, node, part):
    token = f"{node}-{part:03d}"
    return list(read_compact(root / "parts" / token / f"semantic-{token}.jsonl.gz"))


def main():
    run, root = map(Path, sys.argv[1:])
    node = socket.gethostname().split(".")[0]
    parts = json.loads((run / "parts.json").read_text())[node]
    planned = {json.loads(line)["fit_id"] for line in (root / f"fits-{node}.jsonl").open()}
    output = run / f"semantic-votes-{node}.jsonl.gz"
    temp = output.with_suffix(".part")
    seen = set()
    with ThreadPoolExecutor(max_workers=min(16, len(os.sched_getaffinity(0)))) as pool:
        with gzip.open(temp, "wt", compresslevel=2) as stream:
            for rows in pool.map(partial(read_part, root, node), range(parts)):
                for row in rows:
                    fit_id = row["fit_id"]
                    if fit_id in seen or fit_id not in planned:
                        raise ValueError(f"Unexpected receipt {fit_id}")
                    seen.add(fit_id)
                    stream.write(json.dumps(row, separators=(",", ":")) + "\n")
    assert seen == planned, len(planned - seen)
    temp.replace(output)
    print(node, len(seen), "formula vote receipts", flush=True)


if __name__ == "__main__":
    main()
