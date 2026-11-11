---
description: How to install the STACKER desktop app on Windows, where it keeps your data, how to get a new version, and what to do if it doesn't start.
---
# Install the app

STACKER is a desktop app for Windows (64-bit). It installs for you only, so it needs no administrator rights.

!!! note "Where to download it"
    On the [Releases page](https://git.idems.international/IDEMSInternational/STACKER/releases) of STACKER's repository, the newest version is at the top: download its `STACKER-Setup-<version>.exe`.

    For now the installer isn't signed, so Windows may say "Windows protected your PC". Choose **More info**, then **Run anyway**.

## Before you start

- **A GitHub account.** Your [banks](../glossary.md#bank) of questions are kept on GitHub, and the app saves and shares through your account. You can create one, free, during Setup. git and GitHub's gh tool come with the app: you don't install them.
- **An internet connection**, for GitHub and for the STACK server that checks your questions. By default that is IDEMS's STACK server, so there is nothing to install for [STACK](../glossary.md#stack).
- **An AI key** only if you want the AI assistants: an Anthropic or an xAI key. Everything else works without one. See [Costs and AI keys](../concepts/costs-and-keys.md).

## Install it

1. Run the installer, `STACKER-Setup-<version>.exe`.
2. Choose the folder to install it in, or keep the one it suggests.
3. When it finishes, the app opens. It also puts **STACKER** on your desktop and in the Start menu.
4. The first time, the app opens [Setup](../pages/setup.md): GitHub, your banks, and an AI key if you want one.

Only one copy of the app runs at a time: opening it again brings its window to the front.

## Where your data is

Your settings, your list of banks, the assistants' choices, your conversations, the question previews already drawn (in `previews`, so they show at once next time) and the logs are in `%APPDATA%\STACK Authoring`; deleting `previews` only makes each preview slower once. Your AI keys are not there: Windows keeps them. [Settings › This computer](../pages/settings.md#this-computer) shows the folder and opens it. Uninstalling the app leaves the folder where it is.

## New versions

The app doesn't update itself. To get a new version, download its installer from the [Releases page](https://git.idems.international/IDEMSInternational/STACKER/releases) and run it over the one you have. [Settings › This computer](../pages/settings.md#this-computer) shows which version you have.

## If it doesn't start

While it starts, the window says "Starting STACKER…", usually for a few seconds. If it can't:

- **"STACKER didn't start."**: **Try again**. If it happens again, **Open the log folder**: the window names the log file that says why. Nothing in your banks was changed.
- **"Your settings file can't be read."**: the window says what is wrong with the file, and **Show the file** opens its folder with the file selected.
- **"STACKER's server stopped."**: **Start again**.

For a bug report, [Settings › This computer](../pages/settings.md#this-computer) has **Copy details for a bug report**, without your keys.
