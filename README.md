# PRECAD — public installer

This repository holds only the **public PRECAD installer** for Windows (64-bit). It contains no source code.

## Download

Open **Releases** (right side of this page) and download `PRECAD-<version>-Setup.exe` from the latest release.
Each release lists the installer's SHA-256 checksum in `SHA256SUMS.txt`.

## Install

1. Run the setup file. It installs for your Windows user and does not need administrator rights.
2. Start PRECAD. The public version needs a **licence** before its features can be used; use **Help → Register**.

Double-clicking a `.csmap` project file opens it in PRECAD.

## Check the download (optional)

In PowerShell, in the folder with the download:

    Get-FileHash .\PRECAD-1.38.5-Setup.exe -Algorithm SHA256

The result must equal the value in `SHA256SUMS.txt`.
