"""Resolve cited primary works for attribution, retaining explicit access gaps."""
from hashlib import sha256
from functools import lru_cache
from contextlib import nullcontext
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time
from urllib.parse import urlencode, urlparse
from urllib.request import Request, build_opener, HTTPRedirectHandler

from .attribution_sources import prepared_source
from .catalogue import ROOT, exclusive_lock, write_json
from .citations import MetadataClient, SOURCE

CACHE = ROOT / 'output/attribution-terra/primary-cache'
RESOLVER_VERSION = 'primary-resolver-3'
METADATA_FIELDS = ('titles', 'authors.full_name', 'dois', 'arxiv_eprints',
                   'publication_info', 'earliest_date', 'documents')
ARXIV = re.compile(r'(?<![\w-])(?:[a-z-]+/\d{7}|\d{4}\.\d{4,5})(?:v[1-9]\d*)?', re.I)
DOI = re.compile(r'10\.\d{4,9}/[-._;()/:A-Z0-9]+', re.I)
ALLOWED_HOSTS = {'inspirehep.net', 'cds.cern.ch', 'arxiv.org', 'export.arxiv.org',
                 'journals.aps.org', 'link.aps.org', 'scoap3-prod-backend.s3.cern.ch',
                 'api.crossref.org'}


def _hash(data):
    return sha256(data).hexdigest()


def _safe(url):
    p = urlparse(url)
    if p.scheme != 'https' or p.hostname not in ALLOWED_HOSTS or p.username or p.password or p.port not in (None, 443):
        raise ValueError('Unsupported primary-source URL')
    return url


class _Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _safe(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _download(url, maximum):
    _safe(url)
    CACHE.mkdir(parents=True, exist_ok=True)
    with exclusive_lock(CACHE / 'network.lock', wait=True):
        clock = CACHE / 'network-time.json'
        try: last = json.loads(clock.read_text())['last']
        except (OSError, ValueError, KeyError): last = 0
        time.sleep(max(0, 3.1 - (time.time() - last)))
        try:
            request = Request(url, headers={'User-Agent':'bsm-atlas/1 attribution research', 'Accept':'application/pdf, application/json'})
            from .request_gate import arxiv_slot
            gate = arxiv_slot() if urlparse(url).hostname in {'arxiv.org', 'export.arxiv.org'} else nullcontext()
            with gate, build_opener(_Redirect()).open(request, timeout=45) as response:
                final = _safe(response.geturl())
                data = response.read(maximum + 1)
                if len(data) > maximum: raise ValueError('Response exceeds size limit')
                return data, final
        finally:
            write_json(clock, {'last':time.time()})


def _metadata_query(query):
    url = SOURCE + '?' + urlencode({'q':query, 'size':20, 'fields':','.join(METADATA_FIELDS)})
    data, final = _download(url, 2_000_000)
    result = json.loads(data)
    hits = result.get('hits', {})
    total = hits.get('total', 0)
    if isinstance(total, dict): total = total.get('value', 0)
    if total > 20: raise ValueError('Ambiguous INSPIRE search: too many matches')
    return hits.get('hits', []), {'url':final, 'sha256':_hash(data)}


def _candidate_metadata(record):
    m = record.get('metadata', {})
    return {'title':next((x.get('title','') for x in m.get('titles',[]) if x.get('title')), ''),
            'authors':'; '.join(x.get('full_name','') for x in m.get('authors',[]) if x.get('full_name')),
            'date':str(m.get('earliest_date') or m.get('publication_info',[{}])[0].get('year','')),
            'date_precision':{10:'day',7:'month'}.get(len(str(m.get('earliest_date',''))), 'year'),
            'inspire_id':str(record.get('id','')), 'metadata_verified':True}


def _known(value):
    value = str(value or '').strip()
    if value.lower().strip('. ') in {'not supplied', 'unknown', 'not known', 'n/a', 'none', 'unspecified', 'not available', 'unavailable'}:
        return ''
    return value


def _author_tokens(value):
    return list(dict.fromkeys(x for x in re.findall(r'[a-z]+', _known(value).lower())
                              if len(x) > 2 and x not in {'and', 'the', 'von', 'van', 'de', 'del'}))


def _select(citation, hits, doi=None, arxiv=None):
    selected = []
    surnames = _author_tokens(citation.get('authors',''))
    year = re.search(r'\b(?:19|20)\d{2}\b', str(citation.get('date','')))
    title = re.sub(r'\W+', '', _known(citation.get('title','')).lower())
    for hit in hits:
        m = hit.get('metadata', {})
        if doi:
            if doi.lower() not in [str(x.get('value','')).lower() for x in m.get('dois',[])]: continue
        if arxiv:
            base = re.sub(r'v[1-9]\d*$', '', arxiv).lower()
            if base not in [re.sub(r'v[1-9]\d*$', '', str(x.get('value',''))).lower() for x in m.get('arxiv_eprints',[])]: continue
        if not doi and not arxiv:
            meta = _candidate_metadata(hit)
            author_text = meta['authors'].lower()
            if not surnames or not all(x in author_text for x in surnames): continue
            if year and year.group() not in json.dumps(m.get('publication_info',[])) and not meta['date'].startswith(year.group()): continue
            if title and title != re.sub(r'\W+', '', meta['title'].lower()): continue
        reference = str(citation.get('bibliography','') or citation.get('citation',''))
        if not doi and not arxiv and reference and len(re.findall(r'(?<!\d)\d{2,4}(?!\d)', reference)) >= 2:
            publications = m.get('publication_info', [])
            volumes_pages = [(str(p.get('journal_volume','')), str(p.get('page_start',''))) for p in publications]
            if not any(v and page and re.search(r'(?<!\d)'+re.escape(v)+r'(?!\d)', reference) and re.search(r'(?<!\d)'+re.escape(page)+r'(?!\d)', reference) for v,page in volumes_pages): continue
        selected.append(hit)
    if len(selected) != 1: raise ValueError('INSPIRE identity unresolved or ambiguous ('+str(len(selected))+' matches)')
    return selected[0]


def _gap(citation, error):
    key = _hash(json.dumps(citation, sort_keys=True, ensure_ascii=False).encode())[:20]
    return {'source_id':'unavailable-'+key, 'text':'', 'provenance':{'error':str(error)},
            'metadata':dict(citation, error=str(error)), 'url':citation.get('url',''), 'complete':False}


def _doi_value(value):
    value = value.rstrip('.,;')
    while value.endswith(')') and value.count(')') > value.count('('):
        value = value[:-1]
    return value


def _crossref_doi(citation):
    """Resolve a printed reference using multiple exact facts, never its score."""
    reference = _known(citation.get('bibliography')) or _known(citation.get('citation'))
    if len(reference) < 20: raise ValueError('Insufficient printed bibliography for DOI lookup')
    plain = re.sub(r'\\(?:bibitem|artref|bookref)(?:\[[^]]*\])?\s*\{[^}]*\}', '', reference)
    plain = re.sub(r'\\[A-Za-z]+', ' ', plain).replace('{',' ').replace('}',' ')
    # A grouped bibitem is not a single identity, even when its papers share a year.
    printed_years = re.findall(r'\b(?:19|20)\d{2}\b', plain)
    if len(printed_years) > 1:
        raise ValueError('Printed reference may contain multiple works')
    years = re.findall(r'\b(?:19|20)\d{2}\b', _known(citation.get('date')) or plain)
    if len(set(years)) != 1: raise ValueError('Printed reference has no unique year')
    year = years[0]
    url = 'https://api.crossref.org/works?' + urlencode({
        'query.bibliographic':plain[:2500], 'rows':5,
        'select':'DOI,title,author,published,issued,volume,page'})
    raw, final = _download(url, 2_000_000)
    matches = {}
    normalized = lambda s: re.sub(r'\W+', '', str(s).casefold())
    title = normalized(_known(citation.get('title')))
    for item in json.loads(raw).get('message',{}).get('items',[]):
        dates = (item.get('published') or item.get('issued') or {}).get('date-parts',[])
        if not dates or not dates[0] or str(dates[0][0]) != year: continue
        families = [a.get('family','').strip() for a in item.get('author',[])]
        if not any(name and re.search(r'(?<!\w)'+re.escape(name)+r'(?!\w)', plain, re.I) for name in families): continue
        exact_title = len(title)>15 and any(normalized(t)==title for t in item.get('title',[]))
        volume, page = str(item.get('volume','')), str(item.get('page','')).split('-')[0]
        exact_location = bool(volume and page and re.search(r'(?<!\w)'+re.escape(volume)+r'(?!\w)',plain,re.I)
                              and re.search(r'(?<!\w)'+re.escape(page)+r'(?!\w)',plain,re.I))
        if not (exact_title or exact_location): continue
        doi = item.get('DOI','')
        if DOI.fullmatch(doi): matches[doi.casefold()] = doi
    if len(matches) != 1: raise ValueError('Printed-reference DOI unresolved or ambiguous ('+str(len(matches))+' matches)')
    return next(iter(matches.values())), {'url':final,'sha256':_hash(raw),
        'match_policy':'unique author/year plus exact title or volume/page'}


@lru_cache(maxsize=1)
def _catalogue_papers():
    try:
        data = json.loads((ROOT / 'atlas/catalogue.json').read_text())
        return {p['arxiv']:p for p in data.get('papers',[]) if p.get('arxiv')}
    except (OSError, ValueError):
        return {}


def _catalogue_metadata(identifier):
    row = _catalogue_papers().get(identifier)
    if not row or not row.get('title') or not row.get('authors'): return None
    base = identifier.split('/')[-1]
    if not re.match(r'^\d{4}', base): return None
    year = int(base[:2]); year += 1900 if year >= 90 else 2000
    month = base[2:4]
    if not 1 <= int(month) <= 12: return None
    return {'title':row['title'], 'authors':row['authors'], 'date':f'{year}-{month}',
            'date_precision':'month', 'metadata_verified':True,
            'metadata_source':'atlas catalogue, exact arXiv version; date is identifier submission month'}


def _from_arxiv(identifier, citation, extra=None, *, allow_pdf=True):
    version = identifier if re.search(r'v[1-9]\d*$', identifier) else identifier+'v1'
    metadata = {k:citation.get(k,'') for k in ('title','authors','date','date_precision')}
    metadata['metadata_verified'] = bool(extra and extra.get('inspire_metadata'))
    local = _catalogue_metadata(version)
    if local and not metadata['metadata_verified']:
        metadata.update(local)
    metadata.update({'arxiv':version, 'paper_id':'arxiv-'+version.replace('/','-').replace('.','-')})
    choice = 'explicit citation version' if version == identifier else 'earliest arXiv version v1; citation did not specify version'
    try:
        p = prepared_source(version)
    except (ValueError, OSError) as error:
        if not allow_pdf: raise
        # Missing retained TeX is a source-access problem, not a lost identifier.
        # The official exact-version PDF is another complete primary source.
        provenance = dict(extra or {}, version_choice=choice, tex_preparation_error=str(error))
        return _pdf('https://arxiv.org/pdf/'+version, metadata, provenance)
    p['provenance']['version_choice'] = choice
    if extra: p['provenance'].update(extra)
    return {'source_id':metadata['paper_id'], 'text':p['text'], 'provenance':p['provenance'],
            'metadata':metadata, 'url':p['url'], 'complete':True, 'parts':p['parts']}


def _pdf(url, metadata, extra):
    pdf, final = _download(url, 20_000_000)
    if not pdf.startswith(b'%PDF-'): raise ValueError('Publisher did not provide a PDF')
    with tempfile.TemporaryDirectory() as d:
        path = Path(d)/'paper.pdf'; path.write_bytes(pdf)
        result = subprocess.run(['pdftotext','-layout',str(path),'-'], capture_output=True, timeout=60, check=True)
    text = result.stdout.decode('utf-8', errors='replace')
    if len(text.strip()) < 100: raise ValueError('PDF has no usable extracted text')
    key = _hash(pdf)
    (CACHE/(key+'.pdf')).write_bytes(pdf)
    return {'source_id':metadata.get('paper_id') or 'inspire-'+metadata['inspire_id'], 'text':text, 'metadata':metadata,
            'url':('https://arxiv.org/abs/'+metadata['arxiv']) if metadata.get('arxiv') else final,
            'complete':True, 'provenance':dict(extra, download_url=final, pdf_sha256=key,
            text_sha256=_hash(text.encode()), pdf_path=str(CACHE/(key+'.pdf')), format='pdf text with form-feed page breaks')}


def _resolve(citation):
    blob = ' '.join(str(citation.get(k,'')) for k in ('arxiv','url','citation','title','bibliography'))
    arxiv = ARXIV.search(blob)
    local = None
    if arxiv:
        try:
            local = _from_arxiv(arxiv.group(), citation, allow_pdf=False)
            if local.get('metadata',{}).get('metadata_verified'): return local
        except (ValueError, OSError): pass
    doi_match = DOI.search(' '.join(str(v) for v in citation.values()))
    doi = _doi_value(doi_match.group()) if doi_match else None
    crossref = None
    if arxiv: query = 'arxiv:"'+re.sub(r'v[1-9]\d*$', '', arxiv.group())+'"'
    elif doi: query = 'doi:"'+doi+'"'
    else:
        authors = str(citation.get('authors',''))
        year = re.search(r'\b(?:19|20)\d{2}\b', str(citation.get('date','')))
        names = _author_tokens(authors)
        if not names or not year:
            if not citation.get('bibliography'): raise ValueError('Citation lacks DOI or sufficient author/year identity')
            doi, crossref = _crossref_doi(citation)
            query = 'doi:"'+doi+'"'
        else: query = ' and '.join(['a '+x for x in names]+['date '+year.group()])
    try:
        hits, provenance = _metadata_query(query)
        record = _select(citation, hits, doi, arxiv.group() if arxiv else None)
    except ValueError:
        if arxiv or doi or not citation.get('bibliography'): raise
        doi, crossref = _crossref_doi(citation)
        hits, provenance = _metadata_query('doi:"'+doi+'"')
        record = _select(citation, hits, doi)
    meta = _candidate_metadata(record)
    extra = {'inspire_metadata':provenance, 'inspire_id':str(record.get('id','')), 'metadata_verified':True}
    if crossref: extra['crossref_citation_lookup'] = crossref
    if arxiv:
        if local:
            # Reuse already obtained text; bind newly verified metadata to it.
            local['metadata'].update(meta)
            local['provenance'].update(extra)
            return local
        try: return _from_arxiv(arxiv.group(), meta, extra)
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            arxiv_error = str(error)
    else: arxiv_error = None
    eprints = record.get('metadata',{}).get('arxiv_eprints',[])
    if len(eprints) == 1:
        if not arxiv:
            try: return _from_arxiv(eprints[0]['value'], meta, extra)
            except (ValueError, OSError, subprocess.SubprocessError) as error: arxiv_error = str(error)
    if len(eprints)>1 and not arxiv: raise ValueError('INSPIRE record has ambiguous arXiv identifiers')
    docs = record.get('metadata',{}).get('documents',[])
    urls = [d.get('url','') for d in docs if d.get('url')]
    for item in record.get('metadata',{}).get('dois',[]):
        value = item.get('value','')
        if value.startswith('10.1103/PhysRevLett.'):
            urls.append('https://journals.aps.org/prl/pdf/'+value)
    errors=[arxiv_error] if arxiv_error else []
    for url in urls:
        try: return _pdf(url, meta, extra)
        except Exception as error: errors.append(str(error))
    gap = _gap(citation, 'No accessible primary full text' + (': '+'; '.join(errors) if errors else ' in INSPIRE record'))
    gap['metadata'].update(meta)
    gap['provenance'].update(extra)
    return gap


def resolve_followups(citations, *, known_sources=[]):
    CACHE.mkdir(parents=True, exist_ok=True)
    known = {x.get('source_id') for x in known_sources}
    result = []
    for citation in citations:
        if not isinstance(citation, dict): citation = {'citation':str(citation)}
        key = _hash((RESOLVER_VERSION + json.dumps(citation, sort_keys=True, ensure_ascii=False)).encode())
        path = CACHE/(key+'.json')
        with exclusive_lock(CACHE/(key+'.lock'), wait=True):
            if path.exists():
                try: item = json.loads(path.read_text())
                except (ValueError,OSError): item = None
                if item and item.get('complete') and (not item.get('provenance',{}).get('text_sha256') or _hash(item.get('text','').encode()) != item['provenance']['text_sha256']):
                    item = None
            else: item = None
            if item is None:
                try: item = _resolve(citation)
                except Exception as error: item = _gap(citation,error)
                write_json(path,item)
        if item['source_id'] not in known:
            result.append(item); known.add(item['source_id'])
    return result


def citation_bibliography(citation, text):
    """Recover named or numeric bibliography references from prepared full text."""
    result = dict(citation)
    if result.get('bibliography'): return result
    pattern = re.compile(r'\\(?:bibitem|artref|bookref)\s*(?:\[([^]]*)\]\s*)?\{([^}]+)\}')
    matches = list(pattern.finditer(text))
    entries = {}
    ambiguous = set()
    for i, match in enumerate(matches):
        stop = matches[i+1].start() if i+1<len(matches) else len(text)
        end = re.search(r'\\end\s*\{(?:thebibliography|references|document)|^SOURCE BIBLIOGRAPHY', text[match.end():stop], re.M)
        if end: stop = match.end()+end.start()
        body = text[match.start():stop].strip()
        if match[2] in entries and re.sub(r'\s+', ' ', entries[match[2]][1]) != re.sub(r'\s+', ' ', body):
            ambiguous.add(match[2])
        entries.setdefault(match[2], (match[1], body))
    label = str(citation.get('citation','')).strip()
    def matches_label(key, display):
        return (label == key or bool(re.search(r'(?<![\w:-])'+re.escape(key)+r'(?![\w:-])', label))
                or bool(display and label.strip('[] ') == display.strip()))
    selected = [body for key, (display, body) in entries.items() if matches_label(key, display)]
    if any(matches_label(key, entries[key][0]) for key in ambiguous):
        return result
    if not selected and not ambiguous:
        number = re.fullmatch(r'(?:Ref(?:erence)?\.?\s*)?\[?(\d+)\]?', label, re.I)
        if number and 1 <= int(number[1]) <= len(entries): selected = [list(entries.values())[int(number[1])-1][1]]
    if len(selected) == 1: result['bibliography'] = selected[0]
    return result


def review_sources(entry, luna):
    leads = luna.get('earliest_linked_papers',[])
    if not leads: return [_gap({}, 'No oldest linked paper metadata')]
    lead = leads[0]
    try: oldest = _from_arxiv(lead['arxiv'],lead)
    except Exception as error: oldest = _gap(lead,error)
    citations = []
    for cited in luna.get('priority_check',{}).get('earlier_proposals',[]):
        cited = dict(cited)
        if oldest.get('complete'): cited = citation_bibliography(cited, oldest['text'])
        citations.append(cited)
    return [oldest] + resolve_followups(citations, known_sources=[oldest])
