"""Deterministic navigation topics from version-pinned titles and abstracts.

No model interpretation, body-text search, network access, or model calls.
The frozen metadata input makes website generation independent of the corpus.
"""
from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata
import xml.etree.ElementTree as ET
from urllib.parse import urlencode

from .catalogue import ROOT, SOURCE

DICTIONARY = ROOT/'atlas/topic-keywords.json'
METADATA = ROOT/'atlas/topic-metadata.json.gz'
METHOD = 'title-abstract-keywords-1'


def plain(text):
    """Render harmless TeX text formatting, without executing any source."""
    text = re.sub(r'\\(?:cite\w*|ref|label)\*?(?:\[[^\]]*\])?\{[^{}]*\}', ' ', text)
    text = re.sub(r'\\[\'`^"~=.]\s*\{?([A-Za-z])\}?', r'\1', text)
    text = re.sub(r'\\(?:textbf|textit|textrm|textsf|emph|mathrm|mathbf|mbox)\b', '', text)
    text = re.sub(r'\\(?:begin|end)\s*\{[^{}]*\}', ' ', text)
    text = text.replace('~', ' ').replace('\\-', '').replace('\\&', '&')
    text = re.sub(r'\\[A-Za-z@]+\b', ' ', text)
    return ' '.join(text.translate(str.maketrans({'{':'', '}':'', '$':''})).split())


def normalize(text):
    text = plain(text)
    text = ''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c)).lower()
    text = text.replace('flavour', 'flavor').replace('technicolour', 'technicolor')
    text = re.sub(r'[-\u2010-\u2015\u2212]', ' ', text)
    text = re.sub(r'\bsee\s+saw\b', 'seesaw', text)
    text = re.sub(r'\bfreeze\s*(in|out)\b', r'freeze \1', text)
    text = re.sub(r'\bco\s*annihilation(s?)\b', r'coannihilation\1', text)
    text = re.sub(r'\btype\s+(1|2|3)\b', lambda m: 'type '+{'1':'i','2':'ii','3':'iii'}[m[1]], text)
    return ' '.join(re.findall(r'[^\W_]+', text, re.UNICODE))


def compile_terms(dictionary):
    result = {}
    for kind in ('problems', 'mechanisms'):
        result[kind] = []
        for term in dictionary[kind]['terms']:
            aliases = []
            for alias in term['aliases']:
                # Preserve case-sensitive whole acronyms before normalizing.
                acronyms = re.findall(r'\b[A-Z]{2,}\b', alias)
                literal = normalize(alias)
                aliases.append((alias, literal, re.compile(r'(?<!\w)'+re.escape(literal)+r'(?!\w)'), acronyms))
            result[kind].append((term['id'], aliases))
    return result


def matches(record, terms):
    result = {kind: {} for kind in terms}
    for field in ('title', 'abstract'):
        original = record.get(field) or ''
        normalized = normalize(original)
        for kind, definitions in terms.items():
            for term_id, aliases in definitions:
                for alias, literal, pattern, acronyms in aliases:
                    if literal not in normalized:
                        continue
                    if any(not re.search(r'(?<!\w)'+re.escape(a)+r'(?!\w)', original) for a in acronyms):
                        continue
                    if pattern.search(normalized):
                        result[kind].setdefault(term_id, []).append({'field': field, 'alias': alias,
                            'quote': original})
                        break  # One visible alias per field is enough; keep both fields.
    return result


def abstract_from_tex(text):
    """Accept literal abstract environments/macros only; never body fallbacks."""
    from .tex_source import _strip_comments, _group, _COMMAND, _DEFINITION, _definition_end
    text = _strip_comments(text)
    # Definitions are not visible text, including definitions of abstract macros.
    out, cursor = [], 0
    for match in _COMMAND.finditer(text):
        if match.start() < cursor:
            continue
        if match[1] in _DEFINITION:
            try:
                end = _definition_end(text, match.end(), match[1])
            except ValueError:
                return None
            out.append(text[cursor:match.start()]); cursor = end
    out.append(text[cursor:]); text = ''.join(out)
    candidates = re.findall(r'\\begin\s*\{abstract\}(.*?)\\end\s*\{abstract\}', text, re.S)
    for match in re.finditer(r'\\abstract\b', text):
        try:
            value, _ = _group(text, match.end())
        except ValueError:
            continue
        candidates.append(value)
    values = {plain(value) for value in candidates if len(plain(value)) >= 40}
    return values.pop() if len(values) == 1 else None


def collect_one(arguments):
    paper, corpus = arguments
    from .corpus import paper_dir
    from .papers import arxiv_id
    from .citations import base_id
    record = {'arxiv': paper.get('arxiv'), 'title': paper['title'], 'abstract': None,
              'abstract_status': 'unavailable'}
    try:
        identifier = arxiv_id(paper['arxiv'])
        base = base_id(identifier)
        directory = paper_dir(Path(corpus), base, identifier[len(base):])
        meta = json.loads((directory/'meta.json').read_text())
        if meta.get('arxiv') != base or meta.get('version') != identifier[len(base):]:
            raise ValueError('Corpus version mismatch')
        candidates = {}
        for item in meta.get('files', []):
            if not item['path'].lower().endswith(('.tex', '.ltx', '.latex')):
                continue
            source_directory = directory/'source'
            path = source_directory/item['path']
            if path.is_symlink() or not path.resolve().is_relative_to(source_directory.resolve()):
                continue
            raw = path.read_bytes()
            if sha256(raw).hexdigest() != item['sha256']:
                continue
            text = raw.decode('utf-8', errors='replace')
            if not re.search(r'\\(?:begin\s*\{abstract\}|abstract\b)', text):
                continue
            abstract = abstract_from_tex(text)
            if abstract:
                candidates.setdefault(abstract, []).append(item['sha256'])
        if len(candidates) == 1:
            record['abstract'], hashes = next(iter(candidates.items()))
            record.update(abstract_status='available', abstract_source='retained-arxiv-tex',
                          source_sha256=sorted(hashes))
        elif candidates:
            record['abstract_status'] = 'ambiguous'
    except (OSError, ValueError, KeyError, TypeError):
        pass  # Explicit incomplete coverage; no guessed abstract.
    return paper['id'], record


def collect(source=SOURCE, target=METADATA, corpus=None):
    from .corpus import CORPUS
    catalogue = json.loads(Path(source).read_bytes())
    linked = {r['paper_id'] for entry in catalogue['entries'] for r in entry['references']}
    papers = sorted((p for p in catalogue['papers'] if p['id'] in linked), key=lambda p: p['id'])
    records = {}
    with ProcessPoolExecutor(max_workers=4) as pool:
        for index, (pid, record) in enumerate(pool.map(collect_one,
                ((p, str(corpus or CORPUS)) for p in papers), chunksize=25), 1):
            records[pid] = record
            if index % 1000 == 0:
                print(f'Collected {index}/{len(papers)} title/abstract records', flush=True)
    payload = {'schema_version': 'atlas-topic-metadata-1', 'papers': records}
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    Path(target).write_bytes(gzip.compress(raw, mtime=0))
    print(json.dumps({'papers': len(records), 'abstracts': dict(Counter(r['abstract_status'] for r in records.values())),
                      'compressed_bytes': Path(target).stat().st_size}), flush=True)


def fetch_missing(target=METADATA, batch_size=50):
    """Fill missing fields using exact-version arXiv Atom metadata, paced serially."""
    from .papers import ArxivClient, ATOM, arxiv_id, RetrievalBlocked
    saved = json.loads(gzip.decompress(Path(target).read_bytes()))
    wanted = [(pid, r) for pid, r in saved['papers'].items() if not r.get('abstract') and r.get('arxiv')]
    client = ArxivClient()
    for offset in range(0, len(wanted), batch_size):
        batch = wanted[offset:offset+batch_size]
        lookup = {arxiv_id(r['arxiv']): pid for pid, r in batch}
        url = 'https://export.arxiv.org/api/query?'+urlencode({'id_list': ','.join(lookup), 'max_results': len(batch)})
        try:
            raw = client.get(url)
            for item in ET.fromstring(raw).findall(ATOM+'entry'):
                identifier = item.findtext(ATOM+'id', '').split('/abs/')[-1]
                if identifier not in lookup:
                    continue  # Never substitute the latest or a different version.
                title = ' '.join(item.findtext(ATOM+'title', '').split())
                abstract = ' '.join(item.findtext(ATOM+'summary', '').split())
                if not title or not abstract:
                    continue
                saved['papers'][lookup[identifier]].update(title=title, abstract=abstract,
                    abstract_status='available', abstract_source='arxiv-atom', source_sha256=[sha256(raw).hexdigest()])
        except RetrievalBlocked:
            raise
        except Exception as error:
            print(f'Metadata batch {offset//batch_size+1}: {error}', flush=True)
        temporary = Path(target).with_suffix('.tmp')
        temporary.write_bytes(gzip.compress(json.dumps(saved, ensure_ascii=False, sort_keys=True,
            separators=(',', ':')).encode(), compresslevel=1, mtime=0))
        temporary.replace(target)
        print(f'Metadata batches: {min(offset+batch_size,len(wanted))}/{len(wanted)}; '
              f'abstracts available: {sum(bool(r.get("abstract")) for r in saved["papers"].values())}', flush=True)


def preview(kind, source=SOURCE, metadata=METADATA, dictionary=DICTIONARY):
    from .spacetime import public_catalogue_bytes
    definition_raw = Path(dictionary).read_bytes()
    definitions = json.loads(definition_raw)
    metadata_raw = Path(metadata).read_bytes()
    saved = json.loads(gzip.decompress(metadata_raw))
    catalogue_raw = public_catalogue_bytes(Path(source).read_bytes(), Path(source).resolve().parent.parent)
    catalogue = json.loads(catalogue_raw)
    terms = compile_terms(definitions)
    records, paper_matches = saved['papers'], {}
    papers = {p['id']: p for p in catalogue['papers']}
    linked = {r['paper_id'] for entry in catalogue['entries'] for r in entry['references']}
    for pid in sorted(linked):
        paper = papers[pid]
        record = records.get(pid)
        if not paper.get('arxiv'):
            # Historical non-arXiv references remain in the catalogue, but are
            # outside this title/abstract arXiv navigation index.
            record = {'title': None, 'abstract': None, 'arxiv': None}
        elif record is None or record['arxiv'] != paper.get('arxiv'):
            record = {'title': paper['title'], 'abstract': None, 'arxiv': paper.get('arxiv')}
        paper_matches[pid] = (record, matches(record, terms)[kind])
    layer = definitions[kind]
    payload = {'method': METHOD, 'dictionaryVersion': definitions['version'],
               'dictionarySha256': sha256(definition_raw).hexdigest(),
               'metadataSha256': sha256(metadata_raw).hexdigest(),
               'currentCatalogueSha256': sha256(catalogue_raw).hexdigest(),
               'categories': deepcopy(layer['categories']),
               kind: [{**deepcopy(term), 'include': 'Keywords in a linked paper’s title or abstract: '+
                       '; '.join(term['aliases'])+'.', 'main_idea': 'Title/abstract keywords: '+
                       '; '.join(term['aliases'])+'.'} for term in layer['terms']],
               'assessed': [], 'coverage': {}, 'links': {}}
    for entry in catalogue['entries']:
        eid = entry['id']; total = complete = 0
        for ref in entry['references']:
            pid = ref['paper_id']; record, found = paper_matches[pid]
            total += 1
            complete += bool(record.get('title') and record.get('abstract'))
            for term, evidence in found.items():
                row = {'paperId': pid, 'method': METHOD,
                       'matches': [{'field': hit['field'], 'alias': hit['alias']} for hit in evidence],
                       'evidence': [{'quote': hit['quote'], 'locator': hit['field'].capitalize()} for hit in evidence]}
                payload['links'].setdefault(eid, {}).setdefault(term, []).append(row)
        if complete == total:
            payload['assessed'].append(eid)
        payload['coverage'][eid] = {'papers': total, 'complete': complete}
    payload['assessed'].sort()
    payload['summary'] = {'linkedPapers': len(linked),
                          'completePapers': sum(bool(r.get('title') and r.get('abstract')) for r, _ in paper_matches.values()),
                          'matchedEntries': len(payload['links']),
                          'entryTopicLinks': sum(len(terms) for terms in payload['links'].values())}
    return payload


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--collect', action='store_true')
    parser.add_argument('--fetch-missing', action='store_true')
    parser.add_argument('--source', type=Path, default=SOURCE)
    args = parser.parse_args()
    if args.collect:
        collect(args.source)
    elif args.fetch_missing:
        fetch_missing()
    else:
        for kind in ('problems', 'mechanisms'):
            print(kind, json.dumps(preview(kind, args.source)['summary']))


if __name__ == '__main__':
    main()
