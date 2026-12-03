"""JSONL logger: one JSON object per line, every record has "t" (epoch) and "type".

Types written by the controller:
  start, cycle (state + decision), flow_new, reroute, mitigation, port_status, error
Analysis scripts and tools/replay.py only read this file.
"""
import gzip
import json
import os
import time


class JsonlLogger:
    def __init__(self, path):
        self.path = path
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        self.f = open(path, "a", encoding="utf-8")

    def write(self, type_, **data):
        rec = {"t": data.pop("t", time.time()), "type": type_}
        rec.update(data)
        self.f.write(json.dumps(rec, default=_default) + "\n")
        self.f.flush()

    def close(self):
        self.f.close()


def _default(o):
    if isinstance(o, (set, tuple)):
        return list(o)
    return str(o)


def resolve_jsonl(path):
    """Return the existing log path, preferring the plain file and falling back to .gz.

    Campaign archives keep `controller.jsonl.gz` to save space; analysis scripts ask for
    `controller.jsonl`. Returning None means neither exists.
    """
    if os.path.exists(path):
        return path
    if os.path.exists(path + ".gz"):
        return path + ".gz"
    return None


def read_jsonl(path, type_=None):
    path = resolve_jsonl(path)
    if path is None:
        return
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if type_ is None or rec.get("type") == type_:
                yield rec
