# Parity list: what the Streamlit dev UI does that the web app must also do

Ground truth for D6–D10. Read from the code at commit 460e403 (2026-10-03); nothing was run.
Every code claim cites `file:line`. Anything not checked by reading code is marked **UNVERIFIED**.

Paths are repo-relative to `C:/Users/ACER/stack-agents-michele`.

---

## 0. Key findings first

1. **The service layer covers the agents, the bank browsing and the hand-edit save, and nothing else.** Everything
   about the *question editor* (its store, undo, restore, building the edited XML, Validate, Save locally), the *PRT
   and INPUT/QTEST forms' logic*, the *preview preparation* (seed, language, title, Technical information), the *plain-words
   run status* and the *transcript display rules* lives in `ui/`. Some of it is pure Python already (`ui/prt_editor.py`
   top half, `ui/keyed_section_editor.py` top half, `ui/run_status.py`, `ui/navigation_sync.py`,
   `ui/interactive_preview.py`'s helpers, `ui/technical_info.py`), but it sits in the `ui` package and some is bound to
   `st.session_state` (`ui/editor_store.py`). A FastAPI layer cannot wrap it as it stands. Section 5 lists each gap.
2. **"Stop always available" is not true today.** The Stop button is drawn only inside the chat panel, and only while
   the run is working (`ui/chat_panel.py:457-468`). With the chat panel hidden there is no Stop on screen at all; while
   the run waits for the user there is none either (nothing runs then, but there is also no "end this sitting" control
   besides typing to the Concierge).
3. **Settings changes made from the sidebar are logged to the wrong session (found by reading, UNVERIFIED at runtime).**
   `LiveSettings.set_effort/set_model/set_enabled/set_cache_ttl` call `emit()` (`agents/agent_settings.py:319,371,415,454`),
   and `emit()` writes to `current_session()` (`agents/progress_log.py:79`). The sidebar calls them from Streamlit's
   thread with no `use_session` (`ui/settings_sidebar.py:53,74,80,138,142`; `grep use_session ui/` finds nothing). So
   the "effort changed" record lands in the process-default session, whose log is `experiments/progress_log.jsonl`
   (`agents/session.py:68`), not in the tab's transcript, contrary to the comment at
   `agents/agent_settings.py:312-318`. The web layer must wrap every settings write in `use_session(session)`, or the
   service should offer a settings method that does.
4. **Records carry server-local paths and the save trusts the record.** Planner question records carry `bank_root` and
   `worktree_path` (`agents/human_edit.py:298-318`, spread at `agents/planning_session.py:287,377,611`), and
   `commit_hand_edit` rebuilds the git session from whatever `record` dict it is given
   (`agents/app_service.py:608-626`, `agents/human_edit.py:321-342`). In the web app the server must (a) strip those
   fields before sending a record to the browser and (b) look the record up server-side by its `seq`, never accept it
   back from the client.
5. **Navigation requests share the reply channel with typed text.** A reply is put on the queue as raw text
   (`agents/app_service.py:278`) and a navigation request is the marker `[[interface-navigation]]` + JSON on the same
   queue (`agents/navigation_request.py:79,110-113`). A user who types that marker followed by valid JSON is parsed as a
   navigation request (`agents/navigation_request.py:116-` "only the exact marker followed by valid JSON ... parses").
   Harmless for one trusted developer; for paying external users the API must reject or escape a reply that starts
   with the marker.
6. **BYOK (D8) is only half there.** `Session.api_key` is the Anthropic key only (`agents/session.py:108-112`,
   "The Anthropic key this session's calls are billed to"); every other provider's key is read from the process
   environment (`agents/backend_router.py:75-83`, `agents/api_keys.py:44-53`). A per-user key for xAI, DeepSeek or any
   OpenAI-compatible endpoint needs a change below the service.
7. **The preview calls the STACK-API from the browser** with the server's base URL baked into the page
   (`ui/interactive_preview.py:543`, `ui/interactive_preview.py:26-31`). D10 (preview through our server) means
   proxy routes for render/validate/grade and an edit to the vendored `stackapicalls.js` URL. Technical information
   already goes through Python, but via the private `StackApiClient._post("grade", ...)` (`ui/technical_info.py:57`).
8. **"Save locally" writes a file on the server** (`agents/moodle_export.py:112-125`, folder `moodle_exports/` at
   `:53`) and tells the user that server path (`:136,141`). The Concierge's own export tool does the same
   (`agents/concierge.py:671-683`). The web app needs a download response instead, and `MOODLE_IMPORT_URL` per user
   (today one value from `.env`, `agents/moodle_export.py:68-72`).
9. **Stale comment against a standing rule:** `agents/moodle_export.py:122-123` says "The bank keeps its compact form;
   only this hand-off copy is expanded". Since 2026-08-26 the bank stores only import-safe XML (CLAUDE.md). Behaviour is
   fine (the export expands again, harmless), the comment is wrong.

---

## 1. Parity list, by part of the page

Format for each item: **what the user sees/does** · service call / event used · Michele's rule cited in comments ·
quirks and known bugs. "Page state" means something kept in `st.session_state` or the page's `run` dict, not in the
service, which the web app has to keep itself (per user, server or browser side).

### A. The page shell

| # | Feature (user terms) | Service / event | Rule cited (date) | Quirks |
|---|---|---|---|---|
| A1 | Title "Question Bank and Authoring STACK Assistant(s)", caption, wide layout (`ui/app.py:343-346`). | none | — | Copy is a placeholder ("Baby assistant grew up..."), not product copy. |
| A2 | **"📖 Words used here"** popover: plain-words glossary for question bank, issue, branch, commit, PR, merge, PRT, qtest, effort, and the four agents (`ui/app.py:301-322, 350-351`). | none | cleanup review D3, 2026-10-02: these terms "appeared unexplained" (`ui/app.py:347-349`). | Says "a question bank: a GitHub repository" (`ui/app.py:302`): GitHub-specific wording, weakens repo-agnostic copy. |
| A3 | **Three panel toggles** side by side on the left: 💬 Agent chat, ✏️ Edit by hand, 👁 Live preview (`ui/app.py:252-297`). All start **off** (`:271-273`). Editor and preview are greyed out with "Pick a question first." until a question is picked or an agent put one on screen (`:274-281, 290-295`); clearing the question closes both. Visible panels share the width equally (`ui/app.py:195-200`). | `AgentRun.records()` (any record with `xml`) | Michele 2026-09-29 (three toggles), 2026-09-30 (all off; editor/preview need a question; one group on the left, not spread). | TODO "Michele: open the page with the chat (and preview) on?" is an open decision (TODO.md:27). |
| A4 | **Intro text when every panel is off**: what the agents are for, "Nothing is billed until you talk to an agent" (`ui/app.py:196-199, 234-249`). | none | Michele 2026-09-30. | Text mentions GitHub issues/PRs directly (`:242-246`). |
| A5 | **Settings behind a gear**: sidebar collapsed at start, its open-arrow redrawn as a gear (`ui/app.py:325-344`). | none | Michele 2026-09-30 ("the sidebar is the session settings"). | CSS hack on Streamlit internals; no web analogue needed beyond a settings button. |
| A6 | **Live updates**: one 1 s watcher that redraws the chat and/or preview only when something changed, and a full redraw on a hand-off, a chat-driven selection move, an editor question switch or build start/end, or a stale Author on/off checkbox (`ui/app.py:129-179`; `ui/session_watch.py:61-101`). | `EventStream.record_count()`, `live_version`, `AgentRun.started/awaiting/finished/error`, settings `enabled` | 2026-09-30 (five timers became one: "the UI is not running smooth", `ui/session_watch.py:7-15`). | The web app replaces this with a push (SSE/WebSocket) over `EventStream.wait_for_news` (`agents/event_stream.py:172-183`). Lessons that carry over: never redraw a text box being typed in on a tick (`ui/editor_panel.py:294-306`); a programmatic click closed open dropdowns (`ui/session_watch.py:114-124`). |
| A7 | **A fresh sitting keeps the selection**: "Start a new session" makes a new `AgentRun` and re-previews the picked question/version so the editor and preview aren't blank (`ui/app.py:86-126`). | `AgentRun(session)`, `BankBrowser.versions`, `preview_version` | Michele 2026-09-30 ("I don't want to spend money just to start a conversation that I then do not use"). | The new sitting reuses the tab's session and stream; `first_record` hides older records (`agents/app_service.py:180`). |

### B. The navigation row (Bank / Question / Version, and Talking to / Switch)

| # | Feature | Service / event | Rule cited | Quirks |
|---|---|---|---|---|
| B1 | **Bank dropdown**, empty at start ("Choose a bank"); picking one **sends nothing**, only reloads the question list and clears Question/Version (`ui/navigation_row.py:153-159, 251-257`). Warning and no row when no bank is configured (`:242-246`). | `BankBrowser.bank_names()` (`agents/app_service.py:393-395`) | Settled with Michele 2026-09-09: "Bank: silent" (`ui/navigation_row.py:33-36`). | Bank list is the global `question_banks.json` (`agents/question_banks.py:67`): single-user (D11). |
| B2 | **Question dropdown**: label "path · idnumber · 🏷️ tags", "no idnumber" when missing; typing filters on the whole label (`ui/navigation_row.py:77-96, 265-272`). Picking **only previews**: logs an `interface/question_preview` record with the XML of the latest version, remembers "what the user is looking at", and turns the preview panel on (`:162-178, 194-203`). | `BankBrowser.questions`, `identities`, `versions`, `preview_version` (`agents/app_service.py:405-485`) | Michele 2026-09-29 (pick = preview only; no issue/branch/PR unless asked; "four issues and three PRs in one bank came from just looking", `ui/navigation_row.py:37-45`), 2026-09-30 (idnumber and tags in the list). | A brand-new question that exists only on its session branch is not listed (list reads main), so the dropdown stays empty for it (`ui/navigation_row.py:433-436`). |
| B3 | **↻ refresh**: download the bank again to see commits pushed from elsewhere (`ui/navigation_row.py:273-277`). | `BankBrowser.forget()` (`agents/app_service.py:487-490`) | 2026-09-29 speed change: download once, then local reads (~1.7 s vs ~0.05 s measured, `agents/app_service.py:372-377`). | Until refreshed, the list can be stale. Versions are never cached (`:448-462`). |
| B4 | **Version dropdown**: "v3 ★ latest · 2026-09-30", v1 = oldest; the open session branch's commits first, then main's (`ui/navigation_row.py:99-114, 285-297`). Picking previews that version (`:181-191`). | `BankBrowser.versions`, `preview_version` (record carries `version_number`, `version_count`) | Michele 2026-09-30 (make clear whether you are on the latest; short labels). | Uses the open branch only when exactly one session is open on the question (`agents/app_service.py:457-462`). |
| B5 | **Selection note**: what the user is looking at reaches the agent as one line in front of their **next** chat message, only if it changed since the agent last heard; logged apart as a status line (`ui/navigation_row.py:206-218`; `ui/chat_panel.py:444-447`). | `selection_note()` (`agents/app_service.py:513-526`), `AgentRun.reply(text, note=...)` (`:266-278`) → records `interface/selection_note` + `user/message` | Michele 2026-09-29: worded as a fact, not a request. | "Told" tracking (`nav_previewed`/`nav_told`) is page state, not service state. |
| B6 | **The row follows the chat**: when an agent works in another bank or opens/shows another question, Bank and Question update by themselves; each record followed once so the user's own later pick is never snapped back; clears the pending selection note (`ui/navigation_row.py:384-461`; `ui/navigation_sync.py:84-125`). | reads records; `list_known_banks()` | Michele 2026-09-30 ("The dropdowns should be automatically updated to the choices that we are making in the chat", `ui/navigation_sync.py:5-13`). | Logic in `ui/navigation_sync.py` (pure Python, no Streamlit). Planner records name the bank only by local folder (`bank_root`), matched against configured paths (`ui/navigation_sync.py:58-73`). |
| B7 | **"Talking to Concierge / Planner" + "Switch to <the other>"**, under the chat box; hidden before any agent starts; Switch to Planner disabled until a question is picked (`ui/navigation_row.py:304-333`). | `current_agent(records)` (`agents/app_service.py:114-129`), `AgentRun.send_navigation(NavigationRequest)` (`:285-297`) → record `interface/navigation` | Michele 2026-09-09 ("only show the other option"), moved under the chat 2026-09-30. | Refused with a notice when no prompt is open: "An agent is still working — wait for its reply, then select again." (`ui/navigation_row.py:135-139`). Not disabled mid-call because a timer-redrawn dropdown closes under the mouse (`:66-72`). |
| B8 | **"Are you sure?"** before leaving a live Planner session for the Concierge: names the question, says the branch and PR stay open; "Yes, interrupt it" / "No, stay" (No restores the dropdown) (`ui/navigation_row.py:145-150, 335-352`). | `send_navigation` | 2026-09-09/29: "the ONE confirmation in this feature, and it is the UI's, not an agent's" (`ui/navigation_row.py:52-57`). | — |
| B9 | **Notices above the row** (warning/info) for preview failures and refused switches (`ui/navigation_row.py:126, 298-301`). | — | — | — |

### C. The chat panel

| # | Feature | Service / event | Rule cited | Quirks |
|---|---|---|---|---|
| C1 | **Before any agent runs**: "No agent is running. Pick, preview and edit questions freely — nothing is billed." + **💬 Start with Concierge** (free until the first message) and **📝 Start with Planner** (needs a picked question; a billed opening call; if the question has no or several open sessions the Concierge asks first) (`ui/chat_panel.py:312-334`). | `AgentRun.start()` / `start(then=NavigationRequest(...planner))` (`agents/app_service.py:240-253`); the page hands the queued request over at the first prompt via `take_queued_navigation()` + `send_navigation()` (`ui/chat_panel.py:388-391`; `agents/app_service.py:299-308`) | Michele 2026-09-30. | The hand-over is done by the chat panel's redraw: with the chat hidden it does not happen (TODO.md:26, "Save & start Planner with the chat hidden opens the Planner only once the chat is shown"). The web layer should do the hand-over server-side. |
| C2 | **Concierge's opening bubble**, always first, synthesised (no model call), naming the configured banks and mentioning the controls (`ui/chat_panel.py:208-213`). | `describe_concierge_intro(interface_controls=True)` (`agents/concierge_session.py:100-125`) | 2026-07-19 (computed fresh), 2026-09-09 (controls sentence). | Says "Type 'stop' to abandon this session entirely." |
| C3 | **Transcript**: one bubble per agent reply with name and avatar (🧭 Concierge, 🗂️ Planner, 🔍 Retriever, ✍️ Author, You) (`ui/chat_panel.py:40-63, 215-223`). Display rules: Retriever replies hidden; Author replies reduced to their human part (`human_readable_part_of_change`, `agents/question_editor.py:220`); everything else as written (`ui/chat_panel.py:66-117`). | records `event == "message"` (MESSAGE) | 2026-07-16 (machine blocks shown as bubbles, "54 of 294 bubbles"). | These rules live in `ui/`; the web front end needs them server-side or ported. |
| C4 | **Thinking, as logged**: a "💭 <Agent> thinking:" block-quote, cut at 800 characters (`ui/chat_panel.py:25, 224-240`). | records `event == "thinking"` (THINKING) | Michele: see thinking but not the full XML (`:20-24`). | Standing rule: thinking visible in the chat. |
| C5 | **Thinking in flight**: the newest bubble "💭 <Agent> thinking (live)…", a fixed-height box pinned to the newest line, whole text scrollable, capped at the last 20,000 characters (`ui/chat_panel.py:120-170, 393-401`). Shown only while the run is working (`agents/app_service.py:222-228`). | `AgentRun.live_thinking()` → `EventStream.live_thinking()` / `live_version` (`agents/event_stream.py:140-168`) | Michele 2026-09-01 (wanted the terminal's live thinking; "I can only see a few lines of the thinking at a time"). | Not an event: the push layer must watch `live_version` and send a synthetic update. |
| C6 | **Status lines** for every other record: muted caption "[Agent] message" (`ui/chat_panel.py:308-309`), with special wording for `draft_ready` ("📄 Draft ready … see the live preview →"), `final_description` ("📝 Final description written…"), `human_edit` ("✏️ … the Planner is told at your next message"), `navigation` ("🧭➡️ …"), `left` ("⏸️ …"), and `submit_review_decision` with its `final_description` hidden (`:241-307`). | records (STATUS, TOOL_CALL) | 2026-07-24, 2026-10-01 (final description not shown as chat). | Deliberately not an allowlist: unknown events still show (`:190-193`). Raw tool inputs are shown as Python dict text (`:306`), which is jargon for a teacher. |
| C7 | **Build-round pause**: the pause message plus "⏸️ A setting just changed for this round… press Continue below", and a **▶️ Continue** button instead of the reply box (`ui/chat_panel.py:262-287, 431-437`). | record `build_round_pause` (`agents/planned_authoring.py:682`); `AgentRun.continue_build()` (`agents/app_service.py:280-283`) | Cleanup review D3, 2026-10-02 (the reply box asked for text nobody read). | — |
| C8 | **Reply box** "Your reply", only while the run waits for the user (`ui/chat_panel.py:438-452`). | `AgentRun.awaiting`; `reply(text, note)`; run event WAITING | — | See finding 5 (marker spoofing). |
| C9 | **While working**: "⏳ <who> is <doing what> (build round 2 of 3)…" in plain words, with **⏹️ Stop** beside it (`ui/chat_panel.py:457-468`). After Stop: "⏹️ Stopping…" until the run unwinds (`:453-456`). | `activity_line(records, live_agent)` (`ui/run_status.py:121-131`, tables `:38-76`); `AgentRun.stop()` (`agents/app_service.py:255-264`), `stopping` | Cleanup review D2, 2026-10-02: no running cost "at least for now" (`ui/run_status.py:15-18`). | Stop only here: see finding 2. A STACK check or git step finishes before the stop takes (`agents/app_service.py:210`). |
| C10 | **Stopped**: "⏹️ Stopped. Nothing more runs or is billed. Anything already committed stays on its question's branch…" + Start a new session (`ui/chat_panel.py:408-414`). | `AgentRun.stopped`; run event FINISHED outcome "stopped" | D2. | — |
| C11 | **Finished**: "Finished. This sitting's questions:" with one plain line per question ("…: approved and merged into the bank", "paused…", etc.), or "Finished without working on any question." + Start a new session (`ui/chat_panel.py:415-430`). | `AgentRun.result.sessions[].relative_path/.stopped_reason`; `describe_session_ending` (`ui/run_status.py:189-207`) | D2. | `result` is a Python object (`SessionLoopResult`, `agents/planned_authoring.py:162`), not JSON. |
| C12 | **Crash**: a plain-words explanation (missing/refused key, out of credit, rate limit, connection, provider down, reply cut off, empty reply, STACK checker down, gh/git failure, or an honest general sentence) + "Technical details" expander with the traceback + Start a new session (`ui/chat_panel.py:481-486`; `ui/run_status.py:134-184`). | `AgentRun.error`, `.traceback`; run event ERROR {error, traceback} | D2. | `describe_crash` needs the exception object (isinstance checks); the ERROR event carries only a string (`agents/app_service.py:351`). The texts tell the user to edit `.env` and restart the app (`ui/run_status.py:144-150`), meaningless to a web customer. |
| C13 | **Start a new session** button (`ui/chat_panel.py:489-492`). | new `AgentRun` (A7) | — | — |

### D. The "Edit by hand" panel

| # | Feature | Service / event | Rule cited | Quirks |
|---|---|---|---|---|
| D1 | **Loads the question on screen** (latest record with XML) into one box/form per section of the fields view (`ui/editor_panel.py:339-370`; `ui/editor_store.py:57-122`). "Nothing to edit yet", "no content yet", "can't be edited here: <reason>" when a PRT/qtest can't be offered as a spec (`ui/editor_panel.py:340-369`). | `sections_from_xml`, `fields_text_from_xml` (`agents/human_edit.py:110-132`) | Michele 2026-08-26 (edit by hand mid-session). | Store, history and saved values are page state (`ui/editor_store.py:96-122`). |
| D2 | **Follows a question switch automatically**; on a newer draft of the *same* question shows "A newer version (#N) is on screen — you're editing #M. Your unsaved edits stay until you load it." + **↻ Load #N** (`ui/editor_panel.py:349-378`). | records | Michele 2026-09-02 (old question's fields left on screen). | Identity is `relative_path` only (`ui/editor_store.py:356-373`): two banks with the same path would not count as a switch (found by reading). |
| D3 | **Read-only while the Author builds**: every box and button greyed, "The Author is building — the boxes are read-only until it finishes." (`ui/editor_panel.py:337, 379-380`). | `AgentRun.build_running()` (`agents/app_service.py:132-154, 234-236`) | Michele 2026-09-30. | — |
| D4 | **Section order and folding**: QUESTIONVARIABLES first, then the Author's order (`ui/editor_store.py:34-44`); **every section collapsed** in its own expander; **question tests together** in one collapsed "Question tests (N)" section with a tab per test (`ui/editor_panel.py:384-407`). | — | Michele 2026-09-29 (variables first), 2026-09-30 (each section folds; qtests together). | Standing rule: qtests collapsed unless expanded. |
| D5 | **Plain text sections** (question text, variables, general feedback, note, …) as text boxes (`ui/editor_panel.py:544-555`) with **live colours** for `[[…]]` blocks, LaTeX, `{@…@}` CAS, HTML tags, light/dark palettes (`ui/editor_highlight.py:1-41`). | — | Michele 2026-09-29. | Overlay-on-textarea hack; a real code editor (TODO "Colour the variables…", TODO.md:57) would replace it. |
| D6 | **PRT form, laid out like Moodle's**: Question value, Auto-simplify, Feedback style, Feedback variables; a **tree graph** (nodes numbered from 1, T/F edges green/red, score at each stop); warning for nodes no branch reaches; **one block per node**: Answer test (Moodle's 41 tests in Moodle's order), SAns, TAns, Description, Test options, Quiet; then "when true"/"when false": Mod (=,+,-), Score, Penalty, Next, Answer note (auto note shown), Feedback; **Delete node** (branches into it stop; last node can't go); **Add node** (copy of the last node's comparison, unconnected); **Delete PRT** behind a "Confirm" tick (`ui/prt_editor.py:39-57, 63-177, 261-356`). A PRT whose text doesn't parse falls back to the plain box (`ui/editor_panel.py:573-593`). | `parse_prt_spec`, `format_prt_spec_body`, plus private `_answer_note`, `_input_name_for_prt` (`agents/prt_qtest_format.py`, imported at `ui/prt_editor.py:28-35`) | Michele 2026-09-29: spec text "completely unusable for a human user"; 2026-09-30: no "Show as text" switch. | Standing rule (structured PRT editor, one row per node, add/delete, tree graph) is met here. Logic (`add_node`…`tree_dot`) is pure Python in `ui/`. Penalty field placeholder says "default" (`:230-233`), not 0. |
| D7 | **INPUT and QTEST forms**: each KEY a fixed label, only its value editable; dropdowns with Moodle's values for TYPE, ANSWERTEST, INSERTSTARS, SYNTAXATTRIBUTE, SHOWVALIDATION and the yes/no options; an unknown current value kept "(as written)"; help shows STACK's default; emptying an optional value removes its line; **"Add a line"** offers missing keys (QTEST: DESCRIPTION, `INPUT <name>`, `EXPECT <prt>`) (`ui/keyed_section_editor.py:52-279`). Unparseable text falls back to the plain box (`ui/editor_panel.py:596-619`). | — (parsers `agents/author_fields.py`, `agents/prt_qtest_format.py`; defaults `agents/moodle_import_defaults.py`) | Michele 2026-09-30. | Logic pure Python in `ui/`. |
| D8 | **New sections from tags**: typing `[[input:X]]`/`[[validation:X]]` or `[[feedback:Y]]` in the question text adds INPUT X (algebraic, AlgEquiv, empty TANS) or PRT Y (one node), with an info message (`ui/editor_store.py:206-229`; `agents/human_edit.py:500-525`). | `sections_for_new_tags` | Michele 2026-09-30 (as Moodle does; the free "New sections" box removed: "I don't understand this. Let's take it out", `ui/editor_panel.py:408-410`). | Add-only: removing a tag leaves its section. |
| D9 | **Undo per box** (↶ Undo, one step per change, a change counts when you leave the box), **⟲ Back to last save** per box, **⟲ All back to last save** (`ui/editor_panel.py:443-448, 663-679`; `ui/editor_store.py:137-262`). | — | Michele 2026-09-29 ("for every field we should have an undo button and also a button that goes back to before any edit"). | Page state. |
| D10 | **Real-time preview** toggle (on by default) next to the title: the preview follows edits, unsaved; text boxes within ~300 ms of a typing pause, forms when you leave a field (`ui/editor_panel.py:315-332`; `ui/editor_store.py:173-203, 291-319`; `ui/live_typing.py:1-55`). An edit that doesn't build leaves the last good one on screen with a warning. | — | Michele 2026-09-29/30 ("refresh … every 3 seconds or so, but make the transition smooth"; "it does not update while I'm typing"; "easily reversible"). | `ui/editor_autocommit.py` is switched **off** (`:168-179`): it lost or moved letters in 2 runs of 3. Live typing depends on a Streamlit "keypress" quirk (`ui/live_typing.py:33-39`). In React this whole area becomes ordinary controlled inputs. |
| D11 | **Send to preview ➜** (only when real-time preview is off), opens the preview panel if hidden (`ui/editor_panel.py:519-541`). | — | Michele 2026-09-30. | — |
| D12 | **✅ Validate**: one real STACK-API check, spinner, result "passed (N qtest observations)" or "FAILED:" + messages, or "Couldn't reach the STACK API" (`ui/editor_panel.py:416-422`; `ui/editor_store.py:322-339`). | `StackApiClient().check_question(xml)` | Michele 2026-09-30 (spinner). | Not on the service. |
| D13 | **💾 Save as commit** (quiet button): only while the pipeline waits or before any agent runs; saves on the question's one open session branch, or a new branch off main (its PR opens with the save), or asks which when there are several; warns and asks before replacing a different version; "Nothing changed — nothing to save." (`ui/editor_panel.py:62-131, 134-192, 426-436`). Record `user/human_edit` with the new XML and branch; the bank's open-session listing is refreshed. | `save_blocked`, `save_targets`, `save_needs_a_choice`, `commit_hand_edit` (`agents/app_service.py:536-636`); `BankBrowser.forget_open_sessions` | Michele 2026-09-29: any previewed question can be edited; no issue is filed, "pressing Save IS asking for the commit" (`agents/human_edit.py:375-390`). | Saves via `git` and the `gh` CLI under the server's login (`agents/human_edit.py:348-372`, `open_pr_url_for_branch`): D7 needs this behind the repo-host interface. Commit message prefix "Human edit:" (`agents/human_edit.py:84`). |
| D14 | **⬅ Save & tell Planner** with an optional "Note for Planner": only while talking to the Planner and it's your turn; commits, then sends "I edited the question by hand: question text, PRT prt_ans1…" + the note as your message (`ui/editor_panel.py:470-509`; `agents/human_edit.py:224-242`). Disabled with a reason at a build pause or while busy. | as D13, then `AgentRun.reply(message)` | Michele 2026-09-30. | **Known bug** (TODO.md:25): when the save needs a choice, the "Save here" question shows only at the next click. |
| D15 | **⬅ Save & start Planner** (before any agent runs): commit, then start the agents straight to the Planner on that question (`ui/editor_panel.py:173-192, 510-518`). | as D13, then `AgentRun.start(then=NavigationRequest)` | Michele 2026-09-30. | Same pending-choice bug (TODO.md:25); with the chat hidden the Planner opens only when the chat is shown (TODO.md:26). |
| D16 | **⬇ Save locally**: the question as edited (saved or not) written as a Moodle-importable file, with where to import it (`ui/editor_panel.py:437-442`; `ui/editor_store.py:382-405`). | `export_for_moodle`, `describe_export` (`agents/moodle_export.py:92-145`) | 2026-07-16 (hand-off, no Moodle connection); moved into the editor 2026-09-30. | Server-side file path (finding 8). |
| D17 | **Messages**: one quiet notice line at the bottom; errors/warnings as a small red **🚨** button in the pinned bottom bar that opens the message (`ui/editor_panel.py:622-660`). Any edit re-checks that the edit still builds and clears a stale error (`ui/editor_store.py:177-203`). The bottom bar (alarm, Save & tell/start Planner, Send to preview) stays pinned to the panel's bottom (`:256-280, 452-529`). | — | Michele 2026-09-29 ("Always visible"), 2026-09-30 ("a small red alarm button that appears only if errors are there"). | — |

### E. The live preview panel

| # | Feature | Service / event | Rule cited | Quirks |
|---|---|---|---|---|
| E1 | **Shows the latest question on screen** (any record with `xml`: Concierge preview, Planner opening, each draft, a branch resync, a dropdown pick, a hand edit), or the unsaved edit when it is based on that record (`ui/preview_panel.py:66-148`). Placeholders "Nothing to preview yet…", "Nothing to render — this question has no content yet." | records with `xml` (`agents/concierge.py:663`, `agents/planning_session.py:285-287, 373-377, 610-611`, `agents/app_service.py:480-485, 631-635`) | — | Each draft resends the full XML in the stream (payload size for a web push). |
| E2 | **Interactive question**: real inputs, live per-input validation, Submit grades; **Fill in correct responses**, **Start again**, **Show new example question** in one row; **Correct / Partially correct / Incorrect** label beside the score (`ui/interactive_preview.py:63-183`). | Browser → STACK-API directly (`ui/interactive_preview.py:26-31`) | Michele 2026-09-09 (fill in), 2026-09-30 (start again, verdict, one row). | D10 changes the transport. Loads MathJax 2.7.7 from cdnjs and Bootstrap from jsdelivr (`:49-60`). TODO.md:55: vendor STACK's `styles.css` (matrix inputs in a set stack vertically). TODO.md:56: one question fails `/render` intermittently. |
| E3 | **Smooth swap**: the page stays, the new question renders behind a snapshot of the old and crossfades (`ui/interactive_preview.py:402-557`). | — | Michele 2026-09-29 ("make the transition smooth (not a flash…)"). | Mailbox element + same-origin iframe trick; React can do this directly. |
| E4 | **Title + variant picker**: the question's name as title; a "🎲 i/N" dropdown of the question's own deployed seeds, or a "🎲 seed" button cycling 1,2,3…; the variant number carries across questions (`ui/preview_panel.py:149-160, 293-345`; `ui/interactive_preview.py:194-252`). | — | 2026-07-16 ("i think i either see the same seed…"), Michele 2026-09-30 (dropdown like Moodle's "Question variant"). | Seed forcing is preview-only (`ui/interactive_preview.py:242-245`). |
| E5 | **Language picker** (EN/IT…) for a multilingual question, remembered across questions (`ui/preview_panel.py:24-63`; `ui/interactive_preview.py:255-313`). | — | Michele 2026-09-24. | Works by renaming `[[lang]]` codes, since the STACK-API ignores a language parameter (`ui/interactive_preview.py:255-258`). |
| E6 | **Badges under the title**: "Version 3 (latest)" green / "Version 2 of 3 — not the latest" orange / "Session draft #N" blue / "Your unsaved edit" violet; idnumber badge or "no idnumber"; tags; "#N" with the record's full message as tooltip; **Back to branch** when showing an unsaved edit (`ui/preview_panel.py:165-178, 253-290`). | record fields `version_number`, `version_count`, `branch_name` | Michele 2026-09-30 ("make it clear if we are working on latest version or not"). | — |
| E7 | **🔧 Technical information** (collapsed): seed, question note, each input's teacher answer, the teacher's answers' score per PRT with a red warning when below full marks, response summary; asked only while open, cached per variant (`ui/preview_panel.py:207-250`; `ui/technical_info.py:27-70`). | `StackApiClient.render`, private `_post("grade")` | Michele 2026-09-30 (after sending Moodle's preview page). | Not on the service. |

### F. Session settings (sidebar)

| # | Feature | Service / event | Rule cited | Quirks |
|---|---|---|---|---|
| F1 | **Cache freshness (Anthropic only)** 5m / 1h, disabled with an explanation when no agent is on a model it applies to (`ui/settings_sidebar.py:186-212`). | `settings.cache_ttl()`, `set_cache_ttl()` (`agents/agent_settings.py:422-459`); `model_registry.any_supports_cache_ttl` | Default 1h, Michele 2026-07-22 (`agents/agent_settings.py:180-186`). | Provider-specific control in the main settings. |
| F2 | **Per agent (Concierge, Planner, Retriever, Author)**: effort slider with the model's own levels, or "… takes no effort setting"; model dropdown with readable names; "recommended: …" note when off-recommendation (`ui/settings_sidebar.py:214-298`). Changes apply from the agent's next turn, also mid-run. | `settings.get`, `set_effort`, `set_model` (effort snapped to the new model's levels) (`agents/agent_settings.py:275-386`); `AVAILABLE_MODELS`, `model_registry.spec(m).display_name`, `effort_levels` | 2026-07-17 (model switchable mid-run). | Finding 3 (logged to the wrong session). The model list is a fixed registry plus a price table (`agents/agent_settings.py:133-152`): "any OpenAI-compatible endpoint" is not user-addable. |
| F3 | **🔑 missing-key warning** under a model whose key isn't set; every model is offered anyway (`ui/settings_sidebar.py:270-275`). | `api_keys.missing_key_message(model)` (`agents/api_keys.py:32-60`) | Michele 2026-09-30. | Message says "add … to your .env file and restart". Checks `current_session()` from the page thread, i.e. the default session, not the tab's (same cause as finding 3). |
| F4 | **"Author enabled"** checkbox; redrawn when the Planner turns the Author off in chat (`ui/settings_sidebar.py:85-128`). | `set_enabled` (`agents/agent_settings.py:388-420`), `TOGGLABLE_AGENTS = ("author",)` | 2026-07-23 bug (checkbox stayed "enabled"). | — |
| F5 | **Reset to recommended** (`ui/settings_sidebar.py:141-151, 277`). | `settings.reset()` (`agents/agent_settings.py:461-479`) | — | — |

### G. Behaviours with no control of their own

- **Each browser tab is its own session**: own settings, own event stream, own log under `experiments/ui_sessions/`, own input channel and Stop (`ui/tab_state.py:12-36`; `agents/app_service.py:84-92, 327-337`). Cleanup review D1, 2026-10-02.
- **A page reload is a new session**: the chat starts empty (`ui/tab_state.py:30-32`). The previous `AgentRun`'s thread is a daemon blocked on its queue with nothing to stop it (found by reading `agents/app_service.py:252, 337`; UNVERIFIED that it leaks in practice). D11 "runs surviving a page refresh" needs a server-side registry of runs per user.
- **Nothing is billed before a start button or a first message** (C1, A4).
- **No running cost shown** (`ui/run_status.py:15-18`); COST events exist in the stream (`agents/backend_router.py:177-186`).

---

## 2. Service API surface a FastAPI layer would wrap (`agents/app_service.py`)

Module constants and functions:

| Name | Signature | What it is | Line |
|---|---|---|---|
| `CONVERSATIONAL_AGENTS` | `("concierge", "planner")` | the two agents the user talks to | 81 |
| `new_user_session()` | `-> Session` | a session with its own settings, stream, and log file `experiments/ui_sessions/<when>_<id>.jsonl`; no `api_key`, no `write_log_file=False` option passed | 84-92 |
| `run_the_agents()` | `-> SessionLoopResult` | the real four-agent pipeline (default `pipeline` for `AgentRun`) | 95-108 |
| `current_agent(records)` | `-> "concierge" \| "planner"` | last Concierge/Planner message wins; default Concierge | 114-129 |
| `build_running(records, awaiting, finished)` | `-> bool` | a `round_start` after the last Concierge/Planner message | 132-154 |
| `version_label(version)` | `-> str` | "date · ref · subject" | 497-499 |
| `version_note_label(versions, index)` | `-> str` | "v3 (the latest) · …" for the agent | 502-510 |
| `selection_note(bank_name, relative_path, version)` | `-> str` | the "[Interface note: …]" line | 513-526 |
| `SaveError` | `Exception` | a save failure in words for the person | 532-533 |
| `save_blocked(agents)` | `-> str` ("" = allowed) | allowed before start, or while awaiting | 536-562 |
| `save_targets(record, relative_path, base_xml, show_wait=…)` | `-> ([SaveTarget], from_record: bool)`, raises `SaveError` | where a hand edit can go | 565-595 |
| `save_needs_a_choice(options, base_xml)` | `-> bool` | several places, or a different version there | 598-605 |
| `commit_hand_edit(agents, record, target, from_record, relative_path, xml, base_fields_text, new_fields_text, show_wait=…)` | `-> EditingSession`, raises `SaveError` | commit + push (+ PR on a new branch) + `user/human_edit` record | 608-636 |

`class AgentRun(session, pipeline=None)` (160-355):

| Member | Kind | Notes | Line |
|---|---|---|---|
| `session`, `first_record` | attrs | `first_record` = where this sitting's records start | 178-180 |
| `result`, `error`, `traceback`, `stopped`, `finished` | attrs written by the run thread | `result` is a `SessionLoopResult` | 191-195 |
| `started`, `awaiting`, `stopping`, `working` | properties | | 199-216 |
| `records()` | `-> list[dict]` | this sitting's transcript | 218-220 |
| `live_thinking()` | `-> (agent, text) \| None` | only while working | 222-228 |
| `current_agent(records=None)`, `build_running(records=None)` | | | 230-236 |
| `start(then: NavigationRequest = None)` | raises `RuntimeError` if started | thread starts; `then` held for the first prompt | 240-253 |
| `stop()` | | sets Stop and wakes a waiting run | 255-264 |
| `reply(text, note="")` | | logs `interface/selection_note` (if note) and `user/message`, then queues | 266-278 |
| `continue_build()` | | logs "Continue", queues "" | 280-283 |
| `send_navigation(request) -> bool` | | only while awaiting; logs `interface/navigation` | 285-297 |
| `take_queued_navigation() -> NavigationRequest \| None` | | the caller must then `send_navigation` | 299-308 |
| `log(agent, event, message, **details)` | | a record from the front end's thread, inside `use_session` | 310-319 |

`class BankBrowser(show_wait=nullcontext)` (366-494): `bank_names()`, `questions(bank)`, `identities(bank) -> {path: (idnumber, tags)}`,
`open_session_branches(bank) -> {path: [branch]}`, `versions(bank, path) -> [QuestionVersion(commit, date, subject, ref_label)]`
(`agents/question_bank.py:1226-1236`), `preview_version(agents, bank, path, versions, index)` (logs `interface/question_preview`
with `relative_path, xml, bank_name, version_number, version_count`; raises `ValueError`), `forget()`, `forget_open_sessions(bank)`.
Caches are per instance, in memory, keyed by bank name only (not by user).

Also used by the page from below the service: `NavigationRequest(bank_name, relative_path, agent)` and `describe_target()`
(`agents/navigation_request.py:85-107`); `SaveTarget(branch_name, current_xml)`, `based_on_current`, `changed_sections`,
`hand_edit_message`, `sections_from_xml`, `fields_text_from_xml`, `fields_text_from_sections`, `xml_from_fields_text`,
`sections_for_new_tags` (`agents/human_edit.py`); `export_for_moodle`, `describe_export` (`agents/moodle_export.py`);
`LiveSettings` methods and constants (`agents/agent_settings.py`); `describe_concierge_intro` (`agents/concierge_session.py:100`);
`human_readable_part_of_change` (`agents/question_editor.py:220`); `StackApiClient.check_question`, `.render`
(`agents/stack_api_client.py:344, 384`); `question_identity` (`agents/question_model.py`).

### Events (`agents/event_stream.py`)

`Event(seq: int from 1, kind: str, data: dict)` (57-63). Reading: `record_count()`, `records_from(i)`, `last_seq()`,
`events_after(seq)`, `live_thinking()`, `live_version`, `wait_for_news(after_seq, live_version, timeout) -> bool` (118-183).
All in memory, unbounded, gone with the process.

| Kind | Source | `data` fields |
|---|---|---|
| `message` | `emit(agent, "message", text, hit_limit=…)` (`agents/backend.py:951`, `agents/openai_backend.py:579`); the user's own line (`agents/app_service.py:277`) | every transcript record has `timestamp, agent, event, message` + details (`agents/progress_log.py:68-74`) |
| `thinking` | `agents/backend.py:927`, `agents/openai_backend.py:556` | `message` = full thinking of one call |
| `tool_call` | `agents/backend.py:1123`, `agents/openai_backend.py:716` | `tool_name`, `tool_input` |
| `status` | every other `emit()` | `event` = the specific tag; details vary (below) |
| `waiting` | `agents/ui_bridge.py:93,103` | `waiting: bool` |
| `cost` | `agents/backend_router.py:186` | `agent, model, cost_usd, seconds` (only when priced) |
| `error` | `agents/app_service.py:351` | `error` ("Type: text"), `traceback` |
| `finished` | `agents/app_service.py:355` | `outcome`: "finished" / "stopped" / "crashed" |

Status-record tags the page treats specially, and their extra fields:

- `question_preview` (concierge: `relative_path, xml, bank_name`; planner: `relative_path, xml` + branch identity; interface: + `version_number, version_count`), `draft_ready` and `branch_resync` (planner: `relative_path, xml, branch_name, bank_root, worktree_path, pr_url, layout`), `human_edit` (user: `relative_path, xml, bank_name` + branch identity). Anything carrying `xml` is "a question on screen".
- `round_start` (`round`, `max_rounds`), `build_round_pause`, `final_description`, `navigation`, `left`, `selection_note`, `retry`, and the build steps in `ui/run_status.py:66-76`.
- `effort_changed`, `model_changed`, `enabled_changed`, `cache_ttl_changed` (`agents/agent_settings.py`): shown as status lines when they reach the tab's stream (see finding 3).
- Full tag inventory from `grep emit(` (status lines are not an allowlist): `phase_start, done, stopped, abandoned, paused, skipped, session_crashed, pr_updated, pr_merged, pr_closed, multilingual_done, format_retry, exhausted, branch_kept, branch_deleted, author_disabled, assembling, applying_edits, apply_failed, agent_settings_change_rejected, qtest_expectations_adopted, unreachable, checking, check_passed, check_failed, selecting, selected, reused, planner_suggested, no_selection_signal, invalid_fields, scope_violation, proposing, invalid_response, full_rewrite, empty_diff`.

---

## 3. What a web front end needs that the service does NOT offer yet

Grouped by the parity area that needs it. "Where it lives now" says what to move or wrap.

**Session and run lifecycle**
1. A registry of sessions and runs per user, so a run survives a refresh or a second device (D11), and a way to reattach to its stream from a `seq`. Today `AgentRun` lives in Streamlit's `session_state` (`ui/app.py:353-366`).
2. A push loop: `wait_for_news` + `events_after(seq)` + a synthetic "thinking in flight" message when `live_version` moves (C5). Nothing turns the stream into SSE/WebSocket messages yet.
3. Server-side hand-over of `take_queued_navigation()` (today done by the chat panel's redraw, `ui/chat_panel.py:388-391`; TODO.md:26).
4. A JSON shape for the finished result (`result.sessions[]: relative_path, stopped_reason`) and the plain-words endings (`ui/run_status.py:189-207`).
5. An error category or plain-words message on the ERROR event (today a string; `describe_crash` needs the exception, `ui/run_status.py:134-184`). The log entry of 2026-10-02 session 6 rejected putting the wording in the service because "the service must not import from `ui/`" (PROJECT_LOG.md, D5 "Considered"); moving `run_status.py` into `agents/` would remove that obstacle.
6. A Stop reachable from anywhere on the page (finding 2), and an explicit "end this sitting" (today only by telling the Concierge).
7. Memory bounds on the stream (records include full XML per draft; nothing trims). UNVERIFIED how large a long sitting gets.

**Transcript display**
8. The display projection: which records are bubbles, hidden (Retriever), reduced (Author → `human_readable_part_of_change`), thinking truncation (800), live thinking cap (20,000), status-line wording (`ui/chat_panel.py:66-309`); the Concierge intro bubble. Either a server "display record" or a TS port.
9. Plain-words activity line (`ui/run_status.py:38-131`).
10. Stripping server paths (`bank_root`, `worktree_path`) and possibly the XML (send on demand) before records reach the browser (finding 4).

**Navigation**
11. The "told" state for the selection note (`nav_previewed`/`nav_told`, `ui/navigation_row.py:140, 177, 190, 206-218`) and the follow-the-chat cursor (`nav_followed`, `nav_chat_last`, `ui/navigation_row.py:396-419`) are page state; the logic (`ui/navigation_sync.py`) is pure Python in `ui/`.
12. Banks per user, plus adding/removing banks (D11; today the global `question_banks.json`).
13. Rejecting a typed reply that carries the navigation marker (finding 5).
14. Concurrency on a shared bank clone: two users fetching/committing in one local clone at once. UNVERIFIED whether `agents/question_bank.py` locks git operations; needs checking before multi-user.

**Editor**
15. An editor model on the server or a documented port: sections, saved values, per-box history, added-by-tag sections, "based on draft #N", building the edited XML and its error (`ui/editor_store.py:57-353`). The building blocks are in `agents/human_edit.py`; the store and undo are not.
16. Endpoints: build/preview an edit (fields → XML or error), Validate (`check_question`), Save locally (export → file bytes + import URL).
17. The PRT editor's model as JSON: `PrtSpec`/`PrtNodeSpec` ↔ spec text (`agents/prt_qtest_format.py`, whose `_answer_note` and `_input_name_for_prt` are private), `add_node`, `delete_node`, `set_prt_setting`, `set_node_field`, `next_node_choices`, `unreachable_nodes`, the tree as data rather than Graphviz DOT, and the Moodle lists `ANSWER_TESTS`, `SCORE_MODES`, `FEEDBACK_STYLES` (`ui/prt_editor.py:39-177`). Porting to TS risks drift from the parser the Author uses; serving parse/format from the server keeps one parser.
18. The INPUT/QTEST form model: `INPUT_CHOICES`, `INPUT_REQUIRED`, `INPUT_OPTION_KEYS`, defaults, `split_rows`/`join_rows`/`add_row`/`addable_keys` (`ui/keyed_section_editor.py:49-197`).
19. Who may save, and when, as one call (today the page combines `save_blocked`, `current_agent`, `awaiting`, build pause, `started`, `finished` to enable buttons, `ui/editor_panel.py:470-518`).

**Preview**
20. STACK-API proxy routes (render, validate, grade) for D10, and the preview helpers moved out of `ui/`: `prepared_preview_xml`, `deployed_seeds`, `question_languages`, `with_preview_language`, `question_title` (`ui/interactive_preview.py:194-326`), `technical_info` with a public grade call (`ui/technical_info.py:44-70`).
21. Self-hosting or allow-listing MathJax 2.7.7 and Bootstrap (today from public CDNs, `ui/interactive_preview.py:49-60`).

**Settings and keys**
22. A model catalogue endpoint: id, display name, provider, effort levels, default effort, cache-TTL support, recommended per agent, key present or missing (`AVAILABLE_MODELS`, `model_registry.spec`, `RECOMMENDED`, `api_keys.missing_key_message`).
23. A settings write that logs into the right session (finding 3).
24. Saved settings per user (D11): `LiveSettings` starts from `RECOMMENDED` on every new session (`agents/session.py`, `new_session`).
25. Per-user keys for every provider (finding 6), never returned to the browser (D8); the missing-key and crash texts reworded away from ".env and restart".
26. Per-user `MOODLE_IMPORT_URL` (finding 8).

**Repo host**
27. Commits, branches, PRs and the open-PR lookup go through `git` and the `gh` CLI under whoever is logged in on the server (`agents/human_edit.py:348-372`; crash text `ui/run_status.py:176-178`). D7 (GitHub App, Forgejo possible) needs these behind the repo-host interface with the user's own installation token.

---

## 4. Known bugs and quirks to carry over or fix (from TODO.md "Dev UI" and the code)

- TODO.md:25: "Save & tell/start Planner" that needs a choice shows nothing until the next click.
- TODO.md:26: "Save & start Planner" with the chat hidden opens the Planner only once the chat is shown.
- TODO.md:27: open question for Michele, start with the chat (and preview) on?
- TODO.md:55: preview differs from Moodle (vendor STACK's `styles.css`; matrix inputs in a set stack vertically; other differences still to collect).
- TODO.md:56: `algebra/exponential_equation_logarithms` fails `/render` intermittently.
- TODO.md:57: colour the variables (moot if D6 brings a real code editor).
- TODO.md:58: co-design, start the Author directly on a question from the browser.
- `ui/editor_autocommit.py:168-179`: auto-commit while typing is off; it lost letters.
- Navigation controls stay live during a call and refuse with a notice (`ui/navigation_row.py:66-72`).
- A brand-new question only on its branch never shows in the Question dropdown (`ui/navigation_row.py:433-436`).
- Bank listing cached until ↻ (`agents/app_service.py:372-377`).
- Accepted race: save and send a message in the same second, the Planner may miss the edit for one turn (`agents/app_service.py:547-551`).
- Editor question identity is `relative_path` only (`ui/editor_store.py:373`).
- Findings 2, 3, 4, 5, 6, 8 and 9 above.
