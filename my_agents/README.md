# my_agents: your versions of the assistants' instructions

Each assistant's instructions are numbered parts in `definitions/agents/<agent>/`,
for example `definitions/agents/planner/2_teaching_choices.md`.

To change a part for yourself, put a file at the SAME path here:

    my_agents/planner/2_teaching_choices.md

- Your file replaces ours completely, so start from a copy of ours.
- An EMPTY file switches that part off. Don't create empty parts by accident.
- Delete your file to go back to ours.
- A folder part works the same way, for example `my_agents/author/5_STACK/1_question_text.md`.

The assistants: analysis_reviewer, author, bank_organizer, ben_author, ben_enricher,
ben_planner, ben_reviewer, breaker, concierge (the Guide), description_keeper,
diagnostician, docs_finder, docs_reader, gaps_reader, group_reviewer, maxima,
orchestrator (the Coordinator), plan_drafter, plan_listener, plan_reader,
plan_router, plan_voice, planner, retriever, solver, student, teaching_reader, variants, writer.

This README is safe here: only the files at a part's path are read.
