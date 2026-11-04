/* desktop.js: the desktop app (docs/desktop_plan.md, step 3; Michele 2026-10-08).
   The same pages, run on one Windows computer for people who already use git
   (Michele's answer, 2026-10-08). What differs from the web app's first visit
   and Settings: GitHub sign-in is gh's own (a code typed on GitHub), banks are
   folders on this computer (cloned here or already there), AI keys are kept by
   Windows, the STACK server is IDEMS's unless you name another, and Settings
   gains STACK, GitHub and This computer. Moodle sync is not in the first
   version: Download for Moodle and the import pages stay. */
"use strict";
(() => {
const { esc, icon, C, M } = MK;

const DATA_DIR = "C:\\Users\\ACER\\AppData\\Roaming\\STACK Authoring";
const CLONE_DIR = "C:\\Users\\ACER\\Documents\\STACK banks";
const IDEMS = "stackapi-1-43834256136.europe-west1.run.app";
const CODE = "8F2C-41DA";

/* Illustrative GitHub repositories this account can open, and folders already on the computer. */
const REPOS = [
  { id: "la", repo: "your-school/linear-algebra", meta: "shared with 2 colleagues · you can save", layout: "Moodle Gitsync layout" },
  { id: "we", repo: "MichelePancera/worked-examples", meta: "only you · you can save", layout: "one folder per question" },
  { id: "ro", repo: "idems/stack-examples", meta: "public · read-only for you", layout: "one folder per question" },
];

const stepper = (n) => {
  const names = ["GitHub", "Your banks", "AI (optional)", "Ready"];
  return `<ol class="road" aria-label="Setup steps">${names.map((name, i) => `<li class="road__step ${i < n ? "is-done" : i === n ? "is-current" : ""}" ${i === n ? 'aria-current="step"' : ""}><span class="road__dot" aria-hidden="true"></span>${name}<span class="sr-only">${i < n ? " (done)" : i === n ? " (current step)" : ""}</span></li>${i < names.length - 1 ? `<span class="road__line ${i < n ? "is-done" : ""}" aria-hidden="true"></span>` : ""}`).join("")}</ol>`;
};
const header = (who) => `<header class="topbar"><span class="brand">${MK.brandMark()}<span class="brand__name">STACK authoring</span></span><span class="topbar__spacer"></span>${who ? `<span class="muted small">GitHub: @${esc(MK.data.user.handle)}</span>` : ""}${C.iconBtn("help", "Help and words used here", { act: "open-drawer", arg: "help" })}</header>`;
const page = (who, n, body) => `${header(who)}<div class="page page--setup"><div class="stack-l">${n === null ? "" : stepper(n)}${body}</div></div>`;
const later = (ms, fn) => setTimeout(() => { fn(); MK.render(); }, ms);
const mono = (text) => `<span style="font-family:var(--font-mono)">${esc(text)}</span>`;

/* ---------- Starting the app ---------- */
MK.SCREENS["d-start"] = {
  title: "Desktop: starting", bare: true,
  states: [["starting", "Starting"], ["failed", "Didn't start"], ["settings", "Settings file unreadable"]],
  render() {
    const st = MK.state("d-start") === "normal" ? "starting" : MK.state("d-start");
    let body;
    if (st === "failed") {
      body = C.errorCard("STACK authoring didn't start.", `Its server didn't answer within a minute. Nothing in your banks was changed. Try again; if it happens again, the log says why.`,
        `${C.btn("Try again", { kind: "primary", act: "mk-state", arg: "starting" })}${C.btn("Open the log folder", { icon: "external", act: "toast", arg: "The log folder opens in Explorer." })}`,
        `${DATA_DIR}\\logs\\server.log`);
    } else if (st === "settings") {
      body = C.errorCard("Your settings file can't be read.", `${mono(DATA_DIR + "\\settings.env")} isn't UTF-8 text. Open it in Notepad and save it as UTF-8, then try again. Nothing else was touched.`,
        `${C.btn("Try again", { kind: "primary", act: "mk-state", arg: "starting" })}${C.btn("Show the file", { icon: "external", act: "toast", arg: "Explorer opens with the file selected." })}`);
    } else {
      body = `<div class="card stack-s" role="status"><p class="row-s"><span class="spinner" aria-hidden="true"></span>Starting STACK authoring…</p><p class="muted small">Usually a few seconds.</p></div>`;
    }
    return `${header(false)}<div class="page page--setup"><div class="stack-l">${body}
      ${C.note("The window shows this while the shell waits for the server's ready line (webapp/server/desktop.py, built in step 2). “Didn't start”: no ready line within 60 s; the shell keeps the server's last lines for the log. “Settings file unreadable” is desktop.py's SettingsUnreadable message, word for word. A second copy of the app never shows a screen: the first window comes to the front (step 5).")}</div></div>`;
  },
};

/* ---------- 1. GitHub, through gh ---------- */
MK.SCREENS["d-welcome"] = {
  title: "Desktop: GitHub", bare: true,
  states: [["found", "Signed in already"], ["start", "Not signed in"], ["code", "Code to type on GitHub"], ["expired", "Code expired"], ["unreachable", "GitHub unreachable"]],
  render() {
    const st = MK.state("d-welcome") === "normal" ? "found" : MK.state("d-welcome");
    const intro = `<div class="stack-s prose"><h1 class="t-display">Write, check and share STACK questions.</h1>
      <p class="muted">Your questions live in your own banks on GitHub, with every version. This app works on copies of them on this computer and uses your GitHub account to save and share.</p></div>`;
    let body;
    if (st === "found") {
      body = `<div class="card card--accent stack-s"><p class="row-s"><span class="ok">${icon("check")}</span><b>This computer is already signed in to GitHub as @${esc(MK.data.user.handle)}.</b></p>
        <p class="small">The app uses the same sign-in as git and the gh tool on this computer.</p></div>
        <div class="spread">${C.btn("Use another account", { kind: "quiet", act: "mk-state", arg: "start" })}${C.btn(`Continue as @${MK.data.user.handle}`, { kind: "primary", href: "#d-bank" })}</div>`;
    } else if (st === "code" || st === "expired") {
      body = `<div class="card stack">${st === "expired" ? C.banner("error", "The code expired before GitHub saw it. Nothing was changed. Get a new code.", C.btn("Get a new code", { act: "mk-state", arg: "code" }), { alert: true }) : ""}
        <p>1. Copy this code:</p>
        <div class="row-s"><span class="t-display" style="font-family:var(--font-mono);letter-spacing:.08em">${CODE}</span>${C.btn("Copy", { size: "sm", icon: "copy", act: "toast", arg: "Copied the code." })}</div>
        <p>2. Type it on GitHub's page, which opens in your browser, and allow access.</p>
        ${C.btn("Open GitHub", { kind: "primary", icon: "external", act: "d-sign-in" })}
        ${st === "code" ? `<p class="row-s small muted" role="status"><span class="spinner" aria-hidden="true"></span>Waiting for GitHub. This window carries on by itself.</p>` : ""}</div>
        <div>${C.btn("Back", { act: "mk-state", arg: "start" })}</div>`;
    } else {
      body = `${st === "unreachable" ? C.banner("error", `We can't reach GitHub. Check this computer's internet connection, then try again. ${C.link("GitHub's status page", "https://www.githubstatus.com", { external: true })}`, C.btn("Try again", { act: "mk-state", arg: "start" }), { alert: true }) : ""}
        <div class="stack-s">${C.btn("Sign in with GitHub", { kind: "primary", icon: "user", act: "mk-state", arg: "code" })}
          <p class="small">${C.link("No GitHub account? Create one, free", "https://github.com/signup", { external: true })}</p></div>`;
    }
    return `${page(st === "found", 0, `${intro}${body}
      ${C.note("Sign-in is gh's browser login (gh auth login --web): gh shows a one-time code, the person types it at github.com/login/device. The app ships its own gh.exe (step 4) but reads the computer's existing gh login, which is why “Signed in already” is the usual first screen for people who use git. git push goes through the same login (gh auth setup-git). Illustrative: the code and the account.")}`)}`;
  },
};
MK.ACTIONS["d-sign-in"] = () => { MK.toast("GitHub's page opens in your browser."); later(1600, () => { if (MK.state("d-welcome") === "code") { M.st["d-welcome"] = "found"; MK.go("d-bank"); } }); };

/* ---------- 2. Your banks: folders on this computer ---------- */
const FOLDER_STATES = ["folder", "fchecking", "found", "notbank", "nogithub", "readonly"];
const CLONE_STATES = ["clone", "cloning", "cloned", "clonefail"];
const NEW_STATES = ["new", "taken", "creating", "created"];
MK.SCREENS["d-bank"] = {
  title: "Desktop: your banks", bare: true,
  states: [["folder", "A folder I have"], ["fchecking", "Checking the folder"], ["found", "Found a bank"], ["notbank", "Not a bank"], ["nogithub", "Not on GitHub"], ["readonly", "Read-only"],
    ["clone", "Copy one from GitHub"], ["cloning", "Copying"], ["cloned", "Copied"], ["clonefail", "Copy failed"],
    ["new", "Start a new one"], ["taken", "Name already used"], ["creating", "Creating"], ["created", "Created"], ["unreachable", "GitHub unreachable"]],
  render() {
    const st = MK.state("d-bank") === "normal" ? "folder" : MK.state("d-bank");
    const choice = CLONE_STATES.includes(st) ? "clone" : NEW_STATES.includes(st) ? "new" : "folder";
    const cards = C.choiceCards("d-bank", [
      { id: "folder", title: "Use a bank already on this computer", text: "A folder you cloned with git, for example the one the Streamlit tool or the terminal uses." },
      { id: "clone", title: "Copy a bank from GitHub", text: "Pick one of the banks your GitHub account can open. It's copied into a folder you choose." },
      { id: "new", title: "Start a new bank", text: "An empty bank on GitHub, made for you, with its copy on this computer." },
    ], choice, { act: "d-bank-choice", label: "Where your bank is" });
    const pickFolder = C.btn("Choose a folder…", { icon: "file", act: "d-pick-folder" });
    let detail;
    if (st === "fchecking") {
      detail = `<div class="card stack-s" role="status"><p class="row-s"><span class="spinner" aria-hidden="true"></span>Looking inside ${mono("C:\\Users\\ACER\\question-banks\\linear-algebra-stack-test")}…</p><span class="skel" style="width:50%"></span></div>`;
    } else if (st === "found") {
      detail = `<div class="card card--accent stack-s" role="status"><p class="row-s"><span class="ok">${icon("check")}</span><b>Found 24 questions in 1 category.</b></p>
        <dl class="kv"><dt>Folder</dt><dd>${mono("C:\\Users\\ACER\\question-banks\\linear-algebra-stack-test")}</dd><dt>On GitHub</dt><dd>your-school/linear-algebra · you can save</dd><dt>Layout</dt><dd>one folder per question</dd><dt>Name here</dt><dd>${C.input("d-bank-name", { value: "Linear Algebra STACK TEST", size: "sm", label: "Name here" })}</dd></dl>
        <p class="small">Nothing in the folder is changed by adding it. ${C.btn("Add another bank", { kind: "quiet", size: "sm", act: "mk-state", arg: "folder" })}</p></div>`;
    } else if (st === "notbank") {
      detail = C.errorCard("This folder isn't a bank.", "It isn't a git copy of a repository, so there's nothing to save versions to. Choose the folder you cloned, or copy a bank from GitHub instead. Nothing was changed.", `${pickFolder}${C.btn("Copy from GitHub instead", { kind: "quiet", act: "d-bank-choice", arg: "clone" })}`);
    } else if (st === "nogithub") {
      detail = C.errorCard("This bank isn't on GitHub.", "Its git copy has no GitHub address, so saving and sharing can't work. Add one with git (git remote add origin …), or choose another folder. Nothing was changed.", pickFolder, "git remote -v: no remote called origin");
    } else if (st === "readonly") {
      detail = C.errorCard("You can read this bank but not save to it.", "Your GitHub account can't write to idems/stack-examples. Use it to look and try questions, or ask its owner for write access. Nothing was changed.", `${C.btn("Add it read-only", { act: "toast", arg: "Added read-only. Every save button says why it is off." })}${pickFolder}`);
    } else if (st === "clone") {
      detail = `<div class="card stack"><div class="stack-s" role="radiogroup" aria-label="Banks on GitHub">${REPOS.map((r, i) => `<label class="check"><input type="radio" name="d-repo" ${i === 0 ? "checked" : ""}><span><b>${esc(r.repo)}</b> <span class="muted small">${esc(r.meta)}</span></span></label>`).join("")}</div>
        ${C.field("Copy it into", C.input("d-clone-dir", { value: CLONE_DIR + "\\linear-algebra", mono: true }), { for: "d-clone-dir", hint: "A new folder. Your other folders aren't touched." })}</div>`;
    } else if (st === "cloning") {
      detail = `<div class="card stack-s" role="status"><p class="row-s"><span class="spinner" aria-hidden="true"></span>Copying your-school/linear-algebra… 62%</p><div class="progress" aria-hidden="true"><span style="width:62%"></span></div><p class="muted small">Every version of every question comes too, so a large bank takes a minute.</p></div>`;
    } else if (st === "cloned") {
      detail = `<div class="card card--accent stack-s" role="status"><p class="row-s"><span class="ok">${icon("check")}</span><b>Copied. Found 14 questions in 6 categories.</b></p><dl class="kv"><dt>Folder</dt><dd>${mono(CLONE_DIR + "\\linear-algebra")}</dd><dt>Layout</dt><dd>Moodle Gitsync layout (one file per question)</dd></dl></div>`;
    } else if (st === "clonefail") {
      detail = C.errorCard("The copy stopped before it finished.", "This computer lost its connection to GitHub. The half-made folder was removed, so try again when you're back online.", C.btn("Try again", { act: "d-clone" }), "git clone: RPC failed; curl 92 HTTP/2 stream 0 was not closed cleanly (illustrative)");
    } else if (st === "new" || st === "taken") {
      const taken = st === "taken";
      detail = `<div class="card stack"><div class="grid-form">
          ${C.field("Owner", C.select("d-new-owner", [`${MK.data.user.handle} (you)`, "your-school"]), { for: "d-new-owner", hint: "You, or an organization where you may create repositories." })}
          ${C.field("Name", C.input("d-new-name", { value: "stack-questions", invalid: taken }), { for: "d-new-name" })}</div>
        <fieldset class="stack-s" style="border:0;padding:0;margin:0"><legend class="label">Who can see it</legend>
          <label class="check"><input type="radio" name="d-new-vis" checked><span><b>Private</b> <span class="muted small">only you and the people you invite on GitHub</span></span></label>
          <label class="check"><input type="radio" name="d-new-vis"><span><b>Public</b> <span class="muted small">anyone can read it; only you and your invitees can change it</span></span></label></fieldset>
        ${C.field("Its copy on this computer", C.input("d-new-dir", { value: CLONE_DIR + "\\stack-questions", mono: true }), { for: "d-new-dir" })}
        ${taken ? C.errorCard(`You already have a repository called stack-questions on GitHub.`, "Type another name, or copy that one from GitHub if it is a bank. Nothing was made.", C.btn("Copy it from GitHub instead", { kind: "quiet", act: "d-bank-choice", arg: "clone" })) : ""}</div>`;
    } else if (st === "creating") {
      detail = `<div class="card stack-s" role="status"><p class="row-s"><span class="spinner" aria-hidden="true"></span>Creating ${esc(MK.data.user.handle)}/stack-questions on GitHub…</p><p class="muted small">Then its copy is made in ${mono(CLONE_DIR + "\\stack-questions")}.</p></div>`;
    } else if (st === "created") {
      detail = `<div class="card card--accent stack-s" role="status"><p class="row-s"><span class="ok">${icon("check")}</span><b>Created ${esc(MK.data.user.handle)}/stack-questions, private.</b></p>
        <p class="small">It's empty, and that's fine: your first question goes in it.</p><dl class="kv"><dt>Folder</dt><dd>${mono(CLONE_DIR + "\\stack-questions")}</dd><dt>Layout</dt><dd>one folder per question</dd></dl></div>`;
    } else if (st === "unreachable") {
      detail = C.errorCard("We can't reach GitHub.", "A bank already on this computer still works: choose its folder. Copying one from GitHub needs the connection.", pickFolder);
    } else {
      detail = `<div class="card stack-s"><p class="small">Choose the folder of a bank you already cloned. The app reads it where it is; it doesn't move or copy it.</p><div>${pickFolder}</div></div>`;
    }
    const done = ["found", "cloned", "created"].includes(st);
    const primary = done ? C.btn("Continue", { kind: "primary", href: "#d-ai" })
      : st === "clone" ? C.btn("Copy it", { kind: "primary", act: "d-clone" })
      : st === "cloning" ? C.btn("Copying…", { kind: "primary", loading: true, disabled: true })
      : st === "new" || st === "taken" ? C.btn("Create it", { kind: "primary", act: "d-create" })
      : st === "creating" ? C.btn("Creating…", { kind: "primary", loading: true, disabled: true }) : "";
    return page(true, 1, `<div class="stack-s prose"><h1 class="t-display">Which banks do you use?</h1>
        <p class="muted">A bank is a GitHub repository of STACK questions, with every version. Add one now; add more any time in Settings.</p></div>
      ${cards}${detail}
      <div class="spread">${C.btn("Back", { href: "#d-welcome" })}${primary}</div>
      ${C.note("The bank list is the app's own question_banks.json in the person's folder (desktop.py reads it from there). The folder check: a git copy, a GitHub address (origin), write access (gh repo view's viewerPermission), and the layout found from the files (BankLayout: native or gitsync). Start a new bank (Michele, 2026-10-08): gh repo create, then a clone, with the native layout; “Name already used” is GitHub's own answer. Illustrative: the repositories, counts and percentages; the first folder is a real path of yours.")}`);
  },
};
MK.ACTIONS["d-bank-choice"] = (id) => { M.st["d-bank"] = id === "clone" ? "clone" : id === "new" ? "new" : "folder"; };
MK.ACTIONS["d-create"] = () => { M.st["d-bank"] = "creating"; later(1400, () => { M.st["d-bank"] = "created"; }); };
MK.ACTIONS["d-pick-folder"] = () => { MK.toast("Windows' folder picker opens."); M.st["d-bank"] = "fchecking"; later(1000, () => { M.st["d-bank"] = "found"; }); };
MK.ACTIONS["d-clone"] = () => { M.st["d-bank"] = "cloning"; later(1500, () => { M.st["d-bank"] = "cloned"; }); };

/* ---------- 3. AI: one provider, or none (Michele, 2026-10-08) ---------- */
/* One key is enough: every assistant runs on the provider you choose. The reference picker needs
   a small, fast model: Claude Haiku 4.5 with Anthropic, xAI's small fast model with xAI. */
const PROVIDERS = {
  none: { title: "Without AI for now", text: "Write and edit by hand, check with STACK, add to your bank. Add a key any time in Settings." },
  anthropic: { title: "Anthropic (Claude)", text: "One Anthropic key runs every assistant.", small: "Claude Haiku 4.5", name: "Anthropic" },
  xai: { title: "xAI (Grok)", text: "One xAI key runs every assistant.", small: "xAI's small, fast Grok model", name: "xAI" },
};
const provider = () => (PROVIDERS[M.form.dProvider] ? M.form.dProvider : "none");
MK.SCREENS["d-ai"] = {
  title: "Desktop: AI", bare: true,
  states: [["empty", "Start"], ["testing", "Testing"], ["works", "Works"], ["refused", "Refused"]],
  render() {
    const st = MK.state("d-ai") === "normal" ? "empty" : MK.state("d-ai");
    const id = provider();
    const p = PROVIDERS[id];
    const cards = C.choiceCards("d-provider", Object.entries(PROVIDERS).map(([k, v]) => ({ id: k, title: v.title, text: v.text })), id, { act: "d-provider", label: "AI provider" });
    let detail = "";
    if (id !== "none") {
      const keyField = st === "works" ? `<div class="receipt" role="status"><p class="row-s"><span class="ok">${icon("check")}</span><b>Works. Kept by Windows on this computer.</b></p><p class="small">It's never shown again, here or anywhere.</p></div>`
        : C.field(`${p.name} key`, C.input("d-key", { type: "password", placeholder: "paste your key here", invalid: st === "refused" }), { for: "d-key", hint: "We test it with one tiny request (your provider may count it)." });
      detail = `<div class="card card--pad-l stack">${keyField}
        ${st === "testing" ? `<p class="row-s" role="status"><span class="spinner" aria-hidden="true"></span>Testing with ${p.name}…</p>` : ""}
        ${st === "refused" ? C.errorCard(`${p.name} refused this key.`, `It may be mistyped, expired or revoked. Copy it again from your ${p.name} account. Nothing was saved.`, "", "401 (illustrative)") : ""}
        <dl class="kv small"><dt>Planner, AI author, Concierge</dt><dd>${id === "anthropic" ? "a Claude model" : "Grok 4.6"}</dd><dt>Reference picker</dt><dd>${esc(p.small)} <span class="muted">(a small, fast model is enough)</span></dd></dl>
        <p class="muted small">Change the models, or add another provider, any time in Settings → Assistants.</p></div>`;
    }
    const primary = id === "none" ? C.btn("Continue without AI", { kind: "primary", act: "d-no-ai" })
      : st === "works" ? C.btn("Continue", { kind: "primary", href: "#d-ready" })
      : C.btn(st === "testing" ? "Testing…" : "Test and save", { kind: "primary", loading: st === "testing", act: "d-test-key", disabled: st === "testing" });
    return page(true, 2, `<div class="stack-s prose"><h1 class="t-display">Do you want the AI assistants?</h1>
        <p class="muted">The Planner and the AI author run on your own key with one AI provider. They're optional: everything else works without them.</p></div>
      ${cards}${detail}
      <div class="spread">${C.btn("Back", { href: "#d-bank" })}${primary}</div>
      ${C.note("Michele, 2026-10-08: one key, one provider, is enough; or none. Every assistant then runs on that provider; the reference picker needs only a small, fast model (Claude Haiku 4.5; for xAI, its small model, not yet in agents/model_registry.py). Keys go to Windows Credential Manager (Python keyring), never to settings.env. Illustrative: which key worked.")}`);
  },
};
MK.ACTIONS["d-provider"] = (id) => { M.form.dProvider = id; M.st["d-ai"] = "empty"; };
MK.ACTIONS["d-no-ai"] = () => { M.hasAiKey = false; MK.go("d-ready"); };
MK.ACTIONS["d-test-key"] = () => { M.st["d-ai"] = "testing"; later(1200, () => { M.st["d-ai"] = "works"; M.hasAiKey = true; }); };

/* ---------- 4. Ready ---------- */
MK.SCREENS["d-ready"] = {
  title: "Desktop: ready", bare: true, states: [["normal", "Ready"]],
  render() {
    const keys = provider() === "none" ? "none yet (optional)" : `${PROVIDERS[provider()].name} key`;
    return page(true, 3, `<h1 class="t-display">You're set up.</h1>
      <dl class="kv card"><dt>GitHub</dt><dd>@${esc(MK.data.user.handle)}</dd><dt>Bank</dt><dd>Linear Algebra STACK TEST · 24 questions</dd><dt>AI</dt><dd>${keys}</dd>
        <dt>Checked with</dt><dd>IDEMS's STACK server <span class="muted small">(change it in Settings → STACK)</span></dd><dt>Your settings and logs</dt><dd>${mono(DATA_DIR)}</dd></dl>
      <div class="spread">${C.btn("Back", { href: "#d-ai" })}<div class="btn-group">${C.btn("Look around first", { kind: "quiet", href: "#questions" })}${C.btn("Make my first question", { kind: "primary", href: "#new" })}</div></div>`);
  },
};

/* ---------- Settings, desktop ---------- */
const SECTIONS = [["keys", "AI keys"], ["assistant", "Assistants"], ["defaults", "Question defaults"], ["banks", "Banks"], ["stack", "STACK"], ["github", "GitHub"], ["moodle", "Moodle"], ["display", "Display"], ["language", "Language"], ["computer", "This computer"]];

function keys(st) {
  if (st === "empty") return C.empty("No AI keys.", "You don't need one: writing, editing, checking with STACK and adding to the bank all work without. A key lets the Planner and the AI author help.", C.btn("Add a key", { kind: "primary", icon: "plus", act: "dialog", arg: "add-key" }));
  const rows = [["xAI (Grok)", "added 8 Oct", st === "refused" ? `<span class="bad small">${icon("alert")} Refused today</span>` : `<span class="ok small">${icon("check")} Worked today</span>`],
    ["Anthropic (Claude)", "added 8 Oct", st === "testing" ? `<span class="row-s small"><span class="spinner" aria-hidden="true"></span>Testing…</span>` : `<span class="ok small">${icon("check")} Worked today</span>`]];
  return `<div class="card divider-list" style="padding:0">${rows.map(([p, meta, s]) => `<div class="set-row"><div><b>${p}</b><br><span class="muted small">${meta}</span></div><div class="row-s">${s}${C.btn("Test", { size: "sm", act: "mk-state", arg: "testing" })}${C.btn("Replace", { size: "sm", act: "toast", arg: "Paste the new key: the old one is deleted only once the new one works." })}${C.iconBtn("trash", `Delete the ${p} key`, { act: "dialog", arg: "delete-key" })}</div></div>`).join("")}</div>
    ${st === "refused" ? C.errorCard("xAI refused your key today.", "It may be mistyped, expired or revoked. The assistants set to Grok stop until you replace it or choose another model. Nothing else is affected.", `${C.btn("Replace the key", { size: "sm" })}${C.btn("Choose another model", { size: "sm", kind: "quiet", href: "#d-settings-assistant" })}`) : ""}
    <div class="row">${C.btn("Add a key", { icon: "plus", act: "dialog", arg: "add-key" })}<span class="muted small">Kept by Windows on this computer (Credential Manager). Once saved, a key is never shown again.</span></div>`;
}
function banks() {
  const rows = [
    ["Linear Algebra STACK TEST", "C:\\Users\\ACER\\question-banks\\linear-algebra-stack-test", "one folder per question · you can save", "default"],
    ["MOOC U16 test", "C:\\Users\\ACER\\question-banks\\mooc-stack-test", "one folder per question · you can save", ""],
    ["linear-algebra", CLONE_DIR + "\\linear-algebra", "Moodle Gitsync layout · you can save", ""],
  ];
  return `<div class="card divider-list" style="padding:0">${rows.map(([n, path, meta, def]) => `<div class="set-row"><div><b>${esc(n)}</b>${def ? ` <span class="muted small">${def}</span>` : ""}<br>${mono(path)}<br><span class="muted small">${meta}</span></div><div class="row-s set-row__actions">${C.btn("Open folder", { size: "sm", icon: "external", act: "toast", arg: "The folder opens in Explorer." })}${C.btn("Remove from the app", { size: "sm", kind: "quiet", act: "toast", arg: `Removed ${n} from the app. The folder and the bank on GitHub aren't touched.` })}</div></div>`).join("")}</div>
    <div class="btn-group">${C.btn("Add a folder I have", { icon: "plus", href: "#d-bank" })}${C.btn("Copy one from GitHub", { icon: "download", act: "d-bank-from-settings", arg: "clone" })}${C.btn("Start a new bank", { icon: "plus", act: "d-bank-from-settings", arg: "new" })}</div>
    ${C.note("Remove from the app only takes the bank off question_banks.json in the person's folder. Real paths and names from your question_banks.json; the third is the illustrative clone from the first run.")}`;
}
function stack(st) {
  const status = st === "stackdown" ? C.errorCard("IDEMS's STACK server isn't answering.", "Checking with STACK, the student preview and builds wait until it's back; writing and editing by hand work. If it lasts, choose your own STACK server above.", C.btn("Try again", { size: "sm", act: "mk-state", arg: "normal" }), `${IDEMS}: no answer within 30 s`)
    : st === "stackslow" ? C.banner("warning", "IDEMS's STACK server answered, but slowly (9.8 s). It may have been asleep; the next checks are usually quicker.")
    : `<p class="row-s small"><span class="ok">${icon("check")}</span>Answered in 0.6 s, just now.</p>`;
  return `<fieldset class="card stack-s" style="margin:0"><legend class="label">Check questions with</legend>
      <label class="check"><input type="radio" name="d-stack" checked><span><b>IDEMS's STACK server</b> <span class="muted small">recommended: nothing to install</span><br>${mono(IDEMS)}</span></label>
      <label class="check"><input type="radio" name="d-stack"><span><b>My own STACK server</b> <span class="muted small">for example STACK-API in Docker on this computer</span></span></label>
      ${C.field("Address", C.input("d-stack-url", { value: "http://localhost:3080", mono: true, size: "sm" }), { for: "d-stack-url", hint: "Used only when “My own STACK server” is chosen." })}</fieldset>
    ${status}<div>${C.btn("Test", { size: "sm", act: "toast", arg: "STACK answered in 0.6 s." })}</div>
    ${C.note("Long question tests (hundreds of checks) stop after 60 s on IDEMS's server (desktop step 1). Decided (Michele, 2026-10-08): the app sends them as several smaller requests and puts the results together, without telling you; you hear only if a check still fails.")}
    ${C.note("The setting is STACK_API_URL in the person's settings.env (desktop.py presets IDEMS's address). What goes to the server: the question and test answers, never student data. Illustrative: the timings.")}`;
}
function github() {
  return `<div class="card divider-list" style="padding:0"><div class="set-row"><div><b>@${esc(MK.data.user.handle)}</b><br><span class="muted small">Signed in on this computer. git and the gh tool use the same sign-in.</span></div>${C.btn("Sign out on this computer", { size: "sm", act: "dialog", arg: "d-sign-out" })}</div></div>
    ${C.note("Signing out runs gh auth logout: it also signs out git and gh in the terminal, hence the dialog.")}`;
}
function moodle() {
  return `<p class="muted prose">This version downloads questions as files for Moodle's import page. Sending to Moodle directly comes with the web app.</p>
    <h3 class="t-h3">Moodle import pages</h3>
    <div class="card set-row"><span class="small"><b>Linear algebra 2026</b> · https://moodle.your-school.example/question/bank/importquestions/…</span>${C.btn("Edit", { size: "sm", kind: "quiet" })}</div>
    <div>${C.btn("Add an import page", { size: "sm", icon: "plus" })}</div>
    ${C.note("Today's MOODLE_IMPORT_URL, one per bank. No Moodle credentials in the desktop app (CLAUDE.md, no Moodle connection by design).")}`;
}
function computer() {
  return `<dl class="kv card"><dt>Version</dt><dd>0.1.0 · ${C.link("What's new", "#d-settings-computer")}</dd><dt>Settings and logs</dt><dd>${mono(DATA_DIR)}</dd></dl>
    <div class="btn-group">${C.btn("Open the folder", { icon: "external", act: "toast", arg: "The folder opens in Explorer." })}${C.btn("Copy details for a bug report", { icon: "copy", act: "toast", arg: "Copied: version, Windows version, STACK server, the last 200 lines of the log. No keys." })}</div>
    <p class="muted small">New versions are downloaded and installed by hand for now.</p>
    ${C.note("No auto-update in the first version (plan: left out to go fast). The bug-report text never includes a key: the log never holds one (desktop.py, tested).")}`;
}

MK.SCREENS["d-settings"] = {
  title: "Desktop: settings",
  states: [["normal", "Normal"], ["empty", "No keys"], ["testing", "Testing a key"], ["refused", "Key refused"], ["stackslow", "STACK slow"], ["stackdown", "STACK not answering"]],
  render() {
    const st = MK.state("d-settings");
    // A state that belongs to one section shows that section (the mockup bar offers them all).
    const sec = st.startsWith("stack") ? "stack" : ["empty", "testing", "refused"].includes(st) ? "keys"
      : SECTIONS.some(([id]) => id === M.dSettingsSection) ? M.dSettingsSection : "keys";
    const shared = MK.settingsParts || {};
    const parts = { keys: () => keys(st), assistant: shared.assistants, defaults: shared.defaults, banks, stack: () => stack(st), github, moodle, display: shared.display, language: shared.language, computer };
    const content = (parts[sec] || parts.keys)();
    const title = SECTIONS.find(([id]) => id === sec)[1];
    return `<div class="page">${C.back("#questions", "Questions")}<div class="settings"><nav class="settings-nav" aria-label="Settings sections">${SECTIONS.map(([id, label]) => `<a href="#d-settings-${id}" ${id === sec ? 'aria-current="page"' : ""}>${label}</a>`).join("")}<a href="#usage">Usage</a></nav>
      <section class="set-section" aria-labelledby="d-set-h"><h1 class="t-h1" id="d-set-h">${title}</h1>${content}<p class="muted small">Every setting saves when you change it.</p></section></div></div>`;
  },
};
MK.ACTIONS["d-bank-from-settings"] = (id) => { M.st["d-bank"] = id === "new" ? "new" : "clone"; MK.go("d-bank"); };
MK.DIALOGS["d-sign-out"] = () => C.dialog("Sign out of GitHub on this computer?", "<p>The app, git and the gh tool all sign out: saving and sharing stop until you sign in again. Your banks and the questions on this computer aren't touched.</p>",
  `${C.btn("Cancel", { act: "close-dialog" })}${C.btn("Sign out", { kind: "danger", act: "done", arg: "Signed out of GitHub on this computer." })}`, { alert: true });
})();
