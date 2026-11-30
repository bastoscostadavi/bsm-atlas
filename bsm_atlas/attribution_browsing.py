"""Import a completed browsing research finding, without another model review."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import re

from .attribution_research import exact_quote, utc
from .attribution_review import (BROWSING_PROTOCOL, MODEL, digest, route,
                                 source_provenance, validate_response)
from .catalogue import identity


def component_metadata(proposal, source):
    """Recognize a named chapter only from its retained heading and byline.

    A report title is not a chapter title, and report contributors are not
    automatically the chapter authors. No fuzzy name matching is used here.
    """
    path, expected = source.get('local_text_path'), source.get('text_sha256')
    if not path or not expected:
        return None
    raw = Path(path).read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError('Retained primary text hash mismatch')
    text = raw.decode('utf-8')
    heading = re.compile(r'\\(?:chapter|section|subsection)\s*\{'+re.escape(proposal['title'])+r'\}')
    matches = list(heading.finditer(text))
    if len(matches) != 1:
        return None
    match = matches[0]
    byline = re.match(r'\s*(?:\\label\s*\{[^{}]*\}\s*)*\{\s*\\it\s+([^{}]+)\}',
                      text[match.end():match.end()+2000])
    if not byline:
        return None
    names = [' '.join(name.split()) for name in
             re.split(r'\s*,\s*|\s+and\s+', byline[1].replace('~', ' '))]
    if names != proposal['authors']:
        return None
    return {'container_title': source['title'], 'component_title': proposal['title'],
            'component_heading_line': text[:match.start()].count('\n')+1,
            'author_binding': 'exact retained component heading and immediate byline'}


def recorded_browsing_sources(result):
    """Preserve a single research pass's primary-read attestations honestly.

    A web-read paper need not have a local text copy. Never invent a text hash
    or claim that its quotations received an additional verbatim check. Retain
    the read URL/date separately from the proposal's URL/date and date basis.
    """
    source_map = {s['source_id']:s for s in result['sources']}
    sources = []
    for proposal in result['proposals']:
        source = source_map.get(proposal['source_id'], {})
        if not (source.get('primary') and source.get('access') == 'full_text'
                and source.get('read_scope') in {'complete', 'relevant_sections'}):
            raise ValueError('Proposal lacks recorded primary full-text reading')
        if source.get('authors') != proposal.get('authors'):
            raise ValueError('Proposal author/title differs from its recorded primary source')
        component = None
        if source.get('title') != proposal.get('title'):
            component = component_metadata(proposal, source)
            if component is None:
                raise ValueError('Proposal author/title differs from its recorded primary source')
        metadata = {k:proposal[k] for k in ('title','date','date_precision','date_basis')}
        metadata.update(authors='; '.join(proposal['authors']), metadata_verified=True,
                        metadata_basis='Terra single-pass primary-paper research; no independent verification')
        provenance = {'kind':'browsing_primary_read_attestation',
                      'access_url':source['url'], 'read_scope':source['read_scope'],
                      'sections_checked':source.get('sections_checked', []),
                      'recorded_source_date':source.get('date'),
                      'recorded_source_date_precision':source.get('date_precision'),
                      'quotation_validation':'recorded research excerpt; no additional verbatim check'}
        if component:
            metadata.update(container_title=component['container_title'])
            provenance['component_authorship'] = component
        item = {'source_id':proposal['source_id'], 'url':proposal['url'],
                'complete':True, 'metadata':metadata, 'provenance':provenance}
        path = source.get('local_text_path')
        expected = source.get('text_sha256')
        if path and expected:
            data = Path(path).read_bytes()
            if sha256(data).hexdigest() != expected:
                raise ValueError('Retained primary text hash mismatch')
            item['text_sha256'] = expected
            provenance['text_path'] = path
        sources.append(item)
    return sources


def promoted_saved_record(entry, first_pass, previous, result, *, protocol_text,
                          result_sha256, transport_log=None, receipt_sha256=None):
    """Import an accepted browsing finding without another scientific assessment."""
    from .browsing_research import validate_result
    validate_result(result, {'entry_id':entry['id'], 'fingerprint':first_pass['fingerprint']},
                    transport_log or result.get('browsing_log', []))
    if result['decision'] != 'supported_proposal':
        raise ValueError('Only supported findings create canonical proposer credits')
    fingerprint = identity(entry['specification'])['fingerprint']
    if fingerprint != first_pass['fingerprint'] or fingerprint != result['fingerprint']:
        raise ValueError('Browsing finding does not match the current inventory')
    if (previous or {}).get('browsing_result_sha256') == result_sha256:
        return deepcopy(previous)
    provenance = recorded_browsing_sources(result)
    record = {'entry_id':entry['id'], 'fingerprint':fingerprint,
              'luna_sha256':digest(first_pass), 'initial_source_sha256':digest(provenance),
              'source_sha256':digest(provenance), 'sources':provenance,
              'method_sha256':digest({'protocol':BROWSING_PROTOCOL,
                  'instructions_sha256':sha256(protocol_text.encode()).hexdigest(),
                  'model':MODEL, 'independent_verification':False,
                  'import_policy':'recorded-primary-read-attestations-1'}),
              'protocol':BROWSING_PROTOCOL, 'model':MODEL, 'route':route(first_pass),
              'reviewed_at':result['completed_at'], 'imported_at':utc(),
              'independent_verification':False, 'browsing_result_sha256':result_sha256,
              'browsing_sources':deepcopy(result['sources']),
              'remaining_leads':deepcopy(result.get('remaining_leads', [])),
              'inventory_match':deepcopy(result['inventory_match']),
              'browsing_log':deepcopy(result['browsing_log']),
              'decision':'corrected', 'proposals':deepcopy(result['proposals']),
              'evidence':[], 'followups':[],
              'notes':result['priority_explanation']}
    if transport_log: record['transport_browsing_log'] = deepcopy(transport_log)
    if receipt_sha256: record['browsing_receipt_sha256'] = receipt_sha256
    for key in ('citation_chain','terminal_reason','model_scope','known_prior_comparisons'):
        if key in result:record[key]=deepcopy(result[key])
    if previous: record['history'] = [deepcopy(previous)]
    return record



def uncredited_saved_record(entry, first_pass, previous, result, *, protocol_text,
                             result_sha256, transport_log=None, receipt_sha256=None):
    """Publish a continued investigation without assigning or clearing authors."""
    from .authorship import credited_proposal
    from .browsing_research import validate_result
    validate_result(result, {'entry_id':entry['id'], 'fingerprint':first_pass['fingerprint']},
                    transport_log or result.get('browsing_log', []))
    if result['decision'] == 'supported_proposal' or result.get('proposals'):
        raise ValueError('Uncredited research cannot carry proposer credits')
    if credited_proposal(first_pass, previous):
        raise ValueError('Uncredited research cannot replace an existing proposer credit')
    fingerprint = identity(entry['specification'])['fingerprint']
    if fingerprint != first_pass['fingerprint'] or fingerprint != result['fingerprint']:
        raise ValueError('Browsing finding does not match the current inventory')
    if (previous or {}).get('browsing_result_sha256') == result_sha256:
        return deepcopy(previous)
    provenance, retention_gaps = [], []
    for source in result['sources']:
        item = {'source_id':source['source_id'], 'url':source['url'],
                'complete':source.get('access') == 'full_text' and source.get('read_scope') in {'complete','relevant_sections'},
                'metadata':{k:deepcopy(source.get(k)) for k in ('title','authors','date','date_precision')},
                'provenance':{'kind':'browsing_research_access_record',
                    'access':source.get('access'), 'read_scope':source.get('read_scope'),
                    'sections_checked':deepcopy(source.get('sections_checked', []))}}
        path, expected = source.get('local_text_path'), source.get('text_sha256')
        if path and expected:
            # A broken retained copy is itself an evidence gap. Preserve that
            # gap for uncredited research, without inventing a valid text hash
            # or weakening the stricter supported-proposal importer.
            try:
                raw = Path(path).read_bytes()
            except OSError:
                issue = 'Declared retained text is unavailable'
            else:
                issue = None if sha256(raw).hexdigest() == expected else 'Declared retained text hash does not match'
            if issue:
                item['complete'] = False
                item['provenance']['retained_text_binding'] = 'unverified'
                retention_gaps.append({'source_id':source['source_id'], 'reason':issue})
            else:
                item['text_sha256'] = expected
                item['provenance']['text_path'] = path
        provenance.append(item)
    record = {'entry_id':entry['id'], 'fingerprint':fingerprint,
              'luna_sha256':digest(first_pass), 'initial_source_sha256':digest(provenance),
              'source_sha256':digest(provenance), 'sources':provenance,
              'method_sha256':digest({'protocol':BROWSING_PROTOCOL,
                  'instructions_sha256':sha256(protocol_text.encode()).hexdigest(),
                  'model':MODEL, 'independent_verification':False,
                  'import_policy':'uncredited-research-update-1'}),
              'protocol':BROWSING_PROTOCOL, 'model':MODEL, 'route':route(first_pass),
              'reviewed_at':result['completed_at'], 'imported_at':utc(),
              'independent_verification':False, 'browsing_result_sha256':result_sha256,
              'browsing_sources':deepcopy(result['sources']),
              'remaining_leads':deepcopy(result.get('remaining_leads', [])),
              'documented_uses':deepcopy(result.get('documented_uses', [])),
              'inventory_match':deepcopy(result['inventory_match']),
              'browsing_log':deepcopy(result['browsing_log']),
              'research_decision':result['decision'],
              'decision':'rejected' if result['decision'] == 'rejected' else 'needs_evidence',
              'proposals':[], 'evidence':[], 'followups':[],
              'notes':result['priority_explanation'], 'research_notes':result.get('notes','')}
    if retention_gaps:record['retained_source_gaps'] = retention_gaps
    if transport_log:record['transport_browsing_log'] = deepcopy(transport_log)
    if receipt_sha256:record['browsing_receipt_sha256'] = receipt_sha256
    for key in ('citation_chain','terminal_reason','model_scope','known_prior_comparisons'):
        if key in result:record[key] = deepcopy(result[key])
    if previous:record['history'] = [deepcopy(previous)]
    return record


def promoted_record(entry, first_pass, previous, result, sources, *, protocol_text,
                    result_sha256, transcriptions=None):
    """Bind an already researched positive to the current inventory and sources.

    Checks here concern data integrity and literal excerpts. They do not perform
    an independent attribution assessment. Transcriptions preserve PDF/TeX math
    spelling; the original model response remains unchanged in the audit trail.
    """
    fingerprint = identity(entry['specification'])['fingerprint']
    if (result.get('schema_version') != 'bsm-atlas-browsing-attribution-result-1'
            or result.get('entry_id') != entry['id']
            or result.get('fingerprint') != fingerprint
            or first_pass.get('fingerprint') != fingerprint):
        raise ValueError('Browsing finding does not match the current entry')
    if result.get('model') != MODEL or result.get('decision') != 'supported_proposal':
        raise ValueError('Only supported Terra browsing proposals can be promoted')
    if result.get('inventory_match', {}).get('matches') is not True:
        raise ValueError('Supported proposal requires a recorded inventory match')
    if (previous or {}).get('browsing_result_sha256') == result_sha256:
        return deepcopy(previous)
    sources = deepcopy(sources)
    source_map = {s['source_id']: s for s in sources}
    response = {'decision':'corrected', 'proposals':deepcopy(result['proposals']),
                'evidence':[], 'followups':[], 'notes':result['priority_explanation']}
    transcript_audit = []
    words = Counter()
    for proposal in response['proposals']:
        source = source_map[proposal['source_id']]
        if isinstance(source['metadata'].get('authors'), list):
            source['metadata']['authors'] = '; '.join(source['metadata']['authors'])
        if proposal.get('date_basis') not in {'submission','publication','version'}:
            raise ValueError('Proposal date must record its basis')
        for evidence in proposal['evidence']:
            original = evidence['quote']
            replacement = (transcriptions or {}).get(original, original)
            evidence['quote'] = exact_quote(replacement, source['text'])
            if replacement != original:
                transcript_audit.append({'original':original,'retained_excerpt':evidence['quote'],
                                         'source_id':source['source_id']})
            words[source['source_id']] += len(evidence['quote'].split())
    if any(n > 24 for n in words.values()):
        raise ValueError('Browsing excerpts exceed 24 words per source')
    validate_response(response, sources)
    provenance = source_provenance(sources)
    record = {'entry_id':entry['id'], 'fingerprint':fingerprint,
              'luna_sha256':digest(first_pass), 'initial_source_sha256':digest(provenance),
              'source_sha256':digest(provenance), 'sources':provenance,
              'method_sha256':digest({'protocol':BROWSING_PROTOCOL,
                  'instructions_sha256':sha256(protocol_text.encode()).hexdigest(),
                  'model':MODEL,'independent_verification':False}),
              'protocol':BROWSING_PROTOCOL, 'model':MODEL, 'route':route(first_pass),
              'reviewed_at':result['completed_at'], 'imported_at':utc(),
              'independent_verification':False, 'browsing_result_sha256':result_sha256,
              'browsing_sources':deepcopy(result['sources']),
              'remaining_leads':deepcopy(result.get('remaining_leads', [])),
              'inventory_match':deepcopy(result['inventory_match']),
              'browsing_log':deepcopy(result['browsing_log']), **response}
    if transcript_audit: record['evidence_transcriptions'] = transcript_audit
    if previous: record['history'] = [deepcopy(previous)]
    return record
