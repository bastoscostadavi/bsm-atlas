"""Provenance survives exports without entering identity or the bootstrap."""
from copy import deepcopy
import csv
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from bsm_atlas.build import database, entry_csv, main_data
from bsm_atlas.catalogue import identity, normalize
from bsm_atlas.web_bundle import make_bundle

ROOT = Path(__file__).resolve().parent.parent


class AttributionExports(unittest.TestCase):
    def setUp(self):
        spec = normalize(json.loads((ROOT / 'atlas/examples/two-higgs-doublets.json').read_text()))
        self.source = {'schema_version': 'bsm-atlas-1',
            'papers': [{'id': 'p', 'arxiv': 'hep-ph/0011335v3', 'title': 'Linked paper', 'authors': 'Later Author'}],
            'entries': [{'id': 'test-entry', 'name': 'Test entry', 'specification': spec,
                'references': [{'paper_id': 'p'}],
                'contributions': [{'id': 'event-1', 'action': 'added', 'at': '2026-11-27T12:00:00Z',
                    'actor': {'kind': 'ai', 'name': 'Atlas assistant', 'provider': 'openai', 'model': 'test-model'}}]}]}
        self.record = {'entry_id': 'test-entry', 'fingerprint': identity(spec)['fingerprint'],
            'status': 'researched', 'earliest_linked_papers': [{'paper_id': 'p', 'arxiv': 'hep-ph/0011335v3',
                'title': 'Linked paper', 'authors': 'Later Author', 'date': '2000-11', 'date_precision': 'month'}],
            'original_proposal': {'authors': ['Original Author'], 'title': 'Original paper', 'date': '1973',
                'date_precision': 'year', 'url': 'https://example.org/original',
                'evidence': [{'url': 'https://example.org/original', 'locator': 'Introduction', 'quote': 'Model proposal.'}]},
            'investigated_at': '2026-11-27T12:00:00Z',
            'investigator': {'kind': 'ai', 'name': 'Research assistant', 'provider': 'openai', 'model': 'test-model'},
            'notes': 'Separate literature priority from catalogue history.', 'evidence': []}
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'attributions.json'

    def build(self, record=None):
        self.path.write_text(json.dumps({'schema_version': 'bsm-atlas-attributions-1', 'entries': [record or self.record]}))
        data = main_data(self.source, include_properties=False, attribution_source=self.path)
        data['entries'][0]['properties'] = {'anomalies': {'perturbative': {'status': 'cancels'}, 'global': {'status': 'not_assessed'}},
            'parameters': {'total': {'status': 'not_computed', 'value': None}, 'physical': {'status': 'not_computed', 'value': None}}}
        return data

    def test_attribution_attachment_is_explicit_and_fingerprint_bound(self):
        baseline = main_data(self.source, include_properties=False)
        self.assertNotIn('attribution', baseline['entries'][0])
        built = self.build()
        self.assertEqual(built['entries'][0]['attribution'], self.record)
        self.assertEqual(built['entries'][0]['identity'], baseline['entries'][0]['identity'])
        stale = deepcopy(self.record); stale['fingerprint'] = '0' * 64
        self.assertNotIn('attribution', self.build(stale)['entries'][0])

    def test_review_export_preserves_original_and_identity(self):
        from bsm_atlas.attribution_review import digest, method_hash, PROTOCOL, MODEL
        self.build()
        evidence = {'source_id': 'correct-source', 'locator': 'Introduction', 'quote': 'Model proposal.'}
        proposal = {**self.record['original_proposal'], 'source_id': 'correct-source',
                    'authors': ['Correct Author'], 'date': '1972', 'evidence': [evidence]}
        sources = [{'source_id': 'correct-source', 'url': proposal['url'], 'complete': True,
                    'text_sha256': 'a' * 64, 'metadata': {'metadata_verified': True,
                    'authors': 'Correct Author', 'title': proposal['title'],
                    'date': proposal['date'], 'date_precision': proposal['date_precision']}}]
        review = {'entry_id': 'test-entry', 'fingerprint': self.record['fingerprint'],
                  'luna_sha256': digest(self.record), 'decision': 'corrected',
                  'protocol': PROTOCOL, 'model': MODEL, 'method_sha256': method_hash(),
                  'source_sha256': digest(sources), 'initial_source_sha256': digest(sources),
                  'sources': sources, 'evidence': [evidence], 'reviewed_at': '2026-11-28T12:00:00Z',
                  'proposals': [proposal],
                  'history': [{'decision': 'needs_evidence'}]}
        path = Path(self.directory.name) / 'reviews.json'
        path.write_text(json.dumps({'schema_version': 'bsm-atlas-attribution-reviews-1', 'entries': [review]}))
        baseline = self.build()
        data = main_data(self.source, include_properties=False, attribution_source=self.path, review_source=path)
        entry = data['entries'][0]
        self.assertEqual(entry['identity'], baseline['entries'][0]['identity'])
        self.assertEqual(entry['attribution'], self.record)
        self.assertEqual(entry['attribution_review'], review)
        entry['properties'] = baseline['entries'][0]['properties']
        row = next(csv.DictReader(io.StringIO(entry_csv(data))))
        self.assertEqual((row['proposal_authors'], row['proposal_date']), ('Correct Author', '1972'))
        link = next(x for x in data['entry_authors'] if x['role'] == 'original_proposer')
        self.assertEqual(link['recorded_at'], review['reviewed_at'])
        self.assertEqual(json.loads(row['review_json']), review)
        db = Path(self.directory.name) / 'review.sqlite'
        database(db, data)
        with sqlite3.connect(db) as connection:
            self.assertEqual(json.loads(connection.execute('SELECT review_json FROM entry_attribution_reviews').fetchone()[0]), review)
        review['luna_sha256'] = '0' * 64
        path.write_text(json.dumps({'schema_version': 'bsm-atlas-attribution-reviews-1', 'entries': [review]}))
        self.assertNotIn('attribution_review', main_data(self.source, include_properties=False, attribution_source=self.path, review_source=path)['entries'][0])

    def test_sqlite_and_csv_preserve_dates_authors_and_actor_details(self):
        data = self.build()
        path = Path(self.directory.name) / 'catalogue.sqlite'
        database(path, data)
        with sqlite3.connect(path) as connection:
            status, record = connection.execute('SELECT status,attribution_json FROM entry_attributions').fetchone()
            self.assertEqual(status, 'researched'); self.assertEqual(json.loads(record), self.record)
            action, at, kind, provider, model, event = connection.execute(
                'SELECT action,occurred_at,actor_kind,provider,model,contribution_json FROM entry_contributions').fetchone()
            self.assertEqual((action, at, kind, provider, model), ('added', '2026-11-27T12:00:00Z', 'ai', 'openai', 'test-model'))
            self.assertEqual(json.loads(event), self.source['entries'][0]['contributions'][0])
            roles = connection.execute('SELECT role,date,date_precision FROM entry_authors ORDER BY role').fetchall()
            self.assertEqual(roles, [('atlas_adder', '2026-11-27T12:00:00Z', 'timestamp'), ('original_proposer', '1973', 'year')])
            self.assertEqual(connection.execute('SELECT count(*) FROM authors').fetchone()[0], 2)
            self.assertEqual(connection.execute('PRAGMA foreign_key_check').fetchall(), [])
        row = next(csv.DictReader(io.StringIO(entry_csv(data))))
        self.assertEqual((row['original_authors'], row['original_proposal_date']), ('Original Author', '1973'))
        self.assertEqual(json.loads(row['attribution_json']), self.record)
        self.assertEqual(json.loads(row['contributions_json']), self.source['entries'][0]['contributions'])

    def test_earliest_linked_authors_are_not_credited_with_the_proposal(self):
        record = deepcopy(self.record)
        record['original_proposal'] = None; record['status'] = 'unresolved'
        data = self.build(record)
        self.assertEqual({link['role'] for link in data['entry_authors']}, {'atlas_adder','earliest_paper_author'})
        self.assertEqual({author['name'] for author in data['authors']}, {'Atlas assistant','Later Author'})
        row = next(csv.DictReader(io.StringIO(entry_csv(data))))
        self.assertEqual((row['original_authors'],row['proposal_authors']),('',''))
        self.assertEqual((row['credited_authors'],row['credit_role'],row['credit_date']),
                         ('Later Author','earliest_paper_author','2000-11'))
        path=Path(self.directory.name)/'fallback.sqlite';database(path,data)
        with sqlite3.connect(path) as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM entry_authors WHERE role='earliest_paper_author'").fetchone()[0],1)

    def test_documented_proposal_does_not_fill_original_priority_columns(self):
        record = deepcopy(self.record)
        record['original_proposal']['claim'] = 'documented_proposal'
        data = self.build(record)
        row = next(csv.DictReader(io.StringIO(entry_csv(data))))
        self.assertEqual((row['original_authors'], row['original_proposal_date']), ('', ''))
        self.assertEqual((row['proposal_authors'], row['proposal_date'], row['proposal_claim']),
                         ('Original Author', '1973', 'documented_proposal'))
        path = Path(self.directory.name) / 'documented.sqlite'
        database(path, data)
        with sqlite3.connect(path) as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM entry_authors WHERE role='literature_proposer'").fetchone()[0], 1)
            self.assertEqual(connection.execute("SELECT count(*) FROM entry_authors WHERE role='original_proposer'").fetchone()[0], 0)

    def test_earlier_citation_flag_exports_evidence_without_proposer_credit(self):
        record = deepcopy(self.record)
        record.update(protocol='oldest-paper-priority-1', status='needs_investigation', original_proposal=None,
            priority_check={'decision': 'cites_earlier', 'checked_paper_id': 'p', 'checked_arxiv': 'hep-ph/0011335v3',
                'earlier_proposals': [{'citation': '[1]', 'authors': 'Earlier Author', 'title': 'Earlier work',
                    'date': '1970', 'url': '', 'locator': 'Introduction, citation [1]', 'quote': 'The model was proposed in [1].'}]})
        data = self.build(record)
        row = next(csv.DictReader(io.StringIO(entry_csv(data))))
        self.assertEqual(row['needs_investigation'], 'true')
        self.assertEqual(row['priority_decision'], 'cites_earlier')
        self.assertEqual(row['checked_arxiv'], 'hep-ph/0011335v3')
        self.assertEqual(json.loads(row['earlier_proposals_json']), record['priority_check']['earlier_proposals'])
        self.assertEqual((row['original_authors'], row['proposal_authors'], row['proposal_date']), ('', '', ''))
        self.assertEqual({link['role'] for link in data['entry_authors']}, {'atlas_adder','earliest_paper_author'})
        path = Path(self.directory.name) / 'flagged.sqlite'
        database(path, data)
        with sqlite3.connect(path) as connection:
            self.assertEqual(connection.execute('SELECT status FROM entry_attributions').fetchone()[0], 'needs_investigation')

    def test_sql_rejects_incomplete_authors_duplicate_orcid_and_undated_precision(self):
        data = self.build()
        path = Path(self.directory.name) / 'constraints.sqlite'
        database(path, data)
        with sqlite3.connect(path) as connection:
            connection.execute('PRAGMA foreign_keys=ON')
            invalid = [('bad-kind', 'robot', 'Author', None, None, None),
                       ('blank-name', 'human', ' ', None, None, None),
                       ('no-provider', 'ai', 'Model', None, 'model', None),
                       ('no-model', 'ai', 'Model', 'openai', None, None),
                       ('blank-model', 'ai', 'Model', 'openai', ' ', None),
                       ('human-model', 'human', 'Author', 'openai', 'model', None)]
            for author in invalid:
                with self.subTest(author=author), self.assertRaises(sqlite3.IntegrityError):
                    connection.execute('INSERT INTO authors VALUES (?,?,?,?,?,?)', author)
            known = ('orcid-author', 'human', 'Known Author', None, None, '0000-0002-1825-0097')
            connection.execute('INSERT INTO authors VALUES (?,?,?,?,?,?)', known)
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute('INSERT INTO authors VALUES (?,?,?,?,?,?)', ('duplicate', *known[1:]))
            author_id = data['authors'][0]['id']
            for value, precision in [(None, 'year'), ('1973', None), (' ', 'year')]:
                with self.subTest(date=value, precision=precision), self.assertRaises(sqlite3.IntegrityError):
                    connection.execute('INSERT INTO entry_authors VALUES (?,?,?,?,?,?,?,?,?)',
                        ('bad-date', 'test-entry', author_id, 'original_proposer', value, precision, None, '[]', None))

    def test_public_bodies_include_provenance_without_bootstrap_bloat(self):
        data = self.build()
        annotations = {kind: {'categories': [], kind: [], 'assessed': [], 'links': {}} for kind in ('problems', 'mechanisms')}
        data['entries'][0]['attribution_review'] = {
            'decision': 'needs_evidence', 'model': 'terra', 'reviewed_at': '2026-11-28',
            'sources': [{'source_id': 's', 'url': 'https://example.org/paper', 'complete': True,
                         'text_sha256': 'f' * 64, 'pdf_path': '/Users/private/paper.pdf',
                         'metadata': {'title': 'Paper', 'corpus_meta': '/Users/private/meta'}}],
            'evidence': [{'source_id': 's', 'locator': 'p. 1', 'quote': 'Evidence.'}],
            'proposals': [], 'followups': [{'reason': 'citation unresolved', 'followup': {'citation': '[1]', 'url': 'https://example.org/ref', 'pdf_path': '/private/tmp/secret'}}],
            'history': [{'decision': 'rejected', 'model': 'terra', 'reviewed_at': '2026-11-27', 'findings': 'private-debug'}],
            'findings': 'private-debug', 'validation_issues': 'private-debug', 'unvalidated_response': 'private-debug'}
        files = make_bundle(data, annotations, source_sha256='a' * 64)
        manifest = json.loads(next(raw for name, raw in files.items() if name.startswith('data/manifest-')))
        summary = json.loads(files[manifest['catalogue']])
        self.assertNotIn('attribution_review', summary['entries'][0])
        self.assertNotIn('attribution', summary['entries'][0])
        self.assertNotIn('contributions', summary['entries'][0])
        routes = json.loads(files[manifest['records']['entries']])
        bodies = {key: value for path in routes.values() for key, value in json.loads(files[path]).items()}
        review = bodies['test-entry']['attribution_review']
        self.assertEqual(review['decision'], 'needs_evidence')
        self.assertEqual(review['sources'][0]['url'], 'https://example.org/paper')
        self.assertEqual(review['followups'][0]['followup']['citation'], '[1]')
        self.assertEqual(review['history'][0]['decision'], 'rejected')
        public_text = json.dumps(review)
        for private in ('/Users/', '/private/', 'pdf_path', 'corpus_meta', 'findings', 'validation_issues', 'unvalidated_response', 'private-debug'):
            self.assertNotIn(private, public_text)
        self.assertEqual(bodies['test-entry']['attribution'], self.record)
        self.assertEqual(bodies['test-entry']['contributions'], self.source['entries'][0]['contributions'])


if __name__ == '__main__':
    unittest.main()
