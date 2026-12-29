---
description: Which file to download for Windows or a Mac, how to install it, where your data is, how to get a new version, and what to do if it doesn't start.
---
# Install the app

## 1. Download one file

| Your computer | Download |
|---|---|
| **Windows** 10 or 11 | [STACKER-Setup-0.3.0.exe](https://git.idems.international/IDEMSInternational/STACKER/releases/download/v0.3.0/STACKER-Setup-0.3.0.exe) |
| **Mac** with an Apple chip (M1 or later, macOS 13 or later) | [STACKER-0.3.0-Mac-Apple-silicon.dmg](https://git.idems.international/IDEMSInternational/STACKER/releases/download/v0.3.0/STACKER-0.3.0-Mac-Apple-silicon.dmg) |

Not sure which Mac? Apple menu › **About This Mac**: **Chip** means an Apple chip. If it says **Processor** (an older Intel Mac), download [the Intel version](https://git.idems.international/IDEMSInternational/STACKER/releases/download/v0.3.0/STACKER-0.3.0-Mac-Intel.dmg) instead.

!!! warning "Tested only a little"
    Version 0.3.0 has passed automatic tests only. Version 0.4.0, tested on Windows by the people who make it and with Linux added, comes out once it is signed. If something doesn't work, [open an issue](https://git.idems.international/IDEMSInternational/STACKER/issues).

## 2. Install it

### Windows

1. Open the file you downloaded. If Windows says "Windows protected your PC", choose **More info**, then **Run anyway**.
2. Keep the folder it suggests and finish. No administrator rights are needed.
3. STACKER opens, and is on your desktop and in the Start menu.

### Mac

1. **First, git.** Open **Terminal**, type `xcode-select --install` and choose **Install**. If it says the tools are already installed, go on.
2. Open the `.dmg` and drag **STACKER** onto **Applications**.
3. Open STACKER. When macOS says it can't check the app, choose **Done** (not **Move to Bin**).
4. Go to **System Settings** › **Privacy & Security**, scroll down and choose **Open Anyway** next to STACKER. You do this once for each new version.
5. If macOS says the app "is damaged", type `xattr -dr com.apple.quarantine /Applications/STACKER.app` in Terminal and open it again.
6. If your Mac asks whether STACKER may use the Keychain, allow it: your AI keys are kept there.

## 3. First start

The app opens on [one screen](../pages/setup.md) that asks where you want to start. **Try the example bank** shows you a question a few seconds later. You need:

- **An internet connection**, for IDEMS's [STACK](../glossary.md#stack) server, which shows and checks your questions. Nothing else to install.

Later, and only if you want them:

- **A GitHub account** (free), to share a [bank](../glossary.md#bank) with colleagues or have it on another computer. Until then your banks stay on this one.
- **An AI key**, for the AI assistants: Anthropic or xAI (from 0.4.0 also OpenAI or OpenRouter). Everything else works without one. See [Costs and AI keys](../concepts/costs-and-keys.md).

Then go on to [First steps](first-steps.md), or [read the documentation](../index.md).

## New versions

When a new version is out, the top bar says so: press **Update**. The app downloads it and checks it is the released file.

- **Windows:** STACKER closes, installs the new version and opens again.
- **Mac:** the new version opens in a Finder window. Drag **STACKER** onto **Applications**, choose **Replace**, and open it again.

Versions before 0.4.0 have no **Update**, only **Get it**: install the new version by hand once. You can always download it from the [Releases page](https://git.idems.international/IDEMSInternational/STACKER/releases) and install it over the old one. [Settings › This computer](../pages/settings.md#this-computer) shows your version.

## Where your data is

Settings, banks list, conversations, preview cache (`previews`) and logs: `%APPDATA%\STACK Authoring` on Windows, `~/Library/Application Support/STACK Authoring` on a Mac. Removing the app leaves this folder. AI keys are not in it: Windows' Credential Manager or the Mac's Keychain keeps them. [Settings › This computer](../pages/settings.md#this-computer) opens the folder.

## If it doesn't start

- **It takes long the first time**: your computer checks a new app before running it, which can take up to a minute. After that it opens in a few seconds.
- **"STACKER didn't start."**: **Try again**. If it happens again, **Open the log folder**: the window names the log file that says why. Your banks are not changed.
- **"Your settings file can't be read."**: the window says what is wrong; **Show the file** opens its folder.
- **"STACKER's server stopped."**: **Start again**.

Something wrong? Press **?** at the top right, then **Report a problem**: a report opens in your browser with the version already in it, and nothing is sent until you press the button there. If a page ever stops working, the rest of the app stays: it says so, with **Open the page again** and **Report it**.

To tell somebody by email instead, use **Copy details for a bug report** in [Settings › This computer](../pages/settings.md#this-computer). It leaves out your keys.
