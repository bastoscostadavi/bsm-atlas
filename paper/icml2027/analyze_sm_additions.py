#!/usr/bin/env python3
"""Count exact SM-algebra entries by their additions to the full SM baseline.

Read-only analysis. Run with --output DIR to retain the snapshot census and
per-entry decomposition. Scalars count real modules; fermions are LH Weyl rows.
An additional diagnostic pairs conjugate complex fermion irreps into Dirac
multiplets when their multiplicities agree. It imposes no interaction model.
"""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from fractions import Fraction as Q
from hashlib import sha256
import csv
import json
from pathlib import Path
from dataclasses import dataclass
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from bsm_atlas.charge_expressions import parse_charge, parameter_names
from bsm_atlas.scalar_conventions import uniform_scalar


@dataclass(frozen=True)
class SymbolicCharge:
    names: tuple
    terms: tuple

    def __neg__(self):return self.scaled(-1)

    def scaled(self,scale):
        return SymbolicCharge(self.names,tuple((p,c*scale) for p,c in self.terms))

    def __str__(self):
        parts=[]
        for powers,coefficient in self.terms:
            monomial='*'.join(name if power==1 else name+'**'+str(power)
                              for name,power in zip(self.names,powers) if power)
            magnitude=abs(coefficient)
            term=(('' if magnitude==1 else '('+str(magnitude)+')*')+monomial
                  if monomial else str(magnitude))
            parts.append(('-' if coefficient<0 else '' if not parts else '+')+term)
        return ''.join(parts) or '0'


def scalar(l):
    return l['dimension']==4 and l['irreps']==[['0','0']]


def spin(row):
    l=row['lorentz']
    if l['dimension']!=4:return 'D'+str(l['dimension'])
    if scalar(l):return 'S'
    if l['irreps']==[['1/2','0']]:return 'F'
    return 'other'


def orientation(c,w,q):
    """Canonical representative of a representation/conjugate pair."""
    if isinstance(q,Q):
        if q<0 or (q==0 and c[::-1]>c):return c[::-1],w,-q
    elif q.terms and q.terms[0][1]<0:
        return c[::-1],w,-q
    return c,w,q


def inventory(spec,scale=Q(1),colour_flip=False):
    ids={(a['family'],a['rank']):a['id'] for a in spec['gauge_factors']}
    result=Counter()
    for row in spec['matter']:
        if spec['schema_version']=='field-content-3' and scalar(row['lorentz']):
            row=uniform_scalar(row,spec['gauge_factors'],spec['parameters'],spec.get('constraints',[]))
        r=row['gauge_representations'];c=tuple(r[ids['A',2]]['dynkin']);w=tuple(r[ids['A',1]]['dynkin'])
        if colour_flip:c=c[::-1]
        raw=r[ids['U1',1]]['charge']
        try:q=Q(raw)/scale
        except ValueError:
            polynomial=parse_charge(raw,parameter_names(spec['parameters']))
            q=SymbolicCharge(polynomial.names,tuple((powers,Q(c)/scale)
                    for powers,c in sorted(polynomial.terms.items(),reverse=True)))
        k=spin(row)
        if k=='S':c,w,q=orientation(c,w,q)
        result[k,c,w,q]+=row['copies']
    return result


def contains(rows,template):
    return all(rows[k]>=n for k,n in template.items())


def align(spec,baseline):
    opts=[]
    fsm=Counter({k:n for k,n in baseline.items() if k[0]=='F'})
    for flip in (False,True):
        raw=inventory(spec,colour_flip=flip)
        scales={q for (s,c,w,q),n in raw.items() if s=='F' and c==(1,0) and w==(1,)
                and n>=3 and isinstance(q,Q) and q}
        for scale in scales or {Q(1)}:
            rows=inventory(spec,scale,flip)
            score=(contains(rows,baseline),contains(rows,fsm),
                   sum(min(rows[k],n) for k,n in baseline.items()),not flip,str(scale))
            opts.append((score,rows,scale,flip))
    _,rows,scale,flip=max(opts,key=lambda x:x[0])
    return rows,scale,flip


def gauge_text(rep):
    c,w,q=rep;dim=(c[0]+1)*(c[1]+1)*(c[0]+c[1]+2)//2
    # Exact Dynkin labels distinguish equal-dimensional SU(3) irreps.
    colour=str(dim)+('bar' if c[1]>c[0] else '')
    if dim>=15:colour+='['+','.join(map(str,c))+']'
    y=str(q/6) if isinstance(q,Q) else str(q.scaled(Q(1,6)))
    return f'({colour},{w[0]+1},Y={y})'


def fermion_blocks(extra):
    """Count conjugate complex pairs; keep self-conjugate Weyl copies explicit."""
    fermions=Counter({(c,w,q):n for (s,c,w,q),n in extra.items() if s=='F'})
    blocks=[];remaining=set(fermions)
    for rep in sorted(fermions,key=str):
        if rep not in remaining:continue
        c,w,q=rep
        dual=(c[::-1],w,-q)
        if rep==dual:
            blocks.append(('Weyl F',rep,fermions[rep]));remaining.remove(rep)
        else:
            paired=min(fermions[dual],fermions[rep])
            if paired:blocks.append(('Dirac F',orientation(*rep),paired))
            if fermions[rep]>paired:blocks.append(('chiral F',rep,fermions[rep]-paired))
            if fermions[dual]>paired:blocks.append(('chiral F',dual,fermions[dual]-paired))
            remaining.discard(rep);remaining.discard(dual)
    return blocks


def analyze(source):
    raw=Path(source).read_bytes();data=json.loads(raw)
    entries=[e for e in data['entries'] if sorted((a['family'],a['rank']) for a in e['specification']['gauge_factors'])
             ==[('A',1),('A',2),('U1',1)]]
    reference=json.loads((ROOT/'atlas/reference_spectra.json').read_text())
    sm=inventory(reference['R_SM']['specification'])
    mssm=inventory(reference['R_MSSM']['specification'])
    categories=Counter();scalar_matrix=Counter();species_matrix=Counter();patterns=Counter()
    s_presence=Counter();f_presence=Counter();single_s=Counter();single_f=Counter()
    scalar_shapes=defaultdict(list);fermion_shapes=defaultdict(list)
    mixed=defaultdict(list)
    rows_out=[];detailed=[];ordinary=[];copyfree=defaultdict(list);chargefree=defaultdict(list)
    numerical_copyfree=defaultdict(list)
    for e in entries:
        spec=e['specification'];rows,scale,flip=align(spec,sm);has_sm=contains(rows,sm)
        dimensions={f['lorentz']['dimension'] for f in spec['matter']}
        types={spin(f) for f in spec['matter']}
        extra=rows-sm if has_sm else Counter()
        S=Counter({(c,w,q):n for (s,c,w,q),n in extra.items() if s=='S'})
        F=Counter({(c,w,q):n for (s,c,w,q),n in extra.items() if s=='F'})
        ns=sum(S.values());nf=sum(F.values());blocks=fermion_blocks(extra)
        if dimensions!={4}:category='Higher-dimensional'
        elif types-{'S','F'}:category='4D other Lorentz representations'
        elif not has_sm:category='No matched full SM baseline'
        elif ns and nf:category='Scalars and fermions'
        elif ns:category='Scalars only'
        elif nf:category='Fermions only'
        else:category='SM only'
        categories[category]+=1
        is_ordinary=has_sm and dimensions=={4} and not types-{'S','F'}
        record={'id':e['id'],'name':e['name'],'category':category,'charge_family':bool(spec.get('parameters')),
                'scalar_copies':ns if has_sm else '', 'Weyl_fermion_copies':nf if has_sm else '',
                'scalar_representation_types':len(S) if has_sm else '',
                'fermion_types_conjugates_grouped':len(blocks) if has_sm else '',
                'full_MSSM_contained':contains(rows,mssm),
                'scalar_additions':'; '.join(str(n)+' x S '+gauge_text(k) for k,n in sorted(S.items(),key=lambda x:str(x[0]))),
                'fermion_additions':'; '.join(str(n)+' x '+kind+' '+gauge_text(k) for kind,k,n in blocks),
                'url':'https://davibc.com/bsm-atlas/#entry/'+e['id']}
        rows_out.append(record)
        if not is_ordinary:continue
        ordinary.append(record)
        scalar_matrix[ns,nf]+=1;species_matrix[len(S),len(blocks)]+=1
        for k in S:s_presence[gauge_text(k)]+=1
        for kind,k,n in blocks:f_presence[kind+' '+gauge_text(k)]+=1
        pattern=' + '.join(['S '+gauge_text(k) for k in sorted(S,key=str)]
                           +[kind+' '+gauge_text(k) for kind,k,n in blocks])
        patterns[pattern]+=1
        signature=(tuple(sorted(map(str,S))),tuple(sorted((kind,str(rep)) for kind,rep,n in blocks)))
        copyfree[signature].append(e['id'])
        if not spec.get('parameters'):
            numerical_copyfree[tuple(sorted(map(str,extra)))].append(e['id'])
        # Ignore numerical hypercharge values but retain gauge dimensions,
        # exact non-Abelian weights, field type, and copy counts.
        coarse=Counter()
        for (s,c,w,q),n in extra.items():
            c=min(c,c[::-1]);coarse[s,c,w]+=n
        chargefree[tuple(sorted(coarse.items()))].append(e['id'])
        if not F and len(S)==1:
            (rep,n),=S.items();single_s[gauge_text(rep)]+=1
            c,w,q=rep;scalar_shapes[c,w].append({'Y':str(q/6) if isinstance(q,Q) else str(q),
                'copies':n,'id':e['id'],'numeric':isinstance(q,Q)})
        if not S and len(blocks)==1:
            kind,rep,n=blocks[0];single_f[kind+' '+gauge_text(rep)]+=1
            c,w,q=rep;fermion_shapes[kind,c,w].append({'Y':str(q/6) if isinstance(q,Q) else str(q),
                'copies':n,'id':e['id'],'numeric':isinstance(q,Q)})
        if len(S)==1 and len(blocks)==1:
            (sr,sn),=S.items();fk,fr,fn=blocks[0]
            mixed[gauge_text(sr),fk,gauge_text(fr)].append({'scalar_copies':sn,'fermion_copies':fn,'id':e['id']})
        detailed.append({'entry':record,'S':S,'F':F,'blocks':blocks,'extra':extra})
    assert sum(categories.values())==len(entries)
    def detail_counter(predicate,key):return Counter(key(x) for x in detailed if predicate(x))
    minimal=Counter()
    for x in detailed:
        S=x['S'];blocks=x['blocks'];ns=sum(S.values())
        if len(S)==1 and ns==1 and not blocks:minimal['Exactly one scalar module, no extra fermions']+=1
        if not S and len(blocks)==1 and blocks[0][2]==1:
            minimal['Exactly one '+blocks[0][0]+', no extra scalars']+=1
        if len(S)==1 and ns==1 and len(blocks)==1 and blocks[0][2]==1:
            minimal['Exactly one scalar module + one '+blocks[0][0]]+=1
    result={'source':str(source),'source_sha256':sha256(raw).hexdigest(),'entries':len(entries),
        'categories':dict(categories),'ordinary_entries':len(ordinary),
        'ordinary_numerical':sum(not r['charge_family'] for r in ordinary),
        'ordinary_symbolic':sum(r['charge_family'] for r in ordinary),
        'scalar_Weyl_copy_matrix':[{'S':s,'F':f,'entries':n} for (s,f),n in sorted(scalar_matrix.items())],
        'representation_type_matrix':[{'S_types':s,'F_types':f,'entries':n} for (s,f),n in sorted(species_matrix.items())],
        'minimal_additions':dict(minimal),
        'scalar_presence':dict(s_presence.most_common()),'fermion_presence':dict(f_presence.most_common()),
        'single_scalar_representation_only':dict(single_s.most_common()),
        'single_fermion_representation_only':dict(single_f.most_common()),
        'common_combinations_ignoring_copies':dict(patterns.most_common()),
        'distinct_field_block_sets_ignoring_copies_and_symbolic_domains':len(copyfree),
        'distinct_numerical_representation_sets_ignoring_copies':len(numerical_copyfree),
        'coarse_patterns_ignoring_charges_domains_and_colour_orientation':len(chargefree),
        'one_scalar_and_one_fermion_type':[{'scalar':s,'fermion_kind':fk,'fermion':f,
             'entries':len(v),'multiplicity_pairs':sorted(set((r['scalar_copies'],r['fermion_copies']) for r in v)),
             'members':v} for (s,fk,f),v in sorted(mixed.items(),key=lambda item:-len(item[1]))],
        'largest_copy_families':[{'ids':v,'entries':len(v)} for v in sorted(copyfree.values(),key=len,reverse=True)[:20]],
        'scalar_single_type_shapes':[{'colour_dynkin':list(c),'weak_dynkin':list(w),
            'entries':len(v),'fixed_charge_choices':sorted({r['Y'] for r in v if r['numeric']},key=Q),
            'multiplicities':sorted({r['copies'] for r in v}),'members':v}
            for (c,w),v in sorted(scalar_shapes.items(),key=lambda item:-len(item[1]))],
        'fermion_single_type_shapes':[{'kind':kind,'colour_dynkin':list(c),'weak_dynkin':list(w),
            'entries':len(v),'fixed_charge_choices':sorted({r['Y'] for r in v if r['numeric']},key=Q),
            'multiplicities':sorted({r['copies'] for r in v}),'members':v}
            for (kind,c,w),v in sorted(fermion_shapes.items(),key=lambda item:-len(item[1]))]}
    # Frequently useful exact subsets, not inferred mechanism labels.
    result['extra_summary']={
        'MSSM_containing_ordinary':sum(x['entry']['full_MSSM_contained'] for x in detailed),
        'only_gauge_singlets':sum(bool(x['extra']) and all(c==(0,0) and w==(0,) and q==0 for s,c,w,q in x['extra']) for x in detailed),
        'one_scalar_type_any_copies_only':sum(len(x['S'])==1 and not x['F'] for x in detailed),
        'one_fermion_type_any_copies_only':sum(not x['S'] and len(x['blocks'])==1 for x in detailed),
        'one_scalar_type_and_one_fermion_type_any_copies':sum(len(x['S'])==1 and len(x['blocks'])==1 for x in detailed)}
    return result,rows_out


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=ROOT/'atlas/catalogue.json')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();result,rows=analyze(args.source)
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    with (args.output/'entries.csv').open('w') as handle:
        writer=csv.DictWriter(handle,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    print(json.dumps({k:result[k] for k in ('entries','ordinary_entries','ordinary_numerical','ordinary_symbolic','categories','minimal_additions','extra_summary','distinct_numerical_representation_sets_ignoring_copies')},indent=2))


if __name__=='__main__':main()
