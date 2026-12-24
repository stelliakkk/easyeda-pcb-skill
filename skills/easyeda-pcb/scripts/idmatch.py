"""Match a batch of line creation receipts to the full native readback."""

import argparse
import json
import sys

from journal import load_segs, same_trace


def compare(created, actual):
    result = []
    receipts = {k for rows in created.values() for k in rows}
    ids = {sid: net for net, rows in actual.items() for sid in rows}
    for net, rows in created.items():
        final = actual.get(net, {})
        for sid, line in rows.items():
            matches = [k for k, v in final.items() if same_trace(line, v)]
            state = "UNKNOWN"
            if (
                len(matches) == 1
                and sum(same_trace(v, final[matches[0]]) for v in rows.values()) == 1
            ):
                if matches[0] == sid:
                    state = "SAME"
                elif sid not in ids and matches[0] not in receipts:
                    state = "REMAP"
            result.append(dict(net=net, created=sid, candidates=matches, state=state))
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("created")
    ap.add_argument("readback")
    args = ap.parse_args()
    a, b = load_segs(args.created, "created")
    c, d = load_segs(args.readback, "readback")
    result = compare(a, c)
    print(
        json.dumps({"missing_ids": b + d, "rows": result}, ensure_ascii=False, indent=2)
    )
    return (
        2 if b + d or not result or any(x["state"] == "UNKNOWN" for x in result) else 0
    )


if __name__ == "__main__":
    sys.exit(main())
