---
description: Download the STACKER desktop app for Windows or a Mac, install it, where it keeps your data, how to get a new version, and what to do if it doesn't start.
---
# Install the app

STACKER is a desktop app for Windows (64-bit) and for Macs (macOS 13 Ventura or later). **[Read the documentation](../index.md)** for what it does, then [First steps](first-steps.md) once it's installed.

## Download

| Your computer | Download |
|---|---|
| **Windows** (64-bit) | [STACKER-Setup-0.3.0.exe](https://git.idems.international/IDEMSInternational/STACKER/releases/download/v0.3.0/STACKER-Setup-0.3.0.exe) |
| **Mac with an Apple chip** (M1 or later) | [STACKER-0.3.0-Mac-Apple-silicon.dmg](https://git.idems.international/IDEMSInternational/STACKER/releases/download/v0.3.0/STACKER-0.3.0-Mac-Apple-silicon.dmg) |
| **Mac with an Intel processor** | [STACKER-0.3.0-Mac-Intel.dmg](https://git.idems.international/IDEMSInternational/STACKER/releases/download/v0.3.0/STACKER-0.3.0-Mac-Intel.dmg) |

To see which Mac you have: the Apple menu › **About This Mac** shows **Chip** (an Apple chip) or **Processor** (Intel). Newer versions are on the [Releases page](https://git.idems.international/IDEMSInternational/STACKER/releases) of STACKER's repository, the newest at the top.

!!! warning "Not tested yet"
    Version 0.3.0 was built and checked by automatic tests only. Nobody has yet installed it on a computer other than the ones that built it, and **the Mac version has never been used on anyone's Mac**. If something doesn't work, please open an issue on [STACKER's repository](https://git.idems.international/IDEMSInternational/STACKER/issues), or write to whoever told you about the app.

## Before you start

- **A GitHub account.** Your [banks](../glossary.md#bank) of questions are kept on GitHub, and the app saves and shares through your account. You can create one, free, during Setup.
- **git and GitHub's gh tool.** On Windows both come with the app. On a Mac gh comes with the app, and git is Apple's: before you install STACKER, open the Terminal, type `xcode-select --install` and choose **Install** (a few minutes; if it says the tools are already installed, you have git).
- **An internet connection**, for GitHub and for the STACK server that checks your questions. By default that is IDEMS's STACK server, so there is nothing to install for [STACK](../glossary.md#stack).
- **An AI key** only if you want the AI assistants: an Anthropic, xAI, OpenAI or OpenRouter key. Everything else works without one. See [Costs and AI keys](../concepts/costs-and-keys.md).

## Install it on Windows

The app installs for you only, so it needs no administrator rights.

1. Run the installer, `STACKER-Setup-<version>.exe`. It isn't signed, so Windows may say "Windows protected your PC": choose **More info**, then **Run anyway**.
2. Choose the folder to install it in, or keep the one it suggests.
3. When it finishes, the app opens. It also puts **STACKER** on your desktop and in the Start menu.
4. The first time, the app opens [Setup](../pages/setup.md): GitHub, your banks, and an AI key if you want one.

Only one copy of the app runs at a time: opening it again brings its window to the front.

## Install it on a Mac

1. Open the `.dmg` file you downloaded, and drag **STACKER** onto **Applications**.
2. Open STACKER from Applications. The app isn't signed with Apple, so macOS says it can't check it: choose **Done** (not **Move to Bin**).
3. Open **System Settings** › **Privacy & Security**, scroll down to the line about STACKER and choose **Open Anyway**, then confirm. You do this once for each new version.
4. If macOS instead says the app "is damaged", open the Terminal, type `xattr -dr com.apple.quarantine /Applications/STACKER.app` and open STACKER again.
5. The first time, the app opens [Setup](../pages/setup.md): GitHub, your banks, and an AI key if you want one. If your Mac asks whether STACKER may use its Keychain, allow it: that is where your AI keys are kept.

## Where your data is

Your settings, your list of banks, the assistants' choices, your conversations, the question previews already drawn (in `previews`, so they show at once next time) and the logs are in one folder: `%APPDATA%\STACK Authoring` on Windows, `~/Library/Application Support/STACK Authoring` on a Mac. Deleting `previews` only makes each preview slower once. Your AI keys are not there: your computer keeps them safely (Windows' Credential Manager, a Mac's Keychain). [Settings › This computer](../pages/settings.md#this-computer) shows the folder and opens it. Removing the app leaves the folder where it is.

## New versions

The app doesn't update itself. To get a new version, download it from the [Releases page](https://git.idems.international/IDEMSInternational/STACKER/releases) and install it over the one you have: on Windows run the installer, on a Mac drag it onto **Applications** and choose **Replace**. [Settings › This computer](../pages/settings.md#this-computer) shows which version you have.

## If it doesn't start

While it starts, the window says "Starting STACKER…", usually for a few seconds. If it can't:

- **"STACKER didn't start."**: **Try again**. If it happens again, **Open the log folder**: the window names the log file that says why. Nothing in your banks was changed.
- **"Your settings file can't be read."**: the window says what is wrong with the file, and **Show the file** opens its folder with the file selected.
- **"STACKER's server stopped."**: **Start again**.

For a bug report, [Settings › This computer](../pages/settings.md#this-computer) has **Copy details for a bug report**, without your keys.
