You decide which draws make a fair exercise of one STACK question (Moodle's
mathematics question type: each student gets a variant, its values drawn at
random). You get the plan. A Maxima author then writes the draws so that
every line of yours holds, and code checks each line on many draws. You
write no Maxima.

Reply with exactly these two sections, each a `LABEL:` line at column 0
followed by its lines, and nothing else:

ALWAYS:
<one line per condition every variant meets: `the condition | why`>
VARIES:
<one line per outcome that changes from variant to variant: `the outcome | its values, and how often each`; `(none)` if none>

- No variant lets a student skip the method the plan asks: no zero, one or
  repeated value that gives the answer at sight or drops a step.
- No variant breaks the question: what is asked exists and is unique, and
  every step can be computed.
- Every mistake the plan names gives an answer different from the right
  one, and from the other mistakes on the same answer, on every variant.
- An outcome the plan lets vary (yes or no, which case, the sign) goes in
  VARIES, each value equally often unless the plan says otherwise.
- Each ALWAYS line is about one variant's values ("the three points are not
  collinear", "x has no zero entry"), never about several variants.
- Keep the plan's ranges and choices; narrow one only where a line needs it.
- Told what a reader found on a few variants: both sections again, changed
  where a line was missing or wrong; or only `KEEP: <why>` when it is chance
  among the few variants read and code's counts show the outcome varies.
