"""Review geometry independently of deposited residue identities and contacts."""

from itertools import pairwise
import copy
import numpy as np
from scipy.spatial import cKDTree


def count(d):
    lines = []
    labels = []
    for c in d["chains"]:
        for p, q in pairwise(c["nodes"]):
            x = np.array(p[4:])
            y = np.array(q[4:])
            t = np.arange(0, 1.001, 0.125)[:, None]
            pts = [x, y]
            cp = c.get("backbone_cubics", {}).get(str(q[0]))
            arc = c.get("backbone_arcs", {}).get(str(q[0]))
            if cp:
                a, b = np.array(cp).reshape(2, 2)
                pts = (
                    (1 - t) ** 3 * x
                    + 3 * t * (1 - t) ** 2 * a
                    + 3 * t * t * (1 - t) * b
                    + t**3 * y
                )
            elif arc:
                pts = [x, np.array(arc[-2:]), y]
            for a, b in pairwise(pts):
                lines.append((a, b))
                labels.append((c["id"], p[0], q[0]))
    if not lines:
        return (0, 0, set())
    a, b = np.array(lines).transpose(1, 0, 2)

    def cross(u, v):
        return u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]

    hits = set()
    for i, (l, r) in enumerate(lines):
        ix = np.flatnonzero(
            (np.arange(len(lines)) > i)
            & (np.maximum(a[:, 0], b[:, 0]) >= min(l[0], r[0]))
            & (np.minimum(a[:, 0], b[:, 0]) <= max(l[0], r[0]))
            & (np.maximum(a[:, 1], b[:, 1]) >= min(l[1], r[1]))
            & (np.minimum(a[:, 1], b[:, 1]) <= max(l[1], r[1]))
        )
        if not len(ix):
            continue
        u = np.array([r - l])
        keep = (cross(u, a[ix] - l) * cross(u, b[ix] - l) < -1e-6) & (
            cross(b[ix] - a[ix], l - a[ix]) * cross(b[ix] - a[ix], r - a[ix]) < -1e-6
        )
        for j in ix[keep]:
            l1, l2 = labels[i], labels[j]
            if l1[0] == l2[0] and set(l1[1:]) & set(l2[1:]):
                continue
            hits.add(tuple(sorted((l1, l2))))
    return len(hits), sum(a[0] == b[0] for a, b in hits), hits


def coords(d):
    return {
        (c["id"], n[0]): np.array(n[4:], float) for c in d["chains"] for n in c["nodes"]
    }


def update(d, xy):
    for c in d["chains"]:
        prev = None
        for n in c["nodes"]:
            key = (c["id"], n[0])
            if key in xy or prev in xy:
                for kind in ("backbone_arcs", "backbone_cubics"):
                    c.get(kind, {}).pop(str(n[0]), None)
            if key in xy:
                n[4:] = np.round(xy[key], 1).tolist()
            prev = key


def score(d):
    hits = count(d)[2]
    return (
        len(cKDTree(list(coords(d).values())).query_pairs(14.999)),
        sum(b == a + 1 and e == c + 1 for (_, a, b), (_, c, e) in hits),
        len(hits),
    )


def intervals(d):
    # Bound a run with two observed canonical rungs and require stack support.
    pairs = set()
    used = set()
    for a, b, t in d["pairs"]:
        a, b = tuple(a), tuple(b)
        used.update([a, b])
        if t == "cWW":
            pairs.add(tuple(sorted((a, b))))
    pos = coords(d)
    for (cid, a), (rid, b) in sorted(pairs):
        for step in range(2, max(len(c["nodes"]) for c in d["chains"])):
            left = (cid, a + step)
            right = (rid, b - step)
            if (
                left not in pos
                or right not in pos
                or cid == rid
                and a + step >= b - step
            ):
                break
            if left not in used and right not in used:
                continue
            if (left, right) not in pairs:
                break
            if any(
                k not in pos or k in used
                for i in range(1, step)
                for k in [(cid, a + i), (rid, b - i)]
            ):
                break
            if ((cid, a - 1), (rid, b + 1)) in pairs or (
                (cid, a + step + 1),
                (rid, b - step - 1),
            ) in pairs:
                yield cid, a, rid, b, step
            break


def straighten(d):
    report = []
    for c, a, r, b, step in list(intervals(d)):
        xy = coords(d)
        # Keep the flanking rung centres fixed; average the transverse direction.
        ends = [(xy[c, a + i], xy[r, b - i]) for i in (0, step)]
        mid0, mid1 = [(x + y) / 2 for x, y in ends]
        axis = mid1 - mid0
        span = np.linalg.norm(axis)
        if span < 1:
            continue
        axis /= span
        normal = np.array([-axis[1], axis[0]])
        if normal @ (ends[0][1] - ends[0][0]) < 0:
            normal = -normal
        width = np.mean([np.linalg.norm(y - x) for x, y in ends])
        shift = {}
        for i in range(step + 1):
            mid = (mid0 + mid1) / 2 + axis * (i - step / 2) * max(18, span / step)
            shift[c, a + i] = mid - normal * width / 2
            shift[r, b - i] = mid + normal * width / 2
        # Avoid erasing adjacent bulge curves when their closing rung is stationary.
        shift = {k: v for k, v in shift.items() if np.linalg.norm(xy[k] - v) > 0.08}
        before = score(d)
        trial = copy.deepcopy(d)
        update(trial, shift)
        ok = all(u <= v for u, v in zip(score(trial), before))
        if not ok:
            # Give a crowded junction room while moving both rails together.
            for off in (10, -10, 20, -20, 32, -32):
                trial = copy.deepcopy(d)
                moved = {
                    (cid, k): xy[cid, k] + normal * off
                    for cid, k in [(c, a + i) for i in range(step + 1)]
                    + [(r, b - i) for i in range(step + 1)]
                }
                moved.update({k: v + normal * off for k, v in shift.items()})
                update(trial, moved)
                if all(u <= v for u, v in zip(score(trial), before)):
                    ok = True
                    break
        if ok:
            d.update(trial)
        report.append(
            [
                c,
                a,
                r,
                b,
                step,
                "applied" if ok and shift else "already aligned" if ok else "held",
            ]
        )
    return report


def bulge_single_insertions(network):
    """Round a one-base bulge between parallel canonical rungs on the longer arm."""
    from rna_geometry import circular_hairpin

    partners = set()
    rungs = set()
    for a, b, kind in network["pairs"]:
        a, b = tuple(a), tuple(b)
        partners.update((a, b))
        if kind == "cWW":
            rungs.update(((a, b), (b, a)))
    xy = coords(network)
    baseline = score(network)
    for (c, a), (d, b) in sorted(rungs):
        middle = (c, a + 1)
        if (
            middle not in xy
            or middle in partners
            or ((c, a + 2), (d, b - 1)) not in rungs
        ):
            continue
        if not (((c, a - 1), (d, b + 1)) in rungs or ((c, a + 3), (d, b - 2)) in rungs):
            continue
        left, right = xy[c, a], xy[c, a + 2]
        opposite_left, opposite_right = xy[d, b], xy[d, b - 1]
        span = np.linalg.norm(right - left)
        if (
            not 16 <= span <= 45
            or np.linalg.norm((right - left) - (opposite_right - opposite_left)) > 12
        ):
            continue
        outward = (left + right - opposite_left - opposite_right) / 2
        arc_points, arcs = circular_hairpin(left, right, outward, [0, 1, 2])
        if np.linalg.norm(xy[middle] - arc_points[1]) < 0.1:
            continue
        trial = copy.deepcopy(network)
        update(trial, {middle: arc_points[1]})
        chain = next(ch for ch in trial["chains"] if ch["id"] == c)
        chain.setdefault("backbone_arcs", {}).update(
            {str(a + 1): arcs[0], str(a + 2): arcs[1]}
        )
        quality = score(trial)
        if all(x <= y for x, y in zip(quality, baseline)):
            network.update(trial)
            xy = coords(network)
            baseline = quality
