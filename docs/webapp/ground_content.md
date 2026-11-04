# Ground content for the web-app mockup

Written 2026-10-03, read-only, for planning the STACK web app. Two parts:

1. **Sample content**: every STACK question under `reference/examples/`, with the 7 best picks for a mockup quoted verbatim.
2. **The STACK-API surface** the preview uses today, and what a server-side proxy (decision D10) must forward.

How to read the claims:
- A code claim cites `file:line`.
- "Measured 2026-10-03" means I ran it today against the local STACK-API (Docker, `http://localhost:3080`). That service is free and local. No model API was called, nothing in the repo was changed, and the pipeline was not run.
- **UNVERIFIED** marks anything I inferred but did not check.

---

## Part 1: Sample content

### 1.1 What is there

There are 21 files. They come in two formats:

- **`linear-algebra/*.fields` (15 files).** These are the project's own "fields" text view of a question, not Moodle XML. The format has `QUESTIONTEXT:`, `QUESTIONVARIABLES:`, `GENERALFEEDBACK:` and `QUESTIONNOTE:` sections, then `INPUT <name>:` blocks, `PRT <name>:` blocks with `NODE n:` lines, and `QTEST n:` blocks. A node line with no `SANS:` means "the input itself" (`agents/author.py:83`). All 15 are bilingual: Italian plus English, using `[[lang code='it']]` and `[[lang code='en']]` blocks. They come from the Trieste linear-algebra course.
- **`on-demand/*.xml` (6 files).** These are Moodle XML, in **compact** form: elements are left out and STACK defaults fill them in. Under the standing rule "the bank holds import-safe XML only", none of them is in the form the bank stores. They are reference material for the agents, not bank questions.

**Staleness warning (UNVERIFIED in detail).** Memory notes say the bank versions of some of these were reworked after these reference copies were made:
- U4.10 was redesigned (6 equally likely scenarios, `varmatrix`, no rank).
- U09.08 was regraded (Gram-Schmidt only, strict signs).
- U07.01, U07.03, U07.06 and U07.07 were reworked in August.

I did not diff the reference copies against the bank. For a mockup this doesn't matter, because the maths is real either way. But don't present these copies as the current bank versions.

### 1.2 Inventory (all 21)

"PRTs (nodes)" lists each PRT with its node count. "Qtests" is the number of test cases. "Random" means the question variables draw random values (`rand`, `rand_with_prohib`, `random_permutation` or `rand_invertible`).

| File (under `reference/examples/`) | The maths, in one line | Inputs | PRTs (nodes) | Random | Languages | Qtests |
|---|---|---|---|---|---|---|
| `linear-algebra/U06.13 - Determine parameter for invertible matrix.fields` | 2x2 matrix A_lambda over C: determinant; set of lambda where A is singular; which fields Q/R/C keep it invertible (checkbox); det(A)*A^-1 (adjugate) | algebraic×2, checkbox, matrix | 4 (1+2+2+1 nodes) | yes | it/en | 3 |
| `linear-algebra/U07.01 - Determine a cartesian equation of a line.fields` | Line through P and Q in A^2(R): direction vector, parametric equations, Cartesian equation; concept-check dropdown | matrix×2, dropdown, algebraic×2 | 5 (2+1+1+2+1 nodes) | yes | it/en | 12 |
| `linear-algebra/U07.02 - Determine a cartesian equation of the plane.fields` | Cartesian equation of the plane through P parallel to a given plane; concept-check dropdown on what makes planes parallel | algebraic, dropdown | 2 (2+1 nodes) | yes | it/en | 5 |
| `linear-algebra/U07.03 - Parametric and Cartesian equations, skew lines.fields` | Two lines in A_3(R): parametric and Cartesian equations, cross product v x v', mutual position (dropdown), two parallel planes containing them | matrix×3, algebraic×4, dropdown | 8 (1+1+1+1+1+1+1+1 nodes) | yes | it/en | 6 |
| `linear-algebra/U07.04 - Parametric and cartesian equations of a line.fields` | Line R_a through P and Q_a for a parameter a: parametric and Cartesian equations; concept-check dropdown | matrix×2, algebraic, dropdown | 4 (1+1+2+1 nodes) | yes | it/en | 7 |
| `linear-algebra/U07.05 - Equations of line and plane.fields` | Affine subspace L given by a system: show it is a line, parametric equation (parameter tau); plane through L and Q, parametric and Cartesian | matrix×2, algebraic | 3 (1+1+2 nodes) | yes | it/en | 4 |
| `linear-algebra/U07.06 - determine lines coplanar not coplanar.fields` | Two lines r, s in A^3(R): direction vector and point of each; coplanar? parallel? intersect? (three dropdowns) | matrix×4, dropdown×3 | 7 (1+1+1+1+2+2+2 nodes) | yes | it/en | 3 |
| `linear-algebra/U07.07 - determine lines coplanar not coplanar.fields` | Same as U07.06 but each line given as a system of two Cartesian equations | matrix×4, dropdown×3 | 7 (1+1+1+1+2+2+2 nodes) | yes | it/en | 3 |
| `linear-algebra/U09.06 - Determine the orthogonal projection.fields` | Bilinear form g on R^3: matrix M_B(g), leading principal minors (Sylvester), g-orthonormal basis of a span (Gram-Schmidt), projection of e3 | matrix×4, algebraic | 4 (1+2+2+3 nodes) | yes | it/en | 7 |
| `linear-algebra/U09.07 - inner product and computing of trace matrix.fields` | <A,B> = tr(A B^T) on M_2(R): prove it is a scalar product (Parsons), orthonormal basis (4 matrices), compute values for given A, B | parsons, matrix×4, algebraic×3 (+ [[parsons]] block) | 5 (1+2+1+1+1 nodes) | yes | it/en | 4 |
| `linear-algebra/U09.08 - Bilinearity Orthonormal basis.fields` | Gram-Schmidt: orthonormal basis of V = span(v1,v2,v3) in R^4, entered as one 4x3 matrix; partial credit by column | matrix | 1 (5 nodes) | yes | it/en | 6 |
| `linear-algebra/U3.08 - Ax=0 admits non trivial solutions.fields` | Proof (Parsons drag-and-drop): homogeneous Ax=0 with m<n equations has a non-trivial solution; radio: which step fails if m>=n | parsons, radio (+ [[parsons]] block) | 2 (2+1 nodes) | yes | it/en | 8 |
| `linear-algebra/U4.06 - Polynomials forming a basis and coordinates.fields` | Polynomials P1,P2,P3 in R[t]_2: fill-in-the-blanks proof that they form a basis (linear system, matrix), then coordinates | algebraic×9, matrix, dropdown×2 | 7 (1+1+1+1+1+1+1 nodes) | yes | it/en | 4 |
| `linear-algebra/U4.10 - Intersection and Sum of Subspaces.fields` | Subspaces U, W of R^3 given by equations: generators, intersection U∩W, a basis of U+W; spans R^3? direct sum? (dropdowns) | matrix×5, dropdown×2 | 6 (1+1+1+2+1+2 nodes) | yes | it/en | 4 |
| `linear-algebra/U5.08 - Calculate the rank of a matrix given a parameter.fields` | 3x3 matrix A_lambda: row-echelon form, the lambda where rank<3, rank there and elsewhere, invertibility condition, inverse matrix | matrix×2, algebraic×3, dropdown | 6 (2+2+2+2+1+2 nodes) | yes | it/en | 10 |
| `on-demand/find_subspaces_prt_example.xml` | Subspace U of R^3 given by two equations: general vector in terms of x, then a spanning vector (follow-through) | matrix×2 | 2 (1+3 nodes) | yes, 2 deployed seeds | stem en only; PRT feedback it/en,other | 1 |
| `on-demand/minimal_valid_question.xml` | What is 1+1? (smallest valid STACK question) | algebraic | 1 (1 nodes) | no | en only | 0 |
| `on-demand/parsons_mcq_multilang_vector_subspace_basis.xml` | V = {x in R^4 : x1+x2+x3+x4=0}: prove it is a subspace (Parsons), its dimension, choose a basis among v1..v4 (checkbox), matrix part | parsons, algebraic, checkbox, matrix (+ [[parsons]]) | 4 (1+1+2+1 nodes) | yes, 17 deployed seeds | en/other/it | 2 |
| `on-demand/quadratic_factoring.xml` | Factorise a monic quadratic x^2+bx+c with random integer roots | algebraic | 1 (1 nodes) | yes | en only | 2 |
| `on-demand/venn_diagram_randomised_inline_svg.xml` | Two-set Venn diagram (inline SVG): how many students in the shaded region | numerical (+ inline SVG) | 1 (1 nodes) | yes, 5 deployed seeds | en only | 2 |
| `on-demand/venn_diagram_randomised_jsxgraph.xml` | Two-set Venn diagram (JSXGraph): how many students in the shaded region | numerical (+ [[jsxgraph]]) | 1 (1 nodes) | yes, 5 deployed seeds | en only | 2 |

Counted by `scratchpad/webapp/survey_examples.py` (read-only). I added U09.08's random flag by hand, because `rand_invertible` slipped past the script's pattern.

### 1.3 The picks for the mockup

| Mockup must show | Pick | Why this one |
|---|---|---|
| A simple algebraic question | **P1** `on-demand/quadratic_factoring.xml` | One input, one PRT with one node, random coefficients, two qtests. It's short enough to show whole. (`minimal_valid_question.xml`, "What is 1+1?", is even simpler but has no randomisation and no qtests.) |
| A dropdown / MCQ, and bilingual | **P2** `linear-algebra/U07.02` | An algebraic equation plus a "concept check" dropdown with shuffled options. Each option's text is bilingual through `castext("[[lang ...]]")`. PRT 1 has 2 nodes with half credit. 5 qtests. |
| A matrix question, and one with several PRT nodes | **P3** `linear-algebra/U09.08` | One 4×3 matrix input graded by **one PRT with 5 nodes** (0 → 1 → 2 → 3 → 4, partial credit 0.5 / 0.4 / 0.25). Ideal for the "one row per node" PRT editor and the tree graph. 6 qtests. |
| A multi-part question (and checkbox MCQ, matrix) | **P4** `linear-algebra/U06.13` | Parts a) to d): an algebraic determinant, a set, a **checkbox** over fields Q/R/C, and a matrix (the adjugate). 4 PRTs with follow-through nodes. 4 random "cases". |
| A graph (JSXGraph) | **P5** `on-demand/venn_diagram_randomised_jsxgraph.xml` | A `[[jsxgraph]]` Venn diagram whose counts and shaded region come from the question variables. A numerical input. 5 deployed seeds. |
| Bilingual + Parsons proof + radio | **P6** `linear-algebra/U3.08` | Drag-to-order proof blocks (`[[parsons]]`), then a radio question. The whole stem and every block are it/en. 8 qtests. |
| A second, small matrix question with a 3-node PRT, in XML form | **P7** `on-demand/find_subspaces_prt_example.xml` | Two 3×1 matrix inputs, one of them with a variable inside (`x`). `prt2` has 3 nodes with follow-through. English stem; the feedback is it/en/other. |

Not picked:
- **U4.10** would be the richest multi-part (7 inputs, 6 PRTs). But its reference copy always has the same correct dropdown answers ("No" / "Yes"), which breaks Michele's "vary the conclusion" rule, and the bank version was redesigned. It's listed only.
- **`parsons_mcq_multilang_vector_subspace_basis.xml`** would also cover Parsons + checkbox + bilingual, in XML form. It has `penalty 0.1` and 17 deployed seeds.

### 1.4 Things the mockup must not copy blindly

These are facts about the files. They are not proposals to fix them; the reference copies are not mine to change.

- **Penalty.** Several qtests expect `PENALTY=0.1000000` (U07.02 QTEST 3, U09.08 QTESTS 3 to 5, U06.13 QTEST 2), and `quadratic_factoring.xml` / `venn_*.xml` expect `<expectedpenalty>0.1000000`. Those questions have no `<penalty>`, so STACK's default 0.1 applies. The parsons XML says `<penalty>0.1</penalty>`. The house rule is penalty 0. **A mockup should show penalty 0** and drop the PENALTY= figures from the qtest rows it displays.
- **Follow-through.** Follow-through nodes score **0.5** in U06.13 (`prt_ans2` node 1, `prt_choices` node 1) and U4.10 (`prt_3c` node 1). The house rule since 2026-08-17 is follow-through = full marks (1). Show 1 in a mockup, or pick a node that isn't follow-through.
- **U09.08 general feedback.** It uses `{@e1@}`, `{@e2@}` and `{@e3@}` (fields lines 30–32 and 36), but its question variables define `q1`, `q2` and `q3`. **No `e1`/`e2`/`e3` is defined**, so the worked solution will most likely show the bare symbols e1, e2, e3 instead of vectors. That last part is UNVERIFIED: I did not render this file. Quote its question text and variables, not its general feedback.
- **U3.08 `prt_ans2`.** Its false feedback is English only. Its `[[if]]` branches have no `[[lang]]` blocks.
- **Node 0 in U09.08 and U06.13 has no `SANS:`.** That is the fields shorthand for "the input itself". A Moodle-like PRT editor must show the input name there, not a blank.

### 1.5 Verbatim quotes of the picks

Each block below was cut programmatically from the file named, from the line after the section header up to the next section. Only leading and trailing blank lines were trimmed. For XML, the text is the element's text with the CDATA wrapper removed. Nothing was retyped by hand.

#### P1: `on-demand/quadratic_factoring.xml`: "Factorise a monic quadratic (randomised)"

Input `ans1` is algebraic, tans `ta`, forbidfloat 1. `prt1` has one node: AlgEquiv(ans1, ta). Two qtests: `ta` gets score 1, and `wrong_ans` gets score 0. English only.

Question text:
~~~~
        <p>Factorise the following expression completely:</p>
        <p>\[ {@poly_expr@} \]</p>
        <div>[[input:ans1]] [[validation:ans1]] [[feedback:prt1]]</div>
~~~~

Question variables:
~~~~
        alpha: rand_with_prohib(-5, 5, [0]);
        beta: rand_with_prohib(-5, 5, [0, alpha]);
        b: -(alpha + beta);
        c: alpha * beta;
        poly_expr: x^2 + b*x + c;
        ta: (x - alpha) * (x - beta);
        wrong_ans: (x + alpha) * (x + beta);
~~~~

General feedback:
~~~~
        <p>We need two numbers that multiply to \({@c@}\) and add to \({@b@}\).
        Those numbers are \({@-alpha@}\) and \({@-beta@}\), so:</p>
        <p>\[ {@poly_expr@} = {@ta@} \]</p>
~~~~

#### P2: `linear-algebra/U07.02 - Determine a cartesian equation of the plane.fields`

Question text:
~~~~
<p>[[lang code='it']]Determinare un'equazione cartesiana del piano in \( A^3(\mathbb{R}) \) passante per il punto \( P = {@P@}\) e parallelo al piano \( p:\; {@plane_eqn@}\).[[/lang]][[lang code='en']]Determine a Cartesian equation of the plane in \( A^3(\mathbb{R}) \) containing the point \( P = {@P@}\) and parallel to the plane \( p:\; {@plane_eqn@}\).[[/lang]]</p>
<p>[[lang code='it']]Inserisci la tua risposta come un'equazione in \(x, y, z\) (ad esempio \(a\,x + b\,y + c\,z + d = 0\)):[[/lang]][[lang code='en']]Enter your answer as an equation in \(x, y, z\) (for example \(a\,x + b\,y + c\,z + d = 0\)):[[/lang]]</p>
<p>[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>

<hr>
<p><b>[[lang code='it']]Domanda concettuale.[[/lang]][[lang code='en']]Concept check.[[/lang]]</b> [[lang code='it']]Due piani distinti nello spazio sono paralleli se e solo se:[[/lang]][[lang code='en']]Two distinct planes in space are parallel if and only if:[[/lang]]</p>
<p>[[input:ans_cc]] [[validation:ans_cc]] [[feedback:prt_cc]]</p>
~~~~

Question variables:
~~~~
/* Unimodular integer matrix, giving two linearly independent integer direction vectors. */
L: matrix([1, 0, 0],[rand(7)-3, 1, 0],[rand(7)-3, rand(7)-3, 1]);
U: matrix([1, rand(7)-3, rand(7)-3],[0, 1, rand(7)-3],[0, 0, 1]);
M: L.U;
k1: col(M, 1);
k2: col(M, 2);
varvec: matrix([x], [y], [z]);
/* A second point Q defines the given plane p (spanned by k1,k2 through Q). */
Q: rand(matrix([4],[4],[4])) - matrix([1],[1],[1]);
plane_eqn: expand(determinant(addcol(varvec-Q, k1, k2)))=0;
/* Point P: distinct from Q and NOT on plane p, so the required parallel plane is genuinely different from p. */
P: rand(matrix([4],[4],[4]));
while P=Q or is(expand(determinant(addcol(P-Q, k1, k2)))=0) do P: rand(matrix([4],[4],[4]));
ta1: expand(determinant(addcol(varvec-P, k1, k2)))=0;
/* Normal vector of the plane (same for p and for the required plane). */
nx: coeff(lhs(ta1), x, 1);
ny: coeff(lhs(ta1), y, 1);
nz: coeff(lhs(ta1), z, 1);
nvec: matrix([nx],[ny],[nz]);
/* Concept-check dropdown: what characterises two parallel planes (affine, no metric needed). */
cc_opts: random_permutation([
  ["prop_normals", true,  castext("[[lang code='it']]hanno vettori normali proporzionali (stessa direzione normale)[[/lang]][[lang code='en']]their normal vectors are proportional (same normal direction)[[/lang]]")],
  ["common_point", false, castext("[[lang code='it']]passano per uno stesso punto[[/lang]][[lang code='en']]they pass through a common point[[/lang]]")],
  ["one_line",     false, castext("[[lang code='it']]hanno in comune esattamente una retta[[/lang]][[lang code='en']]they share exactly one line[[/lang]]")],
  ["normal_111",   false, castext("[[lang code='it']]hanno vettori normali proporzionali a \\((1,1,1)\\)[[/lang]][[lang code='en']]their normal vectors are proportional to \\((1,1,1)\\)[[/lang]]")]
]);
cc_ans: first(mcq_correct(cc_opts));
~~~~

Inputs, PRTs and qtests (for the editor and qtest mockups):
~~~~
INPUT ans1:
TYPE: algebraic
TANS: ta1
ANSWERTEST: AlgEquiv
BOXSIZE: 16

INPUT ans_cc:
TYPE: dropdown
TANS: cc_opts
ANSWERTEST: AlgEquiv
SHOWVALIDATION: 0

PRT prt_ans1:
FEEDBACKVARIABLES:
fs: expand(if atom(ans1) then ans1 elseif op(ans1)="=" then lhs(ans1)-rhs(ans1) else ans1);
nsx: coeff(fs, x, 1);
nsy: coeff(fs, y, 1);
nsz: coeff(fs, z, 1);
crs: [nsy*nz - nsz*ny, nsz*nx - nsx*nz, nsx*ny - nsy*nx];
par: is(crs = [0,0,0]);
n_ok: is([nsx,nsy,nsz] # [0,0,0]);
p_on: is(ratsimp(subst([x=P[1,1], y=P[2,1], z=P[3,1]], fs)) = 0);
same_plane: par and n_ok and p_on;
par_ok: par and n_ok;
NODE 0:
SANS: same_plane
TANS: true
FALSENEXT: 1
NODE 1:
SANS: par_ok
TANS: true
TRUESCORE: 0.5
TRUEFEEDBACK: [[lang code='it']]<p>Il tuo piano ha la direzione normale corretta (è parallelo al piano richiesto), ma non passa per \(P\). Controlla il termine noto.</p>[[/lang]][[lang code='en']]<p>Your plane has the correct normal direction (it is parallel to the required plane), but it does not pass through \(P\). Check the constant term.</p>[[/lang]]
FALSEFEEDBACK: [[lang code='it']]<p>Non è un'equazione cartesiana corretta del piano richiesto. Il piano deve essere parallelo a \(p\) (stessa direzione normale) e passare per \(P\).</p>[[/lang]][[lang code='en']]<p>Not a correct Cartesian equation of the required plane. The plane must be parallel to \(p\) (same normal direction) and pass through \(P\).</p>[[/lang]]

PRT prt_cc:
NODE 0:
SANS: ans_cc
TANS: cc_ans
FALSEFEEDBACK: [[lang code='it']]<p>Due piani sono paralleli esattamente quando hanno la stessa direzione normale, cioè vettori normali proporzionali. Passare per uno stesso punto o condividere una retta descrive piani incidenti, non paralleli.</p>[[/lang]][[lang code='en']]<p>Two planes are parallel exactly when they have the same normal direction, i.e. proportional normal vectors. Passing through a common point or sharing a line describes intersecting planes, not parallel ones.</p>[[/lang]]

QTEST 1:
DESCRIPTION: Exact correct equation and correct concept-check option
INPUT ans1: ta1
INPUT ans_cc: cc_ans
EXPECT prt_ans1: NODE0-T
EXPECT prt_cc: NODE0-T

QTEST 2:
DESCRIPTION: Nonzero scalar multiple of the correct equation - same plane, accepted
INPUT ans1: expand(2*lhs(ta1)) = 0
EXPECT prt_ans1: NODE0-T

QTEST 3:
DESCRIPTION: Correct normal direction but wrong constant (does not pass through P) - half credit
INPUT ans1: lhs(ta1) + 1 = 0
EXPECT prt_ans1: NODE1-T SCORE=0.5000000 PENALTY=0.1000000

QTEST 4:
DESCRIPTION: Wrong normal direction (orthogonal to the true normal) - fully wrong
INPUT ans1: (ny-nz)*x + (nz-nx)*y + (nx-ny)*z = 0
EXPECT prt_ans1: NODE1-F

QTEST 5:
DESCRIPTION: Concept check: the "share exactly one line" distractor (intersecting planes) is wrong
INPUT ans_cc: "one_line"
EXPECT prt_cc: NODE0-F
~~~~

#### P3: `linear-algebra/U09.08 - Bilinearity Orthonormal basis.fields`

Question text:
~~~~
<p>[[lang code='it']]Sia \( V \subset \mathbb{R}^4 \) il sottospazio generato da[[/lang]][[lang code='en']]Let \( V \subset \mathbb{R}^4 \) be the subspace spanned by[[/lang]]</p>
<p>\( v_1 = {@v1@}, \quad v_2 = {@v2@}, \quad v_3 = {@v3@} \).</p>
<p>[[lang code='it']]Usare il procedimento di Gram-Schmidt, rispetto al prodotto scalare canonico di \(\mathbb{R}^4\), per trovare una base ortonormale di \( V \).[[/lang]][[lang code='en']]Use the Gram-Schmidt process, with respect to the canonical (standard) scalar product of \(\mathbb{R}^4\), to find an orthonormal basis of \( V \).[[/lang]]</p>
<p><strong>[[lang code='it']]Nota:[[/lang]][[lang code='en']]Note:[[/lang]]</strong> [[lang code='it']]usa valori esatti — <code>sqrt()</code> per le radici quadrate e <code>/</code> per le frazioni (ad esempio scrivi \(\tfrac{2}{\sqrt{13}}\) come <code>2/sqrt(13)</code>). Non usare decimali. Inserisci la base come colonne di un'unica matrice \(4\times3\).[[/lang]][[lang code='en']]use exact values — <code>sqrt()</code> for square roots and <code>/</code> for fractions (e.g. write \(\tfrac{2}{\sqrt{13}}\) as <code>2/sqrt(13)</code>). Do not use decimals. Enter the basis as the columns of one \(4\times3\) matrix.[[/lang]]</p>
<p>[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>
~~~~

Question variables:
~~~~
stack_include("contribl://rand_matrix.mac");
vecs: matrix_to_cols(rand_invertible(4));
[v1,v2,v3,v4]: vecs;
u1: v1;
q1: ev(u1/sqrt(u1 . u1), simp);
proj_u1_v2: ((v2 . u1)*u1)/(u1 . u1);
u2: ev(v2 - proj_u1_v2, simp);
q2: ev(u2/sqrt(u2 . u2), simp);
proj_u1_v3: ((v3 . u1)*u1)/(u1 . u1);
proj_u2_v3: ((v3 . u2)*u2)/(u2 . u2);
u3: ev(v3 - proj_u1_v3 - proj_u2_v3, simp);
q3: ev(u3/sqrt(u3 . u3), simp);
Vm: addcol(v1, v2, v3);            /* 4x3, columns span V */
ta1: addcol(q1, q2, q3);           /* the Gram-Schmidt orthonormal basis, as columns */
/* A frame that is orthonormal in R^4 but NOT contained in V (for a regression qtest). */
w4: ev(v4 - (v4 . q1)*q1 - (v4 . q2)*q2 - (v4 . q3)*q3, simp);
enw: ev(w4/sqrt(w4 . w4), simp);
bad_frame: addcol(q1, q2, enw);
~~~~

Inputs, the 5-node PRT, and qtests:
~~~~
INPUT ans1:
TYPE: matrix
TANS: ta1
ANSWERTEST: AlgEquiv
BOXSIZE: 8
STRICTSYNTAX: 1
INSERTSTARS: 0
SYNTAXHINT: 
SYNTAXATTRIBUTE: 0
FORBIDWORDS: 
ALLOWWORDS: 
FORBIDFLOAT: 1
REQUIRELOWESTTERMS: 0
CHECKANSWERTYPE: 0
MUSTVERIFY: 1
SHOWVALIDATION: 1
OPTIONS: 

PRT prt_ans1:
FEEDBACKVARIABLES:
gram: ev(transpose(ans1) . ans1, simp);
spanV: is(rank(addcol(Vm, ans1)) = 3);
orthonormal: is(gram = ident(3)) and spanV;
offsum: sum(sum(if i=j then 0 else gram[i,j]^2, j, 1, 3), i, 1, 3);
orthogonal: is(offsum = 0) and is(product(gram[i,i], i, 1, 3) # 0) and spanV;
col1_ok: is(gram[1,1] = 1) and is(rank(addcol(v1, col(ans1,1))) = 1);
col12_ok: col1_ok and is(gram[2,2] = 1) and is(gram[1,2] = 0) and is(rank(addcol(v1, v2, col(ans1,1), col(ans1,2))) = 2);
NODE 0:
TANS: ta1
TRUESCORE: 1
FALSENEXT: 1
FALSESCORE: 1
NODE 1:
SANS: orthonormal
TANS: true
TRUESCORE: 1
FALSENEXT: 2
FALSESCORE: 1
NODE 2:
SANS: orthogonal
TANS: true
TRUESCORE: 0.5
TRUEFEEDBACK: [[lang code='it']]<p>I tuoi vettori sono ortogonali e generano \(V\), ma non sono normalizzati (ognuno dovrebbe avere lunghezza \(1\)).</p>[[/lang]][[lang code='en']]<p>Your vectors are orthogonal and span \(V\), but they are not normalised (each should have length \(1\)).</p>[[/lang]]
FALSENEXT: 3
NODE 3:
SANS: col12_ok
TANS: true
TRUESCORE: 0.4
TRUEFEEDBACK: [[lang code='it']]<p>Le prime due colonne sono corrette: \(q_1\) e \(q_2\) vanno bene (unitarie, ortogonali, e generano lo stesso spazio di \(v_1,v_2\)), ma la terza colonna non è corretta.</p>[[/lang]][[lang code='en']]<p>The first two columns are correct: \(q_1\) and \(q_2\) are right (unit length, orthogonal, and spanning the same space as \(v_1,v_2\)), but the third column is not correct.</p>[[/lang]]
FALSENEXT: 4
FALSESCORE: 0
NODE 4:
SANS: col1_ok
TANS: true
TRUESCORE: 0.25
TRUEFEEDBACK: [[lang code='it']]<p>Solo la prima colonna è corretta: \(q_1\) va bene, ma le colonne successive no.</p>[[/lang]][[lang code='en']]<p>Only the first column is correct: \(q_1\) is right, but the later columns are not.</p>[[/lang]]
FALSESCORE: 0
FALSEFEEDBACK: [[lang code='it']]<p>Non è una base ortonormale di \(V\): le colonne devono essere ortonormali E generare lo stesso sottospazio \(V\).</p>[[/lang]][[lang code='en']]<p>Not an orthonormal basis of \(V\): the columns must be orthonormal AND span the same subspace \(V\).</p>[[/lang]]

QTEST 1:
DESCRIPTION: The Gram-Schmidt basis - correct
INPUT ans1: ta1
EXPECT prt_ans1: NODE0-T

QTEST 2:
DESCRIPTION: A different orthonormal basis of V (columns permuted) - full marks
INPUT ans1: addcol(col(ta1,2), col(ta1,1), col(ta1,3))
EXPECT prt_ans1: NODE1-T

QTEST 3:
DESCRIPTION: Orthogonal but not normalised - half credit
INPUT ans1: ev(2*ta1, simp)
EXPECT prt_ans1: NODE2-T SCORE=0.5000000 PENALTY=0.1000000

QTEST 4:
DESCRIPTION: Orthonormal frame NOT contained in V, but first two columns correct (q1,q2) - partial credit, span-V regression check
INPUT ans1: bad_frame
EXPECT prt_ans1: NODE3-T SCORE=0.4000000 PENALTY=0.1000000

QTEST 5:
DESCRIPTION: Only the first column (q1) correct - partial credit
INPUT ans1: addcol(q1, enw, q2)
EXPECT prt_ans1: NODE4-T SCORE=0.2500000 PENALTY=0.1000000

QTEST 6:
DESCRIPTION: Wrong from the first column onward - no credit
INPUT ans1: addcol(enw, q2, q1)
EXPECT prt_ans1: NODE4-F
~~~~

Here is the node tree as a PRT editor would draw it, read from the block above:
- **Node 0:** ans1 = ta1. True ends with score 1. False goes to node 1.
- **Node 1:** "orthonormal" is true. True ends with score 1. False goes to node 2.
- **Node 2:** "orthogonal" is true. True ends with score 0.5 and feedback. False goes to node 3.
- **Node 3:** "first two columns correct". True ends with score 0.4. False goes to node 4.
- **Node 4:** "first column correct". True ends with score 0.25. False ends with score 0 and feedback.

(FALSESCORE 1 on nodes 0 and 1 is what the file says. Under STACK's default "=" score mode it is overwritten by the later nodes. UNVERIFIED which score mode applies here: the fields file states none, so the default is assumed.)

#### P4: `linear-algebra/U06.13 - Determine parameter for invertible matrix.fields`

Question text:
~~~~
<p>
[[lang code='it']]
Si consideri la seguente matrice a coefficienti in \( \mathbb{C} \):
[[/lang]]
[[lang code='en']]
Consider the following matrix with coefficients in \( \mathbb{C} \):
[[/lang]]
</p>

<p>\[ A_{\lambda}={@A@} \]</p>

<p><b>a)</b>
[[lang code='it']]Calcolare il determinante di \(A_{\lambda}\).[[/lang]]
[[lang code='en']]Compute the determinant of \(A_{\lambda}\).[[/lang]]
</p>
<p>\( \det(A_{\lambda})=\) [[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>

<p><b>b)</b>
[[lang code='it']]Determinare i valori di \( \lambda\in\mathbb{C} \) per i quali \(A_{\lambda}\) non è invertibile. Fornire la risposta sotto forma di insieme.[[/lang]]
[[lang code='en']]Determine the values of \( \lambda\in\mathbb{C} \) for which \(A_{\lambda}\) is not invertible. Give your answer as a set.[[/lang]]
</p>
<p>
[[lang code='it']]Nota: inserire gli insiemi con le parentesi graffe, ad esempio <code>{1}</code> oppure <code>{1,2}</code>; l'insieme vuoto è <code>{}</code>. Usare <code>sqrt(x)</code> per \( \sqrt{x} \) e <code>i</code> per l'unità immaginaria.[[/lang]]
[[lang code='en']]Note: enter sets with curly braces, e.g. <code>{1}</code> or <code>{1,2}</code>; the empty set is <code>{}</code>. Use <code>sqrt(x)</code> for \( \sqrt{x} \) and <code>i</code> for the imaginary unit.[[/lang]]
</p>
<p>[[input:ans2]] [[validation:ans2]] [[feedback:prt_ans2]]</p>

<p><b>c)</b>
[[lang code='it']]Per quali di questi campi \(K\) la matrice \(A_\lambda\) è invertibile per ogni \( \lambda\in K \)?[[/lang]]
[[lang code='en']]For which of these fields \(K\) is \(A_\lambda\) invertible for every \( \lambda\in K \)?[[/lang]]
</p>
<p>[[input:ans_choices]] [[validation:ans_choices]] [[feedback:prt_choices]]</p>

<p><b>d)</b>
[[lang code='it']]Calcolare \( \det(A_\lambda)\cdot A_\lambda^{-1} \) per i valori di \( \lambda \) per cui \(A_\lambda\) è invertibile.[[/lang]]
[[lang code='en']]Compute \( \det(A_\lambda)\cdot A_\lambda^{-1} \) for those values of \( \lambda \) for which \(A_\lambda\) is invertible.[[/lang]]
</p>
<p>\( \det(A_\lambda)\cdot A_\lambda^{-1}=\) [[input:ans4]] [[validation:ans4]] [[feedback:prt_ans4]]</p>
~~~~

Question variables:
~~~~
/* Four cases distinguish where the two non-invertibility values (the roots of det) live:
   0 = distinct rational roots, 1 = irrational real roots, 2 = complex roots, 3 = no roots. */
case: rand(4);
r: rand(4)+1;
s: rand([2, 3, 5]);
/* a=0 gives det(A_lambda) = -(lambda-p)(lambda-q), whose roots are exactly {p,q}.
   (The imported version used a=2, whose determinant does NOT have roots {p,q} at all.) */
if case = 0 then ( a: 0, p: rand(7) - 3, q: rand_with_prohib(-3, 3, [0, p]) );
if case = 1 then ( a: 0, p: r-sqrt(s), q: r+sqrt(s) );
if case = 2 then ( a: 0, p: r-%i, q: r+%i );
roots: {p, q};
/* a=1 collapses the quadratic to the nonzero constant p^2, so A is invertible for every lambda. */
if case = 3 then ( a: 1, p: rand_with_prohib(-3, 3, [0]), q: -p, roots: {} );
val_lambda: roots;
A: matrix([a*lambda, lambda-p], [lambda-q, lambda]);
det_A: expand(determinant(A));
ta1: det_A;
ta2: val_lambda;
ta_choices: [
  ["Q",    if case >= 1 then true else false, castext("[[lang code='it']]\\(\\mathbb{Q}\\)[[/lang]][[lang code='en']]\\(\\mathbb{Q}\\)[[/lang]]")],
  ["R",    if case >= 2 then true else false, castext("[[lang code='it']]\\(\\mathbb{R}\\)[[/lang]][[lang code='en']]\\(\\mathbb{R}\\)[[/lang]]")],
  ["C",    if case = 3 then true else false,  castext("[[lang code='it']]\\(\\mathbb{C}\\)[[/lang]][[lang code='en']]\\(\\mathbb{C}\\)[[/lang]]")],
  ["none", if case = 0 then true else false,  castext("[[lang code='it']]nessuna delle precedenti[[/lang]][[lang code='en']]none of the above[[/lang]]")]
];
ta4: ratsimp(ev(det_A*invert(A), simp));
~~~~

Inputs and PRTs (qtests omitted; there are 3):
~~~~
INPUT ans1:
TYPE: algebraic
TANS: ta1
ANSWERTEST: AlgEquiv
BOXSIZE: 15

INPUT ans2:
TYPE: algebraic
TANS: ta2
ANSWERTEST: AlgEquiv
BOXSIZE: 20

INPUT ans_choices:
TYPE: checkbox
TANS: ta_choices
ANSWERTEST: AlgEquiv
SHOWVALIDATION: 0

INPUT ans4:
TYPE: matrix
TANS: ta4
ANSWERTEST: AlgEquiv

PRT prt_ans1:
NODE 0:
TANS: ta1

PRT prt_ans2:
FEEDBACKVARIABLES:
s_sols: setify(map(rhs, solve(ans1, lambda)));
NODE 0:
TANS: ta2
FALSENEXT: 1
NODE 1:
TANS: s_sols
TRUESCORE: 0.5
TRUEFEEDBACK: <p>[[lang code='it']]Hai trovato correttamente le radici del tuo determinante, ma il determinante della parte (a) non era corretto.[[/lang]][[lang code='en']]You correctly found the roots of your own determinant, but the determinant in part (a) was not correct.[[/lang]]</p>

PRT prt_choices:
FEEDBACKVARIABLES:
scls: if not setp(ans2) then -1 elseif ans2 = {} then 3 else block([val], val: rat(radcan(first(ans2))), if is(imagpart(val) # 0) then 2 elseif ratnump(val) then 0 else 1);
s_choices: [["Q", is(scls>=1), "Q"], ["R", is(scls>=2), "R"], ["C", is(scls=3), "C"], ["none", is(scls=0), "none"]];
NODE 0:
SANS: ans_choices
TANS: mcq_correct(ta_choices)
FALSENEXT: 1
NODE 1:
SANS: ans_choices
TANS: mcq_correct(s_choices)
TRUESCORE: 0.5
TRUEFEEDBACK: <p>[[lang code='it']]Il tuo insieme di valori di non invertibilità era errato, ma hai classificato correttamente i campi per l'insieme che hai fornito.[[/lang]][[lang code='en']]Your set of non-invertibility values was incorrect, but you classified the fields correctly for the set you gave.[[/lang]]</p>

PRT prt_ans4:
NODE 0:
TANS: ta4
~~~~

#### P5: `on-demand/venn_diagram_randomised_jsxgraph.xml`: "Venn diagram (randomised counts + shaded region) — JSXGraph"

Input `ans1` is numerical, tans `ta`. `prt1` has one node: AlgEquiv. 2 qtests. 5 deployed seeds (1 to 5). English only. Its inline-SVG twin, `venn_diagram_randomised_inline_svg.xml`, draws the same picture without JavaScript.

Question text:
~~~~
<p>In a group of \({@nU@}\) students, \(A\) is the set of students who study Algebra and \(B\) the set of students who study Biology. The Venn diagram shows how many students lie in each region; \(U\) is the whole group.</p>
[[jsxgraph width="420px" height="260px"]]
// Everything random comes from the question variables, injected with STACK's raw-value hash tags.
// Two CASText gotchas: never write a literal hash-tag pair inside a comment (CASText evaluates it),
// and only use // comments here, since STACK rejects slash-star comments anywhere in question text.
var counts = {#[n_a, n_ab, n_b, n_out]#};   // [A only, both, B only, neither]
var shade  = {#shade#};                     // 1 = shaded, same order as counts

var board = JXG.JSXGraph.initBoard(divid, {
    boundingbox: [-4, 2.5, 4, -2.5], axis: false, showNavigation: false,
    showCopyright: false, pan: {enabled: false}, zoom: {enabled: false}});

var fill = {fillColor: '#1f77b4', fillOpacity: 0.35, strokeWidth: 0, highlight: false, fixed: true};
var ring = {strokeColor: '#000000', strokeWidth: 2, fillOpacity: 0, highlight: false, fixed: true};

// The universal set U (a rectangle) and the two circles.
var U  = board.create('polygon', [[-3.8, -2.3], [3.8, -2.3], [3.8, 2.3], [-3.8, 2.3]],
             {fillOpacity: 0, highlight: false, fixed: true,
              borders: {strokeColor: '#000000', strokeWidth: 2, highlight: false},
              vertices: {visible: false}});
var cA = board.create('circle', [[-1, 0], 1.7], ring);
var cB = board.create('circle', [[ 1, 0], 1.7], ring);

// Shade whichever regions Maxima asked for, using JSXGraph's boolean
// operations on closed shapes (available since JSXGraph 1.0; STACK bundles 1.5).
if (shade[0] === 1) { board.create('curvedifference',   [cA, cB], fill); }  // A only
if (shade[1] === 1) { board.create('curveintersection', [cA, cB], fill); }  // A and B
if (shade[2] === 1) { board.create('curvedifference',   [cB, cA], fill); }  // B only
if (shade[3] === 1) {                                                        // neither
    var AB = board.create('curveunion', [cA, cB], {visible: false});
    board.create('curvedifference', [U, AB], fill);
}

// The numbers in each region, and the set labels (plain text: no MathJax needed).
var txt = {fontSize: 18, anchorX: 'middle', anchorY: 'middle', fixed: true, highlight: false};
board.create('text', [-1.9,  0.0, String(counts[0])], txt);
board.create('text', [ 0.0,  0.0, String(counts[1])], txt);
board.create('text', [ 1.9,  0.0, String(counts[2])], txt);
board.create('text', [ 3.2, -1.9, String(counts[3])], txt);
board.create('text', [-2.7,  1.95, 'A'], txt);
board.create('text', [ 2.7,  1.95, 'B'], txt);
board.create('text', [-3.45, 2.0, 'U'], txt);
[[/jsxgraph]]
<p>How many students are in the shaded region, \( {@shade_tex@} \)?</p>
<p>[[input:ans1]] [[validation:ans1]]</p>
~~~~

Question variables:
~~~~
/* The four regions of a two-set Venn diagram, each count randomised separately. */
n_ab:  rand(4) + 2;      /* in A and B      : 2..5 */
n_a:   rand(6) + 3;      /* in A only       : 3..8 */
n_b:   rand(6) + 3;      /* in B only       : 3..8 */
n_out: rand(5) + 1;      /* in neither      : 1..5 */
nU: n_a + n_ab + n_b + n_out;

/* Which region gets shaded: one of five set expressions, each equally likely.
   Every entry is [LaTeX for the expression, shading pattern over [A only, both, B only, neither]]. */
regions: [["A \\cap B",         [0,1,0,0]],
          ["A \\setminus B",    [1,0,0,0]],
          ["(A \\cup B)'",      [0,0,0,1]],
          ["A'",                [0,0,1,1]],
          ["A \\cup B",         [1,1,1,0]]];
k: rand(length(regions)) + 1;
shade_tex: regions[k][1];
shade:     regions[k][2];

/* Teacher's answer: add up the counts of the shaded regions. */
ta: ev(apply("+", shade * [n_a, n_ab, n_b, n_out]), simp);
~~~~

#### P6: `linear-algebra/U3.08 - Ax=0 admits non trivial solutions.fields`

Question text:
~~~~
[[lang code='it']]
<h5>Enunciato:</h5>
<p>
Sia \( A x = 0 \) un sistema lineare omogeneo costituito da \( m \) equazioni in \( n \) incognite, con coefficienti in un campo \( \mathbb{K} \). Dimostrare che, se \( m < n \), allora \( A x = 0 \) ammette almeno una soluzione non banale.
</p>

<p>Fai doppio clic sui blocchi a destra oppure trascinali a sinistra. Disponili nell'ordine corretto per costruire la dimostrazione. <i>Nota</i>: alcuni blocchi potrebbero non essere necessari per la dimostrazione.</p>
[[/lang]]

[[lang code='en']]
<h5>Statement:</h5>
<p>
Let \( A x = 0 \) be a homogeneous linear system consisting of \( m \) equations in \( n \) unknowns, with coefficients in a field \( \mathbb{K} \). Prove that, if \( m < n \), then \( A x = 0 \) has at least one non-trivial solution.
</p>

<p>Double-click on the blocks on the right or drag them to the left. Arrange them in the correct order to construct the proof. <i>Note</i>: some blocks may not be needed for the proof.</p>
[[/lang]]

[[parsons input="ans1"]]
{# parsons_encode(proof_steps) #}
[[/parsons]]

<p style="display:none">[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>

[[lang code='it']]
<h5>Seconda parte:</h5>
<p>
Quale passaggio della dimostrazione smette di essere valido se, invece, fosse \( m \geq n \)?
</p>
[[/lang]]

[[lang code='en']]
<h5>Part two:</h5>
<p>
Which step of the proof stops being valid if instead \( m \geq n \)?
</p>
[[/lang]]

<p>[[input:ans2]] [[validation:ans2]] [[feedback:prt_ans2]]</p>
~~~~

Question variables (183 lines: 11 proof blocks and 4 radio options, every one of them bilingual):
~~~~
stack_include("contribl://prooflib.mac");

proof_steps:[

["block1",
castext("
[[lang code='it']]
Consideriamo la matrice \\(A\\) associata al sistema omogeneo \\(Ax=0\\), con \\(A\\in M_{m,n}(\\mathbb K)\\).
[[/lang]]
[[lang code='en']]
Consider the matrix \\(A\\) associated with the homogeneous system \\(Ax=0\\), with \\(A\\in M_{m,n}(\\mathbb K)\\).
[[/lang]]
")
],

["block2",
castext("
[[lang code='it']]
Riduciamo \\(A\\) a una matrice a scala mediante operazioni elementari sulle righe. Tali operazioni non modificano l'insieme delle soluzioni del sistema.
[[/lang]]
[[lang code='en']]
Reduce \\(A\\) to row echelon form by elementary row operations. These operations do not change the solution set of the system.
[[/lang]]
")
],

["block3",
castext("
[[lang code='it']]
Nella matrice a scala il numero di colonne pivot è uguale al rango della matrice e non può superare il numero di righe. Quindi il numero di colonne pivot è al più \\(m\\).
[[/lang]]
[[lang code='en']]
In the row echelon matrix, the number of pivot columns equals the rank of the matrix and cannot exceed the number of rows. Therefore the number of pivot columns is at most \\(m\\).
[[/lang]]
")
],

["block4",
castext("
[[lang code='it']]
Poiché il sistema ha \\(n\\) incognite, il numero di variabili libere è uguale al numero di colonne non pivot. Esso vale quindi almeno \\(n-m\\).
[[/lang]]
[[lang code='en']]
Since the system has \\(n\\) unknowns, the number of free variables equals the number of non-pivot columns. Hence it is at least \\(n-m\\).
[[/lang]]
")
],

["block5",
castext("
[[lang code='it']]
Dato che \\( m < n \\), si ha \\( n-m > 0 \\). Ne segue che esiste almeno una variabile libera.
[[/lang]]
[[lang code='en']]
Since \\( m < n \\), we have \\( n-m > 0 \\). It follows that there is at least one free variable.
[[/lang]]
")
],

["block6",
castext("
[[lang code='it']]
Assegniamo dei parametri alle variabili libere e scegliamo almeno uno di tali parametri diverso da zero.
[[/lang]]
[[lang code='en']]
Assign parameters to the free variables and choose at least one of these parameters to be non-zero.
[[/lang]]
")
],

["block7",
castext("
[[lang code='it']]
Le variabili pivot risultano allora determinate dalle equazioni della matrice a scala in funzione dei parametri scelti.
[[/lang]]
[[lang code='en']]
The pivot variables are then determined from the equations of the row echelon matrix in terms of the chosen parameters.
[[/lang]]
")
],

["block8",
castext("
[[lang code='it']]
Si ottiene così una soluzione del sistema. Poiché almeno un parametro è stato scelto non nullo, tale soluzione non coincide con il vettore nullo.
[[/lang]]
[[lang code='en']]
In this way we obtain a solution of the system. Since at least one parameter was chosen to be non-zero, this solution is not the zero vector.
[[/lang]]
")
],

["block9",
castext("
[[lang code='it']]
Pertanto il sistema omogeneo \\(Ax=0\\) ammette almeno una soluzione non banale.
[[/lang]]
[[lang code='en']]
Therefore the homogeneous system \\(Ax=0\\) has at least one non-trivial solution.
[[/lang]]
")
],

/* Distrattori */

["block10",
castext("
[[lang code='it']]
Poiché il sistema è omogeneo, il vettore nullo è sempre una soluzione.
[[/lang]]
[[lang code='en']]
Since the system is homogeneous, the zero vector is always a solution.
[[/lang]]
")
],

["block11",
castext("
[[lang code='it']]
Ogni sistema lineare con più incognite che equazioni ha rango uguale a \\(m\\).
[[/lang]]
[[lang code='en']]
Every linear system with more unknowns than equations has rank equal to \\(m\\).
[[/lang]]
")
]

];

ta:proof(
      "block1",
      "block2",
      "block3",
      "block4",
      "block5",
      "block6",
      "block7",
      "block8",
      "block9"
     );

ta1:proof_alternatives(ta);

proof_steps:random_permutation(proof_steps);

/* Part 2: MCQ on which step fails if m >= n. */
ta2:[
  [freevar, true, castext("
[[lang code='it']]
Il passaggio che conclude \\(n-m>0\\) e quindi l'esistenza di una variabile libera.
[[/lang]]
[[lang code='en']]
The step concluding \\(n-m>0\\) and hence that a free variable exists.
[[/lang]]
")],
  [rowreduce, false, castext("
[[lang code='it']]
Il passaggio in cui si riduce \\(A\\) a una matrice a scala mediante operazioni elementari sulle righe.
[[/lang]]
[[lang code='en']]
The step where \\(A\\) is reduced to row echelon form by elementary row operations.
[[/lang]]
")],
  [rankbound, false, castext("
[[lang code='it']]
Il passaggio in cui si osserva che il numero di colonne pivot (il rango) è al più \\(m\\).
[[/lang]]
[[lang code='en']]
The step observing that the number of pivot columns (the rank) is at most \\(m\\).
[[/lang]]
")],
  [pivotdet, false, castext("
[[lang code='it']]
Il passaggio in cui le variabili pivot vengono determinate in funzione dei parametri scelti.
[[/lang]]
[[lang code='en']]
The step where the pivot variables are determined in terms of the chosen parameters.
[[/lang]]
")]
];
ta2:random_permutation(ta2);
~~~~

#### P7: `on-demand/find_subspaces_prt_example.xml`: "Find subspaces (prt example)"

Inputs `ans1` and `ans2` are matrix (3×1), tans `ta1` and `ta2`. `prt1` has 1 node. `prt2` has 3 nodes:
- Node 0 tests `ok`. True goes to node 2. False goes to node 1.
- Node 1 tests `ok_follow`. If false, it scores 0.
- Node 2 tests `ok_follow`. If true, it scores 0. If false, it scores 1.

1 qtest. 2 deployed seeds.

Question text:
~~~~
<p>
Consider the following vector subspace of \( \mathbb{R}^{3} \).
</p>

<p>
Determine \(U\). First write its general vector in terms of \(x\), then write \(U\) as the span of a vector with no variables.
</p>

<p>
\( U=\left\{ {@mat_xyz@}\in\mathbb{R}^{3}\mid {@equ_1@},\; {@equ_2@}\right\} \)
</p>

<div style="display:flex; align-items:center;">
\( U=\Bigg\{ \)
[[input:ans1]][[validation:ans1]]
\( ,\; x\in\mathbb{R}\Bigg\} \)
</div>

[[feedback:prt1]]

<div style="display:flex; align-items:center;">
\( U=\operatorname{Span}\Bigg\{ \)
[[input:ans2]][[validation:ans2]]
\( \Bigg\} \)
</div>

[[feedback:prt2]]
~~~~

Question variables:
~~~~
/* Random positive integer coefficients */
coef_1: rand(5)+1;
coef_2: rand(5)+1;

/* Variables */
mat_xyz: matrix([x],[y],[z]);

/* Subspace U */
equ_1: coef_1*x + coef_2*y + z = 0;
equ_2: x - y = 0;

/* Teacher answers */
ta1: matrix([x],[x],[(-coef_1-coef_2)*x]);
ta2: matrix([1],[1],[-coef_1-coef_2]);
~~~~

---

## Part 2: The STACK-API surface the preview uses

### 2.1 What runs

`stack-api/docker-compose.yml` (the whole file is 19 lines) starts two containers:

- **`maxima`** runs `mathinstitut/goemaxima:2026042200-latest` (lines 2–14).
  - It is locked down: `read_only: true`, `tmpfs /tmp`, `cap_drop: ALL` plus only SETGID/SETUID back.
  - It sets `GOEMAXIMA_QUEUE_LEN: 32`.
  - Its port is not published.
- **`stack`** runs `stackmaths/stackapi:2026042200-latest` (lines 15–19). Port mapping `'3080:80'`. `restart: unless-stopped`.

**There are no CPU or memory limits** and no healthcheck in our compose file. (The image's own healthcheck on the maxima container exists; `docker ps` showed "healthy".)

Read from the running containers (read-only `docker exec`/`inspect`, 2026-10-03):

**Image sizes.** stackapi 442 MB. goemaxima 258 MB.

**goemaxima.** The image env has `GOEMAXIMA_NUSER=32`. Its log at each start says `Maximum number of processes is 32` and `Ready process queue length is 32`. So the ceiling is **32 Maxima processes at once, with 32 kept pre-started**.

**stackapi `config.php`** (`/srv/stack/api/config.php` inside the container):

| Setting | Value | What it means for us |
|---|---|---|
| Maxima address | `$CFG->maximacommandserver = getenv('MAXIMA_URL') ?: 'http://maxima:8080/maxima'` | Overridable by env. |
| `castimeout` | **10** | A per-CAS-call timeout, in seconds (UNVERIFIED that it is seconds, which is STACK's convention). |
| `casresultscache` | `'none'` | No result cache. |
| `parsercacheinputlength` | `0` | "The API has no parser cache". Every request recompiles the question from scratch. |
| `corsorigin` | `'*'` | Any website may call it. |
| `supportedlanguages` | **`'en,de'`** | Only English and German can be selected (see 2.7). |
| `mathsdisplay` | `'api'` | |
| `httpsurl` | MathJax 3.2.2 from jsdelivr | Our vendored scripts use MathJax **v2** (`ui/interactive_preview.py:45-52`). |
| Input defaults | `inputforbidfloat 0`, `inputrequirelowestterms 1`, `inputcheckanswertype 1`, `inputmustverify 1`, `inputshowvalidation 1` | The API's own defaults for omitted input options. These are not Moodle's (see the import-safe rule). |

**Routes** (`/srv/stack/api/public/index.php`, a Slim app):
- POST: `/render`, `/diff`, `/test`, `/grade`, `/validate`, `/download`.
- `OPTIONS /{routes}` for CORS preflight.
- Any other GET path redirects (301) to `sample.php`.

**Static files** served by Apache:
- `/plots/*` is an Alias to `/var/data/api/stack/plots` (`/etc/apache2/sites-available/000-default.conf`).
- `public/cors.php?name=…` serves whitelisted scripts from `corsscripts/` (JSXGraph and STACK-JS), with CORS headers.

### 2.2 Routes, who calls them, and what they carry

| Route | Called by (today) | Request body (JSON) | Reply keys (measured 2026-10-03) |
|---|---|---|---|
| `POST /render` | **Browser:** `send()` in `ui/preview_assets/stackapicalls.js:77-80`. **Python:** `StackApiClient.render` (`agents/stack_api_client.py:344-346`), `ui/technical_info.py:53`, `bank_tools/stackcheck.py:157` | `questionDefinition` (a whole `<quiz>…</quiz>` string), `seed`, `answers` ({}), `renderInputs` (the input-name prefix, e.g. `q1_stackapi_input_`; "" means don't render input HTML), `readOnly` (false). Built in `stackapicalls.js:29-44`. Python sends only `questionDefinition`. | `questionrender` (HTML with `[[input:x]]`, `[[validation:x]]` and `[[feedback:prt]]` placeholders still in it), `questionsamplesolutiontext` (general feedback), `questioninputs` {name → `validationtype`, `samplesolution` {field → value}, `samplesolutionrender`, `configuration` (incl. `options` for MCQ), `render` (input HTML)}, `questionassets` {moodle name → plot file}, `questionseed`, `questionvariants` (deployed seeds), `iframes` (STACK-JS/JSXGraph), `isinteractive`, `questionnote` |
| `POST /validate` | **Browser:** `validate()` (`stackapicalls.js:216-255`), **debounced 1000 ms** after each keystroke (`:159`) | Same as `/render`, plus `inputName`. `answers` holds every current input value. | `validation` (HTML), `iframes` |
| `POST /grade` | **Browser:** `answer()` on Submit (`stackapicalls.js:259-356`). **Python:** `ui/technical_info.py:57-60` (grades the teacher's answers), `bank_tools/stackcheck.py:146` | Same as `/render`, with `answers` filled and `seed` set to the rendered seed (`:354`). **Matrix inputs go one key per cell**, `ans1_sub_<r>_<c>` (`bank_tools/stackcheck.py:110-135`). A `matrix(...)` string returns `isgradable:false` with no message. Every input must be filled. | `isgradable`, `score`, `scores` {prt → 0..1}, `scoreweights` {prt → weight, `total`}, `specificfeedback`, `prts` {prt → feedback HTML}, `gradingassets`, `responsesummary`, `iframes` |
| `POST /test` | **Python only:** `StackApiClient.test` (`agents/stack_api_client.py:348-350`), its re-run-alone pass (`:352-382`, `:606-641`), `bank_tools/stackcheck.py:77` | `questionDefinition` | `name`, `messages`, `isupgradeerror`, `isgeneralfeedback`, `isdeployedseeds`, `israndomvariants`, `istests`, `results` {seed → {`fails`, `messages`, `outcomes` {testcase → {`passed`, `reason`, `inputs` {name → `inputentered`, `inputstatus`, `errors`}, `outcomes` {prt → `score`, `expectedscore`, `penalty`, `expectedpenalty`, `answernote`, `expectedanswernote`, `reason`}}}}} |
| `POST /download` | **Browser:** `download()` (`stackapicalls.js:359-394`), only when a question offers a generated file | Same as `/render`, plus `filename`, `fileid`, `seed` | File body |
| `POST /diff` | **Nobody in this repo** | (YAML diff against the API's defaults; per log 2026-07-04) | n/a |
| `GET /plots/<file>` | **Browser:** `getPlotUrl()` (`stackapicalls.js:540-541`) rewrites plot names in render and grade replies | (none) | Image file |
| `GET /cors.php?name=<script>` | **Browser, inside the sandboxed STACK-JS iframe:** `createIframes()` rewrites `/cors.php?name=` to `apiUrl + /cors.php?name=` (`stackapicalls.js:419-429`). Measured for P5: `jsxgraphcore.min.js`, `jsxgraph.min.css`, `stackjsiframe.min.js`, `stackjsxgraph.min.js` | (none) | JS/CSS |

How the browser preview calls these today:
- The page is one HTML string per question. The draft XML is embedded as JSON (`ui/interactive_preview.py:330-399`, escaping at `:367`) and `__STACK_API_BASE_URL__` is substituted with `StackApiClient().base_url` (`:358-360`, `:543`).
- The browser talks to the API **directly**, cross-origin, using XHR with `Content-Type: application/json` (`interactive_preview.py:26-31`).
- `getQuestionFile()` is overridden so no `question.xml` is fetched (`:381-383`).
- **No timeout** is set on any of these XHRs.
- The **live** preview is a different host page (`:437-557`). It polls a hidden "mailbox" element in the Streamlit parent page every 300 ms (`:520-531`), which needs same-origin access to `window.parent`. It cross-fades the old render out after MathJax finishes, or after an 8 s fallback (`:516`). This is Streamlit-specific; React replaces it with ordinary state.
- **The seed:** `loadQuestionFromFile()` picks a random deployed seed (`stackapicalls.js:467`). That is why the Python side forces exactly one seed into the XML (`with_preview_seed`, `interactive_preview.py:218-252`). It adds `<deployedseed>1</deployedseed>` if there is none (`ensure_deployed_seed`, `agents/stack_api_client.py:119-138`), because the API refuses a random question with no deployed variants (log 2026-07-06).
- **Language:** `with_preview_language` (`interactive_preview.py:288-313`) renames the chosen language's `[[lang]]` codes to `en`, and the real `en` blocks to `hidden-en`. It assumes the API always renders as English (`STACK_API_LANGUAGE = "en"`, `:258`). See 2.7: that assumption depends on the browser.
- **iframes:** STACK-JS widgets (JSXGraph, Parsons) arrive in `iframes` as `[id, html, targetdiv, title, scrolling, evil]` (arity 6, measured). `create_iframe` puts them in a `srcdoc` iframe with `sandbox='allow-scripts allow-downloads'` and **never** allow-same-origin (`ui/preview_assets/stackjsvle.js:610-649`). The parent page talks to them by `postMessage`.

Python-side timeouts:
- `StackApiClient`: **30 s** (`agents/stack_api_client.py:309`, used at `:330`).
- `bank_tools/stackcheck.py`: **120 s** (`:53`).

### 2.3 Error handling, as it really behaves (measured 2026-10-03)

- **A failing question returns HTTP 500**, `Content-Type: application/json`, body `{"message": "Error(s) in question-variables: …"}`, with **no `Access-Control-Allow-Origin` header**.
  - The CORS headers are added by an app middleware. Slim's error middleware is added after it, so it runs outside it and its replies skip the CORS header (`index.php`).
  - So today's browser preview **cannot read the reason**. That's the "third deliberate edit" in `stackapicalls.js:186-201`.
  - Python reads the message fine (`agents/stack_api_client.py:339-342`).
  - A same-origin proxy removes this problem.
- **Unparseable XML returns HTTP 200 and a "Default question"**: `"<p>Default question</p><p>[[input:ans1]] …"`, built from the API's `questiondefaults.yml`. Sending `<quiz>not xml` produced exactly that. **A proxy or the backend must parse the XML first.** Otherwise a broken draft previews as a fake "Default question".
- **PHP empty arrays.** An empty object arrives as `[]`, not `{}` (`agents/stack_api_client.py:61-74`). Every client must treat a list as "no entries".
- **`/test` skips everything on any STACK warning** (a `[[lang]]` question without a matching block, missing alt text, `[[todo]]`). It returns `isupgradeerror: true` and empty `results` (`agents/stack_api_client.py:448-478`). That's why `bank_tools/stackcheck.py:32-45` strips to one language before testing.
  - Its comment cites `agents/stack_api_client.py`'s `single_language_copy()`. **That function does not exist** (grep finds no definition). The comment is stale. Today's fix for the same skip is `explicit_specificfeedback` (`agents/moodle_import_defaults.py:174`), applied at `agents/stack_api_client.py:403`.
- **The `/test` runner can mix test cases up.** A case that fails is re-run alone (`agents/stack_api_client.py:606-641`, U07.10 2026-09-30).

### 2.4 Resource use and concurrency (measured 2026-10-03, Michele's machine)

The machine: Docker Desktop with 20 CPUs and 15.5 GB. The numbers are wall-clock from Python on the same host, so the network cost is close to zero. Script: `scratchpad/webapp/load_probe.py`.

**One request at a time** (median of 3):

| Request | Time |
|---|---|
| `/render` P1 (quadratic) | 63 ms |
| `/render` P5 (JSXGraph) | 72 ms |
| `/render` of the Parsons + multilang question | **1,351 ms** |
| `/validate` P1 | 66 ms |
| `/grade` P1 | 108 ms |
| `/test` P1 | 188 ms |
| `/test` P5 (5 seeds) | 604 ms |

These agree with the logged 0.14–0.47 s per check (log 2026-07-06) and the 225–460 ms browser `/render` (log 2026-09, line 379).

**Bursts of simultaneous requests:**

| Burst | Result |
|---|---|
| P1 `/render`, steady state, 2 trials | ×8: 0.10–0.14 s wall. ×32: 0.23 s. ×64: 0.43–0.46 s. **×128: 0.85–0.89 s** (median 0.41–0.46 s). All HTTP 200. |
| P1 `/render`, one outlier | The first ×32 burst, right after the heavy Parsons render, took 4.0 s (median 3.0 s). It did not happen again in two later trials. UNVERIFIED cause; plausibly the Maxima process pool refilling. |
| Parsons `/render` | ×1: 1.34 s. ×8: 1.68 s. **×32: 5.0 s** (median 3.95 s). **×64: 8.8 s** (median 6.6 s, max 8.7 s). All 200. The work is CPU-bound and queues behind the 32-process ceiling. |
| P5 `/test` (5 seeds) | ×8: 0.80 s. ×32: 2.5 s. |

**Memory:**
- `stack` container: 19.5 MiB idle, **602.6 MiB and 54 PIDs after the bursts**. Apache/PHP workers stay alive.
- `maxima` container: 61–75 MiB with 75–88 PIDs (the pre-started pool).

What follows for a public service. These are my inferences, not decisions:
- A heavy question costs about 1.3 s of CPU per render. Validate fires on every pause in typing. A per-user, per-question **render cache** (key: XML + seed + language) on our server is safe, because a render is deterministic for a given seed. The API has no cache of its own, so ours would carry real weight.
- **The 10 s `castimeout` is the risk under load.** With a 64-deep queue, heavy renders reached 8.7 s. UNVERIFIED whether time spent waiting for a Maxima process counts against the CAS timeout. If it does, overload shows up as errors, not just slowness. Load-test this before launch.
- **Plots pile up.** `/var/data/api/stack/plots` already holds **531 files / 7.5 MB** on this machine. It sits in the container's writable layer: no volume, no cleanup cron (`docker/files/startcron` only renews certificates). A long-running public instance needs a cleanup job, or periodic recreation.

### 2.5 What a server-side proxy must forward (D10)

The browser should talk only to our FastAPI. FastAPI talks to a STACK-API that is not public.

Forward, as JSON POST with the body passed through unchanged:
- **`/render`, `/validate`, `/grade`** (the interactive preview)
- **`/download`** (only if we support question-generated files)
- **`/test`** (our own checks only; the browser never calls it today)

Forward as GET, or serve the bytes ourselves:
- **`/plots/<file>`**: images referenced from rendered HTML.
- **`/cors.php?name=<script>`**: JSXGraph and STACK-JS assets, loaded *from inside a sandboxed `srcdoc` iframe with an opaque origin*. The vendored code builds these URLs from the same `apiUrl` (`stackapicalls.js:13`, `:420-425`, `:540-541`), so pointing `apiUrl` at our proxy path covers XHR, plots and scripts in one go. UNVERIFIED: whether any STACK-JS script inside the iframe also makes `fetch` calls, which would need CORS from the proxy even when the app itself is same-origin.

The proxy must also:
- **Set `Accept-Language` itself. Never pass on the browser's header.** See 2.7.
- **Return the API's 500 `{"message"}` body to our own page.** Same origin fixes today's blind spot.
- **Check that the XML parses before forwarding.** Otherwise a broken draft becomes "Default question".
- **Insert one deployed seed**, as `with_preview_seed` / `ensure_deployed_seed` do today. This is better done on the server than in the browser.
- **Enforce login, a body-size limit and a rate limit.** `questionDefinition` is teacher-written Maxima code, run on our CPU. goemaxima's sandbox (read-only file system, dropped capabilities, `tmpfs`) limits the damage but not CPU use. Without login and a rate limit, a public `/render` is free compute for anyone.
- **Set its own timeout above the 10 s CAS timeout** (Python uses 30 s today), and keep "Stop" independent of it.

### 2.6 Nothing here talks to Moodle

The API's `ApiLanguage::install_language` can download language packs from `packaging.moodle.org`, but only if `supportedlanguages` contains `'*'` (it is `'en,de'` now). That is moodle.org's packaging server, not a user's Moodle, so the "no network call to Moodle" rule is not touched. If a future configuration turns on `'*'`, that outbound call should be a conscious choice, or the packs should be baked into the image.

### 2.7 Quirks that matter for a worldwide product

1. **The API language is not a body parameter.** Sending `lang`/`language` in the body does nothing (`interactive_preview.py:255-257`). The language comes from the HTTP **`Accept-Language`** header (`emulation/Localization.php:31` in the container), matched against `supportedlanguages = 'en,de'` (`emulation/Language.php:180-218`). Anything else falls back to English.
2. **Measured with a two-block question** (`[[lang code='it']]Ciao`, `[[lang code='en']]Hello`), no other blocks:

   | `Accept-Language` sent | Block shown | Validation messages in |
   |---|---|---|
   | none / `en` / `it-IT,…` / `fr` | "Hello" | English |
   | `de` / `de-DE,de;q=0.9,en;q=0.8` | **"Ciao" (the Italian block)** | **German** |

   So today, **a teacher whose browser prefers German sees Italian text** in an it/en question. The language switcher (which assumes the API renders `en`) then shows the wrong language. That's because the browser sends its own `Accept-Language` on every direct XHR. Python's `requests` sends none, so `/test` and the Python-side technical info always run as English.
3. **What this means for the proxy.** It should send a fixed `Accept-Language: en` and keep the code-renaming trick, or switch to native language selection. The native route needs a mounted `config.php` with more `supportedlanguages` and the language packs installed (UNVERIFIED that `[[lang]]` selection then follows it for `it`).
4. **The validation and feedback chrome is also localised by this header** (German above). For a worldwide product, the teacher's interface language and the question's language are two separate settings. The proxy needs both.

### 2.8 Things I could not verify

- Whether the 10 s CAS timeout includes time spent queueing for a Maxima process. This decides whether overload fails or just slows down.
- Whether STACK-JS code inside the sandboxed iframe makes cross-origin `fetch` calls, beyond the `<script>` tags that load from `/cors.php`.
- The exact meaning of `GOEMAXIMA_QUEUE_LEN` beyond what the startup log prints ("Ready process queue length is 32").
- How these reference copies differ from the current bank versions (U4.10, U09.08, U07.x).
- That U09.08's general feedback really renders e1/e2/e3 as bare symbols (I did not render it).
- Concurrency on a production host. All numbers above are from one 20-CPU development machine with both containers on it, client on the same host.
