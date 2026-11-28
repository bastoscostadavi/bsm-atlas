from contextlib import nullcontext, redirect_stderr
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location('research_attributions_cli', ROOT / 'scripts/research_attributions.py')
CLI = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CLI)


class AttributionRebuildTests(unittest.TestCase):
    def test_unchanged_source_refreshes_metadata_without_recomputing_physics(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            (output / 'status.json').write_text(json.dumps({'state': 'complete'}))
            with patch.object(CLI, 'source_lock', return_value=nullcontext()), \
                 patch.object(CLI, 'cached_data', return_value={'cached': True}), \
                 patch('bsm_atlas.build.main_data') as full_build, \
                 patch('bsm_atlas.build.write_outputs') as write:
                CLI.rebuild_local(output)
            full_build.assert_not_called()
            write.assert_called_once_with({'cached': True})

    def test_interrupted_research_does_not_start_an_obsolete_rebuild(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            source = output / 'source.json'; source.write_text('{}')
            status = output / 'status.json'
            def interrupted(*args):
                status.write_text(json.dumps({'state': 'interrupted', 'completed_this_run': 4}))
            with patch('sys.argv', ['research_attributions.py', '--run', '--rebuild',
                                    '--source', str(source), '--output', str(output)]), \
                 patch.object(CLI, 'SOURCE', source), \
                 patch.object(CLI, 'run', side_effect=interrupted), \
                 patch.object(CLI, 'rebuild_local') as rebuild:
                CLI.main()
            rebuild.assert_not_called()
            final = json.loads(status.read_text())
            self.assertEqual(final['state'], 'interrupted')
            self.assertEqual(final['completed_this_run'], 4)
            self.assertEqual(final['exports_state'], 'deferred')

    def test_success_preserves_research_outcome_and_uses_source_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            status = output / 'status.json'
            status.write_text(json.dumps({'state': 'complete', 'completed_this_run': 7,
                'counts': {'researched': 2, 'unresolved': 5, 'pending': 0}}))
            def export(data):
                self.assertEqual(data, {'built': True})
                current = json.loads(status.read_text())
                self.assertEqual(current['exports_state'], 'building')
                self.assertEqual(current['state'], 'complete')
            with patch.object(CLI, 'source_lock', return_value=nullcontext()) as lock, \
                 patch.object(CLI, 'cached_data', return_value=None), \
                 patch('bsm_atlas.build.main_data', return_value={'built': True}), \
                 patch('bsm_atlas.build.write_outputs', side_effect=export):
                CLI.rebuild_local(output)
            lock.assert_called_once_with(CLI.SOURCE, wait=True)
            final = json.loads(status.read_text())
            self.assertEqual(final['state'], 'complete')
            self.assertEqual(final['completed_this_run'], 7)
            self.assertEqual(final['counts']['researched'], 2)
            self.assertEqual(final['exports_state'], 'complete')

    def test_export_failure_preserves_research_and_records_error(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            status = output / 'status.json'
            status.write_text(json.dumps({'state': 'complete', 'completed_this_run': 7}))
            with patch.object(CLI, 'source_lock', return_value=nullcontext()), \
                 patch.object(CLI, 'cached_data', return_value=None), \
                 patch('bsm_atlas.build.main_data', return_value={}), \
                 patch('bsm_atlas.build.write_outputs', side_effect=RuntimeError('export failed')):
                with self.assertRaisesRegex(RuntimeError, 'export failed'):
                    CLI.rebuild_local(output)
            final = json.loads(status.read_text())
            self.assertEqual(final['state'], 'complete')
            self.assertEqual(final['completed_this_run'], 7)
            self.assertEqual(final['exports_state'], 'failed')
            self.assertEqual(final['exports_error'], 'export failed')

    def test_alternate_source_cannot_rebuild_authoritative_exports(self):
        with patch('sys.argv', ['research_attributions.py', '--run', '--rebuild', '--source', '/tmp/other-atlas.json']), \
             patch.object(CLI, 'run') as run, redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as raised:
                CLI.main()
        self.assertEqual(raised.exception.code, 2)
        run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
