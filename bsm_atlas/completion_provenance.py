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
SOURCE_BASES = 'source-bases-1'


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
    if parts.get('coordinates') == SOURCE_BASES:
        # Wrapped assessments are nonempty and independently require completion.
        return False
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
    bound = fingerprint or identity(spec)['fingerprint']
    if isinstance(parts,dict) and parts.get('coordinates') == SOURCE_BASES:
        from .abelian_basis import match
        from .catalogue import normalize_in_source_basis
        object_keys(parts, {'coordinates','fingerprint','assessments'})
        if parts['fingerprint'] != bound:
            raise IncompleteContent('Source-basis assessments belong to a different retained inventory')
        if not isinstance(parts['assessments'],list) or not parts['assessments']:
            raise IncompleteContent('Source-basis assessments require at least one assessment')
        basis_keys = []
        for assessment in parts['assessments']:
            object_keys(assessment, {KEY}, {'specification'})
            flags = assessment[KEY]
            if not isinstance(flags,dict) or flags.get('coordinates') != COORDINATES:
                raise IncompleteContent('Each source-basis assessment requires canonical-1 flags')
            basis = assessment.get('specification',spec)
            basis_key = bound
            if 'specification' in assessment:
                if not isinstance(basis,dict) or normalize_in_source_basis(basis) != basis:
                    raise IncompleteContent('Source-basis assessment requires a normalized source specification')
                basis_key = identity(basis)['fingerprint']
                if basis_key == bound or match(basis,spec) is None:
                    raise IncompleteContent('Source-basis inventory must be a distinct equivalent representative')
            validate_assumptions({KEY:flags},basis,basis_key)
            if is_empty(flags):
                raise IncompleteContent('Record a complete assessment directly on the retained inventory')
            basis_keys.append(basis_key)
        if basis_keys != sorted(set(basis_keys)) or basis_keys == [bound]:
            raise IncompleteContent('Store distinct source-basis assessments in fingerprint order')
        return
    object_keys(parts,{'coordinates','fingerprint','gauge_factors','matter','representations'})
    if parts['coordinates']!=COORDINATES:raise IncompleteContent('Stored assumed parts require canonical-1 coordinates')
    if parts['fingerprint'] != bound:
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
    if not references:
        return None
    return all(KEY in ref and not is_empty(ref[KEY]) for ref in references)


def with_completion_defaults(entry):
    """Make the no-assumption convention explicit on a completed catalogue entry.

    Apply only after merging sources. An incoming duplicate that omits flags
    must not clear assumptions already recorded for the same paper.
    """
    result = entry.copy()
    if any(KEY not in ref for ref in entry['references']):
        from .catalogue import identity
        fingerprint = identity(entry['specification'])['fingerprint']
        result['references'] = [
            ref if KEY in ref else {**ref, KEY: empty(fingerprint)}
            for ref in entry['references']
        ]
    refresh_flag(result)
    return result


def refresh_flag(entry):
    value=inferred_flag(entry)
    if value is None:entry.pop(FLAG,None)
    else:entry[FLAG]=value


def validate_flag(entry):
    if FLAG not in entry:return
    if type(entry[FLAG]) is not bool or inferred_flag(entry) is None or entry[FLAG]!=inferred_flag(entry):
        raise IncompleteContent('completion_assumed must agree with the paper references')


def _intersect_flags(a,b):
    """Keep source witnesses for each part of the same coordinate inventory."""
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
    return merged


def _assessments(parts):
    if parts['coordinates'] == SOURCE_BASES:
        return parts['assessments']
    return [{KEY:parts}]


def _combine_assessments(items, fingerprint):
    """Intersect within each coordinate system and retain distinct assessments across bases."""
    bases = {}
    for item in items:
        flags = item[KEY]
        basis_key = flags['fingerprint']
        if basis_key in bases:
            flags = _intersect_flags(bases[basis_key][KEY],flags)
            bases[basis_key][KEY] = flags
        else:
            bases[basis_key] = deepcopy(item)
        if is_empty(flags):
            return empty(fingerprint)
    if set(bases) == {fingerprint}:
        return bases[fingerprint][KEY]
    return {'coordinates':SOURCE_BASES, 'fingerprint':fingerprint,
            'assessments':[bases[key] for key in sorted(bases)]}


def retain_source_assessments(parts, source, target_fingerprint):
    """Preserve individual source charge cells through a mixed-generator transformation."""
    assessments = []
    for item in _assessments(parts):
        flags = item[KEY]
        assessment = {KEY:flags}
        if flags['fingerprint'] != target_fingerprint:
            assessment['specification'] = item.get('specification',source)
        assessments.append(assessment)
    return _combine_assessments(assessments,target_fingerprint)


def merge_assumptions(target,incoming):
    """Keep same-paper flags in the coordinates where their meaning is defined."""
    if KEY not in incoming:return
    if KEY not in target:target[KEY]=deepcopy(incoming[KEY]);return
    a,b=target[KEY],incoming[KEY]
    if a['fingerprint']!=b['fingerprint']:raise IncompleteContent('Cannot merge flags from different mathematical inventories')
    target[KEY] = _combine_assessments([*_assessments(a),*_assessments(b)],a['fingerprint'])


def display(entry):
    """Index each paper's flags into the field table for its own charge basis."""
    parts = [ref[KEY] for ref in entry['references'] if KEY in ref and not is_empty(ref[KEY])]
    if not parts:
        return None
    from .catalogue import identity
    canonical=entry.get('identity',{}).get('canonical') or json.loads(identity(entry['specification'])['canonical_json'])
    result = _display_canonical(canonical)
    source_bases = {}
    for assessment in parts:
        for item in assessment.get('assessments', []):
            fingerprint = item['assumed_parts']['fingerprint']
            if 'specification' in item and fingerprint not in source_bases:
                source_identity = identity(item['specification'])
                source_bases[fingerprint] = _display_canonical(json.loads(source_identity['canonical_json']))
    if source_bases:
        result['sourceBases'] = source_bases
    return result


def _display_canonical(canonical):
    from .catalogue_identity import orient_charge_columns
    from .presentation import matrix
    factors=[{**factor,'id':'factor'+str(i+1)} for i,factor in enumerate(canonical['gauge_factors'])]
    spec={'schema_version':canonical['schema_version'],'inventory_complete':True,'gauge_factors':factors,'matter':[]}
    if spec['schema_version']=='field-content-3':spec.update(parameters=canonical['parameters'],constraints=canonical['constraints'])
    result={'factors':matrix(spec)['factors'],'rows':[]}
    for source in canonical['matter']:
        row={key:deepcopy(source[key]) for key in ('lorentz','reality','copies')}
        row['gauge_representations']={a['id']:deepcopy(rep) for a,rep in zip(factors,source['gauge'])}
        spec['matter'].append(row)
    if spec['schema_version'] == 'field-content-2':
        orient_charge_columns(spec)
    for row in spec['matter']:
        one=matrix({**spec,'matter':[row]});assert len(one['rows'])==1
        shown=one['rows'][0]
        shown['sourceCopies']=row['copies'];result['rows'].append(shown)
    return result
