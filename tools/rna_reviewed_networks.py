"""Match reviewed RNA geometry by polymer family, backbone continuity and typed contacts."""

from collections import defaultdict
from hashlib import sha256
from itertools import pairwise, permutations, product
import json


def canonical_network(network):
    """Return a graph fingerprint and its canonical ordering of chain identifiers."""
    groups = defaultdict(list)
    index = {}
    for chain in network["chains"]:
        nodes = chain["nodes"]
        breaks = tuple(b[0] != a[0] + 1 for a, b in pairwise(nodes))
        groups[chain["family"], len(nodes), breaks].append(chain["id"])
        index.update(((chain["id"], n[0]), i) for i, n in enumerate(nodes))

    roles = defaultdict(list)
    for feature in network["features"]:
        chain = feature["chain"]
        roles[chain].append((feature["key"], tuple(index[chain, i] for i in feature["seq"])))

    keys = sorted(groups)
    best = None
    for blocks in product(*(permutations(groups[k]) for k in keys)):
        order = [chain for block in blocks for chain in block]
        ranks = {chain: i for i, chain in enumerate(order)}
        edges = []
        for a, b, kind in network["pairs"]:
            left = (ranks[a[0]], index[tuple(a)])
            right = (ranks[b[0]], index[tuple(b)])
            if left > right:
                left, right = right, left
                kind = kind[:-2] + kind[-2:][::-1]
            edges.append((left, right, kind))
        # Features break ties between graph automorphisms but do not change topology.
        rank = sorted(edges), [sorted(roles[chain]) for chain in order]
        if best is None or rank < best:
            best, chosen = rank, order
    payload = [[(k, len(groups[k])) for k in keys], best[0]]
    digest = sha256(json.dumps(payload, separators=(",", ":")).encode()).hexdigest()
    return digest, chosen


def extract_pose(network, order):
    chains = {ch["id"]: ch for ch in network["chains"]}
    result = []
    for cid in order:
        ch = chains[cid]
        pose = {"xy": [n[4:] for n in ch["nodes"]]}
        for key in ("backbone_arcs", "backbone_cubics"):
            routes = ch.get(key, {})
            if routes:
                pose[key] = {str(i): routes[str(n[0])] for i, n in enumerate(ch["nodes"]) if str(n[0]) in routes}
        result.append(pose)
    return result


def apply_pose(network, order, pose):
    chains = {ch["id"]: ch for ch in network["chains"]}
    for cid, geom in zip(order, pose, strict=True):
        chain = chains[cid]
        for n, xy in zip(chain["nodes"], geom["xy"], strict=True):
            n[4:] = xy
        for key in ("backbone_arcs", "backbone_cubics"):
            chain.pop(key, None)
            if geom.get(key):
                chain[key] = {str(chain["nodes"][int(i)][0]): route for i, route in sorted(geom[key].items(), key=lambda item: int(item[0]))}
