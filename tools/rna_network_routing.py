"""Straighten stacked pairs and route unpaired backbones in schematic coordinates."""
from itertools import accumulate, pairwise
from math import dist
import numpy as np
from scipy.spatial import cKDTree
from rna_geometry import circular_hairpin, open_connector


def route_network(chains, pairs, keep_stems=False):
    nodes = {(ch['id'], row[0]): row for ch in chains for row in ch['nodes']}
    xy = {k: np.array(row[4:6], dtype=float) for k,row in nodes.items()}
    # Some imported reference schematics have compressed glyphs. Separate those
    # targets before fitting curves so their neighbouring endpoints also move.
    points=np.array(list(xy.values()))
    for _ in range(240):
        collisions=cKDTree(points).query_pairs(15.5,output_type='ndarray')
        if not len(collisions):break
        a,b=collisions.T
        delta=points[a]-points[b]
        distance=np.linalg.norm(delta,axis=1)
        delta[distance<.001]=[.01,0];distance=np.maximum(distance,.01)
        shift=delta*((15.65-distance)*.49/distance)[:,None]
        np.add.at(points,a,shift);np.add.at(points,b,-shift)
    xy=dict(zip(xy,points))
    paired = {tuple(key) for a,b,_ in pairs for key in (a,b)}
    contacts = {(tuple(a),tuple(b)) for a,b,_ in pairs}
    ordered = {ch['id']: [(ch['id'],row[0]) for row in ch['nodes']] for ch in chains}
    # Neighbour distances are checked against the entire diagram, including other RNAs.
    def clear(keys, positions):
        other = np.array([v for k,v in xy.items() if k not in keys])
        points = np.array(list(positions))
        if not np.isfinite(points).all() or len(cKDTree(points).query_pairs(15.15)):
            return False
        return not len(other) or min(cKDTree(other).query(points)[0]) >= 15.15

    # Reject bends which introduce new intersections with another chain or
    # contact. Shared endpoints are intentional. Sampling the subcurves also
    # catches intersections that a straight endpoint-to-endpoint test misses.
    edges = [edge for ns in ordered.values() for edge in pairwise(ns)] + sorted(contacts)
    def hits(path, starts, ends):
        left,right = path[:-1,None,:],path[1:,None,:]
        def side(direction,offset):
            return direction[...,0]*offset[...,1]-direction[...,1]*offset[...,0]
        along = right-left
        across = ends-starts
        return np.any((side(along,starts-left)*side(along,ends-left)<-1e-5) &
                      (side(across,left-starts)*side(across,right-starts)<-1e-5),axis=0)

    if not keep_stems:
        canonical = {(tuple(a),tuple(b)) for a,b,k in pairs if k=='cWW'}
        starts = sorted((a,b) for a,b in canonical
                        if ((a[0],a[1]-1),(b[0],b[1]+1)) not in canonical)
        runs = []
        for a,b in starts:
            stack = []
            while (a,b) in canonical:
                stack.append((a,b))
                a,b = (a[0],a[1]+1),(b[0],b[1]-1)
            if len(stack)>=2:
                runs.append(stack)
        for stack in sorted(runs,key=len,reverse=True):
            keys = [k for rung in stack for k in rung]
            if len(set(keys))!=len(keys):continue
            # Fit an ideal antiparallel ladder to the existing helical register,
            # allowing either orientation on the page.
            ideal = np.array([(19*i,y) for i in range(len(stack)) for y in (-20,20)])
            measured = np.array([xy[k] for k in keys])
            centered = ideal-ideal.mean(axis=0)
            u,_,v = np.linalg.svd(centered.T @ (measured-measured.mean(axis=0)))
            fitted = centered @ (u@v) + measured.mean(axis=0)
            for weight in (1.,.75,.5,.25):
                result = weight*fitted+(1-weight)*measured
                if clear(set(keys),result):
                    xy.update(zip(keys,result))
                    break

    for ch in chains:
        keys = ordered[ch['id']]
        anchors = [i for i,k in enumerate(keys) if k in paired]
        for left,right in pairwise(anchors):
            inside = keys[left+1:right]
            if not inside:continue
            a,b = keys[left],keys[right]
            span = keys[left:right+1]
            steps = [k[1] for k in span]
            # Large unresolved spans have no observed path to constrain a curve.
            if any(j-i>12 for i,j in pairwise(steps)):continue
            is_loop = (a,b) in contacts or (b,a) in contacts
            start,end = xy[a],xy[b]
            width = dist(start,end)
            if width<1:continue
            previous = xy[keys[left-1]] if left else None
            following = xy[keys[right+1]] if right+1<len(keys) else None
            middle = np.mean([xy[k] for k in inside],axis=0)
            if is_loop:
                outward = middle-(start+end)/2
                if previous is not None and keys[left-1] in paired:
                    outward = start-previous
                offsets = [s-steps[0] for s in steps]
                options = (circular_hairpin(start,end,direction,offsets) for direction in (outward,-outward))
                field = 'backbone_arcs'
            else:
                if previous is None or following is None:continue
                incoming,outgoing = start-previous,following-end
                if min(np.linalg.norm(incoming),np.linalg.norm(outgoing))<1:continue
                offsets = list(accumulate((min(5,j-i) for i,j in pairwise(steps)),initial=0))
                handle = min(width*.8,max(width/3,19*offsets[-1]*.32))
                options = (open_connector(start,end,incoming,outgoing,(handle*f,handle*f),offsets)
                           for f in (1.,.65,1.35,.35))
                field = 'backbone_cubics'
            active=set(span)
            outside=[(u,v) for u,v in edges if u not in active and v not in active]
            starts=np.array([xy[u] for u,v in outside]).reshape(-1,2)
            ends=np.array([xy[v] for u,v in outside]).reshape(-1,2)
            old_hits=hits(np.array([xy[k] for k in span]),starts,ends)
            for coords,segments in options:
                spacing = [dist(p,q) for p,q in pairwise(coords)]
                if max(spacing)>max(44, max(dist(xy[p],xy[q]) for p,q in pairwise(span))*1.15):continue
                if not clear(set(inside),coords[1:-1]):continue
                samples=[]
                for p,q,seg in zip(coords,coords[1:],segments):
                    samples.append(p)
                    if is_loop:
                        samples.append(seg[-2:])
                    else:
                        p,q=np.asarray(p),np.asarray(q)
                        c1,c2=np.array(seg).reshape(2,2)
                        for t in (.25,.5,.75):
                            u=1-t
                            samples.append(u**3*p+3*u*u*t*c1+3*u*t*t*c2+t**3*q)
                if np.any(hits(np.array([*samples,coords[-1]]),starts,ends) & ~old_hits):continue
                xy.update((key,np.array(point)) for key,point in zip(inside,coords[1:-1]))
                ch.setdefault(field,{}).update((key[1],seg) for key,seg in zip(span[1:],segments))
                break
    for key,point in xy.items():
        nodes[key][4:]=[round(float(v),1) for v in point]
