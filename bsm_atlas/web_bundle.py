"""Content-addressed, bounded static records and prefix search indexes.

The public bootstrap contains catalogue memberships, not field tables, paper
metadata or evidence. The full exports remain useful local research artifacts.
"""
from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
import json
import re
import unicodedata

PAGE_SIZE = 20
SHARD_BYTES = 64 * 1024
EVIDENCE_BYTES = 32 * 1024
VERSION = 'atlas-static-1'


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def normalize(text):
    return ''.join(c for c in unicodedata.normalize('NFD', str(text)).lower()
                   if unicodedata.category(c) != 'Mn')


def tokens(text):
    return set(re.findall(r'[^\W_]+', normalize(text), re.UNICODE))


def route_hash(value):
    result = 2166136261
    for byte in value.encode():
        result = ((result ^ byte) * 16777619) & 0xffffffff
    return f'{result:08x}'


def paper_order(paper):
    if not paper.get('arxiv'):
        value=paper['date'].split('-')
        return int(value[0]), int(value[1]) if len(value)>1 else 0, '', 0, paper['id']
    identifier = paper['arxiv'].split('v')[0]
    legacy = '/' in identifier
    suffix = identifier.split('/')[-1]
    year = int(suffix[:2]); month = int(suffix[2:4])
    year += 1900 if legacy and year >= 91 else 2100 if not legacy and year < 7 else 2000
    return year, month, identifier.split('/')[0] if legacy else '', int(suffix[5:] if not legacy else suffix[4:]), identifier


class Bundle:
    def __init__(self):
        self.files = {}
        self.oversized = []

    def blob(self, value):
        raw = encoded(value)
        name = 'data/blobs/' + sha256(raw).hexdigest() + '.json'
        self.files[name] = raw
        return name

    def shards(self, records):
        routes = {}

        def split(items, prefix=''):
            raw = encoded(items)
            if len(raw) <= SHARD_BYTES or len(items) <= 1 or len(prefix) == 32:
                routes[prefix] = self.blob(items)
                if len(raw) > SHARD_BYTES:
                    self.oversized.append({'bytes': len(raw), 'records': len(items)})
                return
            groups = defaultdict(dict)
            for key, value in items.items():
                groups[f'{int(route_hash(key), 16):032b}'[:len(prefix) + 1]][key] = value
            for key, group in sorted(groups.items()):
                split(group, key)

        split(records)
        return routes


def pages(rows):
    result, current, size = [], [], 2
    for row in rows:
        length = len(encoded(row)) + 1
        if current and (len(current) >= PAGE_SIZE or size + length > EVIDENCE_BYTES):
            result.append(current); current, size = [], 2
        current.append(row); size += length
    if current:
        result.append(current)
    return result


def public_review(record):
    """Project an audit record onto explicitly public fields only."""
    def fields(value, keys):
        return {key: deepcopy(value[key]) for key in keys if key in value}

    def text(value):
        # Diagnostic messages can contain local filenames; omit them entirely.
        return value if isinstance(value, str) and not re.search(r'(?<!:)\/(?:Users|home|private|tmp|var|opt|workspace)\/', value) else None

    def evidence(rows):
        return [fields(row, ('source_id', 'locator', 'quote')) for row in rows if isinstance(row, dict)]

    result = fields(record, ('decision', 'model', 'reviewed_at', 'repaired_at', 'repair_policy', 'protocol', 'fingerprint',
                             'luna_sha256', 'source_sha256', 'initial_source_sha256', 'method_sha256'))
    note = text(record.get('notes'))
    if note: result['notes'] = note
    result['evidence'] = evidence(record.get('evidence', []))
    result['proposals'] = []
    for proposal in record.get('proposals', []):
        item = fields(proposal, ('source_id', 'authors', 'title', 'date', 'date_precision', 'url', 'claim'))
        item['evidence'] = evidence(proposal.get('evidence', []))
        result['proposals'].append(item)
    result['sources'] = []
    for source in record.get('sources', []):
        item = fields(source, ('source_id', 'url', 'complete', 'text_sha256'))
        item['metadata'] = fields(source.get('metadata', {}), ('arxiv', 'title', 'authors', 'date', 'date_precision', 'metadata_verified'))
        result['sources'].append(item)
    result['followups'] = []
    for gap in record.get('followups', []):
        item = {}
        if reason := text(gap.get('reason')): item['reason'] = reason
        for key in ('followup', 'source'):
            if isinstance(gap.get(key), dict):
                item[key] = fields(gap[key], ('source_id', 'citation', 'locator', 'quote', 'url', 'title', 'authors', 'date', 'arxiv'))
        if item: result['followups'].append(item)
    result['history'] = []
    for previous in record.get('history', []):
        item = fields(previous, ('decision', 'model', 'reviewed_at'))
        if note := text(previous.get('notes')): item['notes'] = note
        item['evidence'] = evidence(previous.get('evidence', []))
        result['history'].append(item)
    return result


def map_data(entries, papers):
    """Per-entry values for the Map view, in catalogue entry order.

    The Map draws the full catalogue at once; this keeps it from loading the
    bibliography or field tables. Years use the same arXiv chronology as the
    Papers page; dimensions are the real matter dimensions of browse order.
    """
    from .matter_ordering import matter_dimension
    year = {paper['id']: paper_order(paper)[0] for paper in papers}

    def dimension(entry):
        try:
            return matter_dimension(entry['identity']['canonical'])
        except (KeyError, ValueError):
            return None  # e.g. symbolic families whose scalar counting varies
    return {'schema_version': 'atlas-map-2',
            'firstYears': [min((year[p] for p in entry['paperIds']), default=None) for entry in entries],
            'dimensions': [dimension(entry) for entry in entries]}


def annotation_layers(bundle, annotations, paper_positions):
    """Build navigation records without recalculating scientific catalogue data."""
    routes = {}
    annotation_urls = {}
    for kind in ['problems', 'mechanisms']:
        original = annotations[kind]
        compact = {key: deepcopy(original[key]) for key in ('categories', kind, 'assessed')}
        if original.get('method') == 'title-abstract-keywords-1':
            compact[kind] = [{key: term[key] for key in ('id', 'label', 'category_id')}
                             for term in original[kind]]
        for key in ('method', 'dictionaryVersion', 'dictionarySha256', 'metadataSha256', 'coverage', 'summary'):
            if key in original:
                compact[key] = deepcopy(original[key])
        compact.update(links={}, linkCounts={}, reviewCounts={}, pageCounts={}, paperCounts={})
        term_papers = defaultdict(set)
        evidence_records = {}
        for entry_id, terms in original['links'].items():
            compact['links'][entry_id] = {}
            for field in ['linkCounts', 'reviewCounts', 'pageCounts']:
                compact[field][entry_id] = {}
            for term, rows in terms.items():
                if original.get('method') == 'title-abstract-keywords-1':
                    # The public interface needs bibliography links only.
                    # Full matching inputs remain in the frozen metadata.
                    rows = [{'paperId': row['paperId']} for row in rows]
                # Membership alone is enough for catalogue intersections. It is
                # never interpreted as evidence by the asynchronous renderer.
                compact['links'][entry_id][term] = [{}]
                compact['linkCounts'][entry_id][term] = len(rows)
                compact['reviewCounts'][entry_id][term] = sum(bool(row.get('needsReview')) for row in rows)
                term_papers[term].update(row['paperId'] for row in rows)
                ordered = sorted(rows, key=lambda row: (bool(row.get('needsReview')), paper_positions[row['paperId']]))
                chunks = pages(ordered)
                compact['pageCounts'][entry_id][term] = len(chunks)
                offset = 0
                for number, chunk in enumerate(chunks, 1):
                    key = '\n'.join([entry_id, term, str(number)])
                    evidence_records[key] = {'rows': chunk, 'page': number,
                                             'pages': len(chunks), 'total': len(rows), 'offset': offset}
                    offset += len(chunk)
        compact['paperCounts'] = {key: len(value) for key, value in term_papers.items()}
        annotation_urls[kind] = bundle.blob(compact)
        routes['evidence_' + kind] = bundle.shards(evidence_records)

    return annotation_urls, routes


def make_bundle(data, annotations, *, source_sha256, downloads=None, worker_source=None):
    bundle = Bundle()
    papers = sorted(data['papers'], key=paper_order)
    paper_positions = {paper['id']: index for index, paper in enumerate(papers)}
    entries = data['entries']
    model_positions = {entry['id']: index for index, entry in enumerate(entries)}
    entry_summaries, bodies = [], {}
    for entry in entries:
        summary = {key: deepcopy(entry[key]) for key in (
            'id', 'name', 'algebraExpanded', 'algebraSignature', 'coreId',
            'semisimpleId', 'fullAlgebraId', 'abelianRank')}
        if entry.get('aliases'):
            summary['aliases'] = entry['aliases']
        summary['paperIds'] = sorted(entry['paperIds'], key=paper_positions.__getitem__)
        summary['referenceCount'] = len(entry['references'])
        properties = entry.get('properties', {})
        parameters = properties.get('parameters', {})
        summary['propertySummary'] = {
            'perturbative': properties.get('anomalies', {}).get('perturbative', {}).get('status'),
            **{key: value.get('value') for key, status in [('total', 'computed'), ('physical', 'certified')]
               if (value := parameters.get(key, {})).get('status') == status and value.get('value') is not None}}
        entry_summaries.append(summary)
        bodies[entry['id']] = {key: entry[key] for key in ('specification', 'regime')}
        if 'properties' in entry:
            bodies[entry['id']]['properties'] = entry['properties']
        for key in ('author_credit', 'attribution', 'contributions'):
            if key in entry:
                bodies[entry['id']][key] = entry[key]
        if 'attribution_review' in entry:
            bodies[entry['id']]['attribution_review'] = public_review(entry['attribution_review'])
        if 'completion_assumed' in entry:
            bodies[entry['id']]['completion_assumed'] = entry['completion_assumed']
        assumptions = {ref['paper_id']: ref['assumed_parts'] for ref in entry['references']
                       if ref.get('assumed_parts') and any(ref['assumed_parts'][key] for key in ('gauge_factors','matter','representations'))}
        if assumptions:
            bodies[entry['id']]['assumedParts'] = assumptions
            bodies[entry['id']]['completionRegime'] = entry['completionRegime']
        mapping = next((ref['parameter_names'] for ref in entry['references'] if ref.get('parameter_names')), None)
        if mapping:
            bodies[entry['id']]['referenceParameters'] = mapping

    groups = {}
    for key in ['cores', 'semisimpleAlgebras', 'fullAlgebras']:
        groups[key] = [{k: v for k, v in group.items() if k not in {
            'paperIds', 'canonical', 'regime'}} for group in data[key]]
    summary = {'schema_version': 'bsm-atlas-client-1', 'version': data['version'],
               'representationConvention': data['representationConvention'],
               'counts': data['counts'], 'templates': data['templates'],
               'entries': entry_summaries, 'papers': [], 'downloads': downloads or {}, **groups}
    routes = {'entries': bundle.shards(bodies),
              'cores': bundle.shards({group['id']: {'regime': group['regime']} for group in data['cores']}),
              'papers': bundle.shards({paper['id']: paper for paper in papers})}
    from .author_directory import directory
    author_index, author_credits = directory(data)
    author_pages = {}
    for author in author_index:
        chunks = pages(author_credits[author['id']])
        author['pageCount'] = len(chunks)
        for number, rows in enumerate(chunks, 1):
            author_pages[author['id'] + '\n' + str(number)] = {
                'author': author, 'rows': rows, 'page': number,
                'pages': len(chunks), 'total': author['entryCount']}
    routes['author_credits'] = bundle.shards(author_pages)
    annotation_urls, evidence_routes = annotation_layers(bundle, annotations, paper_positions)
    routes.update(evidence_routes)

    # Each query word is a prefix. Postings union matching word prefixes, then
    # intersect across query words. Model postings include linked bibliography
    # words without copying the bibliography into every model's search string.
    postings = defaultdict(lambda: {'p': set(), 'm': set()})
    for index, paper in enumerate(papers):
        for word in tokens(' '.join([paper['title'], paper['authors'], paper['arxiv'], paper.get('date','')])):
            postings[word]['p'].add(index)
            postings[word]['m'].update(model_positions[entry] for entry in paper['entryIds'])
    for index, entry in enumerate(entries):
        text = ' '.join([entry['id'], entry['name'], entry['algebraExpanded'],
                         json.dumps(entry['specification'], ensure_ascii=False),
                         *[v for alias in entry.get('aliases', []) for v in alias.values()]])
        for word in tokens(text):
            postings[word]['m'].add(index)
    buckets = defaultdict(dict)
    for word, lists in sorted(postings.items()):
        buckets[word[:3]][word] = {key: sorted(value) for key, value in lists.items()}
    search, search_records = {}, {}
    for prefix, words in buckets.items():
        chunks, current, size = [], {}, 2
        for word, lists in words.items():
            length = len(encoded({word: lists}))
            if current and size + length > SHARD_BYTES:
                chunks.append(current); current, size = {}, 2
            current[word] = lists; size += length
        if current:
            chunks.append(current)
        search[prefix] = len(chunks)
        for number, chunk in enumerate(chunks):
            search_records[prefix + '\n' + str(number)] = chunk
    routes['search'] = bundle.shards(search_records)
    year_ranges = {}
    for index, paper in enumerate(papers):
        year = str(paper_order(paper)[0])
        if year not in year_ranges:
            year_ranges[year] = [index, index + 1]
        else:
            year_ranges[year][1] = index + 1
    order = bundle.blob({'ids': [paper['id'] for paper in papers], 'years': year_ranges})
    manifest = {'schema_version': VERSION, 'sourceSha256': source_sha256,
                'catalogue': bundle.blob(summary), 'annotations': annotation_urls,
                'records': {key: bundle.blob(value) for key, value in routes.items()}, 'search': bundle.blob(search), 'paperOrder': order,
                'counts': data['counts'], 'authors': bundle.blob(author_index), 'years': sorted(year_ranges, reverse=True),
                'pageSize': PAGE_SIZE, 'oversizedRecords': bundle.oversized, 'map': bundle.blob(map_data(entries, papers))}
    if worker_source:
        worker = 'data/worker-' + sha256(worker_source).hexdigest() + '.js'
        bundle.files[worker] = worker_source
        manifest['searchWorker'] = worker
    path = 'data/manifest-' + sha256(encoded(manifest)).hexdigest() + '.json'
    bundle.files[path] = encoded(manifest)
    bundle.files['atlas-bootstrap.js'] = ('window.ATLAS_MANIFEST_URL = ' + json.dumps(path) + ';\n').encode()
    return bundle.files
