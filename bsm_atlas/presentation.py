"""Readable matrices derived from exact specifications, never intake inference."""
from copy import deepcopy
from fractions import Fraction
import json
from .scalar_conventions import is_scalar, orient_reps, uniform_scalar
from .field_conventions import irrep_dimension, irrep_dimension_label, young_rows
from .json_memo import memoized_specification


def algebra_label(family,rank):
    return {'A':f'su({rank+1})','B':f'so({2*rank+1})','C':f'sp_rank({rank})','D':f'so({2*rank})','U1':'u(1)'}.get(family,family.lower()+str(rank))


def simple_algebra_dimension(family,rank):
    """Dimension of a validated simple Cartan type, not a matter irrep."""
    if family=='A':return rank*(rank+2)
    if family in {'B','C'}:return rank*(2*rank+1)
    if family=='D':return rank*(2*rank-1)
    return {('E',6):78,('E',7):133,('E',8):248,('F',4):52,('G',2):14}[(family,rank)]


def factors(spec):
    return [{'key':a['id'],'id':'u1' if a['family']=='U1' else a['family']+str(a['rank']),
             'type':a['family'],'rank':a['rank'],'label':algebra_label(a['family'],a['rank']),
             'role':a['id']} for a in spec['gauge_factors']]


def gauge_components(reps, columns, symbolic):
    components=[]
    for a in columns:
        r=reps[a['key']]
        c={'factorKey':a['key'],'factor':a['label'],'role':a['role']}
        if a['type']=='U1':
            c.update(value=r['charge'],dynkin=None,youngRows=None)
            if symbolic:c['chargeExpression']=r['charge']
        else:
            c.update(value=irrep_dimension_label(a,r['dynkin']),dynkin=r['dynkin'],
                     dimension=irrep_dimension(a,r['dynkin']),youngRows=young_rows(a,r['dynkin']))
        components.append(c)
    return components


def order_matter_rows(rows, columns):
    """Sort by copies, then by absolute U(1) charges in column order."""
    abelian = [index for index, factor in enumerate(columns) if factor['type'] == 'U1']

    def charge_key(value):
        try:
            return (0, abs(Fraction(value)))
        except ValueError:
            return (1, 0)  # Symbolic charges have no fixed magnitude.

    def key(row):
        return (row['copies'], tuple(charge_key(row['components'][i]['value']) for i in abelian))

    return sorted(rows, key=key)


@memoized_specification()
def matrix(spec):
    columns=factors(spec); rows={}; symbolic=spec['schema_version']=='field-content-3'
    for source in spec['matter']:
        f=uniform_scalar(source,spec['gauge_factors'],spec['parameters'],spec.get('constraints', [])) if symbolic and is_scalar(source['lorentz']) else source
        l=f['lorentz']; d=l['dimension']; w=l['irreps']
        component='S' if is_scalar(l) else 'F' if d==4 and w==[['1/2','0']] else 'matter'
        label=' ⊕ '.join('('+', '.join(x)+')' for x in w) if d==4 else ' ⊕ '.join('['+','.join(map(str,x))+']' for x in w)
        components=gauge_components(f['gauge_representations'],columns,symbolic)
        lorentz = {'component':component,'reality':f['reality'],'scheme':l['scheme'],'irreps':w,
                   'label':label,'spacetime':{'dimension':str(d),'algebra':f'so(1,{d-1})'}}
        reps = f['gauge_representations']
        if not symbolic and f['reality'] == 'real_module':
            reps = orient_reps(reps, spec['gauge_factors'])
        key = json.dumps([lorentz, reps], sort_keys=True)
        if key in rows:
            rows[key]['copies'] += f['copies']
        else:
            rows[key] = {'copies': f['copies'], 'components': components, 'lorentz': lorentz}
    numerical_multi_u1 = not symbolic and sum(column['type'] == 'U1' for column in columns) > 1
    # The numerical generator basis is defined in specification order.
    ordered_rows = list(rows.values()) if numerical_multi_u1 else order_matter_rows(rows.values(), columns)
    return {'factors':columns,'rows':ordered_rows,'parameters':spec.get('parameters',{}),'constraints':spec.get('constraints',[])}


def standardize_abelian_display(spec, regime):
    """Display numerical charges in the standard basis without changing the specification."""
    positions = [i for i, factor in enumerate(spec['gauge_factors']) if factor['family'] == 'U1']
    if len(positions) < 2 or spec['schema_version'] != 'field-content-2':
        return
    from .abelian_basis import charge_presentation
    basis = charge_presentation(spec)
    roles = {position: str(number) for number, position in enumerate(positions, 1)}
    for position, role in roles.items():
        regime['factors'][position]['role'] = role
    for row in regime['rows']:
        components = row['components']
        charges = basis.apply(components[i]['value'] for i in positions)
        for position, charge in zip(positions, charges):
            components[position].update(value=charge, role=roles[position])
    regime['abelianBasis'] = basis.metadata()


def compact_baseline(regime,templates,*,include_mssm=True):
    """A display shortcut only when a complete reference is literally present."""
    fs=regime['factors']
    expected=['A2','A1','u1']
    if len(fs)!=3:return
    positions=[]
    for identifier in expected:
        matches=[i for i,a in enumerate(fs) if a['id']==identifier]
        if len(matches)!=1:return
        positions.append(matches[0])
    def key(row,order):
        l=row['lorentz']
        return json.dumps([l['spacetime']['dimension'],l['scheme'],l['irreps'],l['reality'],
            [row['components'][i]['dynkin'] if row['components'][i]['dynkin'] is not None else row['components'][i]['value'] for i in order]])
    codes=['R_SM','F_SM']
    scalars=[row for row in regime['rows'] if row['lorentz']['component']=='S']
    # Keep all Higgs doublets together rather than hide one in R_SM.
    if len(scalars)==1 and scalars[0]['copies']>1 and key(scalars[0],positions)==key(templates['H_SM']['rows'][0],[0,1,2]):
        codes.reverse()
    if include_mssm:codes.insert(0,'R_MSSM')
    for code in codes:
        remaining=deepcopy(regime['rows'])
        for reference in templates[code]['rows']:
            match=next((row for row in remaining if key(row,positions)==key(reference,[0,1,2]) and row['copies']>=reference['copies']),None)
            if match is None:break
            match['copies']-=reference['copies']
        else:
            regime['baseline']=code
            regime['additionalRows']=order_matter_rows(
                (row for row in remaining if row['copies']), fs)
            return
