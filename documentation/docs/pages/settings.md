---
description: Settings holds the theme, the text size and the language of previews and, in the desktop app, your AI keys, banks, GitHub sign-in, your Moodles' import pages, the STACK server, reports, the question defaults and this computer's details, and opens the Assistants page.
page: settings
---
# Settings

Settings holds what the desktop app keeps for you: your AI keys, your banks, your GitHub sign-in and the rest, and the way to the [Assistants page](pipeline.md). Open it with the gear at the top right.

![The Settings menu in three groups, Basics, Yours and For experts, with the AI keys section open.](../assets/screens/settings.png)

## What it shows

- **The menu**, in three groups: **Basics** (AI keys, Banks, GitHub, Moodle), **Yours** (Display, Language, Internet) and **For experts** (Assistants, STACK, Reports, Question defaults, This computer).
- **The section you chose**, beside it. Every setting saves when you change it, except the few with their own **Save** or **Use it**.
- **Assistants** opens the [Assistants page](pipeline.md), where each assistant's model and switch are; the gear stays lit there.

Outside the desktop app the page opens on **Display**. **Display**, **Language** and **Assistants** work as described here; the other sections say "These settings live in the desktop app." and offer **Go to your questions**. If your settings can't be read, **Try again**.

## Basics

### AI keys

The keys you have saved, each "Kept safely by this computer", with **Check** (it says **Works**, **Refused** or that it couldn't reach the provider), **Replace** and **Delete**. Deleting asks first; the assistants on that provider stop until you add a key or choose another model.

**Add an Anthropic key**, **Add an xAI key**, **Add an OpenAI key** and **Add an OpenRouter key** (one key for many providers' models, open ones among them) open a box where you paste the key, then **Check and save**: the app checks it with a free request, then your computer keeps it safely, and it is never shown again. One key is enough: every assistant then runs on that provider. Without any key, writing by hand, checking with STACK and adding to the bank all work. Where the AI can't start without a key, the page offers **Add an AI key**, which opens this section. See [Costs and AI keys](../concepts/costs-and-keys.md).

### Banks

Each [bank](../glossary.md#bank): its name (**default** for the one that opens first), its folder, and its layout ("one folder per question", or "Moodle Gitsync layout" for a bank [linked to Moodle](../glossary.md#linked-to-moodle)). "on this computer only" marks a bank that isn't on GitHub. Its buttons: **Open folder**, **Make default**, **Put on GitHub** (a bank on this computer only), and **Remove from the app**, which leaves its folder and the bank on GitHub untouched.

**Add a bank** (here, or at the foot of the bank switcher's menu in the top bar) offers three ways:

- **Start a new bank**: **On this computer** needs only a name, and no account. **On GitHub**, choose the owner (you or an organization), the name, **Private** or **Public**, and its folder, then **Create it**.
- **Copy a bank from GitHub**: pick one of the repositories your account can open, its name in the app and the folder to copy it into, then **Copy it**. Not signed in yet, you sign in here first.
- **Use a folder on this computer**: type or **Choose…** the folder, then **Look inside**. It says how many questions it found, whether you can save to it, and its layout; **Add this bank** adds it without moving or changing anything.

**Put on GitHub** makes a repository there, private unless you choose **Public**, and takes the bank to it whole: every question with every version, its drafts and its issues. The bank's folder stays where it is, and from then on it is a bank like any other on GitHub.

#### Open bank

The open bank is a shared bank of STACK questions with their plans: the Planner looks in it, with your own banks, for questions like the one you ask for, and the AI author takes examples from it. The app keeps a copy of it on this computer, made and updated by itself once a day. This part shows how the copy is: being copied or updated, "found" with its folder and when it was last updated (and why the last update didn't work, if it didn't: the copy you have is still used), or "not found" with what to do.

- **Try again** (not found) copies it again at once; **Update now** (found) updates it at once. **Open folder** opens the copy's folder.
- **Address**: where the app copies it from, IDEMS's repository unless you change it. Type another and press **Use it**: the app copies that one into a folder of its own and leaves the old copy as it was. **Back to IDEMS's open bank** returns to the usual address. Leave the login out of the address: git asks for it once and keeps it.
- With the setting `OPEN_BANK_DIR` in your settings file, the app reads that folder instead, a copy of your own, and never updates it.

#### Community banks

STACK banks their communities shared (statistics, calculus, linear algebra and others), checked by STACKER: only the questions that passed, one copy of each. The Planner and the AI author look in them too, beside the open bank. The app keeps a copy of each on this computer and updates it once a day. This part lists them, how many are read, and for each one "found" (and when it was last updated) or "not found" with why: ours are public on GitHub and need no login.

- **Update now** copies or updates them all at once.
- **Addresses**: one bank a line, STACKER's own list unless you change it. Press **Use them** to read those; empty the box and press it to read none. **Back to STACKER's community banks** returns to the usual list.
- With the setting `COMMUNITY_BANK_DIRS` in your settings file, the app reads those folders instead, copies of your own, and never updates them.

### GitHub

Signed in, it shows your GitHub name, and **Sign out on this computer** (git and the gh tool sign out too). Not signed in, **Sign in with GitHub** gives you a code: **Copy** it, **Open GitHub**, type it there and allow access; the app carries on by itself. A bank on GitHub needs it to save and share; a bank on this computer only doesn't.

### Moodle

**Your Moodles** (optional): each Moodle you import into, with a name ("Trieste", "Test site") and the address of the Import page of a course's question bank in that Moodle. **Add a Moodle** adds one, **Remove** takes one away, **Use first** puts one at the top (the one an assistant links to), and **Save** keeps the list. A Moodle with no name is named after its site. The app never connects to [Moodle](../glossary.md#moodle). These links are offered after every **Download for Moodle** (as **Open your import page ↗** with one Moodle, or each by its name with several), and in the **Download for Moodle** menu on [Questions](questions.md) and the [Overview](overview.md). Without any, those places offer **Set your import page**, which opens this section.

## Yours

### Display

**Theme**: **System**, **Light** or **Dark**. **Text size**: **Normal**, **Large** or **Larger**, for the whole app. **Enter in the chat**: **Sends** or **New line**; Ctrl+Enter always sends. **A question opens with**: **Every STACK field** or **Text and answers**, when you [edit it by hand](editor.md).

### Language

The app is in English. **Preview multilingual questions in** chooses the language the student preview shows, when a question has it: English, Italiano, Español, Français, Deutsch or Português.

## For experts

### Assistants

Opens the [Assistants page](pipeline.md): every assistant as a box, its model and its switch, and the tabs **Instructions**, **Reference pages** and **Rules**.

### STACK

**Check questions with**:

- **STACK on this computer** (Windows, or a Mac with an Apple chip, where the app offers it): one press downloads STACK (136 MB, 492 on disk; on a Mac 42 MB, 140 on disk) and sets it up while you go on working. Checks then take seconds, on every variant, and run by themselves while you are away; no other server is used, and without internet everything works except the AI. Windows runs it with its own Linux (WSL): if that is off, Windows asks for your permission and may want the computer restarted once. **Take STACK off this computer** removes it; there is nothing of yours in it.
- **IDEMS's STACK server** (nothing to download; shared with others, so slower, and it needs internet), **Edinburgh's STACK server** (the University of Edinburgh's demo server, small on purpose: for trying things out, not to rely on), or **My own STACK server**, with its **Address** and **Use it**.

**Check my banks while I'm away**: after three minutes without a key or a click, the app checks your banks' questions with STACK, one at a time, the most recently changed first; your first move stops it. It never runs on battery, uses no AI and changes nothing in your banks: the [list](questions.md) shows a tick beside each question checked. It needs STACK on this computer or a server of your own: on the two shared ones it stays off.

When a shared server is full, the app waits for its turn, up to a minute. **Check it answers** says how fast it answered. Only the question and test answers go to the STACK server, never student data. While it doesn't answer, checking, the student preview and builds wait; writing and editing by hand still work.

### Internet

Whether the Guide, the Planner and the Coordinator may go online: read a page you name (a syllabus, an exercise sheet, STACK's documentation) and search the web.

- **Ask me the first time** (the default): the chat shows a card with **Allow** and **Not now**. **Allow** changes this setting to **Yes**.
- **Yes**: when it helps with what you asked.
- **No**: they say so, and go on without.

Reading a page is free. A search costs about 1 cent on your Anthropic key, or about 2 on your OpenRouter key; with neither, they can still read a page you name. They are told never to put anything from your banks in a search, and they can't read addresses on your computer or its network.

### Reports

What happens when the assistants find a problem every user would hit. Reports are issues on STACKER's public repository on GitHub, filed with your GitHub sign-in, so anyone can read them and see your GitHub name. They never include anything from your banks.

- **Problems in this app or its assistants**: **Report them automatically** (recommended: the chat shows each with its link), **Ask me first** (the chat shows a draft with **File this issue**), or **Don't report them**.
- **Small fixes to the assistants' instructions**: **Propose them as a pull request automatically** (recommended: a maintainer reviews it first), or **Only report them**.
- **Problems in STACK or Maxima**: **Draft a report for me to file** (recommended), or **File them on STACK's GitHub automatically**, in your name.
- **Where reports go**: the project's repository on GitHub, then **Save**.

### Question defaults

Shown, not changed here: the [penalty](../glossary.md#penalty) for each wrong try is 0; a later part done correctly from a wrong earlier answer gets full marks ([follow-through](../glossary.md#follow-through)); new questions are in English. Habits of your own (a decimal comma, other words) go in **Rules**, which it links to.

### This computer

The app's **Version** and the folder of your **Settings and logs**, with **Open the folder** and **Copy details for a bug report** (versions, the STACK server and the end of the log, never your keys). Below them, whether this is the newest version: "This is the newest version.", or "You have 0.3.1; 0.3.2 is out." with **Update**, which downloads and installs it (see [New versions](../start/install.md#new-versions)), or **Get it**, which opens that release's page in your browser. The app asks the project's public Releases page once a day and sends nothing about you; offline, the line doesn't show.

!!! note "You decide"
    Which STACK server checks your questions, and whether problems are reported for you, after asking, or not at all. Both can be changed here at any time.

## Next

- [Setup](setup.md), which sets most of this up on the first run.
- [The Assistants page](pipeline.md), for each assistant's model.

## See also

- [Costs and AI keys](../concepts/costs-and-keys.md)
- [Install the app](../start/install.md)
