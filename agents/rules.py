"""
The layers of rules on top of the agents' instructions: the "onion" (issue #13,
agreed with Michele 2026-10-14; reshaped 2026-10-15).

THE LAYERS. First always the agents' own instructions, definitions/agents/<agent>/,
in parts (agents/definitions.py); a person may keep their own copy of any part,
on the Agents page. Then these, in the person's own order (a later one wins
where two differ):
- This bank's rules ("bank"): shared by the bank's team. bank_rules.md at the
  root of the bank repo, as on main, so every collaborator gets it through git.
  A change is proposed as a pull request on the person's own branch
  (bank-rules/<login>) and applies once someone with write access on GitHub
  merges it (Michele, 2026-10-15). Until then the agents read main.
- My rules ("mine"): the person's own rules, in every bank. One file on this
  computer: MY_RULES_FILE, or my_rules.md in the project (untracked); in the
  desktop app, my_rules.md in the person's data folder (webapp/server/desktop.py).
- My rules for this bank ("mine_bank"): the person's own, in one bank only
  (Michele, 2026-10-15: "a dropdown per bank"). One file per bank, in
  my_rules_by_bank/ beside My rules.
And last the request: the issue and the plan, which already reach the agents
in the conversation. Nothing to add here.

THE ORDER is the person's own setting (rules_order.json beside My rules,
changed on the Rules page by drag and drop). Default: the bank's, then mine,
then mine for this bank: the more personal, the later, so it wins (Michele,
2026-10-15: personal preferences override the bank's). An agent that talks
with the person says so the first time two layers disagree in a conversation
and asks whether that order holds.

In the app all of them look like the same thing, a set of rules to read and
edit; underneath each is stored differently (Michele: "the same kind of
thing, but with a different name").

WHO GETS WHAT: the Planner and the Author get every layer, for the bank they
work in. The Concierge works across banks, so it gets My rules only. The
Retriever only picks cheat-sheets and gets none, for now.

No rules, no change: with every layer empty or missing, the prompt is exactly
the agent's own instructions, byte for byte.
"""

import json
import os
import re
from typing import Optional

from agents import question_bank

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MY_RULES_ENV = "MY_RULES_FILE"
BANK_RULES_FILE = "bank_rules.md"
BANK_RULES_BRANCH = "bank-rules/"   # + the person's GitHub login: their own proposal
LAYERS = ("bank", "mine", "mine_bank")
DEFAULT_ORDER = ("bank", "mine", "mine_bank")

# Agent-facing text. Kept short (dense prompts, Michele 2026-10-02).
_HEADER = (
    "## Rules from other layers\n"
    "\n"
    "Rules this person and this bank add to your instructions. Follow them; "
    "where one differs from your instructions above, it wins, except for the "
    "output format and the tools."
)
_TITLES = {
    "mine": "### My rules (this person's own, in every bank)",
    "mine_bank": "### My rules for this bank (this person's own, in this bank only)",
    "bank": "### This bank's rules (shared by the bank's team)",
}
_ORDER_ASK = (
    "Where these layers disagree on something that matters for the task, the "
    "later one wins. The first time that happens in this conversation, say so "
    "in one line and ask whether that order holds; follow the answer for the "
    "rest of the conversation."
)
_ORDER_SILENT = "Where these layers disagree, the later one wins."


class RulesChanged(Exception):
    """The rules changed since the person opened them: saving would overwrite that change."""


# --- My rules, in every bank or in one ---------------------------------------------


def my_rules_path(bank_name: str = "") -> str:
    """The file holding this person's own rules: in every bank, or (`bank_name`) in that bank only."""
    every_bank = os.environ.get(MY_RULES_ENV) or os.path.join(_PROJECT_ROOT, "my_rules.md")
    if not bank_name:
        return every_bank
    # A bank's name may hold anything; its file name holds only safe characters.
    safe = re.sub(r"[^\w.-]+", "_", bank_name).strip("._") or "bank"
    return os.path.join(os.path.dirname(every_bank), "my_rules_by_bank", f"{safe}.md")


def read_my_rules(bank_name: str = "") -> str:
    """This person's rules (in every bank, or in `bank_name` only), or "" when they have none yet."""
    try:
        with open(my_rules_path(bank_name), encoding="utf-8") as f:
            return f.read().strip()
    except FileNotFoundError:
        return ""


def _as_saved(text: str) -> str:
    """The text as kept: no blank lines around it, one final newline (none when empty)."""
    text = text.strip()
    return text + "\n" if text else ""


def write_my_rules(text: str, opened_as: Optional[str] = None, bank_name: str = "") -> None:
    """
    Replace this person's rules (in every bank, or in `bank_name` only). Only
    on this computer: nothing leaves it.

    `opened_as`, from the Rules page: the text the person started from. If the
    rules changed since (an assistant saved one from the chat meanwhile),
    nothing is written and RulesChanged is raised, so the page never wipes
    that rule unseen. An assistant's own save (remember_rule) passes none: it
    has just read them.
    """
    if opened_as is not None and read_my_rules(bank_name) != opened_as.strip():
        raise RulesChanged("Your rules changed since you opened them.")
    path = my_rules_path(bank_name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(_as_saved(text))


# --- The order of the layers: the person's own -------------------------------------


def _order_path() -> str:
    return os.path.join(os.path.dirname(my_rules_path()), "rules_order.json")


def read_rules_order() -> list:
    """The layers first to last (the last wins); the default when the person hasn't set one."""
    try:
        with open(_order_path(), encoding="utf-8") as f:
            order = json.load(f).get("order")
        if sorted(order) == sorted(LAYERS):
            return list(order)
    except (FileNotFoundError, ValueError, AttributeError, TypeError):
        pass
    return list(DEFAULT_ORDER)


def write_rules_order(order: list) -> list:
    """Keep the person's order of the layers. ValueError unless it names each layer once."""
    if sorted(order) != sorted(LAYERS):
        raise ValueError(f"The order names each of {', '.join(LAYERS)} once.")
    path = _order_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"order": list(order)}, f)
    return list(order)


# --- This bank's rules: main, and the person's proposal ----------------------------


def read_bank_rules(bank_root: Optional[str], fetch: bool = False) -> str:
    """
    The bank's rules as on main, or "" when it has none. By default read as
    this clone last fetched main, with no network call, because a prompt is
    built on every turn; the session already fetched the bank when it
    started. `fetch=True` for the Rules page, which shows the latest.

    A bank that can't be read (none configured, not a git clone, no main yet)
    has no rules to add, rather than stopping the agent: the rules are an
    addition to the instructions, never something an agent needs to work.
    """
    try:
        return question_bank.read_repo_file(BANK_RULES_FILE, bank_root=bank_root, fetch=fetch).strip()
    except (ValueError, RuntimeError, OSError):
        return ""


def _proposal_branch(root: str) -> str:
    """The person's own branch for proposing this bank's rules: bank-rules/<their GitHub login>."""
    login = question_bank._run(["gh", "api", "user", "--jq", ".login"], cwd=root).strip()
    return BANK_RULES_BRANCH + (re.sub(r"[^\w.-]+", "-", login) or "proposal")


def bank_rules_proposal(bank_root: str) -> Optional[dict]:
    """
    The person's open pull request proposing this bank's rules, as
    {"number", "url", "branch", "text"}, or None. RuntimeError when GitHub
    can't be asked.
    """
    root = question_bank._resolve_bank_root(bank_root)
    branch = _proposal_branch(root)
    listed = json.loads(question_bank._run(
        ["gh", "pr", "list", "--state", "open", "--limit", "1000", "--json", "number,url,headRefName"], cwd=root) or "[]")
    pr = next((p for p in listed if p.get("headRefName") == branch), None)
    if not pr:
        return None
    question_bank._run(["git", "fetch", "origin", branch], cwd=root)
    try:
        text = question_bank._read_blob_at_rev(f"origin/{branch}", BANK_RULES_FILE, root).strip()
    except RuntimeError:
        text = ""
    return {"number": pr["number"], "url": pr["url"], "branch": branch, "text": text}


def propose_bank_rules(text: str, bank_root: str, opened_as: str) -> Optional[dict]:
    """
    Propose `text` as this bank's rules: a commit on the person's own branch
    and its pull request (opened the first time; later saves add to it). The
    change applies to everyone once someone with write access merges it.
    The same text as main closes the proposal instead (nothing left to
    propose). Returns the proposal as bank_rules_proposal() does, or None.

    `opened_as` is the text the person started from: their open proposal's,
    else main's. If that changed since, nothing is written and RulesChanged
    is raised. A failed git or gh command raises RuntimeError.
    """
    root = question_bank._resolve_bank_root(bank_root)
    proposal = bank_rules_proposal(root)
    main = read_bank_rules(root, fetch=True)
    if (proposal["text"] if proposal else main) != opened_as.strip():
        raise RulesChanged("This bank's rules changed since you opened them.")
    if text.strip() == main:
        if proposal:
            question_bank._run(["gh", "pr", "close", proposal["branch"], "--delete-branch"], cwd=root)
        return None
    branch = proposal["branch"] if proposal else _proposal_branch(root)
    scratch = question_bank._scratch_clone(root)
    try:
        question_bank._commit_as_the_person(scratch)
        if proposal:
            question_bank._run(["git", "fetch", "origin", branch], cwd=scratch)
            question_bank._run(["git", "checkout", "-B", branch, f"origin/{branch}"], cwd=scratch)
        else:
            question_bank._run(["git", "checkout", "-B", branch, "origin/main"], cwd=scratch)
        with open(os.path.join(scratch, BANK_RULES_FILE), "w", encoding="utf-8", newline="\n") as f:
            f.write(_as_saved(text))
        question_bank._run(["git", "add", "--", BANK_RULES_FILE], cwd=scratch)
        if question_bank._run(["git", "status", "--porcelain"], cwd=scratch):
            question_bank._run(["git", "commit", "-m", "Propose a change to this bank's rules"], cwd=scratch)
            # A new proposal starts from main: --force replaces what a closed earlier one left on
            # the person's own branch (nobody else's work is ever on it).
            question_bank._run(["git", "push", *([] if proposal else ["--force"]), "origin", branch], cwd=scratch)
    finally:
        question_bank._cleanup_scratch_clone(scratch)
    if not proposal:
        question_bank._run(["gh", "pr", "create", "--base", "main", "--head", branch,
                            "--title", "Change this bank's rules",
                            "--body", "A change to this bank's rules (bank_rules.md), proposed from the STACK "
                                      "authoring app. The assistants follow it for everyone on the bank once "
                                      "it is merged."], cwd=root)
    return bank_rules_proposal(root)


def merge_bank_rules(bank_root: str) -> None:
    """Merge the person's proposal into main (GitHub refuses unless they may write to the bank)."""
    root = question_bank._resolve_bank_root(bank_root)
    proposal = bank_rules_proposal(root)
    if not proposal:
        raise ValueError("There's no proposed change to merge.")
    question_bank._run(["gh", "pr", "merge", proposal["branch"], "--merge", "--delete-branch"], cwd=root)
    question_bank._run(["git", "fetch", "origin", "main"], cwd=root)


def withdraw_bank_rules(bank_root: str) -> None:
    """Close the person's proposal without merging it."""
    root = question_bank._resolve_bank_root(bank_root)
    proposal = bank_rules_proposal(root)
    if proposal:
        question_bank._run(["gh", "pr", "close", proposal["branch"], "--delete-branch"], cwd=root)


# --- The prompt ----------------------------------------------------------------------


def with_rules(system_prompt: str, bank_root: Optional[str] = None, include_bank: bool = True,
               can_ask: bool = True) -> str:
    """
    `system_prompt` with the layers of rules after it, in the person's order,
    each under its own heading so the agent (and anyone reading the prompt)
    can tell which layer a rule came from.

    `include_bank=False` for an agent not tied to one bank (the Concierge):
    My rules for every bank only. `can_ask=False` for an agent that never
    talks with the person (the Author): it follows the order without asking.
    """
    bank_name = _bank_name_of(bank_root) if include_bank and bank_root else ""
    texts = {
        "bank": read_bank_rules(bank_root) if include_bank else "",
        "mine": read_my_rules(),
        "mine_bank": read_my_rules(bank_name) if bank_name else "",
    }
    present = [layer for layer in read_rules_order() if texts[layer]]
    if not present:
        return system_prompt
    parts = [system_prompt.rstrip("\n"), "", _HEADER]
    for layer in present:
        parts += ["", _TITLES[layer], "", texts[layer]]
    if len(present) > 1:
        parts += ["", _ORDER_ASK if can_ask else _ORDER_SILENT]
    return "\n".join(parts) + "\n"


# --- Remembering: an agent writes one rule (issue #13, milestone 2) ----------------
#
# Anything worth remembering lands in a layer, through one tool, remember_rule. The
# person asked in their own words: saved at once. Only noticed by the agent: My rules
# only (a bank's rules reach the whole team, so they never come from a guess; checked
# here, not left to the prompt). A bank's rules change by a pull request, which the
# agent names as a change to a shared file. Every save is a "rule_saved" record the
# chat shows with Undo.

REMEMBER_RULE = "remember_rule"
READ_RULES = "read_rules"
RULE_TOOL_NAMES = frozenset({REMEMBER_RULE, READ_RULES})
LAYER_TITLES = {"mine": "My rules", "mine_bank": "my rules for this bank", "bank": "this bank's rules"}


class RuleRefused(Exception):
    """A rule change that can't be made as asked; the message tells the agent what to do instead."""


def remember_rule_tool(bank_property: Optional[dict] = None) -> dict:
    """
    The tool definition. An agent working in one bank (the Planner) needs no
    bank name; the Concierge, which works across banks, passes its bank enum.
    """
    properties = {
        "where": {"type": "string", "enum": ["mine", "mine_bank", "bank"],
                  "description": "mine: this person's rules, in every bank. mine_bank: theirs, in this bank only. "
                                 "bank: this bank's, shared with its team (a pull request, merged by someone "
                                 "with write access)."},
        "rule": {"type": "string",
                 "description": "The rule, one line, in the person's words and language. Empty to remove `replaces`."},
        "replaces": {"type": "string",
                     "description": "Part of an existing rule's line, to change or remove that rule. Omit to add one."},
        "asked": {"type": "boolean",
                  "description": "true if the person asked for it in their own words; false if you only noticed it."},
    }
    required = ["where", "rule", "asked"]
    if bank_property:
        properties["bank_name"] = bank_property
    return {
        "name": REMEMBER_RULE,
        "description": "Save, change or remove one rule in My rules, my rules for this bank, or this bank's rules. "
                       "Returns the rules as they now read.",
        "input_schema": {"type": "object", "properties": properties, "required": required},
    }


def read_rules_tool(bank_property: Optional[dict] = None) -> dict:
    """Read one layer: for an agent that doesn't have it in its prompt (the Concierge and a bank's rules)."""
    properties = {"where": {"type": "string", "enum": ["mine", "mine_bank", "bank"]}}
    if bank_property:
        properties["bank_name"] = bank_property
    return {
        "name": READ_RULES,
        "description": "My rules, my rules for a bank, or a bank's rules, as they now read.",
        "input_schema": {"type": "object", "properties": properties, "required": ["where"]},
    }


def edited_rules(text: str, rule: str, replaces: str = "") -> str:
    """
    `text` with one rule added (a new "- rule" line), changed (the line holding
    `replaces` becomes "- rule") or removed (`rule` empty). Refused when the
    change can't be made unambiguously, so an agent never edits the wrong rule.
    """
    rule, replaces = rule.strip(), replaces.strip()
    lines = text.strip().splitlines() if text.strip() else []
    if not replaces:
        if not rule:
            raise RuleRefused("Nothing to save: give the rule, or `replaces` to remove one.")
        if any(line.strip().lstrip("-*").strip().lower() == rule.lower() for line in lines):
            raise RuleRefused("That rule is already there: nothing changed.")
        return "\n".join(lines + [f"- {rule}"])
    matches = [i for i, line in enumerate(lines) if replaces.lower() in line.lower()]
    if not matches:
        raise RuleRefused(f"No rule contains \"{replaces}\". The rules now read:\n{text.strip() or '(none)'}")
    if len(matches) > 1:
        raise RuleRefused(f"\"{replaces}\" is in {len(matches)} rules: quote more of the one you mean.")
    if rule:
        lines[matches[0]] = f"- {rule}"
    else:
        del lines[matches[0]]
    return "\n".join(lines)


def _bank_name_of(bank_root: Optional[str]) -> str:
    """The configured name of the bank at `bank_root`, for its own rules and the chat's notice ("" if unknown)."""
    from agents.question_banks import list_known_banks
    try:
        target = os.path.normcase(os.path.abspath(bank_root or ""))
        return next((b.name for b in list_known_banks() if os.path.normcase(os.path.abspath(b.path)) == target), "")
    except (RuntimeError, OSError, ValueError):
        return ""


def _current_bank_text(bank_root: str) -> tuple:
    """(the bank's rules as the person's open proposal has them, else main's; that proposal or None)."""
    proposal = bank_rules_proposal(bank_root)
    return (proposal["text"] if proposal else read_bank_rules(bank_root, fetch=True)), proposal


def _readable_bank_text(bank_root: str) -> str:
    """The bank's rules for reading: the person's proposal if GitHub says there is one, else main's."""
    try:
        return _current_bank_text(bank_root)[0]
    except (RuntimeError, ValueError):
        return read_bank_rules(bank_root, fetch=True)


def execute_rule_tool(tool_name: str, tool_input: dict, bank_root: Optional[str], agent: str,
                      bank_name: str = "") -> str:
    """
    Run remember_rule or read_rules for `agent` working in the bank at
    `bank_root` (None: no bank, so only My rules). The answer is plain text
    for the agent: the rules as they now read, or what to do instead.
    """
    from agents.progress_log import emit
    where = tool_input.get("where")
    if where not in LAYER_TITLES:
        return "Error: `where` is mine, mine_bank or bank."
    if where in ("bank", "mine_bank") and not bank_root:
        return "Error: name the bank (`bank_name`) for a bank's rules."
    bank_name = bank_name or (_bank_name_of(bank_root) if where != "mine" else "")
    if where == "mine_bank" and not bank_name:
        return "Error: this bank has no name in the app's list of banks, so it can't have rules of its own."
    own = bank_name if where == "mine_bank" else ""
    try:
        if tool_name == READ_RULES:
            current = read_my_rules(own) if where != "bank" else _readable_bank_text(bank_root)
            return current or f"({LAYER_TITLES[where]}: none yet)"
        if where == "bank" and tool_input.get("asked") is not True:
            return ("Refused: a bank's rules reach its whole team, so they hold only what the person asked for. "
                    "Save it to My rules, or ask them first.")
        before = read_my_rules(own) if where != "bank" else _current_bank_text(bank_root)[0]
        after = edited_rules(before, str(tool_input.get("rule") or ""), str(tool_input.get("replaces") or ""))
        proposal = None
        if where == "bank":
            proposal = propose_bank_rules(after, bank_root, opened_as=before)
        else:
            write_my_rules(after, bank_name=own)
    except RuleRefused as refused:
        return f"Refused: {refused}"
    except RulesChanged:
        return "Refused: a teammate changed this bank's rules just now. Read them again with read_rules, then retry."
    except RuntimeError:
        return "Refused: GitHub didn't accept the change, so the bank's rules are as they were. Tell the person."
    rule, replaces = str(tool_input.get("rule") or "").strip(), str(tool_input.get("replaces") or "").strip()
    action = "Removed from" if not rule else "Changed in" if replaces else "Saved to"
    layer = {"mine": "My rules", "mine_bank": f"my rules for {bank_name}", "bank": f"{bank_name or 'this bank'}'s rules"}[where]
    if where == "bank":
        action = "Proposed for" if rule and not replaces else "Proposed a change to"
    noticed = "" if tool_input.get("asked") is True else "Noticed and "
    action = (noticed + action[0].lower() + action[1:]) if noticed else action
    emit(agent, "rule_saved", f"{action} {layer}: {rule or replaces}", layer=where, bank_name=bank_name,
         rule=rule, replaces=replaces, asked=tool_input.get("asked") is True,
         before=_as_saved(before), after=_as_saved(after), url=(proposal or {}).get("url", ""))
    if where == "bank":
        return (f"Proposed as a pull request ({(proposal or {}).get('url', 'none needed: same as now')}): it changes a "
                f"file shared with everyone on the bank, and applies once someone with write access merges it. "
                f"Say so in one line. The proposal now reads:\n{after.strip() or '(none)'}")
    return f"Saved. {LAYER_TITLES[where][0].upper() + LAYER_TITLES[where][1:]} now read:\n{after.strip() or '(none)'}"


def undo_rule_change(layer: str, before: str, after: str, bank_root: Optional[str] = None,
                     bank_name: str = "") -> None:
    """
    Put a layer back as it was before one remember_rule (the chat's Undo): for
    a bank's rules, the proposal goes back (closed when nothing is left to
    propose). Raises RulesChanged when the layer no longer reads as that
    change left it (edited since, by the person or a teammate): undoing would
    lose that edit.
    """
    if layer in ("mine", "mine_bank"):
        own = bank_name if layer == "mine_bank" else ""
        if read_my_rules(own) != after.strip():
            raise RulesChanged("Your rules changed since; open the Rules page to edit them.")
        write_my_rules(before, bank_name=own)
    else:
        propose_bank_rules(before, bank_root, opened_as=after)
