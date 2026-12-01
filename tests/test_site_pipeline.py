"""Website deploys reuse only complete, input-matched, fully checked results."""
from contextlib import redirect_stdout, redirect_stderr
from hashlib import sha256
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import check, site_pipeline as pipeline
from bsm_atlas import build
from bsm_atlas.snapshot import REPOSITORY


def put(root, name, value):
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(value)
    return target


def fixture(root):
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    sources = {
        'catalogue.json': {'schema_version': 'bsm-atlas-1', 'entries': [], 'papers': []},
        'literature_links.json': {'schema_version': 'atlas-literature-links-1', 'papers': {}},
        'attributions.json': {'schema_version': 'bsm-atlas-attributions-1', 'entries': []},
        'attribution_reviews.json': {'schema_version': 'bsm-atlas-attribution-reviews-1', 'entries': []},
    }
    descriptor = {'schema_version': 'atlas-data-snapshot-1', 'repository': REPOSITORY,
                  'tag': 'fixture', 'sources': {}, 'downloads': {}}
    for name, value in sources.items():
        path = put(root, 'atlas/' + name, json.dumps(value))
        descriptor['sources'][name] = {**pipeline.checksum(path), 'compressedBytes': 1,
            'compressedSha256': '0' * 64,
            'url': 'https://github.com/' + REPOSITORY + '/releases/download/fixture/' + name + '.gz'}
    put(root, 'atlas/snapshot.json', json.dumps(descriptor))
    put(root, 'atlas/reference_spectra.json', '{}')
    put(root, 'bsm_atlas/physics.py', 'calculation_version = 1\n')
    put(root, 'scripts/check.py', '# all checks\n')
    put(root, 'tests/test_physics.py', '# numerical regression\n')
    put(root, 'tests/fixture.json', '{"expected":19}')
    put(root, 'README.md', '# Project documentation\n')
    put(root, 'benchmarks/reference.py', '# regression input\n')
    put(root, 'tests/interface.test.mjs', '// interface check\n')
    put(root, 'requirements-properties.txt', 'sympy==1.14.0\n')
    put(root, 'Makefile', 'build:\n\ttrue\n')
    put(root, '.github/workflows/atlas-pages.yml', '# deployment policy\n')
    put(root, 'website/index.html', '<h1>Current website</h1>')
    put(root, 'website/field-catalogue.js', '// current renderer\n')
    put(root, 'website/field-catalogue.css', 'body{color:black}')
    put(root, 'website/atlas-store.js', '// current loading code\n')
    put(root, 'website/atlas-search-worker.js', '// current search code\n')
    put(root, '.gitignore', '\n'.join('atlas/' + name for name in sources) + '\n.build/\n')
    # Record source paths before adding generated and ignored cache files.
    subprocess.run(['git', 'add', '.'], cwd=root, check=True)
    for name in pipeline.EXPORTS:
        put(root, name, '{"schema_version":"bsm-atlas-export-1","entries":[]}\n')
    return descriptor


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.descriptor = fixture(self.root)
        self.cache = self.root / '.build/validated-catalogue'

    def save(self):
        with redirect_stdout(io.StringIO()):
            pipeline.save_cache(self.cache, self.root)

    def test_website_edits_do_not_invalidate_numerical_checks(self):
        original = pipeline.cache_key(self.root)
        for name in ('website/index.html', 'website/field-catalogue.js', 'website/field-catalogue.css',
                     'website/atlas-store.js', 'website/atlas-search-worker.js', 'tests/interface.test.mjs'):
            with self.subTest(name=name):
                with (self.root / name).open('a') as target:
                    target.write('\nChanged\n')
                self.assertEqual(pipeline.cache_key(self.root), original)

    def test_backend_data_tests_dependencies_and_policy_invalidate(self):
        original = pipeline.cache_key(self.root)
        for name in ('atlas/snapshot.json', 'atlas/reference_spectra.json', 'bsm_atlas/physics.py',
                     'scripts/check.py', 'tests/test_physics.py', 'tests/fixture.json',
                     'README.md', 'benchmarks/reference.py', 'requirements-properties.txt',
                     'Makefile', '.github/workflows/atlas-pages.yml'):
            path = self.root / name
            before = path.read_bytes()
            with self.subTest(name=name):
                path.write_bytes(before + b'\nChanged\n')
                self.assertNotEqual(pipeline.cache_key(self.root), original)
                path.write_bytes(before)
        put(self.root, 'bsm_atlas/new_calculation.py', '# not staged yet\n')
        self.assertNotEqual(pipeline.cache_key(self.root), original)

    def test_calculation_environment_change_invalidates(self):
        original = pipeline.cache_key(self.root)
        with patch.object(pipeline, 'environment', return_value={'python': 'different'}):
            self.assertNotEqual(pipeline.cache_key(self.root), original)

    def test_cache_requires_complete_hash_checked_inputs(self):
        self.save()
        pipeline.validate_cache(self.cache, self.root)
        path = self.cache / 'website/field-catalogue.json'
        path.write_text('damaged result')
        with self.assertRaisesRegex(pipeline.CacheMiss, 'cached file changed'):
            pipeline.validate_cache(self.cache, self.root)

    def test_incomplete_or_unknown_file_set_is_rejected(self):
        self.save()
        path = self.cache / 'validation.json'
        metadata = json.loads(path.read_text())
        metadata['files']['../../outside.json'] = {'bytes': 0, 'sha256': '0' * 64}
        path.write_text(json.dumps(metadata))
        with self.assertRaisesRegex(pipeline.CacheMiss, 'incomplete cache file set'):
            pipeline.validate_cache(self.cache, self.root)

    def test_symlink_and_missing_cached_files_are_rejected(self):
        self.save()
        path = self.cache / 'website/problem-data.js'
        path.unlink()
        with self.assertRaises(pipeline.CacheMiss):
            pipeline.validate_cache(self.cache, self.root)
        path.symlink_to(self.root / 'website/problem-data.js')
        with self.assertRaises(pipeline.CacheMiss):
            pipeline.validate_cache(self.cache, self.root)

    def test_unpinned_source_bytes_cannot_be_certified(self):
        (self.root / 'atlas/catalogue.json').write_text('changed live catalogue')
        with self.assertRaisesRegex(ValueError, 'differs from pinned'):
            self.save()
        self.assertFalse((self.cache / 'validation.json').exists())

    def test_cache_never_overwrites_live_ingestion_or_runtime_code(self):
        self.save()
        put(self.cache, 'website/index.html', '<h1>Obsolete</h1>')
        original = (self.root / 'website/index.html').read_bytes()
        source = self.root / 'atlas/catalogue.json'
        before = source.stat().st_mtime_ns
        pipeline.restore_cache(self.cache, self.root)
        self.assertEqual(source.stat().st_mtime_ns, before)
        self.assertEqual((self.root / 'website/index.html').read_bytes(), original)
        live = self.root / 'atlas/catalogue.json'
        live.write_text('new live source')
        with self.assertRaisesRegex(ValueError, 'Refusing to overwrite'):
            pipeline.restore_cache(self.cache, self.root)
        self.assertEqual(live.read_text(), 'new live source')

    def test_a_source_created_mid_restore_is_not_replaced(self):
        self.save()
        destination = self.root / 'atlas/attributions.json'
        destination.unlink()
        link = pipeline.os.link
        def competing_writer(source, target):
            if Path(target) == destination:
                destination.write_text('{"new":"research"}')
            return link(source, target)
        with patch.object(pipeline.os, 'link', side_effect=competing_writer):
            with self.assertRaisesRegex(ValueError, 'appeared during cache restoration'):
                pipeline.restore_cache(self.cache, self.root)
        self.assertEqual(destination.read_text(), '{"new":"research"}')

    def test_unpinned_optional_store_is_preserved_and_rejected(self):
        # Snapshot without optional sources must not silently ignore local research.
        for name in ('attributions.json', 'attribution_reviews.json'):
            self.descriptor['sources'].pop(name)
            (self.root / 'atlas' / name).unlink()
        put(self.root, 'atlas/snapshot.json', json.dumps(self.descriptor))
        self.save()
        put(self.root, 'atlas/attributions.json', '{"local":"research"}')
        with self.assertRaisesRegex(ValueError, 'unpinned working sources'):
            pipeline.restore_cache(self.cache, self.root)

    def test_warm_build_refreshes_exports_without_calculations(self):
        self.save()
        for name in pipeline.cached_paths(self.root):
            (self.root / name).unlink()
        with patch.object(pipeline, 'refresh_exports') as refresh, \
             patch('bsm_atlas.build.main_data') as calculate, \
             patch.object(pipeline, 'full_build') as run, redirect_stdout(io.StringIO()):
            self.assertEqual(pipeline.build_site(self.cache, self.root), 'website')
        refresh.assert_called_once_with(self.root)
        calculate.assert_not_called()
        run.assert_not_called()
        self.assertEqual((self.root / 'atlas/catalogue.json').read_bytes(),
                         (self.cache / 'atlas/catalogue.json').read_bytes())

    def test_missing_or_changed_cache_uses_full_build(self):
        for save in (False, True):
            if save:
                self.save()
                (self.cache / 'website/field-catalogue.json').write_text('corrupt')
            with self.subTest(cache_present=save), \
                 patch.object(pipeline, 'full_build') as run, \
                 patch.object(pipeline, 'refresh_exports') as refresh, redirect_stdout(io.StringIO()):
                self.assertEqual(pipeline.build_site(self.cache, self.root), 'full')
                run.assert_called_once_with(self.root)
                refresh.assert_not_called()

    def test_force_full_does_not_restore_a_valid_cache(self):
        self.save()
        with patch.object(pipeline, 'full_build') as run, \
             patch.object(pipeline, 'restore_cache') as restore:
            self.assertEqual(pipeline.build_site(self.cache, self.root, full=True), 'full')
        run.assert_called_once_with(self.root)
        restore.assert_not_called()

    def test_full_build_restores_and_verifies_sources_before_building(self):
        real_run = subprocess.run
        def run_command(command, **kwargs):
            if command[0] == 'git':
                return real_run(command, **kwargs)
            return subprocess.CompletedProcess(command, 0)
        with patch.object(pipeline.subprocess, 'run', side_effect=run_command) as run:
            pipeline.full_build(self.root)
        commands = [call.args[0] for call in run.call_args_list if call.args[0][0] != 'git']
        self.assertEqual(len(commands), 3)
        self.assertEqual(commands[0][-2:], ['scripts/data_snapshot.py', 'restore'])
        self.assertEqual(commands[1][-2:], ['scripts/data_snapshot.py', 'verify'])
        self.assertEqual(commands[2][:2], ['make', 'build'])
        self.assertTrue(all(call.kwargs['check'] for call in run.call_args_list))

    def test_fast_check_rejects_changed_results_before_export_verification(self):
        self.save()
        (self.root / 'website/field-catalogue.json').write_text('changed')
        with patch.object(pipeline, 'refresh_exports') as refresh:
            with self.assertRaisesRegex(ValueError, 'differs from the checked cache'):
                pipeline.check_cached_build(self.cache, self.root)
        refresh.assert_not_called()

    def test_fast_check_verifies_current_runtime_exports(self):
        self.save()
        with patch.object(pipeline, 'refresh_exports') as refresh:
            pipeline.check_cached_build(self.cache, self.root)
        refresh.assert_called_once_with(self.root, check=True)

    def test_interrupted_save_has_no_validation_marker(self):
        copy = shutil.copyfile
        def broken(source, destination):
            copy(source, destination)
            with Path(destination).open('ab') as handle:
                handle.write(b'changed during copy')
        with patch.object(pipeline.shutil, 'copyfile', side_effect=broken):
            with self.assertRaisesRegex(ValueError, 'Cache copy changed'):
                self.save()
        self.assertFalse((self.cache / 'validation.json').exists())

    def test_runtime_refresh_passes_checked_results_to_exporter(self):
        # In particular it must never call main_data(), even for --check.
        with patch.object(build, 'ROOT', self.root), patch.object(build, 'write_outputs') as write, \
             patch.object(build, 'main_data') as calculate:
            pipeline.refresh_exports(self.root)
            pipeline.refresh_exports(self.root, check=True)
        self.assertEqual(write.call_count, 2)
        self.assertEqual(write.call_args.kwargs, {'check': True})
        calculate.assert_not_called()


class FreshCalculationTests(unittest.TestCase):
    setUp = CacheTests.setUp
    # Exercise the same realistic source/working-tree fixture as cache tests.
    def record(self):
        pipeline.record_calculation(self.root, expected_key=pipeline.cache_key(self.root))

    def test_fresh_receipt_is_not_a_validated_cache(self):
        self.record()
        pipeline.validate_calculation(self.root)
        self.assertFalse((self.cache / 'validation.json').exists())
        with self.assertRaises(pipeline.CacheMiss):
            pipeline.validate_cache(self.cache, self.root)

    def test_fresh_check_requires_successful_build_and_unchanged_properties(self):
        with self.assertRaisesRegex(ValueError, 'Fresh calculation unavailable'):
            pipeline.check_calculated_build(self.root)
        self.record()
        with patch.object(pipeline, 'refresh_exports') as refresh:
            pipeline.check_calculated_build(self.root)
        refresh.assert_called_once_with(self.root, check=True)
        path = self.root / 'website/field-catalogue.json'
        path.write_text('{"entries":[{"properties":{"wrong":true}}]}')
        with patch.object(pipeline, 'refresh_exports') as refresh:
            with self.assertRaisesRegex(ValueError, 'Calculated source or export changed'):
                pipeline.check_calculated_build(self.root)
        refresh.assert_not_called()

    def test_changed_source_calculator_environment_and_check_policy_reject_reuse(self):
        self.record()
        for name in ('atlas/catalogue.json', 'atlas/snapshot.json', 'bsm_atlas/physics.py',
                     'tests/test_physics.py', 'scripts/check.py'):
            path = self.root / name
            before = path.read_bytes()
            with self.subTest(name=name):
                path.write_bytes(before + b'\nChanged\n')
                with self.assertRaises(ValueError):
                    pipeline.validate_calculation(self.root)
                path.write_bytes(before)
        with patch.object(pipeline, 'environment', return_value={'python': 'changed'}):
            with self.assertRaisesRegex(ValueError, 'inputs or environment changed'):
                pipeline.validate_calculation(self.root)

    def test_failed_rebuild_removes_old_receipt(self):
        self.record()
        with patch.object(pipeline.subprocess, 'run', side_effect=subprocess.CalledProcessError(1, ['make'])):
            with self.assertRaises(subprocess.CalledProcessError):
                pipeline.full_build(self.root)
        self.assertFalse(pipeline.calculation_receipt(self.root).exists())

    def test_mid_build_input_change_cannot_be_recorded(self):
        key = pipeline.cache_key(self.root)
        put(self.root, 'bsm_atlas/physics.py', 'changed = True\n')
        with self.assertRaisesRegex(ValueError, 'changed during build'):
            pipeline.record_calculation(self.root, expected_key=key)
        self.assertFalse(pipeline.calculation_receipt(self.root).exists())

    def test_incomplete_receipt_cannot_skip_result_checks(self):
        self.record()
        path = pipeline.calculation_receipt(self.root)
        manifest = json.loads(path.read_text())
        manifest['files'].pop('website/field-catalogue.json')
        path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, 'Incomplete calculation receipt'):
            pipeline.validate_calculation(self.root)

    def test_changed_inputs_cannot_be_saved_as_checked(self):
        self.record()
        key = pipeline.cache_key(self.root)
        put(self.root, 'bsm_atlas/physics.py', 'changed = True\n')
        with self.assertRaisesRegex(ValueError, 'refusing to certify'):
            pipeline.save_cache(self.cache, self.root, expected_key=key)
        self.assertFalse((self.cache / 'validation.json').exists())


class CheckCommandTests(unittest.TestCase):
    def test_full_checks_save_cache_only_after_success(self):
        with patch.object(check.subprocess, 'run') as run, \
             patch.object(pipeline, 'save_cache') as save, redirect_stdout(io.StringIO()):
            check.main(['--save-cache', '/tmp/fixture-cache'])
        save.assert_called_once_with(Path('/tmp/fixture-cache'))
        self.assertTrue(any(call.args[0][-1] == 'test_*.py' for call in run.call_args_list))

    def test_failed_full_checks_cannot_save_cache(self):
        with patch.object(check.subprocess, 'run', side_effect=subprocess.CalledProcessError(1, ['check'])), \
             patch.object(pipeline, 'save_cache') as save, redirect_stdout(io.StringIO()):
            with self.assertRaises(subprocess.CalledProcessError):
                check.main(['--save-cache', '/tmp/fixture-cache'])
        save.assert_not_called()

    def test_website_checks_require_cache_and_run_all_interface_suites(self):
        with patch.object(check.subprocess, 'run') as run, \
             patch.object(pipeline, 'check_cached_build') as validate, \
             patch.object(pipeline, 'save_cache') as save, redirect_stdout(io.StringIO()):
            check.main(['--website', '--cache', '/tmp/fixture-cache'])
        validate.assert_called_once_with(Path('/tmp/fixture-cache'))
        commands = [call.args[0] for call in run.call_args_list]
        self.assertFalse(any('-m' in command and 'bsm_atlas' in command for command in commands))
        self.assertFalse(any('test_*.py' in command for command in commands))
        suites = {command[-1] for command in commands if command[0] == 'node' and command[1] != '--check'}
        self.assertEqual(suites, {'tests/check_assets.mjs', 'tests/atlas-store.test.mjs',
            'tests/field-catalogue.test.mjs', 'tests/problem-explorer.test.mjs',
            'tests/connection-explorer.test.mjs', 'tests/representation-diagrams.test.mjs',
            'tests/atlas-map.test.mjs'})
        save.assert_not_called()

    def test_fast_mode_cannot_certify_new_results(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            check.main(['--website', '--save-cache', '/tmp/fixture-cache'])

    def test_fresh_build_checks_run_full_suite_without_recalculating(self):
        with patch.object(check.subprocess, 'run') as run, \
             patch.object(pipeline, 'check_calculated_build', return_value={'key': 'fresh-key'}) as verify, \
             patch.object(pipeline, 'validate_calculation') as reverify, \
             patch.object(pipeline, 'save_cache') as save, redirect_stdout(io.StringIO()):
            check.main(['--built', '--save-cache', '/tmp/fixture-cache'])
        verify.assert_called_once_with()
        reverify.assert_called_once_with()
        save.assert_called_once_with(Path('/tmp/fixture-cache'), expected_key='fresh-key')
        commands = [call.args[0] for call in run.call_args_list]
        self.assertFalse(any('-m' in command and 'bsm_atlas' in command for command in commands))
        self.assertTrue(any('test_*.py' in command for command in commands))
        self.assertTrue(any('scripts/build_problem_preview.py' in command for command in commands))
        self.assertTrue(any('scripts/build_mechanism_preview.py' in command for command in commands))
        self.assertEqual(sum(command[0] == 'node' and command[1] != '--check' for command in commands), 7)

    def test_failed_full_suite_cannot_certify_a_fresh_build(self):
        with patch.object(pipeline, 'check_calculated_build', return_value={'key': 'fresh-key'}), \
             patch.object(check.subprocess, 'run', side_effect=subprocess.CalledProcessError(1, ['check'])), \
             patch.object(pipeline, 'save_cache') as save, redirect_stdout(io.StringIO()):
            with self.assertRaises(subprocess.CalledProcessError):
                check.main(['--built', '--save-cache', '/tmp/fixture-cache'])
        save.assert_not_called()

    def test_results_changed_during_tests_cannot_be_certified(self):
        with patch.object(pipeline, 'check_calculated_build', return_value={'key': 'fresh-key'}), \
             patch.object(check.subprocess, 'run'), \
             patch.object(pipeline, 'validate_calculation', side_effect=ValueError('changed during tests')), \
             patch.object(pipeline, 'save_cache') as save, redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ValueError, 'changed during tests'):
                check.main(['--built', '--save-cache', '/tmp/fixture-cache'])
        save.assert_not_called()

    def test_missing_receipt_fails_before_any_checks_or_cache_save(self):
        with patch.object(pipeline, 'check_calculated_build', side_effect=ValueError('missing receipt')), \
             patch.object(check.subprocess, 'run') as run, \
             patch.object(pipeline, 'save_cache') as save:
            with self.assertRaisesRegex(ValueError, 'missing receipt'):
                check.main(['--built', '--save-cache', '/tmp/fixture-cache'])
        run.assert_not_called()
        save.assert_not_called()

    def test_built_and_website_modes_are_exclusive(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            check.main(['--built', '--website'])


class ExportIntegrationTests(unittest.TestCase):
    def test_cold_and_warm_builds_verify_real_exports_without_repeating_physics(self):
        repository = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temporary, redirect_stdout(io.StringIO()):
            root = Path(temporary)
            descriptor = fixture(root)
            for name in ('schema.sql', 'entry.schema.json', 'catalogue.schema.json', 'reference_spectra.json'):
                shutil.copyfile(repository / 'atlas' / name, root / 'atlas' / name)
            references = json.loads((root / 'atlas/reference_spectra.json').read_text())
            source = {'schema_version': 'bsm-atlas-1',
                'entries': [{'id': 'standard-model', 'name': 'Standard Model',
                    'specification': references['R_SM']['specification'],
                    'references': [{'paper_id': 'source'}]}],
                'papers': [{'id': 'source', 'arxiv': '2001.00001v1',
                            'title': 'Fixture paper', 'authors': 'Fixture Author'}]}
            path = put(root, 'atlas/catalogue.json', json.dumps(source))
            descriptor['sources']['catalogue.json'].update(pipeline.checksum(path))
            put(root, 'atlas/snapshot.json', json.dumps(descriptor))
            for name in ('index.html', 'atlas-store.js', 'atlas-search-worker.js', 'field-catalogue.js',
                         'problem-explorer.js', 'connection-explorer.js', 'atlas-map.js'):
                shutil.copyfile(repository / 'website' / name, root / 'website' / name)
            for kind, variable in (('problems', 'ATLAS_PROBLEMS'), ('mechanisms', 'ATLAS_MECHANISMS')):
                data = {'categories': [], kind: [], 'assessed': [], 'links': {}}
                filename = 'problem-data.js' if kind == 'problems' else 'mechanism-data.js'
                put(root, 'website/' + filename, 'window.' + variable + ' = ' + json.dumps(data) + ';\n')
            cache = root / '.build/validated-catalogue'
            with patch.object(build, 'ROOT', root):
                real_run = subprocess.run
                def run_build(command, **kwargs):
                    if command[0] == 'git':
                        return real_run(command, **kwargs)
                    if command[:2] == ['make', 'build']:
                        build.write_outputs(build.main_data(source))
                    return subprocess.CompletedProcess(command, 0)
                # The actual SM calculation runs once in the cold build. Export
                # validation must still detect corruption without assessing it again.
                with patch.object(pipeline.subprocess, 'run', side_effect=run_build), \
                     patch.object(build, 'assess_properties', wraps=build.assess_properties) as assess:
                    pipeline.full_build(root)
                self.assertEqual(assess.call_count, 1)
                data = json.loads((root / 'website/field-catalogue.json').read_bytes())
                self.assertEqual(data['entries'][0]['properties']['parameters']['physical']['value'], 19)
                with patch.object(build, 'assess_properties', side_effect=AssertionError('repeated physics calculation')):
                    receipt = pipeline.check_calculated_build(root)
                    csv = root / 'website/downloads/field-catalogue.csv'
                    original_csv = csv.read_bytes()
                    csv.write_bytes(b'damaged export')
                    with self.assertRaisesRegex(ValueError, 'Stale generated file'):
                        pipeline.check_calculated_build(root)
                    csv.write_bytes(original_csv)
                pipeline.save_cache(cache, root, expected_key=receipt['key'])
                original_boot = (root / 'website/atlas-bootstrap.js').read_bytes()
                original_database = (root / 'website/downloads/field-catalogue.sqlite').read_bytes()
                with (root / 'website/atlas-store.js').open('a') as target:
                    target.write('\n// changed loading code\n')
                with (root / 'website/field-catalogue.js').open('a') as target:
                    target.write('\n// changed renderer\n')
                html = (root / 'website/index.html').read_text().replace('<title>', '<title>Updated ')
                (root / 'website/index.html').write_text(html)
                # Remove outputs to exercise regeneration rather than just reuse
                # of files that happened to survive the previous build.
                shutil.rmtree(root / 'website/data')
                shutil.rmtree(root / 'website/downloads')
                with patch.object(build, 'main_data', side_effect=AssertionError('repeated physics calculation')):
                    self.assertEqual(pipeline.build_site(cache, root), 'website')
                    pipeline.check_cached_build(cache, root)
                self.assertNotEqual((root / 'website/atlas-bootstrap.js').read_bytes(), original_boot)
                self.assertEqual((root / 'website/downloads/field-catalogue.sqlite').read_bytes(), original_database)
                current_html = (root / 'website/index.html').read_text()
                self.assertIn('<title>Updated ', current_html)
                token = sha256((root / 'website/field-catalogue.js').read_bytes()).hexdigest()[:16]
                self.assertIn('field-catalogue.js?v=' + token, current_html)
                manifest_name = json.loads((root / 'website/atlas-bootstrap.js').read_text().split(' = ', 1)[1].strip().removesuffix(';'))
                manifest = json.loads((root / 'website' / manifest_name).read_text())
                self.assertIn('// changed loading code', (root / 'website' / manifest['searchWorker']).read_text())
                blob = next((root / 'website/data/blobs').glob('*.json'))
                blob.write_text('damaged runtime chunk')
                with self.assertRaisesRegex(ValueError, 'Stale generated file'):
                    pipeline.check_cached_build(cache, root)


if __name__ == '__main__':
    unittest.main()
