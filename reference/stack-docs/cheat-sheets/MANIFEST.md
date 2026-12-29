# Cheat-sheet manifest

One row per cheat-sheet: what it's for, and the constructs it answers to. The
`covers` column is the join key to `agents/reference_rules.py` — see `README.md`.
This is the human map and the table's validation target. Keep it in sync as
sheets are added.

Scope: one sheet per real `on-demand/` content page. The denominator is **~71**,
NOT the raw 128 files — the auto-generated `Answer_Tests/Results/*` tables (the
per-test example dumps, ~66% of the doc tokens) and navigational `index.md`
pages are deliberately excluded (they're not authoring knowledge).

Progress: **63 sheets** — 59 covering all content docs, plus four *synthesised*
sheets with no single on-demand source. `Grading_recipes.md` is our own
flag-recipe library, distilled from STACK's answer-test source, backing the
"AlgEquiv-against-a-flag" grading convention; `Specialist_tools/Venn_diagrams.md`
(2026-08-26) is our own validated recipe for set diagrams with randomised
content, a topic the STACK docs never cover; `Drag_and_drop/Proof_assessment.md`
(2026-09-07) is how to grade a Parsons proof on its edit distance instead of
all-or-nothing — measured against the local STACK-API, since the Parsons doc page
only points at the feature without documenting it; `CAS/Genuine_numbers_and_zero.md`
(2026-10-06) is the shared, battery-tested check for numbers a student types
(`bank_tools/numcheck/`). (The 59 is still < the raw file
count because sensible merges collapse one topic spread over several files into
one sheet — see the CAS and Specialist_tools notes below. The excluded set is
unchanged: auto-generated `Answer_Tests/Results/*` tables and navigational
`index.md` pages.)

## Authoring (core)
| Sheet | Summary | Covers |
|---|---|---|
| `Authoring/Variables.md` | QV vs FV KeyVal fields; student-can't-use-QV-names; texput/assume preamble. | `maxima:texput/assume/stack_var_makelist/orderless` |
| `Authoring/Potential_response_trees.md` | The grading tree — FV, nodes, scores/penalties, accumulating feedback, follow-through marking, answer notes, feedbackstyle, `%stack_prt_stop_p`. | `maxima:%stack_prt_stop_p`, `answernote`, `feedbackstyle` |
| `Authoring/CASText.md` | `{@ @}`/`{# #}` display, input/validation/feedback tags, specific vs general feedback, `castext()`. | `maxima:castext/stack_disp_comma_separate` |
| `Authoring/Feedback.md` | Five input validation states; feedback-text assembly; generic-feedback language strings. | `maxima:commonstring` |
| `Authoring/Errors.md` | Save-time validation errors — forbidden/redefined names, unclear substitutions, ev-in-4.4. | `maxima:subst/ev` |
| `Authoring/Error_trapping.md` | `errcatch` in feedback variables; RUNTIME_ERROR vs RUNTIME_FV_ERROR. | `maxima:errcatch` |
| `Authoring/Inclusions.md` | `stack_include`/`stack_include_contrib`; caching + forbidden-words consequences. | `maxima:stack_include/stack_include_contrib` |
| `Authoring/Languages.md` | `[[lang]]` blocks vs Moodle multilang; input-tags-outside-lang-blocks rule. | `block:lang`, `maxima:is_lang` |
| `Authoring/Question_note.md` | Defines variant-sameness; must encode the randomisation. | `concept:question-note` |

## Authoring / Inputs
| Sheet | Summary | Covers |
|---|---|---|
| `Authoring/Inputs/Numerical_input.md` | Requires a literal number; number-kind and dp/sf validity. | `input-type:numerical`, `option:floatnum/intnum/rationalnum/realnum/rationalized/mindp/maxdp/minsf/maxsf` |
| `Authoring/Inputs/Matrix_input.md` | Fixed-grid vs variable-size matrix inputs. | `input-type:matrix`, `input-type:varmatrix` |
| `Authoring/Inputs/Input_options.md` | Shared options + Extra-options gotchas (allowempty, simp, consolidatesubscripts, manualgraded). | `option:allowempty/simp/hideanswer/consolidatesubscripts/checkvars/nounits/monospace/manualgraded/align` |
| `Authoring/Inputs/Input_syntax.md` | Insert-stars & strict-syntax; the single-char-name display trap. | `option:insertstars`, `option:strictsyntax` |
| `Authoring/Inputs/Multiline_input.md` | Text-area / equivalence inputs return a LIST; teacher answer must be a list. | `input-type:textarea`, `input-type:equiv` |
| `Authoring/Inputs/Multiple_choice_input.md` | Checkbox/radio/dropdown; `[[value,correct,display]]`, noun forms, shuffle, partial marking. | `input-type:checkbox/radio/dropdown`, `maxima:mcq_correct/mcq_incorrect/multiselqn` |
| `Authoring/Inputs/Multiple_choice_plots.md` | Plots as MCQ options — display field only, integer value. | `input-type:radio/checkbox/dropdown`, `maxima:plot` |
| `Authoring/Inputs/Text_input.md` | String/freetext/JSON/notes — always strings; notes never reach a PRT. | `input-type:string/freetext/json/notes` |

## Authoring / Answer_Tests
| Sheet | Summary | Covers |
|---|---|---|
| `Authoring/Answer_Tests/Calculus.md` | Diff/Int/Antidiff/AddConst: options, constant-of-integration and logabs traps, their own feedback. | `answertest:Diff/Int/Antidiff/AddConst` |
| `Authoring/Answer_Tests/Grading_recipes.md` | **How this pipeline grades:** STACK's answer test when one does exactly the check (with its TESTOPTIONS), a Maxima flag graded by AlgEquiv for follow-through, properties and combined checks — one row per kind of check with both. Select whenever a plan's grading needs any real check. | `concept:grading`, `answertest:NumDecPlaces/NumAbsolute/NumRelative/NumSigFigs/FacForm/Int/AddConst/Sets`, `maxima:decimalplaces/significantfigures/algebraic_equivalence`, `concept:follow-through` |
| `Authoring/Answer_Tests/Equivalence.md` | AlgEquiv & friends; per-type behaviour + timeout escapes. | `answertest:AlgEquiv/AlgEquivNouns/CasEqual/SubstEquiv/SameType/SysEquiv` |
| `Authoring/Answer_Tests/Form.md` | Factored/partial-fraction/single-fraction/lowest-terms/expanded/completed-square form tests: which take the variable, traps. | `answertest:FacForm/PartFrac/SingleFrac/LowestTerms/Expanded/CompSquare` |
| `Authoring/Answer_Tests/Numerical.md` | Tolerance/sig-fig/dp/comparison tests and their TESTOPTIONS; SAns must be the bare input name. | `answertest:NumRelative/NumAbsolute/GT/GTE/NumSigFigs/SigFigsStrict/NumDecPlaces/NumDecPlacesWrong` |
| `Authoring/Answer_Tests/Other.md` | Sets (detailed feedback), Equiv/EquivFirst (line-by-line reasoning; never compares with TANS), PropLogic, Validator-as-test. | `answertest:Sets/Equiv/EquivFirst/PropLogic/Validator` |
| `Authoring/Answer_Tests/Rule_based.md` | EqualComAss & EqualComAssRules; opt-in rewrite rules. | `answertest:EqualComAss/EqualComAssRules` |
| `Authoring/Answer_Tests/Units.md` | Six Units tests (sig figs/absolute/relative × converting/strict); TANS must carry units, option forms, temperature not converted; units input in one line. | `answertest:Units/UnitsStrict/UnitsAbsolute/UnitsStrictAbsolute/UnitsRelative/UnitsStrictRelative`, `input-type:units` |
| `Authoring/Answer_Tests/String.md` | String/StringSloppy/SRegExp/Levenshtein: case, whitespace, coercion, allow/deny lists. | `answertest:String/StringSloppy/SRegExp/Levenshtein` |

## Authoring / Question_blocks
| Sheet | Summary | Covers |
|---|---|---|
| `Authoring/Question_blocks/Conditional_blocks.md` | if/elif/else, foreach, define; predicate-evaluation trap. | `block:if/foreach/define` |
| `Authoring/Question_blocks/Static_blocks.md` | comment/todo/debug/template/quid/entityescape/format. | `block:comment/todo/debug/template/quid/entityescape/jsstring/textdownload/include` |
| `Authoring/Question_blocks/Dynamic_blocks.md` | reveal/hint/adapt/javascript; reveal-numbered-value trap; a box a reveal hides needs allowempty. | `block:reveal/hint/adapt/adaptbutton/adaptauto/javascript/jsstring/jsxgraph` |
| `Authoring/Question_blocks/Fact_sheets.md` | `[[facts:tag]]` built-in formula sheets + tag list. | `block:facts` |

## CAS
Merges (per the description-first, merge-where-sensible method): `Numbers`+`Numerical_rounding`; `Real_Intervals`+`Inequalities`; `Rules`+`Buggy_rules`. `Maxima_background` trimmed to STACK-only deltas (a Sonnet-class model already knows Maxima).

| Sheet | Summary | Covers |
|---|---|---|
| `CAS/Random.md` | Seeded random generators; how to randomise reliably. | `maxima:rand/rand_with_step/rand_with_prohib/rand_selection/random_subset/random_permutation/rand_matrix` |
| `CAS/Simplification.md` | `simp` control for showing working; ordering; unary-minus; display helpers; `(a^x)^y` gotcha. | `maxima:simp/ordergreat/disp_parens/disp_select/lg` |
| `CAS/Genuine_numbers_and_zero.md` | **Grading numbers a student types** (vector components, matrix entries) by a property: forbid `inf,minf,infinity,und,ind` at the input, then the shared numcheck block (`real_number_p`, `exactly_zero_p`, `equal_p`, `zero_vector_p`, `parallel_p`, `exact_rank`). Never `constantp`, `radcan` alone or a float tolerance. Battery-tested against the STACK-API 2026-10-06. | `concept:numeric-entry/zero-vector/parallel-vectors/rank/counterexample`, `input-type:matrix`, `maxima:constantp/radcan/rank` |
| `CAS/Numbers.md` | Constants; binary-float & trailing-zero traps; sig-fig/dp display; decimal separator. | `maxima:stackfltfmt/stackintfmt/significantfigures/dispdp/dispsf/stack_reset_vars` |
| `CAS/Predicate_functions.md` | Type/form predicates; the `simp:false` requirement; building form-predicates. | `maxima:lowesttermsp/polynomialp/variablep/linear_combination_p/linear_term_p/rationalized` |
| `CAS/Validator.md` | Bespoke input validators — `""`=valid; combining; reuse; localisation. | `option:validator/feedback`, `maxima:stack_multi_validator/stack_seq_validator` |
| `CAS/Subscripts.md` | `a1`≠`a_1`; underscore-atom splitting for display; `texput`; `texsub`. | `maxima:texput/texsub/tex_plain_atoms`, `option:consolidatesubscripts` |
| `CAS/Complex_numbers.md` | Display (`display_complex`/`disp_complex`/`null`); polar form; the CasEqual-not-AlgEquiv rule. | `maxima:display_complex/disp_complex/polarform_simp/complex_exponentialp` |
| `CAS/Matrix.md` | `.` vs `*`; row ops; showing working (`zip_with_matrix`); bracket/column display. | `maxima:rref/zip_with_matrix/lmxchar/stack_matrix_col/matrix` |
| `CAS/Real_Intervals.md` | `oo/oc/co/cc`; `%union`; interval predicates; inequalities & their comparison. | `maxima:oo/oc/%union/intervalp/natural_domain/ineqprepare`, `input-type:algebraic` |
| `CAS/Equations.md` | Solving — correctness vs completeness (substitute, don't compare); repeated roots; aligned display. | `maxima:solve/aligned`, `answertest:GT` |
| `CAS/Maxima_background.md` | STACK's Maxima deltas only — object types, `safe_op`, aliases/forbidden, `sequence`/`ntuple`. | `maxima:safe_op/ntuple/sequence/lambda/exdowncase/zip_with`, `concept:types-of-object` |
| `CAS/Maxima_plot.md` | `plot()` wrapper — options, the alt-text answer-leak trap, sizing, piecewise/discrete. | `maxima:plot`, `option:alt/size/margin` |
| `CAS/STACK-Maxima_sandbox.md` | Offline debugging — how answer tests are called (`AT...`), version matching. | `maxima:algebraic_equivalence/stackmaximaversion` |
| `CAS/Rules.md` | `let`/`letsimp` pattern rewriting (block workaround) + buggy-rule functions. | `maxima:let/letsimp/buggy_pow/mediant/matchdeclare` |
| `CAS/Strings.md` | `string()`/`stringp`; no string→expression; LaTeX-backslash tool. | `maxima:string/stringp` |
| `CAS/Greek_letters.md` | Greek naming and the built-in-function name collisions. | `maxima:pi`, `concept:greek-letters` |
| `CAS/Geometry.md` | `Length`/`Distance`/`Angle` (points as lists, GeoGebra names). | `maxima:Length/Distance/Angle` |
| `CAS/Permutations.md` | Canonical-form pattern for grading disjoint-cycle answers. | `maxima:perm_min_first`, `concept:canonical-form` |
| `CAS/Statistics.md` | Optional stats packages (may be disabled); STACK `mode`. | `maxima:mode`, `concept:statistics` |

## Specialist_tools
Merges: the Equivalence-reasoning trio → one sheet; the Free-text trio → one; Grid+Grouping → one; GeoGebra pair → one; the 7 JSXGraph files → 2 (block/plots + binding); STACK-JS pair → one. JSXGraph/GeoGebra sheets are kept to STACK's *binding + gotchas*, not JS-library tutorials.

| Sheet | Summary | Covers |
|---|---|---|
| `Specialist_tools/Drag_and_drop/Parsons.md` | Drag-and-drop block ordering (proofs); block/input/PRT/test wiring. | `input-type:parsons`, `block:parsons` |
| `Specialist_tools/Drag_and_drop/Proof_assessment.md` | Partial credit on a Parsons proof from its Damerau-Levenshtein edit distance; score-as-formula in a PRT node. | `maxima:proof_assessment/proof_assessment_display/proof_alternatives/proof_damerau_levenstein`, `input-type:parsons` |
| `Specialist_tools/Drag_and_drop/Grid_and_grouping.md` | Grouping & grid matching; matchlib, match_encode/decode, set-comparison. | `block:parsons`, `maxima:match_encode/match_decode/match_column_set` |
| `Specialist_tools/Drag_and_drop/Question_block.md` | The `[[parsons]]` block reference — params, encode/decode, layouts, JSON-key trap. | `block:parsons`, `maxima:parsons_encode/parsons_decode/parsons_answer` |
| `Specialist_tools/Equivalence_reasoning/Equivalence_reasoning.md` | Line-by-line reasoning input, tests, symbols, options; noun-form teacher answers. | `input-type:equiv`, `answertest:Equiv/EquivFirst`, `maxima:stackeq/stacklet` |
| `Specialist_tools/Free_text_input/Free_text_input.md` | Free-text + `[[ascii]]` block filters and `[[extractor]]` routing to auto-graded inputs. | `input-type:freetext`, `block:ascii/extractor/filter` |
| `Specialist_tools/GeoGebra/GeoGebra.md` | `[[geogebra]]` set/watch/remember; naming conventions; float/string gotchas; student constructions marked in the PRT (tools, `appletOnLoad`, watched values, reload; measured 2026-11-22). | `block:geogebra`, `input-type:geogebra` |
| `Specialist_tools/JSXGraph/JSXGraph.md` | `[[jsxgraph]]` block — STACK differences (divid, jc.snippet, `{#..#}`), input linking. | `block:jsxgraph`, `maxima:bind_point`, `option:forbidfloat` |
| `Specialist_tools/JSXGraph/Binding.md` | Storing graph state, convenience binders, custom_bind, reacting to PRT feedback. | `maxima:bind_point/custom_bind/stackjson_parse/stack_js/define_group` |
| `Specialist_tools/STACK-JS/STACK-JS.md` | `stack_mp_lite` Maxima→JS translation; `stack_js` DOM/validation listeners. | `maxima:stack_mp_lite/stack_js`, `block:validator` |
| `Specialist_tools/Graphics.md` | Overview of the five ways to embed plots/images (img, `plot`, JSXGraph, graph plots, inline SVG); `plot` can't shade a region. | `concept:graphics` |
| `Specialist_tools/Venn_diagrams.md` | Venn/Euler/set diagrams with randomised numbers and a randomly chosen shaded region: inline SVG (static stimulus) or `[[jsxgraph]]` boolean ops (clickable); `plot()` can't shade; the two CASText comment traps. Validated against the STACK-API 2026-08-26. | `concept:venn-diagram/set-diagram/euler-diagram/shaded-region/inline-svg`, `block:jsxgraph`, `block:quid` |
| `Specialist_tools/Unsorted_multi_input.md` | Grading order-free inputs as a set; partial-credit formula; `list_cancel` for duplicates. | `maxima:list_cancel/setdifference` |

## AI_authors (STACK's own, copied as they are)
STACK's rules for AI authors, from STACK's repo (`agents/`), copied unchanged at the version pinned in `docs/stack_upstream/PIN.json` by `tools/fetch_stack_ai_rules.py` (issue #49). Not our summaries: STACK's text. Its XML parts say what a question must contain; our build writes the XML from the Author's fields.

| Sheet | Summary | Covers |
|---|---|---|
| `AI_authors/stack_essentials.md` | STACK's own requirements for AI authors: what every question must have (inputs, answer tests, question variables, randomisation, deployed variants), how to test it, and the version stamp. | `concept:requirements/question-tests/deployed-variants/stackversion` |
| `AI_authors/stack_free_text.md` | STACK's own rules for questions where the student types working or a proof: which of four patterns, reading answers out of the text, comparing with a model, marking by hand. | `input-type:freetext`, `block:ascii/extractor` |
| `AI_authors/stack_parsons.md` | STACK's own rules for drag-and-drop (Parsons) questions: choosing the format, the libraries, encoding, grading and test functions. | `input-type:parsons`, `block:parsons` |
| `AI_authors/stack_question_review.md` | STACK's own checklist for reviewing a question: the maths, the feedback, what the student sees, who checked what. | `concept:question-review` |

## STACK_question_admin
| Sheet | Summary | Covers |
|---|---|---|
| `STACK_question_admin/Testing.md` | Question tests (qtests) — inputs→score/penalty/notes, RAW:/CT:, note matching, s_assert. | `concept:testing`, `maxima:s_assert/mcq_correct`, `answernote` |
