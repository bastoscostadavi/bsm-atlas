"""Exact stabilizer pruning for otherwise intractable factor/sign orbits."""
from collections import defaultdict
from copy import deepcopy
from math import factorial
import json
from .scalar_conventions import orient_reps


def _signature(factors, fields, swap=None, flip=None, tags=None):
    merged=defaultdict(int)
    for index,field in enumerate(fields):
        reps={factor['id']:deepcopy(field['gauge_representations'][
            swap.get(factor['id'],factor['id']) if swap else factor['id']]) for factor in factors}
        if flip is not None:
            reps[flip]['charge']=str(-int(reps[flip]['charge']))
        if field['reality']=='real_module':
            reps=orient_reps(reps,factors)
        content={'lorentz':field['lorentz'],'reality':field['reality'],
            'gauge':[reps[factor['id']] for factor in factors]}
        if tags is not None:
            row=tags['rows'][index]
            content['assumed_whole']=row['whole']
            content['assumed_cells']=[(swap.get(f['id'],f['id']) if swap else f['id']) in row['cells'] for f in factors]
        key=json.dumps(content,sort_keys=True,separators=(',',':'))
        merged[key]+=field['copies']
    factor_flags=tuple((swap.get(f['id'],f['id']) if swap else f['id']) in tags['factors'] for f in factors) if tags is not None else ()
    return factor_flags,tuple(sorted(merged.items()))


def stabilizer_plan(factors,fields,groups,tags=None):
    """Prune only generator actions proven to fix the entire exact inventory."""
    original=_signature(factors,fields,tags=tags)
    plans=[];bound=1
    for group in groups:
        parent=list(range(len(group)))
        def find(i):
            while parent[i]!=i:i=parent[i]
            return i
        for i in range(len(group)):
            for j in range(i):
                left,right=group[i]['id'],group[j]['id']
                if _signature(factors,fields,swap={left:right,right:left},tags=tags)==original:
                    parent[find(i)]=find(j)
        blocks=defaultdict(list)
        for i,factor in enumerate(group):blocks[find(i)].append(factor)
        blocks=list(blocks.values());plans.append(blocks)
        bound*=factorial(len(group))
        for block in blocks:bound//=factorial(len(block))
    abelian=[factor for factor in factors if factor['family']=='U1']
    sign_choices={factor['id']:((1,) if _signature(factors,fields,flip=factor['id'],tags=tags)==original else (-1,1)) for factor in abelian}
    for choices in sign_choices.values():bound*=len(choices)
    return plans,sign_choices,bound


def representative_orders(blocks):
    """Coset representatives: preserve the relative order within each block."""
    size=sum(map(len,blocks));positions=[0]*len(blocks)
    def visit(prefix):
        if len(prefix)==size:
            yield tuple(prefix);return
        for i,block in enumerate(blocks):
            if positions[i]<len(block):
                factor=block[positions[i]];positions[i]+=1
                yield from visit([*prefix,factor])
                positions[i]-=1
    yield from visit([])
