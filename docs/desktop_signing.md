# Signing the STACK Authoring desktop app (Windows)

For whoever signs a release. Three files get your signature, in two
rounds, because one of them goes inside another. Nothing else needs to
change.

## What you receive

`win-unpacked`, a folder of about 535 MB (1,598 files). It is the app as
it will be installed, built by `python packaging/build_app.py
--for-signing`.

Unpack it into a short folder, such as `C:\sign\win-unpacked`: some
files inside sit 124 characters deep, and Windows' usual 260-character limit
on a path breaks a copy or unzip into a deeply nested folder.

## Round 1: the two programs in the folder

Sign exactly these two files, in place:

| File | What it is |
|---|---|
| `STACK Authoring.exe` | the app (Electron) |
| `resources\server\stack-authoring-server.exe` | its local server (Python, packed by PyInstaller; unsigned ones of these are often flagged by antivirus programs) |

With SHA-256 and a timestamp, so the signature stays valid after the
certificate expires. With signtool, for example:

```
signtool sign /fd SHA256 /tr <your CA's RFC 3161 timestamp address> /td SHA256 /n "<your certificate's name>" "STACK Authoring.exe" "resources\server\stack-authoring-server.exe"
```

Please do **not**:

- change, add, rename or remove any other file. The app's exe has security
  settings written into it at build time (Electron's "fuses"); signing
  doesn't disturb them, but any other tool that rewrites the exe (a resource
  editor, a compressor) would;
- sign anything under `resources\server\tools\`. That is git and GitHub's
  `gh`, exactly as their publishers release them: `gh.exe` is signed by
  GitHub, `git.exe` by Git for Windows' maintainer, and Git for Windows'
  small helper programs are unsigned in the original too.

Send the folder back.

## Round 2: the installer

We make the installer from your signed folder (`python
packaging/build_app.py --from-signed <folder>`). It copies the two signed
programs into the installer byte for byte (checked on 2026-10-08 with a
throwaway certificate: the installed copies were identical and carried the
signature). You then sign
`STACK-Authoring-Setup-<version>.exe` the same way.

## Checking

For each of the three files: `signtool verify /pa /v <file>`, or right-click,
Properties, Digital Signatures. After installing, the installed copies of the
two programs (in `%LOCALAPPDATA%\Programs\stack-authoring-desktop`) show
the same signature.

## What stays unsigned, and why that's fine

- **The uninstaller**: the installer writes it on the person's computer
  while installing. It is never downloaded, so Windows' SmartScreen doesn't
  check it. Signing it would mean running the signing inside our build
  (below).
- **Electron's own libraries** (`.dll` files beside the app's exe): Electron
  ships them unsigned; Windows checks the program that starts, not each
  library.
- **`resources\elevate.exe`**: the installer tool's helper for installing
  for every user of a computer. This app installs for one person only, so
  it is never run.

SmartScreen may still warn on the first downloads of a new release even when
everything is signed: that is the file's reputation building up, not a
signing fault.

## If you would rather run the build yourself

electron-builder (the tool that makes the installer) can call your signing
command for every file it produces, the uninstaller included, in a single
build (set up so that it leaves git and gh alone). That needs the project,
Node.js and Python on your computer; ask Michele and we will set it up.
