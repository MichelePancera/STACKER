/* setup.js: first visit. Sign in with GitHub -> pick a bank ("Use a bank I
   already have" pre-selected) -> optional AI key -> ready (plan 3.3). */
"use strict";
(() => {
const { esc, icon, C, M } = MK;

const stepper = (n) => {
  const names = ["Sign in", "Your bank", "AI key (optional)", "Ready"];
  return `<ol class="road" aria-label="Setup steps">${names.map((name, i) => `<li class="road__step ${i < n ? "is-done" : i === n ? "is-current" : ""}" ${i === n ? 'aria-current="step"' : ""}><span class="road__dot" aria-hidden="true"></span>${name}<span class="sr-only">${i < n ? " (done)" : i === n ? " (current step)" : ""}</span></li>${i < names.length - 1 ? `<span class="road__line ${i < n ? "is-done" : ""}" aria-hidden="true"></span>` : ""}`).join("")}</ol>`;
};
/* Help stays on every step: the bank step is where "bank" (not Moodle's question bank) must be understood. */
const setupHeader = (signedIn) => `<header class="topbar"><span class="brand">${MK.brandMark()}<span class="brand__name">STACK authoring</span></span><span class="topbar__spacer"></span>${signedIn ? `<span class="muted small">Signed in as @${esc(MK.data.user.handle)}</span>` : ""}${C.iconBtn("help", "Help and words used here", { act: "open-drawer", arg: "help" })}</header>`;

MK.SCREENS.welcome = {
  title: "Sign in", bare: true,
  states: [["start", "Start"], ["working", "Waiting for GitHub"], ["cancelled", "Cancelled"], ["unreachable", "GitHub unreachable"]],
  render() {
    const st = MK.state("welcome");
    const err = st === "cancelled" ? C.banner("error", "You didn't finish signing in on GitHub. Nothing was changed.", C.btn("Try again", { act: "mk-state", arg: "start" }), { alert: true })
      : st === "unreachable" ? C.banner("error", `We can't reach GitHub right now. Try again in a minute. ${C.link("GitHub's status page", "https://www.githubstatus.com", { external: true })}`, C.btn("Try again", { act: "mk-state", arg: "start" }), { alert: true }) : "";
    return `${setupHeader(false)}${err}<div class="page page--setup"><div class="stack-l">
      ${stepper(0)}
      <div class="stack prose"><h1 class="t-display">Write, check and share STACK questions.</h1>
        <p class="muted">Write a question yourself in a form shaped like Moodle's, or describe it and let the AI author draft it. STACK tests every version. Try it as a student, keep it in your bank with every version, and use it in Moodle, in a PreTeXt book, or as a download.</p></div>
      <div class="stack-s">${C.btn(st === "working" ? "Waiting for GitHub…" : "Continue with GitHub", { kind: "primary", icon: st === "working" ? "" : "user", loading: st === "working", act: "sign-in", disabled: st === "working" })}
        <p class="small">${C.link("No GitHub account? Create one, free", "https://github.com/signup", { external: true })}</p>
        <p class="muted small">Continue with Forgejo: coming later.</p></div>
      <div class="card stack-s prose small">
        <p>Signing in only tells us who you are. You choose where your questions live in the next step.</p>
        <p>Your questions stay in your own space on GitHub, with every version. We never hold the only copy.</p>
        <p>You don't need an AI key to start: you can write questions by hand without one.</p></div>
      <p class="small muted">${C.link("Terms", "#welcome")} · ${C.link("Privacy", "#welcome")} · ${C.link("What we store", "#welcome")}</p>
      ${C.note("Login is identity only (GitHub App, decided D7). Forgejo stays possible; whether it is offered at launch is decision 21. The page says “no AI key needed” up front because agents are optional everywhere (plan principle 1).")}
    </div></div>`;
  },
};
MK.ACTIONS["sign-in"] = () => { M.st.welcome = "working"; setTimeout(() => { M.st.welcome = "start"; MK.go("setup-bank"); }, 900); };

/* The banks the picker offers (the pretend app's two), and what "Use this bank" finds in each.
   What it finds follows the bank picked: a link to Moodle only where there is one (plan §4: setup
   never assumes Moodle). "new" is a bank just made on GitHub: new and empty. */
const PICKS = {
  la: { repo: "linear-algebra", meta: "14 questions · shared with 2 colleagues", found: "Found 14 questions in 6 categories." },
  we: { repo: "worked-examples", meta: "4 questions · only you", found: "Found 4 questions in 3 categories." },
};
const picked = () => (PICKS[M.form.setupBank] ? M.form.setupBank : "la");
/* The bank the bank step ended on, read by Ready too: "new" after Start a new bank; the linked bank
   when it found a link; otherwise the one picked (a "Found" picked from the mockup bar shows the unlinked one). */
/* The states of "Start a new bank". GitHub's own page makes it (plan 3.3), so this page only sees
   whether it has appeared and whether this service may use it. A name GitHub refuses shows on
   GitHub's page, not here; "taken" is our own check that the name is already one of your banks. */
const NEW_STATES = ["new", "taken", "waiting", "made", "notseen", "noaccess"];
const chosen = () => {
  const st = MK.state("setup-bank");
  if (NEW_STATES.includes(st)) return "new";
  if (st === "linked") return "la";
  return st === "found" && MK.data.banks[picked()].link ? "we" : picked();
};

MK.SCREENS["setup-bank"] = {
  title: "Setup: your bank", bare: true,
  states: [["choose", "Use one I have"], ["none", "No banks yet"], ["checking", "Checking"], ["found", "Found"], ["linked", "Found, linked to Moodle"], ["readonly", "Read-only"], ["unreachable", "GitHub unreachable"],
    ["new", "Start a new one"], ["taken", "Name already yours"], ["waiting", "Waiting for GitHub"], ["made", "New one found"], ["notseen", "New one not seen"], ["noaccess", "New one, no access"]],
  render() {
    const st = MK.state("setup-bank") === "normal" ? "choose" : MK.state("setup-bank");
    const choice = NEW_STATES.includes(st) ? "new" : "have";
    const cards = C.choiceCards("bank", [
      { id: "have", title: "Use a bank I already have", text: "For example one a colleague shares with you, or one that already feeds a Moodle course or a book." },
      { id: "new", title: "Start a new bank", text: "Best if this is your first time. GitHub opens its own page to make it, then brings you back here." },
    ], choice, { act: "setup-choice", label: "Where your questions live" });
    const pick = chosen() === "new" ? picked() : chosen();
    const bank = MK.data.banks[pick];
    const openAgain = C.btn("Open GitHub again", { icon: "external", act: "setup-create" });
    let detail;
    if (st === "new" || st === "taken") {
      const taken = st === "taken";
      detail = `<div class="card stack"><div class="field"><label class="label" for="new-bank-name">Name</label>${C.input("new-bank-name", { value: "stack-questions", invalid: taken, describedby: taken ? "bank-taken" : "" })}<p class="hint">Only you and the people you invite on GitHub can see it.</p></div>
        ${taken ? C.errorCard("You already have a bank called stack-questions on GitHub.", "It's empty. Use it, or type another name for a new one. Nothing was made.", `${C.btn("Use it", { act: "mk-state", arg: "made" })}${C.btn("Choose another name", { kind: "quiet", act: "setup-rename" })}`, "", { id: "bank-taken" })
          : `<p class="small">We send you to GitHub's own “new repository” page with this name filled in. When you've made it, come back: this page notices by itself.</p>`}
        ${C.note("Whether our GitHub App may create a repository in a personal account is UNVERIFIED (plan 12), so v1 opens GitHub's own page (plan 3.3).")}</div>`;
    } else if (st === "waiting") {
      detail = `<div class="card stack-s" role="status"><p class="row-s"><span class="spinner" aria-hidden="true"></span>Waiting for <b>stack-questions</b> on GitHub…</p><p class="small">Finish on GitHub's page, then come back: this page notices.</p><div>${openAgain}</div></div>`;
    } else if (st === "made") {
      detail = `<div class="card card--accent stack-s" role="status"><p class="row-s"><span class="ok">${icon("check")}</span><b>Found stack-questions.</b></p><p class="small">It's empty, and that's fine: it becomes your bank, and your first question goes in it.</p></div>`;
    } else if (st === "notseen") {
      detail = C.errorCard("We haven't seen stack-questions on GitHub yet.", "GitHub's page may have closed before the bank was made. Nothing was made. Make it there, or change the name here.", `${openAgain}${C.btn("Change the name", { kind: "quiet", act: "setup-rename" })}`);
    } else if (st === "noaccess") {
      detail = C.errorCard("Found stack-questions, but this service can't use it yet.", "On GitHub, give this service access to it. Nothing was changed.", C.btn("Give access on GitHub", { icon: "external", act: "setup-create" }));
    } else if (st === "none") {
      detail = `<div class="card stack-s"><p><b>You haven't let this service use any banks on GitHub yet.</b></p><p class="small">First time? Start a new one. If a colleague shares a bank with you, ${C.link("choose it on GitHub", "https://github.com/apps", { external: true })}, then come back: this page notices.</p></div>`;
    } else if (st === "unreachable") {
      detail = C.errorCard("We can't reach GitHub right now.", "Nothing was changed. Try again in a minute.", C.btn("Try again", { act: "setup-use" }));
    } else if (st === "checking") {
      detail = `<div class="card stack-s" role="status"><p class="row-s"><span class="spinner" aria-hidden="true"></span> Looking inside <b>${esc(PICKS[picked()].repo)}</b>…</p><span class="skel" style="width:50%"></span></div>`;
    } else if (st === "linked") {
      detail = `<div class="card card--accent stack"><p class="row-s"><span class="ok">${icon("check")}</span><b>${PICKS.la.found}</b></p>
        <p>This bank is also linked to <b>${esc(bank.link.moodleBank)}</b> on ${esc(bank.link.site)}. Colleagues who use it send and bring questions with their own Moodle key.</p>
        <div class="btn-group">${C.btn("Connect that Moodle now", { href: "#settings-moodle" })}${C.btn("Later", { kind: "quiet", act: "toast", arg: "You can connect Moodle any time in Settings." })}</div>
        <p class="muted small">Optional. Nothing in Moodle changes until you press Send or Bring yourself.</p></div>`;
    } else if (st === "found") {
      detail = `<div class="card card--accent stack-s" role="status"><p class="row-s"><span class="ok">${icon("check")}</span><b>${PICKS[pick].found}</b></p><p class="small">${esc(bank.name)} is ready to use.</p></div>`;
    } else if (st === "readonly") {
      detail = C.errorCard("You can look at the questions in algebra-questions but not save to it.", "To save, ask its owner for write access, or start your own bank. Nothing was changed.", `${C.btn("Use it read-only", { act: "toast", arg: "Opened read-only. Every save button says why it is off." })}${C.btn("Start my own instead", { act: "setup-choice", arg: "new" })}`);
    } else {
      detail = `<div class="card stack"><p class="small">These are the banks you've let this service use on GitHub:</p>
        <div class="stack-s" role="radiogroup" aria-label="Your banks">${Object.entries(PICKS).map(([id, p]) => `<label class="check"><input type="radio" name="pick-bank" ${picked() === id ? "checked" : ""} data-act="setup-pick" data-arg="${id}"><span><b>${p.repo}</b> <span class="muted small">${p.meta}</span>${M.techNames ? ` <span class="tech">${esc(MK.data.banks[id].repo)}</span>` : ""}</span></label>`).join("")}</div>
        <p class="small">Not listed? ${C.link("Choose more on GitHub", "https://github.com/apps", { external: true })}. Finish there, then come back: this page notices.</p></div>`;
    }
    const primary = st === "new" ? C.btn("Create it on GitHub", { kind: "primary", icon: "external", act: "setup-create" })
      : st === "waiting" ? C.btn("Waiting for GitHub…", { kind: "primary", loading: true, disabled: true })
      : st === "none" ? C.btn("Start a new bank", { kind: "primary", act: "setup-choice", arg: "new" })
      : ["readonly", "taken", "notseen", "noaccess", "unreachable"].includes(st) ? "" : ["linked", "found", "made"].includes(st) ? C.btn("Continue", { kind: "primary", href: "#setup-ai" }) : C.btn("Use this bank", { kind: "primary", act: "setup-use", disabled: st === "checking" });
    return `${setupHeader(true)}<div class="page page--setup"><div class="stack-l">
      ${stepper(1)}
      <div class="stack-s prose"><h1 class="t-display">Where should your questions live?</h1>
        <p class="muted">Your bank keeps your STACK questions and every version of each one. It isn't Moodle's question bank: from your bank, questions can go to Moodle, into a PreTeXt book, or out as a file.</p></div>
      ${cards}${detail}
      <div class="spread">${C.btn("Back", { href: "#welcome" })}${primary}</div>
    </div></div>`;
  },
};
MK.ACTIONS["setup-choice"] = (id) => { M.st["setup-bank"] = id === "new" ? "new" : "choose"; };
MK.ACTIONS["setup-pick"] = (id) => { M.form.setupBank = id; };
/* What "Use this bank" finds follows the bank picked: linked to Moodle only if it is. */
MK.ACTIONS["setup-use"] = () => { M.st["setup-bank"] = "checking"; setTimeout(() => { M.st["setup-bank"] = MK.data.banks[picked()].link ? "linked" : "found"; MK.render(); }, 1100); };
/* GitHub's page opens in a new tab and this page waits; when the bank exists it notices (simulated).
   The mockup bar's "New one not seen" and "New one, no access" draw the two ways that can go wrong. */
MK.ACTIONS["setup-create"] = () => { MK.toast("GitHub's page opens in a new tab."); M.st["setup-bank"] = "waiting"; setTimeout(() => { if (MK.state("setup-bank") === "waiting") { M.st["setup-bank"] = "made"; MK.announce("Found stack-questions."); MK.render(); } }, 1600); };
MK.ACTIONS["setup-rename"] = () => { M.st["setup-bank"] = "new"; M.focusNext = "#new-bank-name"; };

MK.SCREENS["setup-ai"] = {
  title: "Setup: AI key (optional)", bare: true,
  states: [["empty", "Start"], ["testing", "Testing"], ["works", "Works"], ["refused", "Refused"], ["skipped", "Skipped"]],
  render() {
    const st = MK.state("setup-ai") === "normal" ? "empty" : MK.state("setup-ai");
    let result = "";
    if (st === "testing") result = `<p class="row-s" role="status"><span class="spinner" aria-hidden="true"></span>Testing with Anthropic… (one tiny request; your provider may count it)</p>`;
    if (st === "works") result = `<div class="receipt" role="status"><p class="row-s"><span class="ok">${icon("check")}</span><b>Works. Saved and encrypted.</b></p><p class="small">We'll never show it again, not even to you. Anthropic key · added today.</p></div>`;
    if (st === "refused") result = C.errorCard("Anthropic refused this key.", "It may be mistyped, expired or revoked. Copy it again from your Anthropic account and paste it here. Nothing was saved.", "", "401 authentication_error (illustrative)", { id: "ai-key-err" });
    if (st === "skipped") result = C.banner("info", "No AI key for now. You can browse, try, write and edit questions by hand, check them with STACK and add them to your bank. Wherever the assistants would start, a button offers to add a key.");
    const keyField = st === "works" ? "" : `<div class="grid-form">
      ${C.field("Provider", C.select("provider", ["Anthropic (Claude)", "xAI (Grok)", "DeepSeek", "OpenRouter", "Other (OpenAI-compatible address)"], { value: "Anthropic (Claude)" }), { for: "provider" })}
      ${C.field("Key", C.input("ai-key", { type: "password", placeholder: "paste your key here", invalid: st === "refused", describedby: st === "refused" ? "ai-key-err" : "" }), { for: "ai-key" })}</div>
      <details class="fold fold--boxed"><summary>What's a key, and where do I get one?</summary><div class="fold__body small"><p>A key is a password that lets this service use your account with an AI provider. Create one on the provider's site, for example the Anthropic console. It takes a few minutes and needs a payment method there. The provider bills you directly.</p><p><b>You can write questions by hand without one.</b></p></div></details>`;
    return `${setupHeader(true)}<div class="page page--setup"><div class="stack-l">
      ${stepper(2)}
      <div class="stack-s prose"><h1 class="t-display">Connect an AI service, if you want one</h1>
        <p class="muted">The assistants (Planner, AI author) run on a model from a provider you choose. They are optional: everything else works without them.</p></div>
      <div class="card card--pad-l stack">${keyField}${result}</div>
      <div class="spread">${C.btn("Back", { href: "#setup-bank" })}<div class="btn-group">${st === "works" || st === "skipped" ? C.btn("Continue", { kind: "primary", href: "#setup-ready" }) : `${C.btn("Skip for now", { act: "setup-skip" })}${C.btn(st === "testing" ? "Testing…" : "Test and save", { kind: "primary", loading: st === "testing", act: "setup-test", disabled: st === "testing" })}`}</div></div>
      ${C.note("Keys are per provider and stored encrypted, never sent back to the browser (decided). Per-user keys exist today only for Anthropic (agents/session.py); xAI, DeepSeek and others come from the server's environment. Shipping “Anthropic first” would weaken model-agnosticism: flagged in ui_synthesis 6.1.")}
    </div></div>`;
  },
};
MK.ACTIONS["setup-skip"] = () => { M.st["setup-ai"] = "skipped"; M.hasAiKey = false; };
MK.ACTIONS["setup-test"] = () => { M.st["setup-ai"] = "testing"; setTimeout(() => { M.st["setup-ai"] = "works"; M.hasAiKey = true; MK.render(); }, 1200); };

MK.SCREENS["setup-ready"] = {
  title: "Setup: ready", bare: true, states: [["normal", "Ready"]],
  render() {
    const key = MK.state("setup-ai") === "skipped" ? "none yet (optional)" : "Anthropic key";
    // The chosen bank's own facts: linked to Moodle only if it is.
    const b = MK.data.banks[chosen() === "new" ? "la" : chosen()];
    const bankFacts = chosen() === "new" ? "stack-questions · new, empty" : `${esc(b.name)} · ${MK.plural(b.count, "question")}${b.link ? " · linked to Moodle" : ""}`;
    return `${setupHeader(true)}<div class="page page--setup"><div class="stack-l">
      ${stepper(3)}
      <h1 class="t-display">You're set up.</h1>
      <dl class="kv card"><dt>Bank</dt><dd>${bankFacts}</dd><dt>AI</dt><dd>${key}</dd><dt>New questions in</dt><dd>English (add languages per question)</dd></dl>
      <div class="spread">${C.btn("Back", { href: "#setup-ai" })}<div class="btn-group">${C.btn("Look around first", { kind: "quiet", href: "#questions" })}${C.btn("Make my first question", { kind: "primary", href: "#new" })}</div></div>
      <p class="muted small">Using it in Moodle or a PreTeXt book? Link it any time in ${C.link("Settings → Banks", "#settings-banks")}.</p>
    </div></div>`;
  },
};
})();
