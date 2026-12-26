"""Background subtraction and compact body features from a 32x24 thermal frame.

No images are stored or transmitted. Only numeric shape/motion features are
produced: warm-pixel count, centroid, bounding box and aspect ratio.
"""

from array import array

W = 32
H = 24
N = W * H

# 8-connected neighbours, precomputed once.
_NEIGHBOURS = []
for _r in range(H):
    for _c in range(W):
        _n = []
        for _dr in (-1, 0, 1):
            for _dc in (-1, 0, 1):
                if _dr == 0 and _dc == 0:
                    continue
                _rr, _cc = _r + _dr, _c + _dc
                if 0 <= _rr < H and 0 <= _cc < W:
                    _n.append(_rr * W + _cc)
        _NEIGHBOURS.append(_n)


def make_background():
    """Empty background storage (raw MLX units, 1 unit = 0.02 C)."""
    return array('f', [0.0 for _ in range(N)])


def calibrate(sensor, frames=12):
    """Average `frames` captures while the monitored area is empty."""
    bg = make_background()
    for _ in range(frames):
        raw = sensor.capture()
        for i in range(N):
            bg[i] += raw[i]
    for i in range(N):
        bg[i] /= frames
    return bg


def update_background(bg, raw, alpha=0.02):
    """Very slow adaptation to room temperature drift."""
    for i in range(N):
        bg[i] += alpha * (raw[i] - bg[i])


def extract(raw, bg, cfg, prev_raw=None):
    """Return a feature dict for the largest warm connected component."""
    delta_limit = int(cfg.HOT_DELTA_C * 50)
    abs_limit = int(cfg.ABS_HOT_C * 50)

    # Build the warm mask and find the largest component in one pass.
    mask = bytearray(N)
    best = []
    visited = bytearray(N)
    stack = []

    for i in range(N):
        d = raw[i] - bg[i]
        if d > delta_limit and raw[i] > abs_limit:
            mask[i] = 1

    for i in range(N):
        if not mask[i] or visited[i]:
            continue
        comp = []
        stack.append(i)
        visited[i] = 1
        while stack:
            p = stack.pop()
            comp.append(p)
            for q in _NEIGHBOURS[p]:
                if mask[q] and not visited[q]:
                    visited[q] = 1
                    stack.append(q)
        if len(comp) > len(best):
            best = comp

    activity = 0.0
    if prev_raw is not None:
        total = 0
        for i in range(N):
            d = raw[i] - prev_raw[i]
            total += d if d >= 0 else -d
        activity = total / (N * 50.0)  # average degrees C of frame change

    f = {
        'area': len(best),
        'activity': activity,
        'cx': -1.0, 'cy': -1.0,
        'x': 0.5, 'y': 0.5,
        'height': 0.0, 'width': 0.0, 'aspect': 0.0,
        'fill': 0.0, 'peak_delta': 0.0,
    }
    if not best:
        return f

    flip_x = cfg.FLIP_X
    flip_y = cfg.FLIP_Y
    wsum = 0.0
    sx = sy = 0.0
    minc = minr = 999
    maxc = maxr = -999
    peak = 0

    for i in best:
        r = i // W
        c = i - r * W
        if flip_y:
            r = H - 1 - r
        if flip_x:
            c = W - 1 - c
        d = raw[i] - bg[i]
        weight = 1.0 + (d / 200.0)  # warmer pixels count slightly more
        if weight < 0.2:
            weight = 0.2
        sx += c * weight
        sy += r * weight
        wsum += weight
        if c < minc:
            minc = c
        if c > maxc:
            maxc = c
        if r < minr:
            minr = r
        if r > maxr:
            maxr = r
        if d > peak:
            peak = d

    bw = maxc - minc + 1
    bh = maxr - minr + 1
    f['cx'] = sx / wsum
    f['cy'] = sy / wsum
    f['x'] = f['cx'] / (W - 1)
    f['y'] = f['cy'] / (H - 1)
    f['width'] = bw / W
    f['height'] = bh / H
    f['aspect'] = bh / bw if bw else 0.0
    f['fill'] = len(best) / (bw * bh)
    f['peak_delta'] = peak / 50.0
    return f


def ascii_frame(raw, bg=None, cols=32):
    """Compact heat map for the Thonny serial console (diagnostics only)."""
    chars = " .:-=+*#%@"
    lines = []
    for r in range(H):
        line = []
        for c in range(W):
            i = r * W + c
            v = raw[i] if bg is None else raw[i] - bg[i]
            v = int(v / 50)
            if v < 0:
                v = 0
            if v > 18:
                v = 18
            line.append(chars[(v * 9) // 18])
        lines.append(''.join(line))
    return '\n'.join(lines)
