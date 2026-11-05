"""
Cross-agent reference-fetch cache.

WHAT THIS DOES:
Tracks every on-demand STACK reference file fetched by ANY agent — Planner,
or Author — anywhere in one Plan<->Build<->Review pipeline run
(agents/planned_authoring.py's run_planned_pipeline()), so a later call
doesn't have to pay for a redundant tool round-trip to re-fetch a file an
earlier call already looked up for the same question. One shared
ReferenceCache instance is created once per pipeline run and threaded
through every layer (planning conversation, Author's own write/revise
loop, the diff-based editing mechanism) — see PROJECT_LOG.md,
"Cross-agent reference-fetch cache" for the design discussion. Michele's
own framing: Planner and Author should both behave the same way
here — one shared cache, not three separate mechanisms, and no special
casing for which agent fetched what.

THE IN-MEMORY OBJECT IS THE WITHIN-RUN ACCUMULATOR; METADATA IS THE
CROSS-SESSION MEMORY:
Two layers, doing two different jobs. This in-memory ReferenceCache
accumulates fetches across the several calls of ONE pipeline run —
including sub-steps that don't each get committed (e.g. Author's internal
retry rounds), which a purely-from-git approach would miss. The question's
`.md` metadata file (see agents/question_metadata.py) is where the fetch
history PERSISTS across separate sessions. from_metadata() below bridges
them: at the start of a session, the cache is seeded with everything
already recorded in the question's metadata, so an edit session days later
starts already knowing what earlier agents looked up, rather than
re-fetching it. Still scoped to ONE question — a different question needs
different reference material, so the seed always comes from that specific
question's metadata, never a global pool.

WHY THIS DOESN'T STOP AN AGENT FROM FETCHING MORE:
Seeding a later call with what's already known doesn't remove the
read_reference_file tool — an agent can still look up anything else it
decides it needs. This only avoids re-fetching what's already sitting in
the cache.
"""

from dataclasses import dataclass, field

from agents.author import extract_fetched_paths

# What stands in for the current plan in the session history once the plan is
# in the agent's message already — see ReferenceCache.preamble().
_PLAN_POINTER = "[the current plan — given in full in the task message below, not repeated here]"
_MIN_PLAN_CHARS_TO_POINT_AT = 200
from agents.backend import AgentResponse
from agents.question_metadata import parse_fetched_files, parse_issue_ref, parse_key_facts, parse_recommended_files
from agents.retriever import partition_sheet_paths
from agents.reference_loader import (
    build_already_fetched_preamble, build_previously_fetched_paths_only_preamble, build_recommended_preamble,
)


@dataclass
class ReferenceCache:
    """
    paths: every reference file fetched so far for this question, in
    first-fetched order, deduplicated. Exposed directly in case a caller
    wants to inspect/log it, but normal use is just record()/preamble().

    current_session_paths: the subset of `paths` fetched THIS session —
    either recorded live via record() during this conversation, or seeded
    from `session_history`'s own entries (see from_metadata() below). Only
    these get their FULL CONTENT re-embedded by preamble(); anything in
    `paths` but not here (fetched in an earlier session) gets a path-only
    mention instead (see build_previously_fetched_paths_only_preamble()).
    CONFIRMED LIVE 2026-07-24: before this distinction existed, `paths`
    accumulated forever across every session on a question with no
    pruning, and preamble() re-embedded full content for every single one
    of them, unconditionally, on every future call — for a
    many-times-reviewed question, this meant paying for everything any
    earlier session ever looked up, whether or not that round had
    anything to do with it (one 835KB reference file, fetched once months
    earlier, was an outsized share of a real, unusually expensive round).
    Same "cost, without a clear benefit for most cases" reasoning
    session_history already applies below, extended to cover fetched-file
    content too — a stale path can always be re-fetched for a cheap tool
    round-trip if it turns out to still matter.

    session_history: the CURRENT session's own metadata entries (see
    agents/question_metadata.py's entries_since()), formatted as agent
    context — what's happened so far in this specific session (the plan,
    prior deviations, what the last build round actually did). This is what lets
    an agent know "the latest instructions to it" (Michele's own framing)
    by reading history instead of the orchestration layer manually
    constructing a feedback string for every hand-off. Deliberately scoped
    to ONE session, not the question's full cross-session past — see
    entries_since()'s docstring for why (cost, without a clear benefit for
    most cases). Empty string means no session history to add (e.g. a
    reference cache used outside the stateless-via-GitHub flow, or a
    session's very first call before anything's been recorded yet).

    key_facts: durable, question-level facts recorded by any earlier entry
    (see agents/question_metadata.py's MetadataEntry.key_facts) — unlike
    session_history, this is a cross-session union, same treatment as
    `paths`/`recommended_paths` above, since a fact like "this qtest case
    was removed because X" stays true regardless of which session recorded
    it.

    issue_ref: the GitHub issue this question's branch belongs to (see
    MetadataEntry.issue_ref), e.g. "#46" — just the POINTER, shown to
    every agent via preamble() below as a one-line mention. This is
    deliberately NOT the issue's full content: Planner gets that forced
    into its own prompt separately (see agents/issue_context.py's
    fetch_issue_context_block(), injected by agents/planning_session.py,
    not here) since Planner alone is required to actually read it: Author
    and the Author only gets the pointer plus READ_ISSUE_TOOL, so it knows
    there's something to look up if they want it, without it being forced
    into every single call the way Planner's is. See agents/issue_context.py's
    module docstring for the full reasoning behind this split.
    """
    paths: list = field(default_factory=list)
    current_session_paths: list = field(default_factory=list)
    recommended_paths: list = field(default_factory=list)
    session_history: str = ""
    key_facts: list = field(default_factory=list)
    issue_ref: str = ""

    @classmethod
    def from_metadata(cls, metadata_text: str, session_history: str = "") -> "ReferenceCache":
        """
        Build a cache pre-seeded with every reference file already recorded
        in a question's metadata (see module docstring) — so a session
        picking up an existing question starts already knowing what earlier
        agents, possibly in earlier sessions, fetched for it, plus whatever
        Planner has recommended without fetching itself (see
        MetadataEntry.recommended_files's docstring), plus every durable key
        fact recorded so far (see MetadataEntry.key_facts's docstring), plus
        which issue this branch belongs to, if any (see
        MetadataEntry.issue_ref's docstring). An empty or metadata-less
        question just yields an empty cache.

        `session_history`, if given, is passed straight through — see the
        session_history field's docstring above — and also re-parsed for
        its own "Reference files fetched" bullets to seed
        current_session_paths: session_history is already scoped to just
        this session's entries (see entries_since()), so anything fetched
        within it is, by definition, fetched THIS session, even on the
        very first call of a resumed session that's picking up where an
        earlier CALL in the same session (not an earlier session) left off.
        """
        return cls(
            paths=parse_fetched_files(metadata_text),
            current_session_paths=parse_fetched_files(session_history) if session_history else [],
            recommended_paths=parse_recommended_files(metadata_text),
            session_history=session_history,
            key_facts=parse_key_facts(metadata_text),
            issue_ref=parse_issue_ref(metadata_text),
        )

    def suggested_sheets(self) -> list:
        """
        The cheat-sheets Planner named in its REFERENCE POINTERS, if any.

        Planner writes sheets and full on-demand docs into one list (see
        agents/planner.py's "## The final plan"), and this cache stores that
        list verbatim in `recommended_paths`. The two are told apart here, by
        resolving each path against the real sheet corpus, rather than by
        Planner labelling them — so a path that doesn't name a real sheet
        simply stays an on-demand recommendation instead of becoming an error.

        Kept as a derived read rather than a stored field on purpose: this
        means a question whose metadata was written BEFORE sheets could be
        recommended still routes correctly when it's resumed, with no
        migration, and the corpus staying the single source of truth means
        renaming a sheet can't leave a stale routing decision frozen in a
        question's metadata.
        """
        sheets, _on_demand = partition_sheet_paths(self.recommended_paths)
        return sheets

    def record(self, response: AgentResponse) -> None:
        """
        Note any new reference files `response`'s agent fetched — always
        THIS session, by construction (a live call happening right now),
        so every newly recorded path goes into current_session_paths too,
        alongside the cross-session `paths` list.
        """
        for path in extract_fetched_paths(response.tool_calls_detail):
            if path not in self.paths:
                self.paths.append(path)
            if path not in self.current_session_paths:
                self.current_session_paths.append(path)

    def preamble(self, plan_shown_elsewhere: str = "", pasted_sheets=(), documents: bool = True) -> str:
        """
        The full context block to prepend to the next agent call's user
        message — key facts first (if any), then session history (if any),
        then already-fetched reference material (if any), then Planner's
        own recommendations (if any and not already covered by an actual
        fetch), "" if there's none of the four. Threading all of this through
        this ONE method means every existing already_fetched= call site
        (write_question, propose_question_change, plan_turn) gets session
        history, key facts, and recommendations for free, with no changes
        needed to any of them.

        There used to be a fifth block and a `topic` parameter to drive it —
        RAG-retrieved material, gated on reference mode. Both removed
        2026-08-10 with the RAG itself; `topic` had no other purpose, so it
        came out of all five call sites too (see PROJECT_LOG.md).

        WHY KEY FACTS GO FIRST: added 2026-07-18 (see PROJECT_LOG.md) —
        these are meant to be read as settled, load-bearing constraints
        BEFORE the fuller session-history narrative, not discovered midway
        through it or reconstructed from it. Session history is still the
        fuller record for anything not distilled into a key fact.

        `plan_shown_elsewhere` is the plan the caller already puts in front
        of the agent in full (the Author's topic): its copies in the session
        history are replaced by _PLAN_POINTER rather than sent again. The
        Planner passes nothing — the session history is where IT reads the
        plan during a review.

        `documents` False leaves out the reference material (the files read and
        the Planner's recommendations): with the docs_reader tool on, the
        reference desk quotes the documentation instead, and no whole page goes
        to the Author (agents/docs_reader.py, 2026-11-04).
        """
        parts = []
        if self.issue_ref:
            parts.append(f"This question's branch belongs to GitHub issue {self.issue_ref}.")
        if self.key_facts:
            parts.append(
                "KEY FACTS ESTABLISHED ON THIS QUESTION SO FAR (recorded by earlier "
                "agent turns on this question, possibly in an earlier session — treat "
                "these as settled; don't re-derive or contradict them without a stated "
                "reason):\n\n" + "\n".join(f"- {fact}" for fact in self.key_facts)
            )
        if self.session_history:
            history = self.session_history
            # Only a substantial text: a one-line topic ("derivative of
            # x^2") could also occur inside some unrelated entry, and would
            # be cut out of it.
            if len(plan_shown_elsewhere.strip()) >= _MIN_PLAN_CHARS_TO_POINT_AT:
                # The plan sits in the session history twice over — the
                # "plan finalized" entry, and again inside a review
                # decision's "Revised plan:" — and the Author's own message
                # carries it a third time, as its topic (2026-10-01, cleanup
                # review item C6). Every exact copy of the CURRENT plan
                # becomes a pointer; a superseded earlier plan differs from
                # it, so it stays, as the record of what changed.
                history = history.replace(plan_shown_elsewhere.strip(), _PLAN_POINTER)
            parts.append(
                "WHAT'S HAPPENED SO FAR IN THIS SESSION (read this for full context on "
                "what's needed — it includes the plan, and any findings, escalations, "
                "or instructions from earlier in this same session):\n\n" + history
            )
        if not documents:
            return "\n\n".join(parts)
        # Full content only for this session's own fetches; anything from an
        # earlier session gets a path-only mention instead — see
        # current_session_paths's own docstring for why (unbounded cost
        # growth otherwise, confirmed live 2026-07-24).
        # `pasted_sheets`: the sheets the caller already puts in front of the
        # agent in full (the Retriever's pick for the Author). A file read
        # earlier that is one of them is left out here, not sent twice (the
        # Parsons sheet went twice on 2026-10-20).
        pasted = {p[len("cheat-sheets/"):] if p.startswith("cheat-sheets/") else p for p in pasted_sheets}
        paths = [p for p in self.paths if (p[len("cheat-sheets/"):] if p.startswith("cheat-sheets/") else p) not in pasted]
        this_session_fetched = [p for p in paths if p in self.current_session_paths]
        older_fetched = [p for p in paths if p not in self.current_session_paths]
        reference_block = build_already_fetched_preamble(this_session_fetched)
        if reference_block:
            parts.append(reference_block)
        older_block = build_previously_fetched_paths_only_preamble(older_fetched)
        if older_block:
            parts.append(older_block)
        # Anything already actually fetched is already covered by one of the
        # two blocks above (full content or a path-only mention) under its
        # own, stronger label — recommending it again here would just
        # duplicate the same path under a weaker one. Cheat-sheets Planner
        # named come out too: those are the Retriever's business (see
        # suggested_sheets() below), and it pastes the ones it accepts in full.
        _sheets, on_demand = partition_sheet_paths(self.recommended_paths)
        recommended_only = [p for p in on_demand if p not in self.paths]
        recommended_block = build_recommended_preamble(recommended_only)
        if recommended_block:
            parts.append(recommended_block)
        return "\n\n".join(parts)
