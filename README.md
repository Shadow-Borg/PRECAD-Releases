# PRECAD — public Windows downloads

This repository holds the **public PRECAD installer** for Windows (64-bit), its combined download with Beam Delivery, and the small scripts used to package public downloads. It contains no application source code or unrestricted PRECAD owner installer.

## Download

Use [Download PRECAD on the CS Studio website](https://cs-studio-software.pages.dev/precad/) to get one ZIP containing both setup programs:

- `PRECAD-<version>-Setup.exe` — the public licensed PRECAD edition.
- `Beam-Delivery-Span-Register-2026.11.12.3-Setup.exe` — the complete Beam Delivery installer, including its supporting files.

The archive is named `PRECAD-<version>-with-Beam-Delivery-2026.11.12.3-Windows.zip`. It also contains installation notes, `manifest.json`, and `SHA256SUMS.txt` for the two unchanged installers. The ZIP checksum is published separately as `<zip-name>.sha256`.

The individual public PRECAD setup remains available in each stable release. A separate prerelease, `beam-delivery-2026.11.12.3`, supplies the approved Beam Delivery setup used by the bundler. Its existing installer display name is **Beam Delivery Private**; the supplied binary is intentionally preserved unchanged in this authorized public bundle.

## Install

1. Extract the ZIP to a folder and run the two setup files separately. Each setup installs its own supporting files.
2. Start PRECAD. The public version needs a **licence** before its features can be used; use **Help → Register**.

Double-clicking a `.csmap` project file opens it in PRECAD.

## Check the download (optional)

In PowerShell, in the folder with the download:

    Get-FileHash .\PRECAD-1.38.5-Setup.exe -Algorithm SHA256

The result must equal the value in `SHA256SUMS.txt`.

## Publishing future PRECAD bundles

Publish a stable release whose title begins with `PRECAD ` and includes exactly one `PRECAD-<version>-Setup.exe` asset. The public setup must have a completed upload and a GitHub SHA-256 digest. The release workflow then:

1. Verifies the PRECAD setup against its GitHub digest and the Beam Delivery setup against the fixed approved SHA-256.
2. Creates and reopens the ZIP, verifies both archived installer hashes, and uploads the ZIP plus its own checksum to that PRECAD release.
3. Updates `latest-download.json` on `main` only if this is the newest published stable PRECAD release. This manifest contains public release metadata and the verified bundle asset only, allowing the website to avoid a GitHub REST lookup for every visitor.

Do not upload owner builds. Drafts, previews, missing installers, ambiguous assets and unexpected download URLs are rejected. An older release can be bundled again without moving the public download pointer backwards. Repeating the same build replaces only that release's ZIP and ZIP-checksum assets; it does not replace either original setup.

The workflow uses only its repository-scoped `GITHUB_TOKEN` with `contents: write`; no private repository credentials or persistent token is required. The official checkout action is pinned to its verified v7.0.1 commit.

If an automated publisher creates a release using `GITHUB_TOKEN`, GitHub does not trigger a second release workflow automatically. Dispatch **Build PRECAD download bundle** with that release tag, or run:

```sh
gh workflow run build-download-bundle.yml --repo Shadow-Borg/PRECAD-Releases -f tag=v1.38.5-20261202c
```

The workflow must exist on the default branch before a new release is published. Use manual dispatch for releases that already existed when this automation was added.

For a local build, use Python 3 and the GitHub CLI:

```sh
python scripts/build_bundle.py --tag v1.38.5-20261202c
```

Optional `--precad-file` and `--beam-file` arguments reuse local setup files, while still verifying the exact names and full hashes. Add `--publish` to upload the verified archive and update the public manifest. Run `python -m unittest discover -s tests -v` for the packaging checks.

To update Beam Delivery in future bundles, deliberately update `BEAM_VERSION`, `BEAM_TAG`, `BEAM_NAME` and `BEAM_SHA256` in the script after publishing and verifying the new supplied setup. This prevents an unrelated or unverified installer from silently entering a bundle.
