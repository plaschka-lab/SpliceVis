"""Build the combined atlas networks. Requires gemmi, Biopython, numpy, scipy and ViennaRNA.
Run with --help for paths. Input FR3D TSV and original mmCIF downloads are cached locally.
"""
import argparse
from collections import defaultdict
from functools import lru_cache
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from rna_atlas_layout import build as layout_atlas
import re
from urllib.request import urlopen

from Bio.Align import PairwiseAligner
import gemmi
import numpy as np
import RNA
from rna_network_routing import route_network
from rna_layout_5gmk import layout as yeast_reference_layout
from scipy.spatial import cKDTree

BRR2 = ('In humans, Brr2 loads onto this single-stranded U4 region during the pre-B to B transition. '
        'It then unwinds U4/U6 during activation. In budding yeast, Brr2 can already be loaded in the tri-snRNP.')
SOURCE = 'https://pmc.ncbi.nlm.nih.gov/articles/PMC6274647/'
EXONS = {'exon_5','exon_3','exon_defined_exon','ligated_exons'}
ALIGN = PairwiseAligner(mode='global',match_score=2,mismatch_score=-1,open_gap_score=-6,extend_gap_score=-.5)


def resource(paths, cache, name, url):
    for path in [*paths, cache/name]:
        if path.is_file():
            return path
    with urlopen(url, timeout=60) as response:
        content=response.read()
    path=cache/name
    path.write_bytes(content)
    return path


def family(name):
    match=re.search(r'U(11|12|[12456])(atac)?', name, re.I)
    if match:
        return 'U'+match[1]+(match[2] or '').lower()
    return 'substrate'


def description(key, definitions):
    if key=='U4_Brr2_loading_region':
        return BRR2
    if key in definitions:
        return definitions[key]
    if key.endswith('_Sm_site'):
        return 'The Sm protein ring assembles around this single-stranded snRNA segment.'
    if key in ('U1_SL1','U1_SL2'):
        return ('U1-70K binds this stem-loop in the U1 snRNP.' if key.endswith('1') else
                'U1A binds the loop of this hairpin in the U1 snRNP.')
    if key in ('U11_SL1','U11_SL2'):
        return 'This hairpin is part of U11 snRNA in the minor spliceosome, which recognises U12-type introns.'
    return {
        'U6atac_ISL':'The internal stem-loop of U6atac forms part of the catalytic RNA core of the minor spliceosome.',
        'U6atac_AGC_catalytic_triad':'These three U6atac nucleotides help organise the catalytic RNA core of the minor spliceosome.',
        'U6_catalytic_U':'This uridine is annotated within the catalytic U6 RNA core.',
        'U6_5prime_stem_loop':'The 5′ end of U6 folds back to form this intramolecular hairpin.',
        'downstream_intron_segment':'This modelled substrate segment lies downstream in the intron.'
    }.get(key,'')


def network(record,local,cache,definitions):
    pdb=record['pdb_id']
    cif=resource([local/'mmcif'/f'{pdb}.{ext}' for ext in ('cif.gz','cif')],cache,f'{pdb}.cif.gz',
                 f'https://files.rcsb.org/download/{pdb.upper()}.cif.gz')
    block=gemmi.cif.read(str(cif)).sole_block()
    # Resolve by deposited chain ID, as the atlas comparison and Mol* views do.
    # An entity description may name the source chromosome instead of its snRNA.
    identities={chain:item['label'] for item in record.get('comparison_components',[])
                if item['type']=='rna' and item['matched'] for chain in item['chains']}
    for item in record['snrna_alignments']:
        for c in re.split(r';\s*',item['chains']):
            identities[c]=item['snrna']
    palette={item['auth_asym_id']:item['color'] for item in record['molstar_color_selections']}
    chains={}
    for item in record['rnas']:
        for c in re.split(r';\s*',item['chains']):
            name=identities.get(c) or item['display_name']
            fam=family(name)
            if fam!='substrate':
                name=fam+' snRNA'
            elif name.upper() in ('EXON','INTRON'):
                name=name.capitalize()
            else:
                name=item['display_name']
            chains[c]=dict(id=c,name=name,family=fam,color=palette.get(c) or item['color_hex'] or '#64748b',full=[],nodes=[])
    lookup={}
    for c,seq,auth,ins,mon,present in block.find('_pdbx_poly_seq_scheme.',['pdb_strand_id','seq_id','auth_seq_num','pdb_ins_code','mon_id','pdb_mon_id']):
        if c not in chains:continue
        chain=chains[c];n=int(seq)
        letter=gemmi.find_tabulated_residue(mon).one_letter_code.upper().strip() or 'N'
        while len(chain['full'])<n:chain['full'].append('N')
        chain['full'][n-1]=letter
        if present in ('.','?') or not re.fullmatch(r'-?\d+',auth):continue
        code='' if ins in ('.','?') else ins
        key=(c,auth,code)
        if key in lookup:continue
        # The polymer sequence ID distinguishes insertion-coded author residues in Mol*.
        lookup[key]=(c,n)
        chain['nodes'].append([n,int(auth),code,letter])
    for ch in chains.values():
        ch['full']=''.join(ch['full'])
        ch['nodes'].sort()
    chains={c:ch for c,ch in chains.items() if ch['nodes']}
    path=resource(sorted((local/'rna_2d_r2dt'/pdb).glob('chain_*/extraction/*basepair.txt')),cache,f'{pdb}.tsv',
                  f'https://rna.bgsu.edu/rna3dhub/pdb/{pdb.upper()}/interactions/fr3d/basepairs/tsv')
    pairs=set()
    for line in path.read_text().splitlines():
        if not line.strip():continue
        a,kind,b,*_=line.split()
        ends=[]
        for token in [a,b]:
            fields=token.split('|')
            if len(fields)<5 or fields[0].lower()!=pdb:raise ValueError((pdb,token))
            if fields[1]!='1' or (len(fields)>8 and fields[8] not in ('','1_555')):break
            key=lookup.get((fields[2],fields[4],fields[7] if len(fields)>7 else ''))
            if not key:break
            ends.append(key)
        if len(ends)!=2 or ends[0]==ends[1]:continue
        a,b=ends
        if a>b:
            a,b=b,a
            kind=kind[:-2]+kind[-2:][::-1]
        pairs.add((a,b,kind))
    features=[]
    for f in record['molstar_feature_selections']:
        c=f['chain']
        if c not in chains:continue
        seq=[n for n,auth,_,_ in chains[c]['nodes'] if any(q['beg_auth_seq_id']<=auth<=q['end_auth_seq_id'] for q in f['queries'])]
        if not seq:continue
        key=f['feature']; desc=description(key,definitions)
        name=re.sub(r'^U(?:11|12|[12456])(?:atac)? snRNA ','',f['label'])
        feat=dict(chain=c,name=name,seq=seq,tip=desc,key=key)
        if key in EXONS:feat['color']=f['color']
        if key=='U4_Brr2_loading_region':feat['source']=SOURCE
        features.append(feat)
    if not chains:raise ValueError(f'{pdb}: no mapped nucleotides')
    return chains,sorted(pairs),features


@lru_cache(maxsize=1024)
def correspond(template, sequence):
    if template==sequence:return {i:i for i in range(1,len(sequence)+1)}
    blocks=ALIGN.align(template,sequence)[0].aligned
    return {j+1:i+1 for (a,b),(c,d) in zip(*blocks) for i,j in zip(range(a,b),range(c,d))}


def local_fold(ch,pairs):
    # Select nested experimental pairs for the scaffold. All calls are retained as edges.
    ns=[row[0] for row in ch['nodes']]
    ids={n:i for i,n in enumerate(ns)}
    brackets=['.']*len(ns);chosen=[]
    for a,b,kind in sorted(pairs,key=lambda p:(p[2]!='cWW',p[1][1]-p[0][1])):
        if a[0]!=ch['id'] or b[0]!=a[0]:continue
        i,j=ids[a[1]],ids[b[1]]
        if j-i<3 or brackets[i]!='.' or brackets[j]!='.':continue
        if any(i<k<j<t or k<i<t<j for k,t in chosen):continue
        brackets[i],brackets[j]='(',')';chosen.append((i,j))
    if len(ns)<5:return np.array([(i*18.,0) for i in range(len(ns))])
    drawing=RNA.get_xy_coordinates(''.join(brackets))
    return np.array([(drawing.get(i).X,drawing.get(i).Y) for i in range(len(ns))])*1.3


def layout(chains,pairs,refs,pdb,species):
    if not pairs:
        # Without reported pair calls the structure supports sequence tracks only.
        tracks={}
        for i,(c,ch) in enumerate(sorted(chains.items())):
            x=0
            prev=None
            for row in ch['nodes']:
                n=row[0]
                if prev is not None:x+=19*min(n-prev,3)
                tracks[c,n]=(x,i*95)
                prev=n
        return tracks
    pre=any(ch['family'] in ('U4','U4atac') for ch in chains.values())
    refid='8h6l' if pre else ('5gmk' if species=='YEAST' else '8i0u')
    ref=refs[refid]
    positions=[];keys=[];springs=[];weights=[];unanchored={}
    slot={'U1':(-250,320),'U11':(-250,320),'U2':(880,300),'U12':(880,300),'U4':(1220,390),
          'U4atac':(1220,390),'U5':(700,1070),'U6':(620,560),'U6atac':(620,560),'substrate':(865,625)}
    copies=defaultdict(int)
    for c,ch in sorted(chains.items()):
        fam=ch['family']; scaffold=ref.get({'U12':'U2','U4atac':'U4','U6atac':'U6'}.get(fam,fam))
        repeat=copies[fam];copies[fam]+=1
        ns=[r[0] for r in ch['nodes']]
        start=len(keys); keys.extend((c,n) for n in ns)
        folded=local_fold(ch,pairs); folded-=folded.mean(axis=0)
        base=folded+slot[fam]
        mapped={}
        if scaffold:
            seq,points=scaffold
            alignment=correspond(seq,ch['full'])
            # Substrate sequences from unrelated experiments are aligned using their
            # paired neighbours below; matching by sequence alone can be misleading.
            if fam!='substrate' or seq==ch['full']:
                mapped={i:points[alignment[n]] for i,n in enumerate(ns) if alignment.get(n) in points}
        if mapped:
            idx=sorted(mapped)
            for axis in (0,1):
                delta=[mapped[i][axis]-base[i,axis] for i in idx]
                base[:,axis]+=np.interp(range(len(ns)),idx,delta)
        if not mapped:unanchored[c]=slice(start,start+len(ns))
        base[:,0]+=repeat*800
        positions.extend(base)
        weights.extend([.17 if i in mapped else .013 for i in range(len(ns))])
        for i in range(1,len(ns)):
            springs.append((start+i-1,start+i,18 if ns[i]==ns[i-1]+1 else 50,.33))
    pts=np.array(positions); index={key:i for i,key in enumerate(keys)}
    # Preserve the exact common reference layout in the manually laid-out series.
    if pdb in ('8h6l','8i0r','8i0s','8i0t','8i0u','8i0v'):
        return {key:point for key,point in zip(keys,pts)}
    # Place unanchored RNA fragments next to their actual pairing partners.
    # This is particularly important for substrates deposited as multiple chains.
    for c,indices in unanchored.items():
        contacts=[(index[a],index[b]) for a,b,_ in pairs if a[0]==c and b[0] not in unanchored]
        contacts.extend((index[b],index[a]) for a,b,_ in pairs if b[0]==c and a[0] not in unanchored)
        if contacts:
            left,right=np.array(contacts).T
            pts[indices]+=np.mean(pts[right]-pts[left],axis=0)+[0,38]
    for a,b,k in pairs:
        springs.append((index[a],index[b],40,.45 if k=='cWW' else .22))
    if len(pts)>1:
        target=pts.copy();anchor=np.array(weights)[:,None]
        u,v,length,strength=np.array(springs,dtype=float).reshape(-1,4).T
        u=u.astype(int);v=v.astype(int)
        for _ in range(320):
            force=(target-pts)*anchor
            delta=pts[v]-pts[u];d=np.maximum(np.linalg.norm(delta,axis=1),.01)
            f=delta*((d-length)*strength/d)[:,None]
            np.add.at(force,u,f);np.add.at(force,v,-f)
            collision=cKDTree(pts).query_pairs(18,output_type='ndarray')
            if len(collision):
                a,b=collision.T;delta=pts[a]-pts[b];d=np.linalg.norm(delta,axis=1)
                delta[d<.001]=[.01,.01];d=np.maximum(d,.01)
                f=delta*((18-d)*.75/d)[:,None];np.add.at(force,a,f);np.add.at(force,b,-f)
            pts+=np.clip(force,-20,20)*.50
        # Reserve a distinct pointer target for each residue even in crowded cores.
        for _ in range(180):
            collision=cKDTree(pts).query_pairs(15.7,output_type='ndarray')
            if not len(collision):break
            a,b=collision.T;delta=pts[a]-pts[b];d=np.linalg.norm(delta,axis=1)
            delta[d<.001]=[.01,.01];d=np.maximum(d,.01)
            displacement=delta*((15.8-d)*.48/d)[:,None]
            np.add.at(pts,a,displacement);np.add.at(pts,b,-displacement)
    return dict(zip(keys,pts))


def build_inputs(atlas,local,cache,out,template_dir):
    data=json.loads(atlas.read_text());defs={f['feature']:f['definition'] for f in data['rna_feature_definitions']}
    targets_file=atlas.parents[1]/'web/rna-feature-targets.json'
    targets=json.loads(targets_file.read_text()) if targets_file.is_file() else {}
    records={r['pdb_id']:r for r in data['records'] if r['rnas']}
    cache.mkdir(parents=True,exist_ok=True);out.mkdir(parents=True,exist_ok=True)
    refs={}
    for code in ('8h6l','8i0u'):
        chains,_,_=network(records[code],local,cache,defs)
        points=json.loads((template_dir/f'{code}.json').read_text())
        refs[code]={chains[c]['family']:(chains[c]['full'],{int(n):xy for n,xy in byseq.items()}) for c,byseq in points.items()}
    yeast,ypairs,_=network(records['5gmk'],local,cache,defs)
    yeast_reference_layout(yeast.values(),ypairs)
    refs['5gmk']={ch['family']:(ch['full'],{n[0]:n[4:] for n in ch['nodes']})
                  for ch in yeast.values() if ch['family']!='substrate'}
    # Fit the Bact series once to its union of observed nucleotides. A nucleotide
    # involved in a contact in any state remains an anchor in the shared drawing.
    bact_ids=('8i0r','8i0s','8i0t','8i0u','8i0v')
    combined=defaultdict(dict)
    all_pairs=set()
    for pdb in bact_ids:
        model,contacts,_=network(records[pdb],local,cache,defs)
        for c,ch in model.items():
            seq,coordinates=refs['8i0u'][ch['family']]
            for row in ch['nodes']:
                combined[c][row[0]]=[*row,*coordinates[row[0]]]
        all_pairs.update(contacts)
    shared=[dict(id=c,nodes=[rows[n] for n in sorted(rows)]) for c,rows in combined.items()]
    route_network(shared,sorted(all_pairs),keep_stems=True)
    master={ch['id']:ch for ch in shared}
    master_pos={(ch['id'],n[0]):n[4:] for ch in shared for n in ch['nodes']}
    previous={(ch['id'],b[0]):a[0] for ch in shared for a,b in zip(ch['nodes'],ch['nodes'][1:])}
    for pdb,r in records.items():
        chains,pairs,features=network(r,local,cache,defs)
        for entry in targets.get(pdb,[]):
            c=entry['chain']
            if c not in chains:continue
            ns=[row[0] for row in chains[c]['nodes'] if any(a<=row[0]<=b for a,b in entry['ranges'])]
            title=entry['title'].split('; confidence ')[0]
            if title=='substrate RNA' and ns and not any(f['chain']==c and f['key']=='substrate' for f in features):
                features.append(dict(chain=c,name=title,seq=ns,tip=defs['substrate'],key='substrate'))
        pos=master_pos if pdb in bact_ids else layout(chains,pairs,refs,pdb,r.get("species_code"))
        for c,ch in chains.items():
            del ch['full']
            for row in ch['nodes']:
                row.extend(round(float(v),1) for v in pos[c,row[0]])
        if pdb in bact_ids:
            for c,ch in chains.items():
                for field in ('backbone_arcs','backbone_cubics'):
                    segments=master[c].get(field,{})
                    for a,b in zip(ch['nodes'],ch['nodes'][1:]):
                        if b[0] in segments and previous[c,b[0]]==a[0]:
                            ch.setdefault(field,{})[b[0]]=segments[b[0]]
        elif pdb=='5gmk':
            yeast_reference_layout(chains.values(),pairs)
            for ch in chains.values():
                ch.pop('backbone_cubics',None)
            route_network(list(chains.values()),pairs,keep_stems=True,preserve_loops=True)
        else:
            route_network(list(chains.values()),pairs,keep_stems=pdb in ('8h6l','8i0r','8i0s','8i0t','8i0u','8i0v'))
        result=dict(pdb=pdb,chains=list(chains.values()),pairs=pairs,features=features)
        (out/f'{pdb}.json').write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'))+'\n')
    print(f'{len(records)} RNA networks for {len(data["records"])} entries',flush=True)


def build(atlas, local, cache, out, template_dir):
    with TemporaryDirectory(prefix="splicevis-rna-") as staging:
        build_inputs(atlas, local, cache, Path(staging), template_dir)
        layout_atlas(atlas, local, Path(staging), out)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--atlas',type=Path,required=True,help='Published data/structures.json')
    parser.add_argument('--local',type=Path,default=Path('human_spliceosome_cryoem'))
    parser.add_argument('--cache',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    build(args.atlas,args.local,args.cache,args.out,Path(__file__).parent/'rna_layouts')
