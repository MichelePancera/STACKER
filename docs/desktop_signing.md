# Signing the STACKER desktop app

For whoever signs a release of STACKER, IDEMS's desktop app for writing STACK questions. Today the app is
released unsigned, for Windows and for Macs, so Windows warns "Windows protected your PC" and a Mac asks
people to allow it in its settings. Signing removes those steps.

The installers are built on GitHub's machines (`.github/workflows/installers.yml` in this repository). They
are released at https://git.idems.international/IDEMSInternational/STACKER/releases.

## Windows

There are two ways to do it. Please tell Michele which suits you.

### A. Signing in the cloud (recommended if you release often)

If your certificate is in a cloud signing service that GitHub Actions can call, every build is signed on its
own, with no files sent back and forth. Examples are Microsoft's Trusted Signing (about $10 a month), DigiCert
KeyLocker and SSL.com eSigner. What we need from you:

- the service and its account, certificate profile or key name;
- credentials for GitHub to use. You or Michele add them as secrets on the repository
  `MichelePancera/STACKER` (Settings › Secrets and variables › Actions). Nobody else needs to see them.

We then add the signing step to the build. It signs exactly the files listed under "What to sign" below.

### B. Building and signing on your own computer

You need Windows, [Python 3.14](https://www.python.org/downloads/), [Node.js](https://nodejs.org/) (its LTS
version), [git](https://git-scm.com/download/win) and your usual signing tool. Then, in PowerShell:

```
git clone https://git.idems.international/IDEMSInternational/STACKER.git C:\sign\STACKER
cd C:\sign\STACKER
git checkout v0.3.1
python -m pip install -r requirements.txt -r packaging/requirements.txt
python packaging/build_app.py --for-signing
```

Change `v0.3.1` to the version to sign. Keep the folder short (`C:\sign\...`), because some files inside sit
124 characters deep and Windows' usual 260-character path limit breaks longer folders. The build takes about
5 minutes and stops with the app folder `packaging\build\app\win-unpacked`.

1. **Round 1: copy the folder to `C:\sign\win-unpacked`** and sign the two programs in it, listed below.
2. **Make the installer from your signed folder.** Nothing in your folder is changed: the two signed programs
   go into the installer byte for byte.

   ```
   python packaging/build_app.py --from-signed C:\sign\win-unpacked
   ```

3. **Round 2: sign the installer**, `packaging\build\app\STACKER-Setup-<version>.exe`.
4. **Send Michele the installer**, as a download link, or attach it to the release yourself if you can write
   to the repository.

### What to sign

| File | What it is |
|---|---|
| `STACKER.exe` | the app (Electron) |
| `resources\server\stack-authoring-server.exe` | its local server (Python, packed by PyInstaller; unsigned ones are often flagged by antivirus programs) |
| `STACKER-Setup-<version>.exe` | the installer (round 2) |

Use SHA-256 and a timestamp, so the signature stays valid after the certificate expires. With signtool, for
example:

```
signtool sign /fd SHA256 /tr <your CA's RFC 3161 timestamp address> /td SHA256 /n "<your certificate's name>" "STACKER.exe" "resources\server\stack-authoring-server.exe"
```

Please do **not**:

- change, add, rename or remove any other file. The app's exe has security settings written into it at build
  time (Electron's "fuses"). Signing doesn't disturb them, but any other tool that rewrites the exe (a
  resource editor, a compressor) would;
- sign anything under `resources\server\tools\`. That is git and GitHub's `gh`, exactly as their publishers
  release them: `gh.exe` is signed by GitHub, `git.exe` by Git for Windows' maintainer, and Git for Windows'
  small helper programs are unsigned in the original too.

### Checking

For each of the three files: `signtool verify /pa /v <file>`, or right-click › Properties › Digital
Signatures. After installing, the installed copies of the two programs (in
`%LOCALAPPDATA%\Programs\stack-authoring-desktop`) show the same signature.

### What stays unsigned, and why that's fine

- **The uninstaller**: the installer writes it on the person's computer while installing. It is never
  downloaded, so Windows' SmartScreen doesn't check it. Signing it needs route A.
- **Electron's own libraries** (the `.dll` files beside the app's exe): Electron ships them unsigned, and
  Windows checks the program that starts, not each library.
- **`resources\elevate.exe`**: the installer tool's helper for installing for every user of a computer. This
  app installs for one person only, so it never runs.

SmartScreen may still warn on the first downloads of a new release even when everything is signed. That is the
file's reputation building up, not a signing fault.

## Mac

A Mac app is signed during the build and then sent to Apple for an automatic check ("notarization"), so there
is no file to sign afterwards. What we need:

1. **An Apple Developer Program membership** ($99 a year), for IDEMS or for a person. For an organisation,
   Apple first asks for its D-U-N-S number, which can take one to two weeks to get.
2. From that account:
   - a **"Developer ID Application" certificate**, exported from Keychain Access as a `.p12` file with a
     password;
   - an **App Store Connect API key** (Users and Access › Integrations › App Store Connect API, role
     "Developer"): its `.p8` file, its key ID and the issuer ID.
3. These five things added as secrets on the repository `MichelePancera/STACKER` (Settings › Secrets and
   variables › Actions), by you or by Michele. Nobody else needs to see them.

We then turn on signing and notarization in the Mac builds. After that, people open the app on a Mac without
the "Open Anyway" step.

## Questions

Ask Michele. The build itself is `packaging/build_app.py`, and its checks are `packaging/check_build.py`.
