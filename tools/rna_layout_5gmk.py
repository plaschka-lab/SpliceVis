"""Curated helix placements for 5GMK in deposited author numbering."""
from itertools import pairwise
from math import dist
from rna_geometry import circular_hairpin, open_connector

def layout(chains,pairs):

    pos={}
    def stem(c,ns,d,ms,x,y,dx,dy,gx,gy):
        assert len(ns)==len(ms)
        # Explicit empty columns are bulges, never added pair calls.
        for i,(n,m) in enumerate(zip(ns,ms)):
            if n is not None:pos[c,n]=(x+i*dx,y+i*dy)
            if m is not None:pos[d,m]=(x+gx+i*dx,y+gy+i*dy)

    stem('L',range(3,13),'E',range(102,92,-1),88,540,19,0,0,44)
    stem('L',range(21,30),'E',[61,60,59,None,None,58,57,56,55],500,540,19,0,0,44)
    stem('N',range(103,108),'E',range(49,44,-1),835,630,19,0,0,-46)
    stem('L',[32,33,34,None,35,36,37,38,39,40,41,42,None,43,44,45,46,47,48],
         'M',range(504,485,-1),743,465,19,0,0,-45)
    stem('B',[98,97],'D',[97,98],783,760,19,0,0,44)
    stem('E',range(1,11),'E',range(25,15,-1),1280,655,0,-19,-44,0)
    stem('E',[63,64,65,66,67,None,None,68,69,70,71],'E',[84,83,82,None,81,80,79,78,77,76,75],
         476,612,0,18,-48,0)
    stem('L',range(54,64),'L',range(105,95,-1),1340,390,0,-19,44,0)
    stem('L',range(71,75),'L',range(81,77,-1),1310,128,0,-18,45,0)
    stem('L',[1096,1097,1098,1099,1100,1101],'L',[1120,1119,1118,1117,1116,1115],
         1670,400,0,-19,44,0)
    stem('D',[*range(28,41)],'D',[125,124,123,122,121,None,120,119,118,117,116,115,114],
         400,1340,0,-20,48,0)
    stem('D',[42,43,44,45,None,None,None,None,None,46,47,48,49,50,51,52,53],
         'D',[78,None,75,74,73,72,71,70,None,69,68,67,66,65,64,63,62],
         358,1034,-17,-8,24,-42)
    stem('D',[79,80,81,82,83,84,85,86,87,88,89,90,91,92],
         'D',[113,112,111,None,None,110,109,108,107,106,105,104,103,102],
         477,1050,18,-13,28,38)

    pos.update({('B',87):(1005,764),('B',99):(763,756),('N',100):(777,627),('N',114):(895,735),
                ('M',482):(1120,354),('M',510):(633,367),('E',103):(69,584),
                ('L',1):(50,540),('L',110):(1464,472),('L',123):(1664,464),
                ('D',127):(474,1370),('D',163):(586,1424),('D',183):(965,1408),
                ('D',76):(354,957),('D',77):(367,974)})
    routes={
        ('N',107,114):[(929,666),(918,704)],
        ('D',92,97):[(747,863),(756,829)], ('D',98,102):[(811,837),(777,901)],
        ('D',78,79):[(418,978)], ('D',113,114):[(475,1090)],
        ('D',163,183):[(689,1450),(821,1450)],
        ('E',49,55):[(757,605),(699,593)],
        ('L',12,21):[(367,517),(441,519)], ('L',29,32):[(694,511)],
        ('L',48,54):[(1192,477),(1292,442)],
        ('L',63,71):[(1272,198),(1258,153)],
        ('L',81,96):[(1429,136),(1434,195)], ('L',105,110):[(1398,442)],
    }
    # Handle lengths set the breadth of each bend; the adjacent stem arms set
    # their directions. Additional clearance comes from moving whole stems.
    connectors={('E',25,45):(165,110), ('E',61,63):(15,17), ('E',84,93):(35,70)}
    paired = {tuple(key) for a,b,_ in pairs for key in (a,b)}
    closures = {(a[0],min(a[1],b[1]),max(a[1],b[1])) for a,b,_ in pairs if a[0]==b[0]}
    for ch in chains:
        c=ch['id'];rows=ch['nodes'];auth=[n[1] for n in rows];seq={n[1]:n[0] for n in rows}
        fixed=[n for n in auth if (c,n) in pos]
        assert fixed[0]==auth[0] and fixed[-1]==auth[-1],c
        arcs = {}
        cubics = {}
        for step,(a,b) in enumerate(pairwise(fixed)):
            nums=[n for n in auth if a<=n<=b];weights=[0]
            for u,v in pairwise(nums):weights.append(weights[-1]+min(5,seq[v]-seq[u]))
            if (len(nums)>2 and step>0 and (c,seq[a],seq[b]) in closures
                    and all((c,seq[n]) not in paired for n in nums[1:-1])):
                # Extend away from the stem on its incoming arm. Keep both closing bases fixed.
                outward=[x-y for x,y in zip(pos[c,a],pos[c,fixed[step-1]])]
                offsets=[seq[n]-seq[a] for n in nums]
                coords,segments=circular_hairpin(pos[c,a],pos[c,b],outward,offsets)
                for n,point in zip(nums[1:-1],coords[1:-1]):
                    pos[c,n]=point
                arcs.update((seq[n],arc) for n,arc in zip(nums[1:],segments))
                continue
            if (c,a,b) in connectors:
                assert all((c,seq[n]) not in paired for n in nums[1:-1])
                incoming=[v-u for u,v in zip(pos[c,fixed[step-1]],pos[c,a])]
                outgoing=[v-u for u,v in zip(pos[c,b],pos[c,fixed[step+2]])]
                coords,segments=open_connector(pos[c,a],pos[c,b],incoming,outgoing,connectors[c,a,b],weights)
                for n,point in zip(nums[1:-1],coords[1:-1]):
                    pos[c,n]=point
                cubics.update((seq[n],segment) for n,segment in zip(nums[1:],segments))
                continue
            points=[pos[c,a],*routes.get((c,a,b),[]),pos[c,b]]
            lengths=[dist(x,y) for x,y in pairwise(points)]
            for n,w in zip(nums[1:-1],weights[1:-1]):
                t=sum(lengths)*w/weights[-1]
                for (u,v),length in zip(pairwise(points),lengths):
                    if t<=length:
                        pos[c,n]=[x+(y-x)*t/length for x,y in zip(u,v)];break
                    t-=length
        if cubics:ch["backbone_cubics"]=cubics
        if arcs:ch["backbone_arcs"]=arcs
        for node in rows:node[4:]=[round(v,1) for v in pos[c,node[1]]]
