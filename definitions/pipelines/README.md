# The pipelines

Which assistants run, and how the work passes between them (Michele,
2026-11-02: from now on there are several pipelines, some ours, shipped
with the app as defaults, and some a person makes).

- `<name>/pipeline.json`: one pipeline. Ours are here; a person's own are in
  their `my_pipelines/<name>/pipeline.json` (the project's `my_pipelines/`,
  untracked, or `MY_PIPELINES_DIR`; in the desktop app, their data folder),
  read the same way. A person's pipeline can't take the name of one of ours.
- The one in use is `PIPELINE` in `.env` or `settings.env` (`standard` when
  unset); `tools/author_bench.py --pipeline` picks one for a bench run.

A pipeline file says:

| Key | What |
|---|---|
| `title`, `description` | what the app calls it, and what it does, in plain words |
| `agents` | the assistants it uses, each a folder of `definitions/agents/` |
| `tools` | the code tools it turns on (optional; none when left out): code that mends or checks what an agent wrote, with no model. They belong to no pipeline (Michele, 2026-11-02); a pipeline can turn on only those its block calls. The list: `agents/code_tools.py` |
| `build` | how a question is built from a locked plan: `block` names a block of code with a stated contract, the rest are that block's settings |
| `plan` | how a question is planned with the person (optional; ours' Planner when left out): `block` is `planner` or `small_planner` (Small steps' Planner, in the app's chat since 2026-11-09, for new questions), the rest its settings |
| `steps_off` | the house rules it switches off (optional; none when left out): checks of what makes a good question, not of what STACK needs to run it (`agents/pipeline_steps.py`'s `HOUSE_RULES`). The build skips them and tells the Planner what wasn't checked; the Pipeline page marks them. |
| `analyze` | besides `plan` and `build`, for a pipeline that also analyses a set of questions (2026-12-01): `block` is `analysis`, the rest its settings: `questions_at_once` (0: up to 16 on a STACK-API on this computer, 2 on another), `variants` (0: all of each question's), `readers_at_once` (1 to 10). Ours is `analysis/`, chosen like any other: the Guide then gets the `analyze` tool (`agents/analysis_chat.py`); the `analyze` skill reads the same settings (`agents/bank_analysis.py`) |
| `assistants` | its own choice for some of its assistants (optional, 2026-12-29): `{"<agent>": {"model", "effort", "on"}}`, each key optional; put over the person's settings while this pipeline works, and passed over when the model's key isn't there |
| `based_on` | in a person's own, the pipeline of ours it was copied from |
| `arrows`, `arrows_without` | the arrows of the Assistants page this pipeline adds (`from`, `to`, `what`), and the assistants' own arrows it doesn't use (`from`, `to`) |

Beside the file, `instructions/<agent>/<part>.md` (the same path as in
`definitions/agents/`) is this pipeline's own text of a part, read instead of the
app's and the person's. The app makes, changes, saves and brings in a person's
own (`agents/my_pipelines.py`, the Assistants page).

The blocks (code: `agents/pipelines.py`, `BUILD_BLOCKS`):

- `author`: the AI author writes the whole question (`agents/retrieved_authoring.py`),
  from the lines the docs finder and readers quote with the `docs_reader` tool
  on, or from the sheets the Reference picker chooses with it off. No settings.
- `one_form`: Small steps since 2026-12-29 (`agents/form_build.py`): the form filler fills in one short form
  (`agents/question_form.py`), code computes it in STACK, picks the variants and writes the question; the blind solver
  tries two variants. Settings: `rounds` (times what is wrong goes back), `candidates` (forms asked at once, the
  first STACK accepts kept), `variants` (the most students get), `input_types`, `otherwise`. No code tools.
- `small_steps`: its first version, kept as the `small_steps_v1` pipeline: the Maxima author, the text author, the blind solver and the
  diagnostician, with code between them (`agents/small_steps.py`, design in
  `docs/small_steps_pipeline.md`). Settings: `core_rounds` and `check_rounds`
  (how many times each loop may go round), `input_types` (the answer boxes it
  builds), `otherwise` (the block that builds what it can't: an edit to a
  question already in the bank, another kind of answer box), `format_retries`
  (how many times a reply that doesn't read is sent back, free; 1 when unset),
  `core_candidates` (how many cores the Maxima author is asked for at once, the first
  the engine accepts on its own kept; 1 when unset).
  Calls the code tool `tidy_maxima`.

- `finest` (`agents/finest.py`, 2026-12-29): the AI author's build, then its exam (`agents/exam.py`): an
  examiner who never sees the marking writes what students type and what each answer deserves, code types it,
  and the marking judge settles the disagreements; the author mends and improves its question from it, and a
  second exam follows. Settings: `exam_variants` (variants each exam is written on), `better_rounds` (rounds of
  STACK's checks each new version may take), `mend_rounds` (times what the exam still finds goes back).

- `analysis` (in an `analyze` key, 2026-12-01): a set of questions analysed, not a question built
  (`agents/bank_analysis.py`): the check every build gives a question, then, on the person's yes, the analysis
  reviewer's reading and the gaps reader's suggestions, a report and a guided fix. With
  `marking_judge` among its agents, each mark the reviewer calls unfair gets a second opinion (2026-12-29).
  Ours is `analysis/`.

A pipeline only wires blocks and assistants that exist: a person's own code
never runs from a pipeline file (plan §5.2).
