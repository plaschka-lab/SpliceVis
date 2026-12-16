"""Build helix-first maps from deposited contacts and the atlas sequence alignments."""

from collections import defaultdict
from copy import deepcopy
from functools import lru_cache
from itertools import pairwise
from collections import Counter
import xml.etree.ElementTree as ET

import numpy as np
from scipy.spatial import cKDTree
from Bio.Align import PairwiseAligner

from rna_network_routing import route_network

BACT = {"8i0r", "8i0s", "8i0t", "8i0u", "8i0v"}
ALIGN = PairwiseAligner(
    mode="global",
    match_score=2,
    mismatch_score=-2,
    open_gap_score=-7,
    extend_gap_score=-0.5,
)


def ladders(data):
    """Use each residue in at most one ladder. Other contacts remain overlay edges."""
    by_chain = defaultdict(set)
    for (c, n), (d, m), kind in data["pairs"]:
        if kind == "cWW":
            by_chain[c, d].add((n, m))
    candidates = []
    for (c, d), edges in by_chain.items():
        while edges:
            paths = {}
            for n, m in sorted(edges, reverse=True):
                following = [
                    paths[n + i, m - j]
                    for i in range(1, 5)
                    for j in range(1, 5)
                    if min(i, j) <= 2 and (n + i, m - j) in paths
                ]
                best = max(
                    following,
                    key=lambda p: (len(p), -abs(p[0][0] - n) - abs(m - p[0][1])),
                    default=[],
                )
                paths[n, m] = [(n, m), *best]
            path = max(paths.values(), key=len)
            if len(path) < 2:
                break
            edges.difference_update(path)
            candidates.append((c, d, path))
    occupied = set()
    blocks = []
    for c, d, path in sorted(
        candidates, key=lambda x: (x[0] == x[1], -len(x[2]), x[0], x[1], x[2])
    ):
        # Keep a bulge on its own arm. Do not invent a pair across the extra column.
        shape = {}
        col = 0
        for i, (n, m) in enumerate(path):
            if i:
                a, b = path[i - 1]
                width = max(n - a, b - m)
                for chain, lo, hi, y in ((c, a, n, 0), (d, b, m, 42)):
                    for k in range(min(lo, hi) + 1, max(lo, hi)):
                        shape[chain, k] = [19 * (col + width * (k - lo) / (hi - lo)), y]
                col += width
            shape[c, n] = [col * 19, 0]
            shape[d, m] = [col * 19, 42]
        if occupied.isdisjoint(shape):
            blocks.append(shape)
            occupied.update(shape)
    return blocks


def sequences(record, release):
    result = {}
    for alignment in record["snrna_alignments"]:
        path = release / alignment["alignment_fasta"]
        for seq in path.read_text().split(">")[1:]:
            title, *lines = seq.splitlines()
            if ":" in title:
                pdb, chain = title.split(":", 1)
                if pdb.lower() == record["pdb_id"]:
                    result[chain] = "".join(lines).replace("-", "").upper()
    return result


@lru_cache(maxsize=1024)
def match(seq, ref):
    if seq == ref:
        return {i: i for i in range(1, len(seq) + 1)}
    x, y = ALIGN.align(seq, ref)[0].aligned
    return {
        i + 1: j + 1
        for (a, b), (c, d) in zip(x, y)
        for i, j in zip(range(a, b), range(c, d))
    }


def points(data):
    return {(c["id"], n[0]): n[4:] for c in data["chains"] for n in c["nodes"]}


def landmarks(data, seqs, reference, refseq):
    known = {}
    for chain in data["chains"]:
        c = chain["id"]
        for target in reference["chains"]:
            d = target["id"]
            if c not in seqs or d not in refseq or chain["family"] != target["family"]:
                continue
            if sum(t["family"] == chain["family"] for t in reference["chains"]) != 1:
                continue
            ix = match(seqs[c], refseq[d])
            lookup = {r[0]: r[4:] for r in target["nodes"]}
            known.update(
                {
                    (c, r[0]): lookup[ix[r[0]]]
                    for r in chain["nodes"]
                    if ix.get(r[0]) in lookup
                }
            )
    # Transfer substrate positions only when the observed sequence register agrees
    # at every shared position, with enough matching observations to distinguish fragments.
    for ch in data["chains"]:
        if ch["family"] != "substrate":
            continue
        obs = {(n[0], n[1], n[2]): n[3] for n in ch["nodes"]}
        matches = []
        for rc in reference["chains"]:
            if rc["family"] != "substrate":
                continue
            shared = [n for n in rc["nodes"] if tuple(n[:3]) in obs]
            if len(shared) >= 8 and all(obs[tuple(n[:3])] == n[3] for n in shared):
                matches.append(shared)
        if len(matches) == 1:
            known.update({(ch["id"], n[0]): n[4:] for n in matches[0]})
    return known


def fit(shape, target, weights):
    weights = weights / weights.sum()
    a = weights @ shape
    b = weights @ target
    u, _, v = np.linalg.svd(((shape - a) * weights[:, None]).T @ (target - b))
    return (shape - a) @ (u @ v) + b


def place(data, blocks, known, extend=False):
    initial = points(data)
    keys = list(initial)
    ix = {k: i for i, k in enumerate(keys)}
    seed = np.array(list(initial.values()), float)
    if extend:
        # Move sequence outside the reference coverage with its nearest mapped
        # stem. Leaving it in the old coordinate frame stretches its first bond.
        for ch in data["chains"]:
            c = ch["id"]
            anchors = [k for k in known if k[0] == c]
            if len(anchors) < 3:
                continue
            for n in ch["nodes"]:
                k = (c, n[0])
                if k in known:
                    continue
                near = sorted(anchors, key=lambda a: abs(a[1] - k[1]))[:12]
                origin = np.array([initial[a] for a in near])
                target = np.array([known[a] for a in near])
                u, _, v = np.linalg.svd(
                    (origin - origin.mean(axis=0)).T @ (target - target.mean(axis=0))
                )
                seed[ix[k]] = (seed[ix[k]] - origin.mean(axis=0)) @ (
                    u @ v
                ) + target.mean(axis=0)
            for k in anchors:
                seed[ix[k]] = known[k]
    placed = {}
    for block in blocks:
        members = [k for k in block if k in initial]
        shape = np.array([block[k] for k in members])
        anchors = [k for k in members if k in known]
        use_ref = len(anchors) >= 2
        target = np.array(
            [known[k] if use_ref and k in known else seed[ix[k]] for k in members]
        )
        # Without anchors on both arms fit both mirror placements; seed values break ties.
        w = np.array([1 if not use_ref or k in known else 0.015 for k in members])
        ideal = fit(shape, target, w)
        if placed:
            tree = cKDTree(list(placed.values()))

            def free(x):
                return tree.query(x)[0].min() >= 16

            if not free(ideal):
                for radius in range(20, 3000, 20):
                    shifts = radius * np.array(
                        [[np.cos(a), np.sin(a)] for a in np.arange(16) * np.pi / 8]
                    )
                    choices = [s for s in shifts if free(ideal + s)]
                    if choices:
                        ideal += min(
                            choices,
                            key=lambda s: np.linalg.norm(ideal + s - target, axis=1)
                            @ w,
                        )
                        break
        placed.update(zip(members, ideal))
    xy = seed.copy()
    fixed = np.array([k in placed for k in keys])
    for c in data["chains"]:
        ids = [ix[c["id"], r[0]] for r in c["nodes"]]
        anchors = [i for i in ids if fixed[i]]
        if anchors:
            shifts = np.array([placed[keys[i]] - seed[i] for i in anchors])
            for dim in (0, 1):
                xy[ids, dim] += np.interp(ids, anchors, shifts[:, dim])
        elif known:
            deltas = [
                np.array(known[keys[i]]) - seed[i] for i in ids if keys[i] in known
            ]
            if deltas:
                xy[ids] += np.median(deltas, axis=0)
    # Landmarks also position the unpaired junctions where homologous sequence exists.
    for k, target in known.items():
        i = ix[k]
        if not fixed[i]:
            xy[i] = target
    # Position an unattached substrate or accessory chain by its own observed partners.
    for c in data["chains"]:
        ids = [ix[c["id"], n[0]] for n in c["nodes"]]
        if any(fixed[ids]) or any(keys[i] in known for i in ids):
            continue
        deltas = []
        for a, b, _ in data["pairs"]:
            if b[0] == c["id"]:
                a, b = b, a
            if a[0] == c["id"] and b[0] != c["id"]:
                j = ix[tuple(b)]
                deltas.append(xy[j] - seed[j])
        if deltas:
            xy[ids] += np.median(deltas, axis=0)
    edges = []
    for c in data["chains"]:
        for a, b in pairwise(c["nodes"]):
            edges.append(
                (
                    ix[c["id"], a[0]],
                    ix[c["id"], b[0]],
                    19 if b[0] - a[0] == 1 else 45,
                    0.4,
                )
            )
    for a, b, kind in data["pairs"]:
        edges.append((ix[tuple(a)], ix[tuple(b)], 42, 0.3 if kind == "cWW" else 0.09))
    ends = np.array(
        [e for e in edges if not (fixed[e[0]] and fixed[e[1]])], float
    ).reshape(-1, 4)
    u, v = ends[:, :2].astype(int).T
    target = xy.copy()
    for iteration in range(650):
        force = np.zeros_like(xy)
        if iteration < 240:
            force += (target - xy) * 0.025
            delta = xy[v] - xy[u]
            length = np.maximum(0.01, np.linalg.norm(delta, axis=1))
            f = delta * ((length - ends[:, 2]) * ends[:, 3] / length)[:, None]
            np.add.at(force, u, f)
            np.add.at(force, v, -f)
        a, b = cKDTree(xy).query_pairs(16.2, output_type="ndarray").T
        if not len(a) and iteration >= 240:
            break
        diff = xy[a] - xy[b]
        norm = np.linalg.norm(diff, axis=1)
        diff[norm < 0.001] = [0.01, 0]
        norm = np.maximum(norm, 0.01)
        f = diff * ((16.4 - norm) * 0.65 / norm)[:, None]
        np.add.at(force, a, f)
        np.add.at(force, b, -f)
        force[fixed] = 0
        xy += np.clip(force, -20, 20) * 0.65
    result = deepcopy(data)
    for c in result["chains"]:
        c.pop("backbone_cubics", None)
        c.pop("backbone_arcs", None)
        for n in c["nodes"]:
            n[4:] = xy[ix[c["id"], n[0]]].round(1).tolist()
    route_network(result["chains"], result["pairs"], keep_stems=True)
    for chain in result["chains"]:
        for field in ("backbone_arcs", "backbone_cubics"):
            if field in chain:
                chain[field] = {str(k): v for k, v in chain[field].items()}
    return result


def crossings(data):
    """Count intersecting non-adjacent backbone segments, including gap bridges."""
    lines = []
    for ch in data["chains"]:
        for a, b in pairwise(ch["nodes"]):
            mid = ch.get("backbone_arcs", {}).get(str(b[0]))
            pts = [a[4:], mid[-2:], b[4:]] if mid else [a[4:], b[4:]]
            lines.extend(pairwise(pts))
    if not lines:
        return 0
    a, b = np.array(lines).transpose(1, 0, 2)

    def side(x, y):
        return x[..., 0] * y[..., 1] - x[..., 1] * y[..., 0]

    count = 0
    # Chunk the test for maps with many nucleotides.
    for i in range(0, len(a), 80):
        start = a[i : i + 80, None]
        end = b[i : i + 80, None]
        hit = side(end - start, a - start) * side(end - start, b - start) < -1e-5
        hit &= side(b - a, start - a) * side(b - a, end - a) < -1e-5
        count += np.count_nonzero(hit)
    return int(count // 2)


def standalone_positions(pdb, ch, titles):
    """Match only explicitly identified, observed nucleotides from this deposit."""
    mapped = {}
    for seq, auth, ins, base, *_ in ch["nodes"]:
        k = (f"/{ch['id']} seq {seq} auth {auth}{ins}", base)
        if k in titles:
            mapped[seq] = titles[k]
    lengths = [
        np.linalg.norm(mapped[b] - mapped[a]) for a, b in pairwise(mapped) if b == a + 1
    ]
    if not lengths or np.median(lengths) < 0.01:
        return {}
    scale = 19 / np.median(lengths)
    return {n: p * scale for n, p in mapped.items()}


def titles_for(pdb, local, release):
    file = local / f"rna_2d_r2dt/{pdb}/{pdb}_r2dt_dashboard_colored.svg"
    if not file.exists():
        file = release / "rna_2d" / f"{pdb}_{pdb}_r2dt_dashboard_colored.svg"
    if not file.exists():
        return {}
    return {
        (el[0].text, (el[0].tail or "").strip()): np.array(
            [float(el.get("x")), float(el.get("y"))]
        )
        for el in ET.parse(file).iter()
        if el.get("class") == "base" and len(el)
    }


def backbone(ch, coords, moved):
    lines = []
    for a, b in pairwise(ch["nodes"]):
        start, end = coords[a[0]], coords[b[0]]
        arc = ch.get("backbone_arcs", {}).get(str(b[0]))
        if arc and not (a[0] in moved or b[0] in moved):
            middle = arc[-2:]
            lines.extend([(start, middle), (middle, end)])
        else:
            lines.append((start, end))
    return np.asarray(lines).reshape(-1, 2, 2)


def crosses(lines, other):
    if not len(lines) or not len(other):
        return 0
    a, b = lines[:, 0, None], lines[:, 1, None]
    c, d = other[:, 0], other[:, 1]

    def side(x, y):
        return x[..., 0] * y[..., 1] - x[..., 1] * y[..., 0]

    return int(
        np.count_nonzero(
            (side(b - a, c - a) * side(b - a, d - a) < -1e-5)
            & (side(d - c, a - c) * side(d - c, b - c) < -1e-5)
        )
    )


def angle(vector):
    return np.degrees(np.arctan2(vector[1], vector[0]))


def rotation(degrees):
    a = np.deg2rad(degrees)
    return np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])


class ChainLayout:
    def __init__(self, data, ch, locked):
        self.ch = ch
        self.xy = {r[0]: np.array(r[4:]) for r in ch["nodes"]}
        self.locked = locked
        other = [c for c in data["chains"] if c is not ch]
        self.outside = np.array([r[4:] for c in other for r in c["nodes"]]).reshape(
            -1, 2
        )
        self.tree = cKDTree(self.outside)
        self.edges = np.array(
            [
                edge
                for c in other
                for edge in backbone(c, {r[0]: r[4:] for r in c["nodes"]}, set())
            ]
        ).reshape(-1, 2, 2)
        self.removed = set()

    def score(self, coords, moved):
        line = backbone(self.ch, coords, self.removed | moved)
        return crosses(line, line) // 2 + crosses(line, self.edges)

    def try_moves(self, ids, options):
        if not ids or self.locked.intersection(ids):
            return False
        moved = set(ids)
        if "backbone_cubics" in self.ch and self.ch["backbone_cubics"]:
            return False
        others = (
            cKDTree([p for n, p in self.xy.items() if n not in moved])
            if len(moved) < len(self.xy)
            else self.tree
        )
        limit = self.score(self.xy, set())
        original = np.array([self.xy[n] for n in ids])
        best = None
        boundary = [
            (a, b) for a, b in pairwise(self.xy) if (a in moved) != (b in moved)
        ]
        for proposal in options:
            p = np.round(proposal, 1)
            if (
                np.min(self.tree.query(p)[0]) < 15
                or np.min(others.query(p)[0]) < 15
                or cKDTree(p).query_pairs(14.999)
            ):
                continue
            coords = self.xy | dict(zip(ids, p))
            cost = 0.0
            for a, b in boundary:
                span = np.linalg.norm(coords[a] - coords[b])
                old = np.linalg.norm(self.xy[a] - self.xy[b])
                if span > max(old + 10, 45 if b == a + 1 else 140):
                    break
                cost += max(0, span - (19 if b == a + 1 else 55))
            else:
                hits = self.score(coords, moved)
                if hits > limit:
                    continue
                rank = (
                    hits,
                    cost + 0.12 * np.mean(np.linalg.norm(p - original, axis=1)),
                )
                if best is None or rank < best[0]:
                    best = (rank, coords)
        if best is None:
            return False
        self.xy = best[1]
        self.removed.update(ids)
        return True

    def commit(self):
        for row in self.ch["nodes"]:
            row[4:] = self.xy[row[0]].tolist()
        for a, b in pairwise(self.ch["nodes"]):
            if {a[0], b[0]} & self.removed:
                self.ch.get("backbone_arcs", {}).pop(str(b[0]), None)


def rigid_choices(layout, ids, template):
    model = np.array([template[n] for n in ids])
    target = np.array([layout.xy[n] for n in ids])
    fitted = fit(model, target, np.ones(len(ids)))
    yield fitted
    center = fitted.mean(axis=0)
    for deg in (45, -45, 90, -90, 180):
        yield (fitted - center) @ rotation(deg) + center
    if len(ids) == len(layout.xy) and len(layout.outside):
        # A disconnected chain can occupy its own space without stretching a link.
        ymin = layout.outside[:, 1].max() + 55
        yield model - model.mean(axis=0) + [
            center[0],
            ymin - (model[:, 1] - model[:, 1].mean()).min(),
        ]


def gap_runs(pairs, ns):
    """Nested stems adjacent on both arms, separated by a recorded sequence gap."""
    index = {n: i for i, n in enumerate(ns)}
    paths = []
    for a, b in sorted(pairs):
        previous = [p for p in paths if 0 < a - p[-1][0] <= 4 and 0 < p[-1][1] - b <= 4]
        if previous:
            min(previous, key=lambda p: (a - p[-1][0]) + (p[-1][1] - b)).append((a, b))
        else:
            paths.append([(a, b)])
    for outer in paths:
        if len(outer) < 2:
            continue
        a, b = outer[-1]
        for inner in paths:
            if len(inner) < 2:
                continue
            u, v = inner[0]
            if not (a < u < v < b):
                continue
            arm1 = ns[index[a] : index[u] + 1]
            arm2 = ns[index[v] : index[b] + 1]
            if max(len(arm1), len(arm2)) > 6:
                continue
            gap = max(y - x - 1 for arm in (arm1, arm2) for x, y in pairwise(arm))
            if gap >= 2:
                yield outer, inner, gap


def align_gaps(layout, pairs):
    ns = list(layout.xy)
    count = 0
    for outer, inner, gap in gap_runs(pairs, ns):
        lo, hi = outer[0]
        ids = [n for n in ns if lo <= n <= hi]
        if layout.locked.intersection(ids):
            continue
        xy = layout.xy
        mid = lambda pair: (xy[pair[0]] + xy[pair[1]]) / 2
        origin = mid(outer[0])
        v = mid(outer[-1]) - origin
        w = mid(inner[-1]) - mid(inner[0])
        if min(np.linalg.norm(w), np.linalg.norm(v)) < 10:
            continue

        def options():
            snapped = 45 * round(angle(v) / 45)
            for turn in (0, 45, -45, 90, -90):
                deg = snapped + turn
                direction = rotation(deg)[0]
                # Include modelled flanks inside a gap when they sit next to its inner stem.
                left, right = inner[0]
                arm = [n for n in ns if outer[-1][0] <= n <= left]
                breaks = [y for x, y in pairwise(arm) if y > x + 1]
                if breaks:
                    left = breaks[-1]
                arm = [n for n in ns if right <= n <= outer[-1][1]]
                breaks = [x for x, y in pairwise(arm) if y > x + 1]
                if breaks:
                    right = breaks[0]
                spacing = 19 * np.clip(2 + np.log2(1 + gap), 3, 6)
                dest = origin + (np.linalg.norm(v) + spacing) * direction
                yield np.array(
                    [
                        (
                            dest + (xy[n] - mid(inner[0])) @ rotation(deg - angle(w))
                            if left <= n <= right
                            else origin + (xy[n] - origin) @ rotation(deg - angle(v))
                        )
                        for n in ids
                    ]
                )

        count += layout.try_moves(ids, options())
    return count


def refine(data, local, release):
    pdb = data["pdb"]
    titles = titles_for(pdb, local, release)
    counts = Counter()
    for ch in data["chains"]:
        c = ch["id"]
        triad = {
            n
            for f in data["features"]
            if f["chain"] == c and f["key"] == "U6_AGC_catalytic_triad"
            for n in f["seq"]
        }
        fixed = set()
        intra = []
        for a, b, t in data["pairs"]:
            if c not in (a[0], b[0]):
                continue
            if a[0] != b[0] or triad.intersection([e[1] for e in (a, b) if e[0] == c]):
                fixed.update(e[1] for e in (a, b) if e[0] == c)
            if a[0] == b[0] and t == "cWW":
                intra.append((a[1], b[1]))
        layout = ChainLayout(data, ch, fixed)
        template = standalone_positions(pdb, ch, titles)
        ns = list(layout.xy)
        if template and intra:
            # Split at contact anchors. Group closed neighbouring hairpins with their junction.
            groups = []
            group = []
            for n in ns:
                if n in fixed or n not in template:
                    if group:
                        groups.append(group)
                    group = []
                else:
                    group.append(n)
            if group:
                groups.append(group)
            for group in groups:
                group_set = set(group)
                if not any(a in group_set and b in group_set for a, b in intra):
                    continue
                if any((a in group_set) != (b in group_set) for a, b in intra):
                    continue
                if layout.try_moves(group, rigid_choices(layout, group, template)):
                    counts["standalone"] += 1
                else:
                    # An anchored terminus can constrain a longer fragment. Fit closed subdomains separately.
                    for a, b in intra:
                        if a not in group_set or b not in group_set:
                            continue
                        if any(
                            u < a < b < v
                            for u, v in intra
                            if u in group_set and v in group_set
                        ):
                            continue
                        part = [n for n in group if a <= n <= b]
                        if part == group or len(part) < 5:
                            continue
                        if layout.try_moves(
                            part, rigid_choices(layout, part, template)
                        ):
                            counts["standalone"] += 1
        counts["aligned"] += align_gaps(layout, intra)
        layout.commit()
    return counts
