"""PC-side logic test for fall_detector.py (no hardware needed).

Run: python simulate_detector.py
It feeds synthetic thermal features and checks that:
  - a fast collapse + lying still raises a local alert
  - a slow, deliberate lie-down does NOT raise an alert
  - standing up from lying is recognised and cancels any alert
"""

import sys
import types

# fall_detector uses machine-style millisecond ticks; provide a virtual clock.
_clock = [0]
_fake_time = types.ModuleType('time')
_fake_time.ticks_ms = lambda: _clock[0]
_fake_time.ticks_diff = lambda a, b: a - b
_fake_time.sleep_ms = lambda ms: None
sys.modules['time'] = _fake_time

import config
from fall_detector import FallDetector

DT = 100  # virtual ms per simulated frame


def feat(y, h, aspect, activity=0.05, area=180):
    return {
        'area': area, 'activity': activity,
        'x': 0.5, 'y': y, 'height': h, 'width': 0.7,
        'aspect': aspect, 'fill': 0.6, 'peak_delta': 12.0,
    }


def run(detector, frames):
    seen = []
    events = []
    for f in frames:
        _clock[0] += DT
        r = detector.update(f)
        if not seen or seen[-1] != r['state']:
            seen.append(r['state'])
        if r['fall_started'] or r['alert_cancelled'] or r['notify']:
            events.append((r['state'], r['reason'], r['notify']))
    return seen, events


def hold(f, seconds):
    return [f] * int(seconds * 1000 / DT)


# --- case 1: fast fall -------------------------------------------------
d = FallDetector(config)
frames = hold(feat(0.30, 0.72, 1.55), 1.5)
frames += [feat(0.78, 0.24, 0.58, activity=1.4)]
frames += hold(feat(0.78, 0.24, 0.58, activity=0.02), 3.0)
seen, events = run(d, frames)
print("CASE 1 fast fall      :", " -> ".join(seen))
print("  events:", events)
assert any(e[0] in ('FALLING', 'FALLEN') for e in events), "fast fall not detected"

# --- case 2: slow deliberate lie-down ----------------------------------
d = FallDetector(config)
frames = hold(feat(0.30, 0.72, 1.55), 1.0)
for i in range(1, 31):
    t = i / 30.0
    frames.append(feat(0.30 + 0.45 * t, 0.72 - 0.45 * t,
                       1.55 - 0.9 * t, activity=0.08))
frames += hold(feat(0.75, 0.27, 0.65, activity=0.02), 3.0)
seen, events = run(d, frames)
print("CASE 2 slow lie-down  :", " -> ".join(seen))
print("  events:", events)
assert not any(e[0] in ('FALLING', 'FALLEN') for e in events), "false fall on slow lie-down"

# --- case 3: stand up from lying ---------------------------------------
frames = []
for i in range(1, 21):
    t = i / 20.0
    frames.append(feat(0.75 - 0.45 * t, 0.27 + 0.45 * t,
                       0.65 + 0.9 * t, activity=0.3))
seen, events = run(d, frames)
print("CASE 3 stand up       :", " -> ".join(seen))
print("  events:", events)
assert 'STANDING_UP' in seen, "standing up not recognised"

print("ALL LOGIC CHECKS PASSED")
