"""Build the static explorer and relational downloads from atlas/catalogue.json."""
from contextlib import closing
from copy import deepcopy
import csv
import io
import json
from pathlib import Path
import sqlite3
import tempfile

ROOT=Path(__file__).resolve().parent.parent
from .catalogue import load, identity, validate
from .catalogue_identity import normalize_spec
from .core_projection import attach_layers, spectrum_sort_key
from .presentation import matrix, compact_baseline
from .completion_provenance import display as completion_display
from .field_conventions import REPRESENTATION_CONVENTION
from .properties import assess as assess_properties, summary as property_summary

VERSION='gauge-matter-22'

def encoded(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))

def main_data(source=None, *, include_properties=True, _specification_cache=None, attribution_source=None, review_source=None):
    from .attribution_research import load_attributions
    from .authorship import authorship_data, attach_review, attach_associated_paper_credit
    from .attribution_review import load_reviews
    use_working_source=source is None
    legacy=attribution_source is not None or review_source is not None
    source=load() if use_working_source else validate(source, _specification_cache=_specification_cache)
    attributions=load_attributions(attribution_source) if attribution_source is not None else {}
    review_path=review_source
    reviews=load_reviews(review_path) if review_path is not None else {}
    source_papers={p['id']:p for p in source['papers']}
    entries=[]
    for item in source['entries']:
        entry=deepcopy(item); spec=entry['specification']; key=identity(spec)
        entry['identity']={'fingerprint':key['fingerprint'],'canonical':json.loads(key['canonical_json'])}
        attribution=attributions.get(entry['id'])
        if attribution and attribution['fingerprint']==key['fingerprint']:
            entry['attribution']=deepcopy(attribution)
        attach_review(entry, reviews)
        if legacy:
            attach_associated_paper_credit(entry, source_papers)
        else:
            from .paper_authorship import attach
            attach(entry,source_papers)
        if include_properties:
            entry['properties']=assess_properties(spec,key['fingerprint'])
        entry['paperIds']=[ref['paper_id'] for ref in entry['references']]
        entry['regime']=matrix(spec)
        completion=completion_display(entry)
        if completion is not None:entry['completionRegime']=completion
        entry['algebraExpanded']=' ⊕ '.join(a['label'] for a in entry['regime']['factors'])
        entry['algebraSignature']='+'.join(sorted(a['id'] for a in entry['regime']['factors']))
        entries.append(entry)
    cores,algebras,full=attach_layers(entries)
    templates={}
    for code,t in json.loads((ROOT/'atlas/reference_spectra.json').read_text()).items():
        s=normalize_spec(t['specification'])
        if s!=t['specification']:raise ValueError('Reference spectrum must be normalized')
        templates[code]={'name':t['name'],**matrix(s)}
    templates['F_SM']={**templates['R_SM'],'name':'SM fermions','rows':[r for r in templates['R_SM']['rows'] if r['lorentz']['component']!='S']}
    templates['H_SM']={**templates['R_SM'],'name':'SM Higgs','rows':[r for r in templates['R_SM']['rows'] if r['lorentz']['component']=='S']}
    for entry in entries:compact_baseline(entry['regime'],templates)
    entries.sort(key=lambda entry:spectrum_sort_key(entry['identity']['canonical'])+(entry['id'],))
    paper_entries={p['id']:[] for p in source['papers']}
    for entry in entries:
        for paper_id in entry['paperIds']:
            paper_entries[paper_id].append(entry['id'])
    papers=[{**p,'entryIds':sorted(paper_entries[p['id']])} for p in source['papers']]
    if not legacy:
        from .paper_authorship import data as authorship_data
    return {'version':VERSION,'schema_version':'bsm-atlas-export-1','representationConvention':REPRESENTATION_CONVENTION,
        'entries':entries,'papers':papers,'templates':templates,'cores':cores,
        'semisimpleAlgebras':algebras,'fullAlgebras':full,**authorship_data(entries),
        **({'propertySummary':property_summary(entries)} if include_properties else {}),
        'counts':{'entries':len(entries),'papers':len(papers),'linkedPapers':sum(bool(p['entryIds']) for p in papers),
                  'cores':len(cores),'semisimpleAlgebras':len(algebras),'fullAlgebras':len(full)}}

def csv_text(headers,rows):
    out=io.StringIO(newline='')
    writer=csv.writer(out,lineterminator='\n');writer.writerow(headers);writer.writerows(rows)
    return out.getvalue()

def database(path,data):
    with closing(sqlite3.connect(path)) as con:
        con.execute('PRAGMA foreign_keys=ON')
        con.executescript((ROOT/'atlas/schema.sql').read_text())
        con.execute('INSERT INTO metadata VALUES (?,?)',('convention',VERSION))
        for author in data.get('authors',[]):
            con.execute('INSERT INTO authors VALUES (?,?,?,?,?,?)',
                (author['id'],author['kind'],author['name'],author.get('provider'),author.get('model'),author.get('orcid')))
        for p in data['papers']:
            extractor=p.get('extractor',{})
            con.execute('INSERT INTO papers VALUES (?,?,?,?,?,?,?,?)',
                (p['id'],p['arxiv'] or None,p['title'],p['authors'],
                 p.get('extraction_status','not_started'),
                 extractor.get('provider'),extractor.get('model'),extractor.get('reasoning')))
            if p.get('url') or p.get('date') or p.get('author_names'):
                from .bibliography import paper_url
                con.execute('INSERT INTO publication_details VALUES (?,?,?,?,?)',
                    (p['id'],paper_url(p),p.get('date'),p.get('date_precision'),encoded(p.get('author_names'))))
        for a in data['semisimpleAlgebras']:
            con.execute('INSERT INTO semisimple_algebras VALUES (?,?,?)',(a['id'],a['algebra'],encoded(a['canonical'])))
        for a in data['fullAlgebras']:
            con.execute('INSERT INTO full_gauge_algebras VALUES (?,?,?,?,?)',(a['id'],a['algebra'],a['semisimpleId'],a['abelianRank'],encoded(a['canonical'])))
        for c in data['cores']:
            con.execute('INSERT INTO nonabelian_cores VALUES (?,?,?,?)',(c['id'],c['algebra'],c['semisimpleId'],encoded(c['canonical'])))
        for e in data['entries']:
            s=e['specification']
            con.execute('INSERT INTO entries VALUES (?,?,?,?,?,?,?,?,?)',
                (e['id'],e['name'],s['schema_version'],encoded(s),e['identity']['fingerprint'],e['semisimpleId'],e['fullAlgebraId'],e['coreId'],None if 'completion_assumed' not in e else int(e['completion_assumed'])))
            con.execute('INSERT INTO entry_properties VALUES (?,?,?)',
                (e['id'],e['identity']['fingerprint'],encoded(e['properties'])))
            if 'attribution' in e:
                con.execute('INSERT INTO entry_attributions VALUES (?,?,?,?)',
                    (e['id'],e['identity']['fingerprint'],e['attribution']['status'],encoded(e['attribution'])))
            if 'attribution_review' in e:
                con.execute('INSERT INTO entry_attribution_reviews VALUES (?,?,?,?)',
                    (e['id'],e['identity']['fingerprint'],e['attribution_review']['decision'],encoded(e['attribution_review'])))
            for contribution in e.get('contributions',[]):
                actor=contribution['actor']
                con.execute('INSERT INTO entry_contributions VALUES (?,?,?,?,?,?,?,?,?,?)',
                    (e['id'],contribution['id'],contribution['action'],contribution['at'],actor['kind'],
                     actor['name'],actor.get('provider'),actor.get('model'),contribution.get('note'),encoded(contribution)))
            for ref in e['references']:
                con.execute('INSERT INTO entry_papers VALUES (?,?,?,?,?)',(e['id'],ref['paper_id'],encoded(ref.get('locators',[])),encoded(ref.get('parameter_names',{})),encoded(ref['assumed_parts']) if 'assumed_parts' in ref else None))
            for alias in e.get('aliases',[]):
                con.execute('INSERT INTO aliases VALUES (?,?,?)',(alias['id'],e['id'],alias['name']))
            for position,a in enumerate(s['gauge_factors']):
                con.execute('INSERT INTO gauge_factors VALUES (?,?,?,?,?)',(e['id'],a['id'],position,a['family'],a['rank']))
            for name,declaration in s.get('parameters',{}).items():
                con.execute('INSERT INTO entry_parameters VALUES (?,?,?)',(e['id'],name,declaration['domain']))
            for i,expression in enumerate(s.get('constraints',[])):
                con.execute('INSERT INTO entry_constraints VALUES (?,?,?)',(e['id'],i,expression))
            for i,f in enumerate(s['matter']):
                con.execute('INSERT INTO matter VALUES (?,?,?,?,?)',(e['id'],i,encoded(f['lorentz']),f['reality'],f['copies']))
                for a in s['gauge_factors']:
                    r=f['gauge_representations'][a['id']];symbolic=s['schema_version']=='field-content-3'
                    con.execute('INSERT INTO matter_representations VALUES (?,?,?,?,?,?)',
                        (e['id'],i,a['id'],encoded(r['dynkin']) if 'dynkin' in r else None,
                         r.get('charge') if not symbolic else None,r.get('charge') if symbolic else None))
        for link in data.get('entry_authors',[]):
            con.execute('INSERT INTO entry_authors VALUES (?,?,?,?,?,?,?,?,?)',
                (link['id'],link['entry_id'],link['author_id'],link['role'],link.get('date'),
                 link.get('date_precision'),link.get('event_id'),encoded(link.get('evidence',[])),link.get('recorded_at')))
        con.commit()
        if con.execute('PRAGMA integrity_check').fetchone()[0]!='ok' or con.execute('PRAGMA foreign_key_check').fetchall():
            raise ValueError('Invalid relational catalogue')

def version_script_assets(html,assets):
    """Version each expected script once, using the bytes that will be served."""
    from hashlib import sha256
    from html import escape
    from html.parser import HTMLParser
    from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

    offsets=[0]
    for line in html.splitlines(keepends=True):offsets.append(offsets[-1]+len(line))
    versions={name:sha256(content).hexdigest()[:16] for name,content in assets.items()}
    counts={name:0 for name in assets};replacements=[]

    class Scripts(HTMLParser):
        def handle_starttag(self,tag,attrs):
            self.script(tag,attrs,False)

        def handle_startendtag(self,tag,attrs):
            self.script(tag,attrs,True)

        def script(self,tag,attrs,closed):
            if tag!='script':return
            sources=[value for name,value in attrs if name=='src']
            for source in sources:
                if source is None:continue
                url=urlsplit(source);name=url.path.removeprefix('./')
                if url.scheme or url.netloc or name not in versions:continue
                if len(sources)!=1:raise ValueError('Duplicate src attribute for '+name)
                counts[name]+=1
                query=[(key,value) for key,value in parse_qsl(url.query,keep_blank_values=True) if key!='v']
                query.append(('v',versions[name]))
                source=urlunsplit((url.scheme,url.netloc,url.path,urlencode(query),url.fragment))
                updated='<script'+''.join(' '+key+('="'+escape(source if key=='src' else value,quote=True)+'"' if value is not None else '') for key,value in attrs)+(' />' if closed else '>')
                line,column=self.getpos();start=offsets[line-1]+column
                replacements.append((start,start+len(self.get_starttag_text()),updated))

    parser=Scripts();parser.feed(html);parser.close()
    for name,count in counts.items():
        if count!=1:raise ValueError('Expected one script reference to '+name+', found '+str(count))
    for start,end,replacement in reversed(replacements):html=html[:start]+replacement+html[end:]
    return html


def entry_csv(data):
    from .authorship import credited_proposal

    if data['entries'] and all(e.get('author_credit') for e in data['entries']):
        def clean_rows():
            for e in data['entries']:
                credit=e['author_credit'];props=e['properties']
                yield [e['id'],e['name'],e['algebraExpanded'],';'.join(e['paperIds']),e['identity']['fingerprint'],encoded(e['specification']),
                    props['anomalies']['perturbative']['status'],props['anomalies']['global']['status'],
                    props['parameters']['total']['value'],props['parameters']['physical']['value'],encoded(props),
                    ('true' if e['completion_assumed'] else 'false') if 'completion_assumed' in e else '',
                    encoded({ref['paper_id']:ref['assumed_parts'] for ref in e['references'] if 'assumed_parts' in ref}),
                    '; '.join(credit['authors']),credit['paper_id'],credit['date'],credit['date_precision'],credit['url'],encoded(e.get('contributions',[]))]
        return csv_text(['entry_id','name','gauge_algebra','paper_ids','fingerprint','specification_json',
            'perturbative_anomalies','global_cover_checks','total_parameters','physical_parameters','properties_json','completion_assumed','assumed_parts_json',
            'authors','author_paper_id','paper_date','paper_date_precision','paper_url','contributions_json'],clean_rows())

    def rows():
        for e in data['entries']:
            attribution=e.get('attribution') or {}
            review=e.get('attribution_review') or {}
            proposal=credited_proposal(attribution, review) or {}
            priority=attribution.get('priority_check') or {}
            proposals=review.get('proposals',[]) if review.get('decision') in {'confirmed','corrected'} else ([proposal] if proposal else [])
            original=proposal if proposal.get('claim')!='documented_proposal' else {}
            fallback=e.get('author_credit') or e.get('associated_paper_credit') or {}
            yield [e['id'],e['name'],e['algebraExpanded'],';'.join(e['paperIds']),e['identity']['fingerprint'],encoded(e['specification']),
                e['properties']['anomalies']['perturbative']['status'],e['properties']['anomalies']['global']['status'],
                e['properties']['parameters']['total']['value'],e['properties']['parameters']['physical']['value'],encoded(e['properties']),
                ('true' if e['completion_assumed'] else 'false') if 'completion_assumed' in e else '',
                encoded({ref['paper_id']:ref['assumed_parts'] for ref in e['references'] if 'assumed_parts' in ref}),
                attribution.get('status','pending'),'; '.join(original.get('authors',[])),original.get('date',''),
                encoded(e.get('attribution')),encoded(e.get('contributions',[])),
                '; '.join(name for item in proposals for name in item.get('authors',[])),'; '.join(item.get('date','') for item in proposals),
                proposal.get('claim','original_proposal') if proposal else '',
                'true' if attribution.get('status')=='needs_investigation' else 'false',
                priority.get('decision',''),priority.get('checked_paper_id',''),priority.get('checked_arxiv',''),
                encoded(priority.get('earlier_proposals',[])),review.get('decision','pending'),encoded(e.get('attribution_review')),
                '; '.join(name for item in proposals for name in item.get('authors',[])) or '; '.join(fallback.get('authors',[])),
                'paper_author' if e.get('author_credit') else 'earliest_paper_author' if fallback else ('literature_proposer' if proposal.get('claim')=='documented_proposal' else 'original_proposer') if proposal else '',
                proposal.get('date','') or fallback.get('date',''), proposal.get('url','') or fallback.get('url',''),encoded(e.get('author_credit') or e.get('associated_paper_credit'))]
    return csv_text(['entry_id','name','gauge_algebra','paper_ids','fingerprint','specification_json',
        'perturbative_anomalies','global_cover_checks','total_parameters','physical_parameters','properties_json','completion_assumed','assumed_parts_json',
        'attribution_status','original_authors','original_proposal_date','attribution_json','contributions_json','proposal_authors','proposal_date','proposal_claim',
        'needs_investigation','priority_decision','checked_paper_id','checked_arxiv','earlier_proposals_json','review_status','review_json',
        'credited_authors','credit_role','credit_date','credit_source_url','associated_paper_credit_json'],rows())


def write_outputs(data,check=False):
    payload=encoded(data)+'\n'
    outputs={'website/catalogue.json':(ROOT/'atlas/catalogue.json').read_text(encoding='utf-8'),
        'website/field-catalogue.json':payload,
        'website/field-catalogue-data.js':'window.FIELD_CATALOGUE = '+payload.rstrip()+';\n',
        'website/entry.schema.json':(ROOT/'atlas/entry.schema.json').read_text(),
        'website/catalogue.schema.json':(ROOT/'atlas/catalogue.schema.json').read_text(),
        'website/downloads/authors.csv':csv_text(['author_id','kind','name','provider','model','orcid'],
            ([a['id'],a['kind'],a['name'],a.get('provider'),a.get('model'),a.get('orcid')] for a in data.get('authors',[]))),
        'website/downloads/entry-authors.csv':csv_text(['link_id','entry_id','author_id','role','date','date_precision','event_id','evidence_json','recorded_at'],
            ([a['id'],a['entry_id'],a['author_id'],a['role'],a.get('date'),a.get('date_precision'),a.get('event_id'),encoded(a.get('evidence',[])),a.get('recorded_at')] for a in data.get('entry_authors',[]))),
        'website/downloads/field-catalogue.csv':entry_csv(data)}
    for kind,file in [('cores','nonabelian-cores'),('semisimpleAlgebras','semisimple-algebras'),('fullAlgebras','full-gauge-algebras')]:
        outputs['website/downloads/'+file+'.csv']=csv_text(['id','gauge_algebra','entry_ids','canonical_json'],
            ([g['id'],g['algebra'],';'.join(g['entryIds']),encoded(g['canonical'])] for g in data[kind]))
    html=(ROOT/'website/index.html').read_text(encoding='utf-8')
    public_bundle=(ROOT/'website/atlas-store.js').exists() and 'atlas-bootstrap.js' in html
    if public_bundle:
        from hashlib import sha256
        from .web_bundle import make_bundle
        from .snapshot import download_links
        annotations={}
        for kind,name,variable in [('problems','problem-data.js','ATLAS_PROBLEMS'),('mechanisms','mechanism-data.js','ATLAS_MECHANISMS')]:
            text=(ROOT/'website'/name).read_text()
            prefix='window.'+variable+' = '
            if not text.startswith(prefix):raise ValueError('Invalid annotation export')
            annotations[kind]=json.loads(text[len(prefix):].strip().removesuffix(';'))
        downloads=download_links(ROOT)
        files=make_bundle(data,annotations,source_sha256=sha256((ROOT/'atlas/catalogue.json').read_bytes()).hexdigest(),downloads=downloads,worker_source=(ROOT/'website/atlas-store.js').read_bytes()+b'\n'+(ROOT/'website/atlas-search-worker.js').read_bytes())
        outputs.update({'website/'+name:raw for name,raw in files.items()})
        import re
        fallback={'field-catalogue':'downloads/field-catalogue.csv','catalogue':'catalogue.json'}
        html=re.sub(r'(<a data-download="(catalogue|field-catalogue)" href=")[^"]*(")',
                    lambda match:match[1]+downloads.get(match[2],fallback[match[2]])+match[3],html)
        assets={name:(outputs.get('website/'+name) or (ROOT/'website'/name).read_bytes()) for name in ['atlas-bootstrap.js','atlas-store.js','field-catalogue.js','problem-explorer.js','connection-explorer.js']}
    else:
        assets={'field-catalogue-data.js':outputs['website/field-catalogue-data.js'].encode('utf-8'),'field-catalogue.js':(ROOT/'website/field-catalogue.js').read_bytes(),
                **{name:(ROOT/'website'/name).read_bytes() for name in ('problem-data.js','mechanism-data.js','problem-explorer.js','connection-explorer.js') if (ROOT/'website'/name).exists()}}
    outputs['website/index.html']=version_script_assets(html,assets)
    expected_data={name for name in outputs if name.startswith('website/data/')}
    actual_data={str(path.relative_to(ROOT)) for path in (ROOT/'website/data').rglob('*') if path.is_file()} if (ROOT/'website/data').exists() else set()
    if check and actual_data-expected_data:raise ValueError('Stale static data chunks')
    if not check:
        for name in actual_data-expected_data:(ROOT/name).unlink()
    for relative,content in outputs.items():
        path=ROOT/relative;raw=content.encode('utf-8') if isinstance(content,str) else content
        if check:
            if not path.exists() or path.read_bytes()!=raw:raise ValueError('Stale generated file: '+relative)
        else:
            path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
    target=ROOT/'website/downloads/field-catalogue.sqlite'
    with tempfile.TemporaryDirectory() as directory:
        temporary=Path(directory)/'catalogue.sqlite';database(temporary,data)
        if check:
            with closing(sqlite3.connect(temporary)) as new,closing(sqlite3.connect(target.resolve().as_uri()+'?mode=ro',uri=True)) as old:
                if list(new.iterdump())!=list(old.iterdump()):raise ValueError('Stale relational export')
        else:target.write_bytes(temporary.read_bytes())
    print('Catalogue:',data['counts'],'(verified)' if check else '(built)')
