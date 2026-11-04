# docs/webapp: the detail behind the web-app plan

The plan itself is [`docs/webapp_plan.md`](../webapp_plan.md). This folder holds the detailed files it links to.

**How these files were made.** AI agents wrote every file here on 2026-10-03, and nobody edited them afterwards. So
an earlier file may contradict a later decision. Each file says what it read and how it labels its claims.

**Known errors, found after they were written:**
- tech_sync_addendum.md (around line 469) and review_resolution.md call "never sync during a run that writes the
  same bank" Michele's rule. It isn't: the wording came from the brief Claude wrote for the design agent. The plan's
  decision 18 treats it as an open question.
- tech_plan.md and checklist.md still say the web app makes no network call to Moodle. Michele's 2026-10-03
  decision (gitsync sync from our server) supersedes that, as the two sync addenda say.

## Which file wins

Where files differ, the newer layer wins:

0. The plan itself, [`docs/webapp_plan.md`](../webapp_plan.md), wins over every file here: since Michele's review
   (2026-10-04) it carries decisions these files don't know (IDEMS product and servers, agents optional everywhere,
   shared requests and drafts, uploads in this batch, no log file in banks, a fee plus per-token payment).
   Its §0 is the briefing for the build (2026-10-06).
0b. For what a screen shows and says, the [mockup](mockup/README.md) wins over `ui_synthesis.md` and the other files
   here (they still have expert view, replaced on 2026-10-05). For behaviour and rules, the plan wins over the mockup
   (plan §3.7).
1. [review_resolution.md](review_resolution.md) wins over everything else here.
2. [tech_sync_addendum.md](tech_sync_addendum.md) and [ui_sync_addendum.md](ui_sync_addendum.md) win over
   [tech_plan.md](tech_plan.md), [ui_synthesis.md](ui_synthesis.md) and [checklist.md](checklist.md).
3. The rest are background: the three original concepts, the adversarial reviews, the sourced research and checks,
   and the code grounding.

## The files

**The mockup** (2026-10-04, after Michele's review, so it follows the plan)
- [mockup/](mockup/README.md): the clickable mockup of the guided design, its design system, and the scripts that
  build and test it. Published privately at https://claude.ai/artifact/WH1Au2LexmitFz57g9um3z.

**Decisions and design**
- [review_resolution.md](review_resolution.md): the decision on every adversarial-review finding, the changes it
  makes to the architecture, roadmap and checklist, the amended owner decisions, and the cost per user.
- [tech_plan.md](tech_plan.md): architecture, data model, login, keys, metering, uploads, preview, usage ledger,
  hosting, the phased roadmap, and technical decisions 1-46.
- [tech_sync_addendum.md](tech_sync_addendum.md): the technical design of Moodle sync through gitsync (where the PHP
  runs, a sync step by step, the Moodle key, the network exit, locking, the manifest, the layout driver, moving
  banks), with decisions 47-62.
- [ui_synthesis.md](ui_synthesis.md): the chosen design (teacher_first plus parts of the other two): every screen,
  state and word on screen.
- [ui_sync_addendum.md](ui_sync_addendum.md): the Moodle-sync screens and wording (link, Send, Bring, Remove, the
  administrator message), with decisions QS1-QS10.
- [checklist.md](checklist.md): the customer-ready checklist (158 items): privacy, AI Act, accessibility, tax,
  terms, operations.

**The three original UI concepts**
- [concept_teacher_first.md](concept_teacher_first.md): "Describe it, try it, take it to Moodle", for a teacher
  who knows Moodle but not git.
- [concept_conversation_centre.md](concept_conversation_centre.md): "Thread and Table", the conversation as the
  product.
- [concept_expert_workspace.md](concept_expert_workspace.md): "Workbench", a dense workspace for daily STACK authors.

**Adversarial reviews**
- [attack_cost.md](attack_cost.md): what one active teacher costs a month.
- [attack_complexity.md](attack_complexity.md): whether one non-coding owner can keep it running.
- [attack_migration.md](attack_migration.md): whether Streamlit, the terminal and the live tests keep working.
- [attack_consistency.md](attack_consistency.md): contradictions between the UI, the build plan and the checklist.

**Research notes (sourced)**
- [research_architecture.md](research_architecture.md): FastAPI on the service, the live event feed, run workers,
  database, storage.
- [research_auth.md](research_auth.md): GitHub App login and repo access, Forgejo and Codeberg, sessions.
- [research_keys_metering.md](research_keys_metering.md): storing teachers' own AI keys, and the metered option.
- [research_workspaces.md](research_workspaces.md): per-user copies of banks, tabs and users sharing one bank,
  clean-up.
- [research_uploads.md](research_uploads.md): uploads and "search my files".
- [research_preview_proxy.md](research_preview_proxy.md): the STACK preview through our server, and its sandbox.
- [research_usage_billing.md](research_usage_billing.md): usage tracking ready for billing.
- [research_hosting.md](research_hosting.md): EU hosting, deployment, monitoring and backups.
- [research_gitsync.md](research_gitsync.md): the `qbank_gitsync` plugin, and banks whose structure will change.
- [research_quizzes.md](research_quizzes.md): Moodle quizzes from the bank (2026-10-22): gitsync's quiz file, every quiz setting, the routes to Moodle without our code calling it.

**Checklist notes (sourced; orientation, not legal or tax advice)**
- [check_privacy.md](check_privacy.md): privacy and data protection, worldwide.
- [check_ai_act_a11y.md](check_ai_act_a11y.md): EU AI Act transparency and accessibility.
- [check_operations.md](check_operations.md): keeping data apart, backups, monitoring, incidents, deletion, support.

**Code grounding** (read from the code at commit `460e403`)
- [ground_parity.md](ground_parity.md): what the Streamlit dev UI does that the web app must also do.
- [ground_single_user.md](ground_single_user.md): where today's code assumes one user on one machine.
- [ground_content.md](ground_content.md): sample questions for the mockup, and the STACK-API calls the preview uses.

## The plan's decision numbers and their original ids

The plan numbers its decisions 1-47 (47, the four foundations, added 2026-10-06); the files above use their own ids. 39 (no teams feature of our own) and 40
(the on-screen words "request" and "AI author") were added on 2026-10-04 and have no original id. For the rest:

| Plan | Original | Plan | Original | Plan | Original |
|---|---|---|---|---|---|
| 1 | ui_synthesis §1 | 14 | sync 47, QS2 | 27 | tech_plan 29 |
| 2 | D-70 | 15 | sync 48, QS3 | 28 | tech_plan flag (§4) |
| 3 | D-69 | 16 | sync 54, QS1 | 29 | checklist FND-1..3 |
| 4 | ui_synthesis Q1 | 17 | D-75 | 30 | tech_plan 22 |
| 5 | D-6 | 18 | sync 53 | 31 | checklist TP-2 |
| 6 | review A16.3 | 19 | QS8, sync 62 | 32 | checklist AI-3 |
| 7 | D-74 | 20 | sync 57 | 33 | tech_plan 45 |
| 8 | review A12.10 | 21 | tech_plan 7 | 34 | tech_plan 30 |
| 9 | tech_plan 1 | 22 | tech_plan 16, 21 | 35 | tech_plan 20 |
| 10 | D-71 | 23 | D-67 | 36 | new (ui_sync_addendum §2) |
| 11 | ui_synthesis Q4 | 24 | new | 37 | ui_synthesis Q10 |
| 12 | new | 25 | tech_plan 10 | 38 | new |
| 13 | D-60, QS10 | 26 | D-63 | | |

"D-n" ids are in review_resolution.md §5; "sync n" ids in tech_sync_addendum.md §15; "QSn" ids in
ui_sync_addendum.md §9.3; "tech_plan n" ids in tech_plan.md §12. The technical defaults approved through decision 7
are tech_plan 4, 5, 18, 19, 26, 32, 39, 44, 46 and sync 51, 56, 59.
