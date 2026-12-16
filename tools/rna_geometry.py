"""Geometry shared by RNA network schematics."""
from bisect import bisect_left
from itertools import accumulate, pairwise
from math import cos, dist, pi, sin


def circular_hairpin(start, end, outward, offsets):
    """Fit the closing chord and space the intervening sequence along one arc."""
    chord = dist(start, end)
    steps = offsets[-1]
    length = max(19 * steps, pi * chord / 2)
    # chord / arc length = sin(half_angle) / half_angle.
    low, high = 0., pi
    for _ in range(48):
        half = (low + high) / 2
        if sin(half) / half > chord / length:
            low = half
        else:
            high = half
    radius = length / (2 * half)
    axis = [(b-a)/chord for a,b in zip(start,end)]
    normal = [axis[1], -axis[0]]
    sweep = int(sum(a*b for a,b in zip(normal,outward)) >= 0)
    if not sweep:
        normal = [-v for v in normal]
    mid = [(a+b)/2 for a,b in zip(start,end)]

    def point(offset):
        angle = half * (2 * offset / steps - 1)
        return [m + radius*(sin(angle)*u + (cos(angle)-cos(half))*v)
                for m,u,v in zip(mid,axis,normal)]

    arcs = []
    for left,right in pairwise(offsets):
        large = int(2*half*(right-left)/steps > pi)
        mx,my = point((left+right)/2)
        arcs.append([round(radius,3),large,sweep,round(mx,2),round(my,2)])
    return [point(w) for w in offsets], arcs


def open_connector(start, end, incoming, outgoing, handles, weights):
    """Join two stems tangentially and divide the cubic by backbone arclength."""
    def control(point, direction, length):
        norm = dist(direction, (0, 0))
        return [v + length*d/norm for v,d in zip(point,direction)]

    left = control(start, incoming, handles[0])
    right = control(end, outgoing, -handles[1])

    def point(t):
        u = 1-t
        return [u**3*a + 3*u*u*t*b + 3*u*t*t*c + t**3*d
                for a,b,c,d in zip(start,left,right,end)]

    def derivative(t):
        u = 1-t
        return [3*(u*u*(b-a) + 2*u*t*(c-b) + t*t*(d-c))
                for a,b,c,d in zip(start,left,right,end)]

    steps = 240
    samples = [point(i/steps) for i in range(steps+1)]
    lengths = list(accumulate((dist(p,q) for p,q in pairwise(samples)), initial=0))
    times = [0.]
    for w in weights[1:-1]:
        length = w/weights[-1]*lengths[-1]
        k = bisect_left(lengths, length)
        fraction = (length-lengths[k-1])/(lengths[k]-lengths[k-1])
        times.append((k-1+fraction)/steps)
    times.append(1.)
    # Each SVG segment is an exact subcurve, sharing a tangent with its neighbour.
    segments = []
    for t,u in pairwise(times):
        span = (u-t)/3
        c1 = [v+span*d for v,d in zip(point(t),derivative(t))]
        c2 = [v-span*d for v,d in zip(point(u),derivative(u))]
        segments.append([round(v,2) for v in c1+c2])
    return [point(t) for t in times], segments
