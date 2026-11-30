"""Bounded lossless input shorthand; expanded inventories use normal validation.

No source facts are inferred here. Omitted representation cells explicitly mean
singlet/zero in this input language. Chiral components and reference templates
only expand source-selected field definitions; the caller must validate evidence
and assumed_parts against the fully expanded coordinates.
"""
from copy import deepcopy

VERSION = 'inventory-components-1'
MAX_ROWS = 1024
MAX_RANK = 4096
MAX_CELLS = 262144


def keys(value, required, optional=()):
    if not isinstance(value, dict) or set(value)-set(required)-set(optional) or set(required)-set(value):
        raise ValueError('Invalid inventory recipe keys')


def expand(spec, references):
    if not isinstance(spec, dict) or spec.get('inventory_recipe') != VERSION:
        return deepcopy(spec)
    keys(spec, {'inventory_recipe','gauge_factors','reference_sectors','chiral_superfields','matter'}, {'parameters','constraints'})
    factors = deepcopy(spec['gauge_factors'])
    if not isinstance(factors,list) or not factors or len(factors)>16:
        raise ValueError('Recipe needs one to sixteen gauge factors')
    by_id={}
    for factor in factors:
        keys(factor,{'id','family','rank'})
        if (not isinstance(factor['id'],str) or not factor['id'] or factor['id'] in by_id
                or type(factor['rank']) is not int or not 1<=factor['rank']<=MAX_RANK
                or factor['family'] not in ('A','B','C','D','E','F','G','U1')
                or factor['family']=='U1' and factor['rank']!=1):
            raise ValueError('Invalid recipe gauge factor')
        by_id[factor['id']]=factor
    for key in ['reference_sectors','chiral_superfields','matter']:
        if not isinstance(spec[key],list) or len(spec[key])>MAX_ROWS:
            raise ValueError('Recipe component list exceeds bound')
    result={'schema_version':'field-content-3' if 'parameters' in spec else 'field-content-2',
            'inventory_complete':True,'gauge_factors':factors,'matter':[]}
    if 'constraints' in spec and 'parameters' not in spec:raise ValueError('Constraints need explicit parameters')
    if 'parameters' in spec:
        result['parameters']=deepcopy(spec['parameters']);result['constraints']=deepcopy(spec.get('constraints',[]))
    def reps(values):
        if not isinstance(values,dict) or set(values)-set(by_id):raise ValueError('Unknown representation factor')
        output={}
        for key,factor in by_id.items():
            value=deepcopy(values.get(key,{'charge':'0'} if factor['family']=='U1' else {'dynkin_sparse':[]}))
            if factor['family']!='U1' and isinstance(value,dict) and 'dynkin_sparse' in value:
                keys(value,{'dynkin_sparse'});sparse=value['dynkin_sparse']
                if not isinstance(sparse,list) or len(sparse)>factor['rank']:raise ValueError('Invalid sparse Dynkin labels')
                weight=[0]*factor['rank'];seen=set()
                for pair in sparse:
                    if (not isinstance(pair,list) or len(pair)!=2 or any(type(x) is not int for x in pair)
                            or not 1<=pair[0]<=factor['rank'] or pair[0] in seen or pair[1]<1):raise ValueError('Invalid sparse Dynkin position/coefficient')
                    seen.add(pair[0]);weight[pair[0]-1]=pair[1]
                value={'dynkin':weight}
            output[key]=value
        return output
    def append(row):
        if len(result['matter'])>=MAX_ROWS or (len(result['matter'])+1)*sum(f['rank'] for f in factors)>MAX_CELLS:
            raise ValueError('Expanded recipe exceeds bounds')
        row=deepcopy(row);row['gauge_representations']=reps(row['gauge_representations']);result['matter'].append(row)
    for sector in spec['reference_sectors']:
        keys(sector,{'spectrum','factor_map','generations'})
        name=sector['spectrum'];mapping=sector['factor_map'];generations=sector['generations']
        if name not in ('R_SM','R_MSSM') or type(generations) is not int or not 1<=generations<=100:
            raise ValueError('Invalid source-selected reference generations')
        reference=references[name]['specification']
        if (not isinstance(mapping,dict) or set(mapping)!={f['id'] for f in reference['gauge_factors']}
                or len(set(mapping.values()))!=len(mapping)):
            raise ValueError('Reference requires an injective complete factor map')
        for factor in reference['gauge_factors']:
            target=by_id.get(mapping[factor['id']])
            if target is None or (target['family'],target['rank'])!=(factor['family'],factor['rank']):
                raise ValueError('Reference factor type/rank mismatch')
        for row in reference['matter']:
            row=deepcopy(row)
            # In the supplied templates precisely the generation-bearing rows
            # have three copies; Higgs and adjoint rows have one.
            if row['copies']==3:row['copies']=generations
            row['gauge_representations']={mapping[k]:v for k,v in row['gauge_representations'].items()}
            append(row)
    for chiral in spec['chiral_superfields']:
        keys(chiral,{'copies','gauge_representations'})
        if type(chiral['copies']) is not int or chiral['copies']<1:raise ValueError('Invalid chiral copy count')
        for spins,reality in [([['1/2','0']],'none'),([['0','0']],'complex')]:
            append({'lorentz':{'dimension':4,'scheme':'jL_jR','irreps':spins},'reality':reality,
                    'copies':chiral['copies'],'gauge_representations':chiral['gauge_representations']})
    for row in spec['matter']:
        keys(row,{'lorentz','reality','copies','gauge_representations'});append(row)
    return result
