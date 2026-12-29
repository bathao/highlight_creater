"""Replay one or more original Auto Rally reports using read-only local features."""
import argparse
from itertools import zip_longest
import json
from pathlib import Path
from unittest.mock import patch

from backend import auto_rally
from tracking import rally_players, rally_worker
from tracking.rally_timing import blocks


def check(path):
    original = json.loads(path.read_text(encoding="utf-8-sig"))
    cfg = original["auto_rally"]
    cache = auto_rally.cache_dir(cfg)
    if rally_players.enabled(cfg):
        for i, _, _ in blocks(cfg):
            if not rally_players.shirt_path(cache, i).is_file():
                raise ValueError(f"Missing player colors for block {i}. Run analysis first.")
    with patch.object(rally_worker, "progress"):
        events = rally_worker.find_events(cfg, cache)
    current = auto_rally.project_data(cfg, events, "check")
    differences = []
    for i, (before, after) in enumerate(zip_longest(original["clips"], current["clips"]), 1):
        if before is None or after is None:
            differences.append(f"#{i} {'added' if before is None else 'removed'}")
            continue
        fields = [k for k in ("start", "end", "rally") if before[k] != after[k]]
        if fields:
            differences.append(f"#{i} {', '.join(fields)}")
    print(f"{path.name} | {len(events)} raw rallies | {len(differences)} differences")
    for line in differences[:10]:
        print(" ", line)
    return not differences


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", type=Path,
                        help="Original JSON in workspace/ball/rallies, before filtering lets")
    ok = True
    for path in parser.parse_args().reports:
        try:
            if not check(path):
                ok = False
        except (OSError, KeyError, ValueError) as error:
            print(f"{path.name} | cannot compare | {error}")
            ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
