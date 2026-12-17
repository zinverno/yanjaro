"""Cross-check two check.py full-run reports made from the very same fixture archive."""
import json
from pathlib import Path
import sys

windows, linux = (json.loads(Path(p).read_text(encoding="utf-8")) for p in sys.argv[1:])
assert windows['os'] == 'win32' and linux['os'] == 'linux'
assert windows['suite'] == linux['suite'] == 'ok'
assert windows['files'] == linux['files'] and len(linux['files']) == 9
keys = linux['files'].keys()
assert windows['neighbors'].keys() == linux['neighbors'].keys() == keys
assert windows['samples'].keys() == linux['samples'].keys()
diff = [abs(a-b) for k in windows['samples']
        for left, right in zip(windows['samples'][k], linux['samples'][k], strict=True)
        for a, b in zip(left, right, strict=True)]
assert len(diff) == 96
print(json.dumps(dict(
    identical_tracks=len(keys),
    top6_identical=sum(windows['neighbors'][k] == linux['neighbors'][k] for k in keys),
    route_identical=windows['route'] == linux['route'],
    route_length=len(windows['route']),
    positions_seconds=[1, 4.25, 8, 12.5],
    scalar_count=len(diff), max_abs_delta=max(diff),
    slowest_switch_ms={r['os']: max(r['switch_ms']) for r in (windows, linux)}
), indent=2, allow_nan=False))
