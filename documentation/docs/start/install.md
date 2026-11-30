---
description: How to install the STACKER desktop app on Windows, how to run it on a Mac from its code, where it keeps your data, how to get a new version, and what to do if it doesn't start.
---
# Install the app

STACKER is a desktop app for Windows (64-bit). It installs for you only, so it needs no administrator rights. There is no installer for a Mac yet: on a Mac you run it from its code, the way its developers do (see [On a Mac](#on-a-mac)).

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

## On a Mac

There is no Mac installer yet. You run the app from its code, in the Terminal: the same app, with the same pages and Setup. It needs a few free tools first, and about 15 minutes the first time.

### What to install first

1. **Apple's command line tools**, which bring git: in the Terminal, `xcode-select --install`, then **Install**.
2. **Python 3.14** from [python.org](https://www.python.org/downloads/macos/).
3. **Node.js**, its LTS version, from [nodejs.org](https://nodejs.org/).
4. **GitHub's gh tool** from [cli.github.com](https://cli.github.com/). Then sign in once: `gh auth login`.

### The first time

In the Terminal, one line at a time:

```
git clone https://git.idems.international/IDEMSInternational/STACKER.git
cd STACKER
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cd webapp/web && npm ci && npm run build
cd ../../desktop && npm install
npm start
```

The app's window opens, and the first time it opens [Setup](../pages/setup.md), as on Windows.

### Every other time

```
cd STACKER
source .venv/bin/activate
cd desktop && npm start
```

Closing the window stops the app. The Terminal window must stay open while you use it.

### A new version

```
cd STACKER
source .venv/bin/activate
git pull
pip install -r requirements.txt
cd webapp/web && npm ci && npm run build
```

Then start it as every other time.

Your data is in `~/Library/Application Support/STACK Authoring`, and your AI keys in your Mac's Keychain. Running the app this way on a Mac is new: if something doesn't work, open an issue on [STACKER's repository](https://git.idems.international/IDEMSInternational/STACKER/issues), with what [Settings › This computer](../pages/settings.md#this-computer)'s **Copy details for a bug report** gives.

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
