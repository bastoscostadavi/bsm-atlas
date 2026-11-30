"""Year-normalized citation selection from the complete INSPIRE hep-ph population.

This is a sampling heuristic, not a time-independent measure of scientific merit.
Only metadata is retrieved here; extraction remains one call per selected paper.
"""
from collections import defaultdict
from datetime import datetime, timezone
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import urlencode

from .catalogue import SOURCE as CATALOGUE, exclusive_lock, load
from .citations import (SOURCE, QUERY, MetadataClient, base_id, cached_response,
                        parse_atom, parse_hit, private_json, resolve_expanded_version,
                        timestamp)


def posting_year(identifier):
    identifier = base_id(identifier)
    prefix = identifier.split('/')[-1][:4]
    year, month = int(prefix[:2]), int(prefix[2:])
    if not 1 <= month <= 12:
        raise ValueError('Invalid arXiv posting month: ' + identifier)
    return 1900 + year if year >= 91 else 2000 + year


def population_record(hit):
    metadata = hit.get('metadata', {})
    record_id, citations = str(hit.get('id', '')), metadata.get('citation_count')
    if not record_id.isdigit() or type(citations) is not int or citations < 0:
        raise ValueError('Missing record identity or citation count in population')
    eprints = metadata.get('arxiv_eprints')
    if not isinstance(eprints, list) or not eprints:
        raise ValueError('Population record lacks arXiv identifiers: ' + record_id)
    # Some records repeat an identical eprint for an erratum, sometimes with
    # categories absent on the duplicate. This is one identifier, not two works.
    unique = {}
    for eprint in eprints:
        value = eprint['value']
        if re.fullmatch(r'submit/\d+', value):
            # An internal submission token is not a published arXiv identifier.
            # Another public eprint must establish this work's posting cohort.
            continue
        try:
            identifier = base_id(value)
        except ValueError:
            punctuation = re.fullmatch(r'(.+)(?:\.|\(v\.[1-9]\d*\))', value)
            if punctuation and any(other.get('value') == punctuation[1] for other in eprints):
                identifier = base_id(punctuation[1])
                unique.setdefault(identifier, set())
                continue
            # Accept a decorated duplicate only when this same record also
            # supplies its exact bare identifier and the stated category.
            decorated = re.fullmatch(r'(.+) (?:\[([a-z-]+(?:\.[A-Z]{2})?)\]|\(([a-z-]+(?:\.[A-Z]{2})?)\))', value)
            if not decorated or not any(
                    other.get('value') == decorated[1] and
                    (decorated[2] or decorated[3]) in other.get('categories', []) for other in eprints):
                raise
            identifier = base_id(decorated[1])
        categories = eprint.get('categories', [])
        if not isinstance(categories, list) or any(not isinstance(c, str) for c in categories):
            raise ValueError('Invalid arXiv categories in INSPIRE ' + record_id)
        unique.setdefault(identifier, set()).update(categories)
    eprints = [{'value': i, 'categories': sorted(categories)} for i, categories in unique.items()]
    identifiers = list(unique)
    if not identifiers:
        raise ValueError('No published arXiv identifier in INSPIRE ' + record_id)
    if not any('hep-ph' in e.get('categories', []) for e in eprints):
        raise ValueError('Population record does not include hep-ph: ' + record_id)
    return {'inspire_record_id': record_id, 'citation_count': citations,
            'arxiv_ids': sorted(identifiers),
            'cohort_year': min(map(posting_year, identifiers)),
            'metadata': {'citation_count': citations, 'arxiv_eprints': eprints,
                         **({'titles': metadata['titles']} if 'titles' in metadata else {})}}


def page_data(body):
    hits = json.loads(body).get('hits', {})
    total = hits.get('total')
    if isinstance(total, dict):
        if total.get('relation', 'eq') != 'eq':
            raise ValueError('Exact population total unavailable')
        total = total.get('value')
    if type(total) is not int or total < 0 or not isinstance(hits.get('hits'), list):
        raise ValueError('Invalid INSPIRE population page')
    return total, hits['hits']


def cohort_statistics(records):
    years = defaultdict(lambda: {'papers': 0, 'citations': 0})
    for record in records:
        cohort = years[str(record['cohort_year'])]
        cohort['papers'] += 1
        cohort['citations'] += record['citation_count']
    return dict(sorted(years.items()))


def relevance(record, statistics):
    cohort = statistics[str(record['cohort_year'])]
    return (Fraction(record['citation_count'] * cohort['papers'], cohort['citations'])
            if cohort['citations'] else Fraction(0))


def select_population(directory, count=1000, *, source=CATALOGUE, client=None,
                      arxiv_client=None, first_year=1991, last_year=None,
                      page_size=1000, batch_size=100, ranking='year-normalized',
                      primary_only=True, exclude_ids=(), skip_ambiguous=False):
    """Rank a complete population, exclude recorded works, and pin versions.

    INSPIRE date partitions are used only to fit its 10,000-result window. Cohort
    years come from arXiv identifiers, not publication/INSPIRE earliest dates.
    Each INSPIRE work counts once, including zero-citation works. Multiple eprints
    of a work use their earliest posting year, and are resolved before selection.
    Metadata pages and the frozen input catalogue digest support explicit resume.
    Raw citation ranking can reuse the same validated population cache without
    another INSPIRE sweep. Both rankings exclude every recorded arXiv base ID,
    including unresolved papers and alternate eprints of a recorded work.
    New selections require hep-ph as the authoritative arXiv primary category.
    The inclusive metadata population still defines the original impact metric;
    primary_only changes eligibility, not the established cohort normalization.
    Set primary_only=False only to reproduce an older inclusive selection.
    """
    last_year = last_year or datetime.now(timezone.utc).year
    if (type(count) is not int or not 1 <= count <= 100000 or
            not 1 <= page_size <= 1000 or not 1 <= batch_size <= 200 or
            not 1991 <= first_year <= last_year <= 2090 or
            ranking not in {'year-normalized', 'citations'} or type(primary_only) is not bool):
        raise ValueError('Invalid population selection settings')
    directory, source = Path(directory), Path(source).resolve()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with exclusive_lock(directory / 'selection.lock'):
        # INSPIRE permits 15 requests / 5 seconds. Remain below that limit;
        # arXiv requests retain the separate conservative 3.1-second interval.
        client, arxiv_client = client or MetadataClient(0.5), arxiv_client or MetadataClient()
        source_bytes = source.read_bytes()
        excluded_ids = sorted({base_id(value) for value in exclude_ids})
        known = {base_id(p['arxiv']) for p in load(source)['papers'] if p['arxiv']} | set(excluded_ids)
        metric = ('citations / mean citations in first-posting-year cohort'
                  if ranking == 'year-normalized' else 'citation_count including self citations')
        request = {'ranking': metric,
                   'query': QUERY, 'count': count, 'source': str(source),
                   'source_sha256': sha256(source_bytes).hexdigest(),
                   'first_year': first_year, 'last_year': last_year,
                   'page_size': page_size, 'batch_size': batch_size}
        if primary_only:
            request['primary_category'] = 'hep-ph'
        if skip_ambiguous:
            request['ambiguous_metadata_policy'] = 'omit-unresolved-merged-works'
        if excluded_ids:
            request['reserved_ids_sha256'] = sha256(json.dumps(excluded_ids).encode()).hexdigest()
        config = directory / 'selection-request.json'
        if config.exists() and json.loads(config.read_text()) != request:
            raise ValueError('Selection inputs changed; use a new directory')
        if not config.exists():
            private_json(config, request)

        def checkpoint(phase, **values):
            private_json(directory / 'selection-status.json', {
                'phase': phase, 'updated_utc': timestamp(), **values})

        def arxiv_response(name, url):
            try:
                return cached_response(directory, name, url, arxiv_client)
            except (OSError, ValueError) as error:
                checkpoint('blocked_arxiv_metadata', reason=str(error), model_calls=0,
                           message='No automatic retries. Resume only after access is permitted.')
                raise

        selection_path = directory / 'selection.json'
        if selection_path.exists():
            selection = json.loads(selection_path.read_text())
        else:
            records, seen, work_ids, metadata_issues = [], set(), set(), []
            fields = 'citation_count,arxiv_eprints,titles,earliest_date'

            def retrieve(query, tag, split_year=None):
                def get(page):
                    url = SOURCE + '?' + urlencode({'q': query, 'sort': 'mostcited',
                        'fields': fields, 'size': page_size, 'page': page})
                    return page_data(cached_response(directory,
                        f'cohort-{tag}-{page:04}.json', url, client))
                total, hits = get(1)
                if total > 10000:
                    if split_year is None:
                        raise ValueError('Metadata partition exceeds INSPIRE result window: ' + tag)
                    found = sum(retrieve(QUERY + f' and earliest_date:{split_year}-{month:02}',
                                         f'{split_year}-{month:02}') for month in range(1, 13))
                    if found != total:
                        raise ValueError('Monthly metadata partitions do not cover year ' + str(split_year))
                    return total
                pages = max(1, (total + page_size - 1) // page_size)
                for page in range(1, pages + 1):
                    if page > 1:
                        observed, hits = get(page)
                        if observed != total:
                            raise ValueError('Metadata partition changed during retrieval: ' + tag)
                    expected = min(page_size, total - (page - 1) * page_size)
                    if len(hits) != expected:
                        raise ValueError('Incomplete metadata page in ' + tag)
                    for hit in hits:
                        try:
                            record = population_record(hit)
                        except ValueError as error:
                            metadata_issues.append({'record': hit, 'reason': str(error)})
                            continue
                        if record['inspire_record_id'] in seen or work_ids.intersection(record['arxiv_ids']):
                            raise ValueError('Duplicate INSPIRE work across population partitions')
                        seen.add(record['inspire_record_id'])
                        work_ids.update(record['arxiv_ids'])
                        records.append(record)
                    checkpoint('metadata', partition=tag, page=page, records=len(records),
                               metadata_issues=len(metadata_issues))
                return total

            root_url = SOURCE + '?' + urlencode({'q': QUERY, 'fields': fields, 'size': 1})
            population_total, _ = page_data(cached_response(directory, 'population-total.json', root_url, client))
            retrieve(QUERY + f' and earliest_date:<{first_year}', 'before')
            for year in range(first_year, last_year + 1):
                retrieve(QUERY + ' and earliest_date:' + str(year), str(year), year)
            retrieve(QUERY + f' and earliest_date:>{last_year}', 'after')
            retrieve(QUERY + ' and not earliest_date:*', 'undated')
            if len(records) + len(metadata_issues) != population_total:
                raise ValueError('Date partitions do not cover the complete hep-ph population')
            if metadata_issues:
                private_json(directory / 'metadata-issues.json', metadata_issues)
                checkpoint('metadata_needs_correction', records=len(records),
                           metadata_issues=len(metadata_issues))
                raise ValueError('Metadata needs correction before ranking; see metadata-issues.json')
            statistics = cohort_statistics(records)
            private_json(directory / 'cohorts.json', {
                'population_records': len(records), 'cohorts': statistics,
                'citation_metric': request['ranking'], 'retrieved_at': timestamp()})
            checkpoint('ranking', records=len(records), model_calls=0)
            def score_for(record):
                return (relevance(record, statistics) if ranking == 'year-normalized'
                        else record['citation_count'])

            ordered = sorted(records, key=lambda r: (-score_for(r), r['arxiv_ids'][0]))
            candidates, excluded, ambiguous = [], 0, 0
            pending, primary_checks, excluded_nonprimary = [], [], 0

            def accept_pending():
                nonlocal excluded_nonprimary
                if not pending:
                    return
                identifiers = [item['arxiv'] for item in pending]
                name = f'arxiv-primary-{len(primary_checks):05}.json'
                url = 'https://export.arxiv.org/api/query?' + urlencode({
                    'id_list': ','.join(identifiers), 'start': 0, 'max_results': len(identifiers)})
                verified = parse_atom(arxiv_response(name, url), identifiers, include_primary=True)
                primary_checks.append({'file': name, 'arxiv_ids': identifiers})
                for item in pending:
                    if verified[item['arxiv']]['primary_category'] != 'hep-ph':
                        excluded_nonprimary += 1
                        continue
                    candidates.append({**item, 'primary_category': 'hep-ph'})
                    if len(candidates) == count:
                        break
                pending.clear()
                checkpoint('checking_primary_categories', selected=len(candidates),
                           excluded_nonprimary=excluded_nonprimary, model_calls=0)

            for record in ordered:
                if known.intersection(record['arxiv_ids']):
                    excluded += 1
                    continue

                def resolve(record_id, identifiers):
                    url = 'https://export.arxiv.org/api/query?' + urlencode({
                        'id_list': ','.join(identifiers), 'start': 0, 'max_results': len(identifiers)})
                    return resolve_expanded_version(arxiv_response(
                        'arxiv-resolution-' + record_id + '.json', url), identifiers)

                try:
                    item = parse_hit({'id': record['inspire_record_id'], 'metadata': record['metadata']}, resolve)
                except ValueError as error:
                    if not skip_ambiguous or not str(error).startswith('Ambiguous merged INSPIRE work'):
                        raise
                    ambiguous += 1
                    continue
                if ranking == 'year-normalized':
                    score = score_for(record)
                    item.update(cohort_year=record['cohort_year'],
                                score={'numerator': score.numerator, 'denominator': score.denominator})
                if primary_only:
                    pending.append(item)
                    if len(pending) >= batch_size:
                        accept_pending()
                else:
                    candidates.append(item)
                if len(candidates) == count:
                    break
            if primary_only and len(candidates) < count:
                accept_pending()
            if len(candidates) != count:
                raise ValueError('Fewer new papers than requested')
            selection = {'schema_version': ('bsm-year-normalized-selection-1'
                          if ranking == 'year-normalized' else 'bsm-population-citation-selection-1'),
                'source': SOURCE, 'query': QUERY, 'retrieved_at': timestamp(),
                'citation_metric': request['ranking'], 'self_citations_included': True,
                'population_records': len(records), 'cohorts': statistics,
                'excluded_recorded_works_before_cutoff': excluded,
                'omitted_ambiguous_works_before_cutoff': ambiguous,
                'tie_break': 'lowest arxiv base identifier ascending',
                'count': count, 'candidates': candidates, 'catalogue_sha256': request['source_sha256'],
                'limitations': ('Within-year age differences, recent small citation counts and field mixtures remain. '
                    'This is an age/era-adjusted sampling heuristic, not intrinsic scientific relevance.'
                    if ranking == 'year-normalized' else
                    'Raw citation counts favor older papers and reflect the saved metadata retrieval dates. '
                    'This is a sampling heuristic, not intrinsic scientific relevance.')}
            if primary_only:
                selection.update(primary_category='hep-ph',
                    primary_category_checks=primary_checks,
                    excluded_nonprimary_works_before_cutoff=excluded_nonprimary)
            private_json(selection_path, selection)
        candidates = selection['candidates']
        if len(candidates) != count or len({r['arxiv'] for r in candidates}) != count:
            raise ValueError('Frozen selection identities/count changed')
        checkpoint('pinning_versions', selected=count)
        pinned = {}
        if primary_only:
            if selection.get('primary_category') != 'hep-ph':
                raise ValueError('Frozen selection lacks the requested primary-category restriction')
            for index, check in enumerate(selection['primary_category_checks']):
                if check['file'] != f'arxiv-primary-{index:05}.json':
                    raise ValueError('Invalid primary-category cache filename')
                identifiers = check['arxiv_ids']
                url = 'https://export.arxiv.org/api/query?' + urlencode({
                    'id_list': ','.join(identifiers), 'start': 0, 'max_results': len(identifiers)})
                pinned.update(parse_atom(arxiv_response(check['file'], url), identifiers,
                                         include_primary=True))
            for candidate in candidates:
                metadata = pinned.get(candidate['arxiv'], {})
                if (metadata.get('primary_category') != 'hep-ph' or
                        candidate.get('primary_category') != 'hep-ph'):
                    raise ValueError('Selected paper is not verified primary hep-ph')
            pinned = {key: {k: v for k, v in value.items() if k != 'primary_category'}
                      for key, value in pinned.items()}
        else:
            for start in range(0, count, batch_size):
                identifiers = [r['arxiv'] for r in candidates[start:start + batch_size]]
                url = 'https://export.arxiv.org/api/query?' + urlencode({
                    'id_list': ','.join(identifiers), 'start': 0, 'max_results': len(identifiers)})
                pinned.update(parse_atom(arxiv_response(f'arxiv-batch-{start:05}.json', url), identifiers))
        manifest = directory / f'papers-{count}.json'
        private_json(manifest, {'papers': [pinned[r['arxiv']] for r in candidates]})
        checkpoint('selection_complete', selected=count, manifest=str(manifest))
        return selection


def select_year_normalized(directory, count=1000, **kwargs):
    """Backward-compatible year-normalized selection over the full population."""
    return select_population(directory, count, ranking='year-normalized', **kwargs)
