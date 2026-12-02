import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

spec = importlib.util.spec_from_file_location('bundle', Path(__file__).parents[1] / 'scripts/build_bundle.py')
bundle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bundle)


def metadata(name='PRECAD-1.38.5-Setup.exe', data=b'MZ public PRECAD fixture'):
    return {'name': name, 'state': 'uploaded', 'size': len(data),
            'digest': 'sha256:' + hashlib.sha256(data).hexdigest(),
            'browser_download_url': bundle.asset_url('v1.38.5-test', name)}


def release(*assets):
    return {'tag_name': 'v1.38.5-test', 'name': 'PRECAD 1.38.5', 'draft': False,
            'prerelease': False, 'published_at': '2026-12-02T14:56:05Z',
            'assets': list(assets or [metadata()])}


class BundleTests(unittest.TestCase):
    def test_public_setup_selected(self):
        self.assertEqual(bundle.select_precad(release())['name'], 'PRECAD-1.38.5-Setup.exe')

    def test_owner_or_ambiguous_setups_rejected(self):
        for assets in [(metadata('PRECAD-1.38.5-Owner-Setup.exe'),),
                       (metadata(), metadata('PRECAD-1.38.6-Setup.exe'))]:
            with self.subTest(assets=assets), self.assertRaises(ValueError):
                bundle.select_precad(release(*assets))

    def test_draft_preview_non_precad_or_invalid_date_rejected(self):
        for update in ({'draft': True}, {'prerelease': True}, {'name': 'Beam Delivery'},
                       {'published_at': None}, {'published_at': 'not-a-date'}):
            item = release(); item.update(update)
            with self.subTest(update=update), self.assertRaises(ValueError):
                bundle.select_precad(item)

    def test_unexpected_urls_rejected(self):
        for url in ['https://example.com/setup.exe',
                    'https://github.com/Shadow-Borg/CS-Studio/releases/download/v1.38.5-test/PRECAD-1.38.5-Setup.exe',
                    bundle.asset_url('another-tag', 'PRECAD-1.38.5-Setup.exe'),
                    bundle.asset_url('v1.38.5-test', 'PRECAD-1.38.5-Setup.exe') + '?token=x',
                    'https://user:password@github.com/Shadow-Borg/PRECAD-Releases/releases/download/v1.38.5-test/PRECAD-1.38.5-Setup.exe']:
            asset = metadata(); asset['browser_download_url'] = url
            with self.subTest(url=url), self.assertRaises(ValueError):
                bundle.select_precad(release(asset))

    def test_missing_digest_upload_state_or_size_rejected(self):
        for update in ({'digest': None}, {'digest': 'sha256:bad'}, {'state': 'new'}, {'size': 0}):
            asset = metadata(); asset.update(update)
            with self.subTest(update=update), self.assertRaises((ValueError, TypeError)):
                bundle.select_precad(release(asset))

    def test_archive_has_two_exact_installers_and_audit_files(self):
        precad_data = b'MZ public PRECAD fixture'
        beam_data = b'MZ approved Beam Delivery fixture'
        beam_sha = hashlib.sha256(beam_data).hexdigest()
        with tempfile.TemporaryDirectory() as directory, patch.object(bundle, 'BEAM_SHA256', beam_sha):
            root = Path(directory)
            precad = root / 'PRECAD-1.38.5-Setup.exe'; precad.write_bytes(precad_data)
            beam = root / bundle.BEAM_NAME; beam.write_bytes(beam_data)
            archive, checksum, digest = bundle.make_bundle(release(), precad, beam, root / 'out')
            original_zip = archive.read_bytes()
            with zipfile.ZipFile(archive) as content:
                self.assertEqual(set(content.namelist()), {precad.name, beam.name, 'README.txt', 'manifest.json', 'SHA256SUMS.txt'})
                self.assertEqual(content.read(precad.name), precad_data)
                self.assertEqual(content.read(beam.name), beam_data)
                manifest = json.loads(content.read('manifest.json'))
                self.assertEqual([i['version'] for i in manifest['installers']], ['1.38.5', '2026.11.12.3'])
                self.assertIn(beam_sha, content.read('SHA256SUMS.txt').decode())
                self.assertIn('Beam Delivery Private', content.read('README.txt').decode())
            self.assertEqual(digest, hashlib.sha256(original_zip).hexdigest())
            self.assertEqual(checksum.read_text().strip(), f'{digest}  {archive.name}')
            bundle.make_bundle(release(), precad, beam, root / 'out')
            self.assertEqual(archive.read_bytes(), original_zip, 'same inputs must produce the same ZIP bytes')

    def test_changed_installers_fail_hash_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'PRECAD-1.38.5-Setup.exe'
            path.write_bytes(b'MZ corrupted')
            with self.assertRaises(ValueError):
                bundle.verify_file(path, path.name, metadata()['digest'][7:])

    def test_newer_release_keeps_manifest_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / 'PRECAD-1.38.5-with-Beam-Delivery-2026.11.12.3-Windows.zip'
            archive.write_bytes(b'zip fixture')
            checksum = Path(str(archive) + '.sha256'); checksum.write_text('fixture')
            sha = hashlib.sha256(archive.read_bytes()).hexdigest()
            current = release(metadata(archive.name, archive.read_bytes()))
            newer = release(); newer.update(tag_name='v1.39.0', published_at='2026-12-03T00:00:00Z')
            with patch.object(bundle, 'gh') as gh, patch.object(bundle, 'api', side_effect=[current, [current, newer]]):
                bundle.publish(release(), archive, checksum, sha)
                gh.assert_called_once()
                self.assertEqual(gh.call_args.args[:3], ('release', 'upload', 'v1.38.5-test'))


if __name__ == '__main__':
    unittest.main()
