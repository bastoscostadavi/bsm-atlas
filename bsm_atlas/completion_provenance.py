"""Exact assumed gauge/matter parts on paper links, outside model identity.

Workers mark their input factor IDs and zero-based input matter rows. The writer
maps these through the same normalization/identity calculation as the model.
Saved coordinates refer to canonical factors/rows, so a later duplicate can have
other IDs, order, charge units, chirality or row splitting without moving flags.
Counts retain partial assumed copies when equal representation rows aggregate.
"""
from collections import defaultdict
from copy import deepcopy
from fractions import Fraction
import json
from .entry_validation import IncompleteContent, object_keys

KEY = 'assumed_parts'
FLAG = 'completion_assumed'
COORDINATES = 'canonical-1'


def empty(fingerprint):
    return {'coordinates': COORDINATES, 'fingerprint': fingerprint, 'gauge_factors': [], 'matter': [], 'representations': []}


def input_schema():
    integer = {'type':'integer','minimum':0}
    def array(items): return {'type':'array','items':items}
    def obj(properties):
        return {'type':'object','additionalProperties':False,'required':list(properties),'properties':properties}
    return obj({'coordinates':{'type':'string','enum':['specification']},
                'gauge_factors':array({'type':'string'}), 'matter':array(integer),
                'representations':array(obj({'row':integer,'factor':{'type':'string'}}))})


def is_empty(parts):
    return not any(parts[key] for key in ('gauge_factors','matter','representations'))


def _int(value, upper, *, positive=False):
    if type(value) is not int or not (1 if positive else 0) <= value <= upper:
        raise IncompleteContent('Assumed-part index/count is outside the specified inventory')


def _unique(values):
    if len(values) != len(set(values)):
        raise IncompleteContent('Repeated assumed part')


def _input(parts, spec):
    object_keys(parts, {'coordinates','gauge_factors','matter','representations'})
    if parts['coordinates'] != 'specification':
        raise IncompleteContent('Worker flags use coordinates=specification')
    if any(not isinstance(parts[key],list) for key in ('gauge_factors','matter','representations')):
        raise IncompleteContent('Assumed parts must be lists')
    factors={a['id'] for a in spec['gauge_factors']}
    for factor in parts['gauge_factors']:
        if type(factor) is not str or factor not in factors:
            raise IncompleteContent('Assumed gauge factor is not in the specification')
    for row in parts['matter']: _int(row,len(spec['matter'])-1)
    cells=[]
    for cell in parts['representations']:
        object_keys(cell,{'row','factor'});_int(cell['row'],len(spec['matter'])-1)
        if type(cell['factor']) is not str or cell['factor'] not in factors:
            raise IncompleteContent('Assumed representation has an unknown gauge factor')
        if cell['row'] in parts['matter']:
            raise IncompleteContent('An assumed whole row already includes its representation cells')
        cells.append((cell['row'],cell['factor']))
    _unique(parts['gauge_factors']);_unique(parts['matter']);_unique(cells)


def _origins(spec):
    origins=[]
    for index,row in enumerate(spec['matter']):
        l=row['lorentz']
        weights=[[str(Fraction(x)) for x in w] for w in l['irreps']]
        pair=l['dimension']==4 and sorted(weights)==sorted([['1/2','0'],['0','1/2']])
        origins.extend([index]*(2 if pair and row['reality']!='majorana' else 1))
    return origins


def from_specification(spec, parts):
    """Convert input flags, including exact scalar/Weyl copy normalization."""
    from .catalogue import identity
    from .catalogue_identity import _canonicalize_with_trace as numerical_trace
    from .symbolic_identity import _canonicalize_with_trace as symbolic_trace
    from .parameterized_entry import normalize_parameterized, specialize
    _input(parts,spec)
    key=identity(spec)
    if is_empty(parts):
        # Shape is still checked by the entry writer; do not mark old absent
        # metadata as empty/source-complete just because there are no flags.
        return empty(key['fingerprint'])
    target=key['canonical_json'];origins=_origins(spec)
    whole=set(parts['matter']);cells={(c['row'],c['factor']) for c in parts['representations']}
    best=None;answer=None
    def observe(payload,factors,rows,row_keys,ordered_keys):
        nonlocal best,answer
        if payload!=target:return
        if len(rows)!=len(origins):raise IncompleteContent('Provenance normalization trace does not match matter rows')
        positions={key:i for i,key in enumerate(ordered_keys)}
        factor_positions={a['id']:i for i,a in enumerate(factors)}
        assumed_rows=defaultdict(int);assumed_cells=defaultdict(int)
        for i,row in enumerate(rows):
            position=positions[row_keys[i]];source=origins[i]
            if source in whole:assumed_rows[position]+=row['copies']
            else:
                for source_row,factor in cells:
                    if source_row==source:assumed_cells[position,factor_positions[factor]]+=row['copies']
        candidate={'coordinates':COORDINATES,'fingerprint':key['fingerprint'],
                   'gauge_factors':sorted(factor_positions[a] for a in parts['gauge_factors']),
                   'matter':[{'row':row,'copies':count} for row,count in sorted(assumed_rows.items())],
                   'representations':[{'row':row,'factor':factor,'copies':count}
                                      for (row,factor),count in sorted(assumed_cells.items())]}
        encoded=json.dumps(candidate,sort_keys=True,separators=(',',':'))
        # Genuine automorphisms can give several maps onto the same canonical
        # inventory. Minimize the sidecar only among those identical inventories.
        if best is None or encoded<best:best,answer=encoded,candidate
    if spec.get('schema_version')=='field-content-3' and spec.get('parameters'):
        normalized=normalize_parameterized(spec)
        symbolic_trace(json.dumps(normalized,sort_keys=True,separators=(',',':')),observe)
    else:
        tags={'factors':set(parts['gauge_factors']),
              'rows':[{'whole':source in whole,
                       'cells':{factor for row,factor in cells if row==source}} for source in origins]}
        numerical_trace(specialize(spec,{}) if spec.get('schema_version')=='field-content-3' else spec,
                        observe,symmetry_tags=tags)
    if answer is None:raise IncompleteContent('Could not map assumed parts to the exact canonical inventory')
    return answer


def normalize_references(entry, source_spec):
    if not isinstance(entry['references'],list):raise IncompleteContent('References must be a list')
    for reference in entry['references']:
        if not isinstance(reference,dict):raise IncompleteContent('A reference must be an object')
        parts=reference.get(KEY)
        if isinstance(parts,dict) and parts.get('coordinates')=='specification':
            reference[KEY]=from_specification(source_spec,parts)


def validate_assumptions(reference, spec, fingerprint=None):
    if KEY not in reference:return
    from .catalogue import identity
    parts=reference[KEY]
    object_keys(parts,{'coordinates','fingerprint','gauge_factors','matter','representations'})
    if parts['coordinates']!=COORDINATES:raise IncompleteContent('Stored assumed parts require canonical-1 coordinates')
    if parts['fingerprint'] != (fingerprint or identity(spec)['fingerprint']):
        raise IncompleteContent('Assumed parts belong to a different mathematical inventory; reassess the flags')
    if any(not isinstance(parts[key],list) for key in ('gauge_factors','matter','representations')):
        raise IncompleteContent('Assumed parts must be lists')
    if is_empty(parts):return
    canonical=json.loads(identity(spec)['canonical_json']);nf=len(canonical['gauge_factors']);rows=canonical['matter']
    factors=parts['gauge_factors']
    for factor in factors:_int(factor,nf-1)
    whole={};cellkeys=[]
    for row in parts['matter']:
        object_keys(row,{'row','copies'});_int(row['row'],len(rows)-1)
        _int(row['copies'],rows[row['row']]['copies'],positive=True)
        if row['row'] in whole:raise IncompleteContent('Repeated assumed matter row')
        whole[row['row']]=row['copies']
    for cell in parts['representations']:
        object_keys(cell,{'row','factor','copies'});_int(cell['row'],len(rows)-1);_int(cell['factor'],nf-1)
        _int(cell['copies'],rows[cell['row']]['copies']-whole.get(cell['row'],0),positive=True)
        cellkeys.append((cell['row'],cell['factor']))
    _unique(factors);_unique(cellkeys)
    if factors!=sorted(factors) or parts['matter']!=sorted(parts['matter'],key=lambda r:r['row']) or cellkeys!=sorted(cellkeys):
        raise IncompleteContent('Store assumed parts in canonical index order')


def inferred_flag(entry):
    references=entry['references']
    if any(KEY in ref and is_empty(ref[KEY]) for ref in references):return False
    if references and all(KEY in ref for ref in references):return True
    return None


def refresh_flag(entry):
    value=inferred_flag(entry)
    if value is None:entry.pop(FLAG,None)
    else:entry[FLAG]=value


def validate_flag(entry):
    if FLAG not in entry:return
    if type(entry[FLAG]) is not bool or inferred_flag(entry) is None or entry[FLAG]!=inferred_flag(entry):
        raise IncompleteContent('completion_assumed must agree with the assessed paper references')


def merge_assumptions(target,incoming):
    """Keep source witnesses for each part when the same paper is re-extracted."""
    if KEY not in incoming:return
    if KEY not in target:target[KEY]=deepcopy(incoming[KEY]);return
    a,b=target[KEY],incoming[KEY]
    if a['fingerprint']!=b['fingerprint']:raise IncompleteContent('Cannot merge flags from different mathematical inventories')
    merged=empty(a['fingerprint']);merged['gauge_factors']=sorted(set(a['gauge_factors'])&set(b['gauge_factors']))
    ar={r['row']:r['copies'] for r in a['matter']};br={r['row']:r['copies'] for r in b['matter']}
    whole={row:min(ar[row],br[row]) for row in ar.keys()&br.keys()}
    merged['matter']=[{'row':row,'copies':count} for row,count in sorted(whole.items())]
    ac={(r['row'],r['factor']):r['copies'] for r in a['representations']}
    bc={(r['row'],r['factor']):r['copies'] for r in b['representations']}
    # A whole-row assumption includes every cell. Preserve a cell if both
    # assessments still need it, with added whole-row copies counted once.
    keys=set(ac)|set(bc)
    for row,factor in sorted(keys):
        count=min(ar.get(row,0)+ac.get((row,factor),0),br.get(row,0)+bc.get((row,factor),0))-whole.get(row,0)
        if count>0:merged['representations'].append({'row':row,'factor':factor,'copies':count})
    target[KEY]=merged


def display(entry):
    """One-to-one canonical rows for highlighting exact parts in references."""
    if not any(KEY in ref and not is_empty(ref[KEY]) for ref in entry['references']):return None
    from .catalogue import identity
    from .presentation import matrix
    canonical=entry.get('identity',{}).get('canonical') or json.loads(identity(entry['specification'])['canonical_json'])
    factors=[{**factor,'id':'factor'+str(i+1)} for i,factor in enumerate(canonical['gauge_factors'])]
    spec={'schema_version':canonical['schema_version'],'inventory_complete':True,'gauge_factors':factors,'matter':[]}
    if spec['schema_version']=='field-content-3':spec.update(parameters=canonical['parameters'],constraints=canonical['constraints'])
    result={'factors':None,'rows':[]}
    for source in canonical['matter']:
        row={key:deepcopy(source[key]) for key in ('lorentz','reality','copies')}
        row['gauge_representations']={a['id']:deepcopy(rep) for a,rep in zip(factors,source['gauge'])}
        one=matrix({**spec,'matter':[row]});assert len(one['rows'])==1
        result['factors']=one['factors'];shown=one['rows'][0]
        shown['sourceCopies']=source['copies'];result['rows'].append(shown)
    return result
