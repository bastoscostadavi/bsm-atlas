"""Apply exact-version Sol decisions to the working catalogue."""
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re

from .catalogue import (CONTROL_CHARACTERS, SOURCE, equivalent_inventories,
                        source_lock, validate, write_json)
from .entry_review import (MODEL as TERRA, VERSION, _validate_export_changes, capture,
                           current_no_entry_resolution, fingerprint, record_digest,
                           replace_inventory, review_path,
                           review_route, scope_inventory_record)
from .inventory_worker import validate_response
from .entry_validation import IncompleteContent
from .literature import load_links, path_for
from .papers import job_id

MODEL = 'gpt-6.2-sol'
MANIFEST_VERSION = 'sol-terra-luna-inventory-review-1'
BASELINE_VERSION = 'sol-catalogue-baseline-1'
RESULTS = {'cli': 'result.json', 'native_agent': 'native-sol-result.json'}


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def memberships(data, paper_ids):
    result = {paper_id: [] for paper_id in paper_ids}
    for entry in data['entries']:
        linked = [ref for ref in entry['references'] if ref['paper_id'] in result]
        if linked:
            key = fingerprint(entry['specification'])
            spacetime = entry.get('spacetime', {})
            for ref in linked:
                result[ref['paper_id']].append([
                    entry['id'], key, spacetime.get('algebra'), spacetime.get('N'),
                    record_digest(ref),
                ])
    return {paper_id: sorted(refs) for paper_id, refs in result.items()}


def _check_manifest(manifest):
    if (manifest.get('schema_version') != MANIFEST_VERSION
            or manifest['settings']['model'] != MODEL):
        raise ValueError('Unsupported Sol manifest or model')
    if 'linked_inventory_authorization' in manifest:
        linked = manifest['linked_inventory_authorization']
        if ('retry_authorization' in manifest or not isinstance(linked, dict)
                or set(linked) != {'schema_version', 'catalogue_sha256'}
                or linked['schema_version'] != 'sol-linked-inventory-1'
                or not isinstance(linked['catalogue_sha256'], str)
                or not re.fullmatch(r'[0-9a-f]{64}', linked['catalogue_sha256'])):
            raise ValueError('Invalid Sol linked inventory authorization')


def _check_baseline(baseline, manifest):
    if (baseline.get('schema_version') != BASELINE_VERSION
            or baseline.get('manifest_sha256') != record_digest(manifest)):
        raise ValueError('Sol membership baseline does not bind this manifest')
    authorization = manifest.get('retry_authorization')
    if authorization is not None and baseline.get('catalogue_sha256') != authorization['catalogue_sha256']:
        raise ValueError('Sol membership baseline does not bind the authorized retry catalogue')
    linked = manifest.get('linked_inventory_authorization')
    if linked is not None and baseline.get('catalogue_sha256') != linked['catalogue_sha256']:
        raise ValueError('Sol membership baseline does not bind the authorized linked catalogue')


def _check_linked_inventory(record, membership):
    """Allow a fresh, explicitly authorized Sol review of an existing theory link."""
    terra = record.get('terra') or {}
    agreement = (record.get('state') == 'agreement'
                 and record.get('inventory_agrees') is True
                 and record.get('baseline') == terra)
    recovered = (record.get('state') == 'recovered'
                 and record.get('inventory_agrees') is None
                 and record.get('comparison_available') is False
                 and record.get('recovery_kind') == 'luna_validation_rejected'
                 and record.get('baseline') == {'fingerprints': []})
    if (not membership or not terra.get('fingerprints') or record.get('applied') is not True
            or record.get('manual_exclusions') or 'inventory_resolution' in record
            or 'sol' in record or record.get('previous_sol') or not (agreement or recovered)):
        raise ValueError(f"Ineligible Sol linked inventory for {record['paper']['arxiv']}")


def _same_terra_record(record, item):
    paper = item['paper']
    return (record.get('model') == TERRA
            and record.get('paper', {}).get('id') == paper['id']
            and record['paper'].get('arxiv') == paper['arxiv']
            and all(record.get(key) == item[key] for key in ('baseline', 'terra', 'finished')))


def applied_receipt_matches(record, paper, item, receipt_hash):
    """Reuse precisely the intake's existing exact-version idempotency check."""
    arxiv = item['paper']['arxiv']
    prior = record.get('sol', {})
    return (paper is not None and paper.get('arxiv') == arxiv
            and _same_terra_record(record, item)
            and prior.get('receipt_sha256') == receipt_hash
            and prior.get('arxiv') == arxiv and prior.get('model') == MODEL)


def _retry_parent(run, authorization):
    parent_path = Path(authorization['parent_manifest'])
    if (not parent_path.is_absolute() or parent_path.name != 'manifest.json'
            or parent_path != parent_path.resolve() or parent_path.parent == run):
        raise ValueError('Sol retry must name the manifest of a separate parent run')
    parent_bytes = parent_path.read_bytes()
    if sha256(parent_bytes).hexdigest() != authorization['parent_manifest_sha256']:
        raise ValueError('Sol retry parent manifest changed')
    parent_manifest = json.loads(parent_bytes)
    _check_manifest(parent_manifest)
    _check_baseline(read(parent_path.with_name('catalogue-baseline.json')), parent_manifest)
    parent_items = {item['paper']['id']: item for item in parent_manifest['papers']}
    if len(parent_items) != len(parent_manifest['papers']):
        raise ValueError('Sol retry parent manifest contains duplicate paper IDs')
    return parent_path.parent, parent_items


def _check_retry(item, record, retry, parent):
    paper = item['paper']
    paper_id, arxiv = paper['id'], paper['arxiv']
    if current_no_entry_resolution(record, paper) is not None:
        raise ValueError(f'Sol retry cannot replace a user-resolved no-entry decision for {arxiv}')
    receipt_hash = retry['receipt_sha256']
    prior = record.get('sol', {})
    if (prior.get('state') != 'unresolved' or prior.get('outcome') != 'retry'
            or not applied_receipt_matches(record, paper, item, receipt_hash)):
        raise ValueError(f'Sol retry requires the exact unresolved prior decision for {arxiv}')
    if record_digest(record) != retry['registry_record_sha256']:
        raise ValueError(f'Sol retry registry record changed for {arxiv}')
    parent_run, _ = parent
    parent_receipt = parent_run / 'jobs' / job_id(arxiv) / 'review.json'
    if parent_receipt != parent_receipt.resolve():
        raise ValueError(f'Sol retry parent receipt path is invalid for {arxiv}')
    receipt_bytes = parent_receipt.read_bytes()
    if sha256(receipt_bytes).hexdigest() != receipt_hash:
        raise ValueError(f'Sol retry parent receipt changed for {arxiv}')
    saved = json.loads(receipt_bytes)
    row = saved['review']
    if ((saved['arxiv'], saved['model'], saved['luna'], saved['terra'], saved['terra_finished'])
            != (arxiv, MODEL, item['baseline'], item['terra'], item['finished'])
            or (row['coverage'], row['state'], row['outcome']) != ('full_text', 'retry', 'retry')
            or any(prior[key] != saved[key] for key in ('finished', 'provenance', 'reasoning'))
            or any(prior[key] != row[key] for key in
                   ('outcome', 'result_sha256', 'reason', 'confidence', 'uncertainty_reason'))):
        raise ValueError(f'Sol retry parent receipt disagrees with the prior decision for {arxiv}')


def freeze_baseline(run, manifest, *, source=SOURCE):
    """Bind the queue to a verified working snapshot before starting workers."""
    run, source = Path(run).resolve(), Path(source).resolve()
    _check_manifest(manifest)
    path = run / 'catalogue-baseline.json'
    with source_lock(source, wait=True):
        if path.exists():
            saved = read(path)
            _check_baseline(saved, manifest)
            return saved
        authorization = manifest.get('retry_authorization')
        linked = manifest.get('linked_inventory_authorization')
        if linked is not None:
            expected = linked['catalogue_sha256']
        elif authorization is not None:
            expected = authorization['catalogue_sha256']
        else:
            try:
                snapshot = read(source.with_name('snapshot.json'))['sources']
                expected = snapshot[source.name]['sha256']
            except (OSError, KeyError, ValueError) as error:
                raise ValueError('A verified catalogue snapshot is required to freeze the Sol baseline') from error
        source_hash = digest(source)
        if source_hash != expected:
            raise ValueError('Working catalogue changed before the Sol membership baseline was frozen')
        registry_path = review_path(source)
        raw_registry = registry_path.read_bytes()
        if sha256(raw_registry).hexdigest() != manifest['registry_sha256']:
            raise ValueError('Working review registry changed after the Sol manifest was frozen')
        registry = json.loads(raw_registry)
        if registry['schema_version'] != VERSION:
            raise ValueError('Unsupported extraction review registry')
        data = read(source)
        papers = {paper['id']: paper['arxiv'] for paper in data['papers']}
        records = registry['papers']
        retries = authorization['papers'] if authorization is not None else {}
        parent = _retry_parent(run, authorization) if authorization is not None else None
        current_memberships = memberships(data, (item['paper']['id'] for item in manifest['papers']))
        review_digests, job_ids = {}, set()
        for item in manifest['papers']:
            paper_id, arxiv = item['paper']['id'], item['paper']['arxiv']
            directory = job_id(arxiv)
            record = records.get(paper_id, {})
            if (paper_id in review_digests or directory in job_ids or papers.get(paper_id) != arxiv
                    or not _same_terra_record(record, item)):
                raise ValueError(f'Sol manifest does not bind a current Terra disagreement for {arxiv}')
            if parent is not None and parent[1].get(paper_id) != item:
                raise ValueError(f'Sol retry parent manifest does not bind the comparison for {arxiv}')
            if paper_id in retries:
                _check_retry(item, record, retries[paper_id], parent)
            elif linked is not None:
                _check_linked_inventory(record, current_memberships[paper_id])
            elif not review_route(record)['needs_sol']:
                raise ValueError(f'Sol manifest does not bind a current Terra disagreement for {arxiv}')
            review_digests[paper_id] = record_digest(record)
            job_ids.add(directory)
        for paper_id, retry in retries.items():
            if paper_id not in current_memberships or current_memberships[paper_id] != retry['membership']:
                raise ValueError(f'Sol retry does not bind the current catalogue membership for {paper_id}')
        frozen = {
            'schema_version': BASELINE_VERSION,
            'manifest_sha256': record_digest(manifest),
            'catalogue_sha256': source_hash,
            'review_digests': review_digests,
            'memberships': current_memberships,
        }
        write_json(path, frozen)
        return frozen


def _verify_receipt(path, saved, item, manifest):
    """Verify the result and source behind a coordinator-attested Sol outcome."""
    paper = item['paper'].copy()
    for key in ('title', 'authors'):
        paper[key] = CONTROL_CHARACTERS.sub('', paper[key])
    arxiv = paper['arxiv']
    row = saved['review']
    if (saved['arxiv'], saved['model'], saved['luna'], saved['terra'], saved['terra_finished']) != (
            arxiv, MODEL, item['baseline'], item['terra'], item['finished']):
        raise ValueError('Sol receipt does not bind the queued comparison')
    attribution = saved.get('provenance', {})
    producer = attribution.get('producer', {})
    if (producer.get('provider') != 'openai' or producer.get('model') != MODEL
            or 'reasoning' not in producer or producer['reasoning'] != saved.get('reasoning')):
        raise ValueError('Verified Sol producer provenance is missing or inconsistent')
    route = saved.get('route')
    if route not in RESULTS or (route == 'cli' and saved['reasoning'] != manifest['settings']['reasoning']):
        raise ValueError('Sol route or reasoning does not match frozen settings')
    contexts = manifest.get('recovery_contexts')
    if contexts is not None:
        expected_context = contexts.get(paper['id'])
        context_path = path.with_name('recovery-context.json')
        if (expected_context is None or context_path.is_symlink()
                or record_digest(read(context_path)) != record_digest(expected_context)
                or attribution.get('recovery_context_sha256') != record_digest(expected_context)
                or read(path.with_name('verified-cli-attempt.json')).get('recovery_context_sha256')
                    != record_digest(expected_context)):
            raise ValueError('Sol recovery context does not bind the frozen diagnostic')
    image_inputs = manifest.get('prepared_sources', {}).get(paper['id'], {}).get('images', [])
    if image_inputs:
        attempt = read(path.with_name('verified-cli-attempt.json'))
        if (attempt.get('input_images') != image_inputs
                or attribution.get('input_images_sha256') != record_digest(image_inputs)):
            raise ValueError('Sol image inputs do not bind the frozen same-paper evidence')
        for image in image_inputs:
            image_path = path.parent / image['file']
            if (Path(image['file']).name != image['file'] or image_path.is_symlink()
                    or digest(image_path) != image['sha256']):
                raise ValueError('Sol same-paper image evidence changed')
    source_path, result_path = path.with_name('source.json'), path.with_name(RESULTS[route])
    if source_path.is_symlink() or result_path.is_symlink():
        raise ValueError('Sol evidence files cannot be symlinks')
    source_bytes = source_path.read_bytes()
    if sha256(source_bytes).hexdigest() != attribution.get('source_sha256'):
        raise ValueError('Sol source receipt changed after validation')
    provenance = json.loads(source_bytes)
    if paper['id'] in manifest.get('available_source_inventories', {}):
        profile = manifest['prepared_sources'][paper['id']]
        attempt = read(path.with_name('verified-cli-attempt.json'))
        execution = read(path.parent.parent.parent / 'execution.json')
        body = path.with_name('prepared-body.txt')
        if (route != 'cli' or body.is_symlink()
                or digest(body) != profile['body_sha256']
                or profile['body_sha256'] != provenance['text_sha256']
                or profile['provenance_sha256'] != sha256(source_bytes).hexdigest()
                or attempt.get('source_text_sha256') != provenance['text_sha256']
                or attempt.get('arxiv') != arxiv or attempt.get('model') != MODEL
                or attempt.get('reasoning') != saved['reasoning']
                or saved.get('instructions_sha256') != execution['instructions_sha256']
                or attempt.get('instructions_sha256') != execution['instructions_sha256']):
            raise ValueError('Available-source Sol attempt does not bind its frozen paid input')
    if image_inputs and provenance.get('input_images') != image_inputs:
        raise ValueError('Sol image inputs disagree with source provenance')
    if not re.fullmatch(r'[0-9a-f]{64}', provenance.get('text_sha256', '')):
        raise ValueError('Sol source receipt does not identify verified paper text')
    metadata_path = Path(provenance['corpus_meta'])
    if not metadata_path.is_absolute() or metadata_path.is_symlink():
        raise ValueError('Sol corpus metadata path is invalid')
    metadata_bytes = metadata_path.read_bytes()
    if sha256(metadata_bytes).hexdigest() != provenance['corpus_meta_sha256']:
        raise ValueError('Sol corpus metadata changed after the paper was read')
    metadata = json.loads(metadata_bytes)
    if metadata['arxiv'] + metadata['version'] != arxiv or metadata['status'] != 'ok':
        raise ValueError('Sol source receipt belongs to another paper version or unusable source')
    raw_bytes = result_path.read_bytes()
    if sha256(raw_bytes).hexdigest() != row.get('result_sha256'):
        raise ValueError('Sol result bytes changed after validation')
    raw = json.loads(raw_bytes)
    fields = ('outcome', 'coverage', 'reason', 'confidence', 'uncertainty_reason')
    if any(raw[key] != row[key] for key in fields):
        raise ValueError('Sol receipt disagrees with its raw outcome')
    entries = validate_response(paper, raw)
    if any('spacetime' not in entry for entry in entries):
        raise ValueError('Sol results require an explicit spacetime assignment')
    if entries != row['entries']:
        raise ValueError('Sol receipt disagrees with its validated inventory')
    return {key: producer[key] for key in ('provider', 'model', 'reasoning')}


def _available_inventory_approval(path, saved, item, manifest):
    """Accept only explicitly audited inventories, retaining partial coverage."""
    approval = manifest.get('available_source_inventories', {}).get(item['paper']['id'])
    row = saved['review']
    if approval is None:
        return None
    if row.get('coverage') != 'partial_text':
        raise ValueError('Available-source review must preserve partial archival coverage')
    if row.get('state') != 'ready' or row.get('outcome') != 'entries':
        return None
    evidence = path.with_name('available-inventory-audit.json')
    evidence_bytes = evidence.read_bytes()
    if (approval.get('schema_version') != 'available-source-inventory-1'
            or approval.get('authority') != 'user'
            or approval.get('arxiv') != item['paper']['arxiv']
            or approval.get('scope') != 'independently_complete_inventories'
            or approval.get('archival_coverage') != 'partial_text'
            or evidence.is_symlink()
            or sha256(evidence_bytes).hexdigest() != approval.get('evidence_sha256')):
        raise ValueError('Available-source inventory approval is not bound to this paper')
    audit = json.loads(evidence_bytes)
    source = read(path.with_name('source.json'))
    allowed = approval.get('fingerprints')
    if (not isinstance(allowed, list) or not allowed
            or audit.get('arxiv') != item['paper']['arxiv']
            or audit.get('source_text_sha256') != source.get('text_sha256')
            or audit.get('corpus_meta_sha256') != source.get('corpus_meta_sha256')
            or sorted(allowed) != sorted(candidate['fingerprint'] for candidate in audit['complete_inventories'])
            or any(not re.fullmatch(r'[0-9a-f]{64}', value) for value in allowed)):
        raise ValueError('Available-source approval does not bind audited inventories')
    proposed = [fingerprint(entry['specification']) for entry in row['entries']]
    if not proposed or sorted(proposed) != sorted(allowed) or len(set(proposed)) != len(proposed):
        raise ValueError('Sol did not return the exact audited available-source inventory set')
    audited = {candidate['fingerprint']: candidate for candidate in audit['complete_inventories']}
    from .completion_provenance import is_empty
    for key, entry in zip(proposed, row['entries']):
        candidate = audited[key]
        if entry.get('spacetime') != candidate['spacetime'] or entry.get('completion_assumed', False):
            raise ValueError('Available-source inventory changed its audited spacetime or assumptions')
        references = entry['references']
        if (not references or any(not is_empty(ref['assumed_parts']) for ref in references)
                or not any(set(ref['locators']) & set(candidate['source_locators']) for ref in references)):
            raise ValueError('Available-source inventory lacks the audited evidence locator or adds assumptions')
    return approval


def finish_transaction(stage, targets):
    """Roll forward interrupted writes only if every live file matches the journal."""
    journal = stage / 'pending.json'
    if not journal.exists():
        return
    expected = read(journal)
    replacements = []
    for target in targets:
        if target.name not in expected:
            continue
        state = expected[target.name]
        current = digest(target)
        if current == state['after']:
            continue
        staged = stage / target.name
        if current != state['before'] or digest(staged) != state['after']:
            raise ValueError(f'Sol transaction requires reconciliation for {target.name}')
        replacements.append((staged, target))
    for staged, target in replacements:
        staged.replace(target)
    journal.unlink()


def apply_batch_isolated(items, run, all_papers, *, source=SOURCE, write=False,
                         specification_cache=None, export_cache=None, manifest=None):
    """Isolate known reconciliation failures using unchanged saved decisions.

    apply_batch writes only after all inventory checks pass. A failed private
    batch can therefore be split without retaining its partial mutations. Never
    split after a transaction was staged or for an unknown/shared-store error.
    """
    options = dict(source=source, write=write, specification_cache=specification_cache,
                   export_cache=export_cache, manifest=manifest)
    try:
        return apply_batch(items, run, all_papers, **options)
    except IncompleteContent as error:
        isolated_errors = {
            'Abelian basis comparison exceeds the exact search bound; reconcile manually':
                'exact_reconciliation_bound',
            'Conflicting spacetime assignments for the same component spectrum. Review the sources before reconciling them.':
                'spacetime_reconciliation_conflict',
        }
        if (not write or not items
                or str(error) not in isolated_errors
                or (Path(run) / 'intake-stage' / 'pending.json').exists()):
            raise
        if len(items) == 1:
            item, path = items[0]
            status = {'arxiv': item['paper']['arxiv'], 'state': 'apply_blocked',
                      'reason': str(error), 'category': isolated_errors[str(error)],
                      'receipt_sha256': digest(Path(path))}
            write_json(Path(path).with_name('application-blocked.json'), status)
            return [status]
    midpoint = len(items) // 2
    return (apply_batch_isolated(items[:midpoint], run, all_papers, **options)
            + apply_batch_isolated(items[midpoint:], run, all_papers, **options))


def apply_batch(items, run, all_papers, *, source=SOURCE, write=False,
                specification_cache=None, export_cache=None, manifest=None):
    source = Path(source).resolve()
    run = Path(run).resolve()
    stage = run / 'intake-stage'
    baseline_path = run / 'catalogue-baseline.json'
    targets = (source, path_for(source), review_path(source))
    if not items and not (stage / 'pending.json').exists():
        return []
    manifest = manifest if manifest is not None else read(run / 'manifest.json')
    _check_manifest(manifest)
    if all_papers != manifest['papers']:
        raise ValueError('Sol application queue differs from the frozen manifest')
    if not baseline_path.exists():
        raise ValueError('Freeze the Sol membership baseline before applying receipts')
    frozen = read(baseline_path)
    _check_baseline(frozen, manifest)
    baseline = frozen['memberships']
    authorization = manifest.get('retry_authorization')
    retries = authorization['papers'] if authorization is not None else {}
    parent = None
    queued = {item['paper']['id']: item for item in all_papers}
    with source_lock(source, wait=True):
        if (stage / 'pending.json').exists():
            if not write:
                raise ValueError('A prior Sol transaction is pending recovery')
            finish_transaction(stage, targets)
        if not items:
            return []
        data = read(source)
        links = load_links(targets[1])
        registry = read(targets[2])
        if registry['schema_version'] != VERSION:
            raise ValueError('Unsupported extraction review registry')

        paper_ids = {item['paper']['id'] for item, _ in items}
        paper_index = {paper['id']: paper for paper in data['papers'] if paper['id'] in paper_ids}
        manual_exclusions = {decision['fingerprint'] for record in registry['papers'].values()
                             for decision in record.get('manual_exclusions', [])}
        excluded_entries = None
        results, changed_papers, journal_needed = [], set(), False
        for item, path in items:
            paper_id = item['paper']['id']
            arxiv = item['paper']['arxiv']
            status = {'arxiv': arxiv}
            results.append(status)
            path = Path(path)
            if (queued.get(paper_id) != item
                    or path.resolve() != run / 'jobs' / job_id(arxiv) / 'review.json'):
                status.update(state='apply_blocked', reason='Receipt is outside the frozen paper job')
                continue
            try:
                receipt_bytes = path.read_bytes()
                saved = json.loads(receipt_bytes)
                row = saved['review']
                status['state'] = row['state']
                available_approval = _available_inventory_approval(path, saved, item, manifest)
                accepted = (row['state'] == 'ready' and row.get('outcome') in ('entries', 'skip')
                            and (row.get('coverage') == 'full_text' or available_approval is not None))
                unresolved = (row.get('coverage') == 'full_text' and row['state'] == 'retry'
                              and row.get('outcome') == 'retry')
                if not (accepted or unresolved):
                    continue
                record = registry['papers'].get(paper_id, {})
                paper = paper_index.get(paper_id)
                receipt_hash = sha256(receipt_bytes).hexdigest()
                prior = record.get('sol', {})
                if (paper is None or paper['arxiv'] != arxiv or not _same_terra_record(record, item)):
                    raise ValueError('Current paper version or Terra decision changed')
                if applied_receipt_matches(record, paper, item, receipt_hash):
                    status.update(state='already_applied', decision=prior['state'])
                    continue
                if record_digest(record) != frozen['review_digests'].get(paper_id):
                    raise ValueError('Current Terra registry record changed')
                if authorization is not None:
                    if parent is None:
                        parent = _retry_parent(run, authorization)
                    if parent[1].get(paper_id) != item:
                        raise ValueError(f'Sol retry parent manifest does not bind the comparison for {arxiv}')
                if paper_id in retries:
                    _check_retry(item, record, retries[paper_id], parent)
                    if retries[paper_id]['membership'] != baseline.get(paper_id):
                        raise ValueError('Sol retry membership differs from the frozen baseline')
                elif 'linked_inventory_authorization' in manifest:
                    _check_linked_inventory(record, baseline.get(paper_id))
                elif not review_route(record)['needs_sol']:
                    raise ValueError('Current Terra registry record changed')
                before = capture(data, links, paper)
                current = memberships(before, {paper_id})
                if current[paper_id] != baseline.get(paper_id):
                    raise ValueError('Current inventory changed after the Sol baseline')
                if before['links'] is not None and before['links'].get('arxiv') != arxiv:
                    raise ValueError('Luna annotation receipt belongs to another paper version')
                extraction = _verify_receipt(path, saved, item, manifest)
                # Reject policy collisions before replace_inventory mutates the batch.
                # One withdrawn theory must not stop unrelated saved decisions.
                if accepted and row['entries'] and manual_exclusions:
                    if excluded_entries is None:
                        excluded_entries = [entry for entry in data['entries']
                                            if fingerprint(entry['specification']) in manual_exclusions]
                    for candidate in row['entries']:
                        forbidden = fingerprint(candidate['specification']) in manual_exclusions
                        group = sorted((factor['family'], factor['rank'])
                                       for factor in candidate['specification']['gauge_factors'])
                        if not forbidden:
                            forbidden = any(
                                group == sorted((factor['family'], factor['rank'])
                                                for factor in entry['specification']['gauge_factors'])
                                and equivalent_inventories(entry, candidate)
                                for entry in excluded_entries)
                        if forbidden:
                            raise ValueError(f'{arxiv} proposed a manually withdrawn theory')
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError) as error:
                status.update(state='apply_blocked', reason=str(error))
                continue

            decision = {
                'arxiv': arxiv, 'model': MODEL, 'reasoning': saved.get('reasoning'),
                'receipt_sha256': receipt_hash, 'finished': saved['finished'],
                'result_sha256': row['result_sha256'],
                'provenance': saved['provenance'],
                'state': 'definitive' if accepted else 'unresolved', 'outcome': row['outcome'],
                'reason': row['reason'], 'confidence': row['confidence'],
                'uncertainty_reason': row['uncertainty_reason'], 'fingerprints': [], 'entries': [],
            }
            if available_approval is not None:
                decision.update(coverage=row['coverage'],
                                inventory_scope='independently_complete_inventories',
                                available_source_approval=available_approval)
            if accepted:
                entry_ids = replace_inventory(data, links, paper, row['entries'], before['entries'], extraction)
                for entry in data['entries']:
                    if entry['id'] in entry_ids:
                        key = fingerprint(entry['specification'])
                        if key in manual_exclusions:
                            raise ValueError(f'{arxiv} proposed a manually withdrawn theory')
                        decision['entries'].append({
                            'entry_id': entry['id'], 'fingerprint': key, 'checked': True,
                            'spacetime': {key: entry['spacetime'][key] for key in ('algebra', 'N')
                                          if key in entry['spacetime']},
                        })
                decision['fingerprints'] = sorted({entry['fingerprint'] for entry in decision['entries']})
                changed_papers.add(paper_id)
                status['theories'] = len(decision['entries'])
            if write:
                backup = path.with_name('before-sol.json')
                if not backup.exists():
                    write_json(backup, {'inventory': before, 'terra_review': record})
            if prior:
                record.setdefault('previous_sol', []).append(prior)
            record['sol'] = decision
            scope_inventory_record(record)
            status['state'] = decision['state']
            journal_needed = True

        if changed_papers:
            validate(data, _specification_cache=specification_cache)
            _validate_export_changes(data, changed_papers, export_cache if export_cache is not None else set())
        if write and journal_needed:
            stage.mkdir(exist_ok=True)
            expected = {}
            for target, value in zip(targets, (data, links, registry)):
                if not changed_papers and target != targets[2]:
                    continue
                staged = stage / target.name
                write_json(staged, value)
                staged.chmod(target.stat().st_mode & 0o777)
                expected[target.name] = {'before': digest(target), 'after': digest(staged)}
            write_json(stage / 'pending.json', expected)
            finish_transaction(stage, [target for target in targets if target.name in expected])
        return results
