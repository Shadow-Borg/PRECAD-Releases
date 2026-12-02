"""Package the public PRECAD setup with the approved Beam Delivery setup."""

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.parse import quote, unquote, urlsplit
from urllib.request import Request, urlopen
import zipfile

REPOSITORY = 'Shadow-Borg/PRECAD-Releases'
BEAM_VERSION = '2026.11.12.3'
BEAM_TAG = 'beam-delivery-' + BEAM_VERSION
BEAM_NAME = 'Beam-Delivery-Span-Register-' + BEAM_VERSION + '-Setup.exe'
BEAM_SHA256 = '10509dfc429f317c541e93cdf58840ac2b828739f5d315566435a12a967cedde'
PRECAD_NAME = re.compile(r'^PRECAD-(\d+(?:\.\d+){1,3})-Setup\.exe$')
MANIFEST_PATH = 'latest-download.json'


def gh(*arguments):
    result = subprocess.run(['gh', *arguments], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or 'GitHub CLI request failed')
    return result.stdout


def api(path):
    return json.loads(gh('api', path))


def timestamp(value):
    if not isinstance(value, str):
        raise ValueError('A published release date is required')
    return datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(timezone.utc)


def asset_url(tag, name):
    return f'https://github.com/{REPOSITORY}/releases/download/{quote(tag, safe="")}/{quote(name, safe="")}'


def validate_asset(asset, tag):
    name = asset.get('name', '')
    url = urlsplit(asset.get('browser_download_url', ''))
    expected_path = urlsplit(asset_url(tag, name)).path
    if (url.scheme != 'https' or url.netloc != 'github.com' or url.username
            or url.password or url.query or url.fragment
            or unquote(url.path) != unquote(expected_path)):
        raise ValueError('Unexpected public release asset URL')
    if '/' in name or '\\' in name or not name:
        raise ValueError('Invalid asset filename')
    if asset.get('state') != 'uploaded' or not isinstance(asset.get('size'), int) or asset['size'] <= 0:
        raise ValueError('Installer must be a completed, non-empty asset')
    digest = asset.get('digest', '')
    if not isinstance(digest, str) or not re.fullmatch(r'sha256:[0-9a-fA-F]{64}', digest):
        raise ValueError('A GitHub SHA-256 digest is required')
    return digest[7:].lower()


def select_precad(release):
    if release.get('draft') is not False or release.get('prerelease') is not False:
        raise ValueError('PRECAD bundle requires a published stable release')
    if not str(release.get('name', '')).startswith('PRECAD '):
        raise ValueError('Not a PRECAD release')
    timestamp(release.get('published_at'))
    assets = [a for a in release.get('assets', []) if PRECAD_NAME.fullmatch(a.get('name', ''))]
    if len(assets) != 1:
        raise ValueError('Exactly one public PRECAD setup is required; owner setups are not accepted')
    asset = assets[0]
    validate_asset(asset, release['tag_name'])
    return asset


def digest_file(path):
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def verify_file(path, name, expected_digest, expected_size=None):
    path = Path(path)
    if path.name != name or not path.is_file() or path.is_symlink():
        raise ValueError('Installer filename or file type does not match the approved asset')
    if expected_size is not None and path.stat().st_size != expected_size:
        raise ValueError('Installer size does not match GitHub release metadata')
    if digest_file(path) != expected_digest.lower():
        raise ValueError('Installer SHA-256 verification failed')
    return path


def download(url, destination):
    request = Request(url, headers={'User-Agent': 'CS-Studio-Public-Bundle'})
    with urlopen(request, timeout=120) as response:
        final = urlsplit(response.url)
        if final.scheme != 'https' or final.hostname not in {
            'github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com'
        }:
            raise ValueError('Unexpected installer delivery host')
        with destination.open('wb') as output:
            shutil.copyfileobj(response, output, length=1024 * 1024)


def make_bundle(release, precad_path, beam_path, output_dir):
    asset = select_precad(release)
    precad_version = PRECAD_NAME.fullmatch(asset['name']).group(1)
    precad_sha = validate_asset(asset, release['tag_name'])
    precad_path = verify_file(precad_path, asset['name'], precad_sha, asset['size'])
    beam_path = verify_file(beam_path, BEAM_NAME, BEAM_SHA256)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    bundle_name = f'PRECAD-{precad_version}-with-Beam-Delivery-{BEAM_VERSION}-Windows.zip'
    bundle = output_dir / bundle_name
    records = [
        {'product': 'PRECAD', 'version': precad_version, 'edition': 'Public', 'filename': asset['name'],
         'size': precad_path.stat().st_size, 'sha256': precad_sha, 'release_tag': release['tag_name'],
         'source': asset['browser_download_url']},
        {'product': 'Beam Delivery', 'version': BEAM_VERSION, 'filename': BEAM_NAME,
         'size': beam_path.stat().st_size, 'sha256': BEAM_SHA256, 'release_tag': BEAM_TAG,
         'source': asset_url(BEAM_TAG, BEAM_NAME)},
    ]
    manifest = {'format': 1, 'bundle': bundle_name, 'precad_release': release['tag_name'], 'installers': records}
    readme = f'''CS STUDIO — PRECAD + BEAM DELIVERY

This ZIP contains two complete Windows setup programs:
1. {asset['name']} — PRECAD {precad_version}, public licensed edition.
2. {BEAM_NAME} — Beam Delivery {BEAM_VERSION}.

Extract this ZIP to a folder, then run the PRECAD setup and Beam Delivery setup separately.
Each setup installs its own supporting files; no portable application folder is included.
PRECAD activation is required. In PRECAD, use Help > Register to request your licence.

The Beam Delivery setup retains its existing display name, "Beam Delivery Private".
It is supplied unchanged as part of this public bundle. Neither installer is modified by bundling.

SHA256SUMS.txt identifies both original installers. manifest.json records versions, file sizes,
hashes and the public distribution locations. The ZIP's own checksum is a separate release asset.

Website: https://cs-studio-software.pages.dev/precad/
'''
    checksums = ''.join(f"{item['sha256']}  {item['filename']}\n" for item in records)
    # Setup programs are already compressed. Store them unchanged for fast, deterministic packaging.
    stamp = timestamp(release['published_at'])
    date_time = (max(1980, stamp.year), stamp.month, stamp.day, stamp.hour, stamp.minute, stamp.second)
    with zipfile.ZipFile(bundle, 'w', compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
        for path in (precad_path, beam_path):
            info = zipfile.ZipInfo(path.name, date_time=date_time)
            info.create_system = 3  # Identical ZIP metadata on Windows and Linux.
            info.external_attr = 0o100644 << 16
            with path.open('rb') as source, archive.open(info, 'w', force_zip64=True) as destination:
                shutil.copyfileobj(source, destination, length=1024 * 1024)
        for name, content in [('README.txt', readme), ('manifest.json', json.dumps(manifest, indent=2) + '\n'),
                              ('SHA256SUMS.txt', checksums)]:
            info = zipfile.ZipInfo(name, date_time=date_time)
            info.create_system = 3  # Identical ZIP metadata on Windows and Linux.
            info.external_attr = 0o100644 << 16
            archive.writestr(info, content.encode('utf-8'))
    with zipfile.ZipFile(bundle) as archive:
        if set(archive.namelist()) != {asset['name'], BEAM_NAME, 'README.txt', 'manifest.json', 'SHA256SUMS.txt'}:
            raise ValueError('Unexpected archive contents')
        for record in records:
            digest = hashlib.sha256()
            with archive.open(record['filename']) as source:
                for chunk in iter(lambda: source.read(1024 * 1024), b''):
                    digest.update(chunk)
            if digest.hexdigest() != record['sha256']:
                raise ValueError('Archived installer SHA-256 mismatch')
    bundle_sha = digest_file(bundle)
    checksum_path = output_dir / (bundle_name + '.sha256')
    checksum_path.write_text(f'{bundle_sha}  {bundle_name}\n', encoding='ascii')
    return bundle, checksum_path, bundle_sha


def publish(release, bundle, checksum, bundle_sha):
    tag = release['tag_name']
    gh('release', 'upload', tag, str(bundle), str(checksum), '--repo', REPOSITORY, '--clobber')
    current = api(f'repos/{REPOSITORY}/releases/tags/{quote(tag, safe="")}')
    uploaded = [a for a in current['assets'] if a['name'] == bundle.name]
    if len(uploaded) != 1:
        raise ValueError('Uploaded bundle could not be identified')
    item = uploaded[0]
    if validate_asset(item, tag) != bundle_sha or item['size'] != bundle.stat().st_size:
        raise ValueError('Uploaded bundle metadata does not match the verified archive')

    releases = api(f'repos/{REPOSITORY}/releases?per_page=100')
    eligible = [r for r in releases if r.get('draft') is False and r.get('prerelease') is False
                and str(r.get('name', '')).startswith('PRECAD ') and r.get('published_at')]
    latest = max(eligible, key=lambda r: timestamp(r['published_at']))
    if latest['tag_name'] != tag:
        print('Bundle uploaded. The download manifest is unchanged because a newer PRECAD release exists.')
        return
    document = [{key: current[key] for key in ('tag_name', 'name', 'published_at', 'prerelease', 'draft')}]
    document[0]['assets'] = [{key: item[key] for key in ('name', 'state', 'size', 'browser_download_url', 'digest')}]
    content = (json.dumps(document, indent=2) + '\n').encode('utf-8')
    payload = {'message': f'Update public PRECAD bundle pointer for {tag}', 'branch': 'main',
               'content': base64.b64encode(content).decode('ascii')}
    found = subprocess.run(['gh', 'api', f'repos/{REPOSITORY}/contents/{MANIFEST_PATH}?ref=main'],
                           capture_output=True, text=True)
    if found.returncode == 0:
        previous = json.loads(found.stdout)
        payload['sha'] = previous['sha']
        old = json.loads(base64.b64decode(previous['content']))
        if old and timestamp(old[0]['published_at']) > timestamp(current['published_at']):
            print('Bundle uploaded. A newer download manifest was preserved.')
            return
        if base64.b64decode(previous['content']) == content:
            print('Bundle uploaded; latest-download.json is already current.')
            return
    elif '404' not in found.stderr:
        raise RuntimeError('Could not safely read the existing download manifest')
    with tempfile.TemporaryDirectory(prefix='precad-manifest-') as temp:
        request_path = Path(temp) / 'request.json'
        request_path.write_text(json.dumps(payload), encoding='utf-8')
        gh('api', '--method', 'PUT', f'repos/{REPOSITORY}/contents/{MANIFEST_PATH}', '--input', str(request_path))
    print('Published latest-download.json for ' + tag)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tag', required=True)
    parser.add_argument('--output-dir', default='output')
    parser.add_argument('--precad-file', type=Path)
    parser.add_argument('--beam-file', type=Path)
    parser.add_argument('--publish', action='store_true')
    args = parser.parse_args()
    release = api(f'repos/{REPOSITORY}/releases/tags/{quote(args.tag, safe="")}')
    asset = select_precad(release)
    with tempfile.TemporaryDirectory(prefix='precad-bundle-') as temp:
        temp = Path(temp)
        precad = args.precad_file or temp / asset['name']
        beam = args.beam_file or temp / BEAM_NAME
        if args.precad_file is None:
            download(asset['browser_download_url'], precad)
        if args.beam_file is None:
            download(asset_url(BEAM_TAG, BEAM_NAME), beam)
        bundle, checksum, digest = make_bundle(release, precad, beam, Path(args.output_dir).resolve())
    print(f'Verified bundle: {bundle.name} ({bundle.stat().st_size} bytes)')
    print('SHA-256: ' + digest)
    if args.publish:
        publish(release, bundle, checksum, digest)


if __name__ == '__main__':
    main()
