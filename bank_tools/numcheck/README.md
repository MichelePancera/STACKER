# numcheck

One shared Maxima check for numbers a student types into a cell: is it a
genuine finite real number, and is it exactly zero? Use it whenever a PRT grades
such numbers by a property (non-zero, eigenvector, parallel, rank).
`AUTHORING_RULES.md` 1.6; how to use it: the cheat-sheet
`reference/stack-docs/cheat-sheets/CAS/Genuine_numbers_and_zero.md`.

| File | What it is |
|---|---|
| `numcheck.mac` | The block to paste into a question's variables. The cheat-sheet carries an identical copy (a test keeps them equal). |
| `cases.txt` | The common battery: 134 cases (not-a-number forms, disguised zeros, tricky non-zeros, equalities). |
| `adversarial.txt` | 71 harder cases written to break it. |
| `run_battery.py` | Types every case into a scratch question on the local STACK-API, as a student would, and reports pass/fail. |

    python bank_tools/numcheck/run_battery.py bank_tools/numcheck/numcheck.mac
    python bank_tools/numcheck/run_battery.py bank_tools/numcheck/numcheck.mac --cases bank_tools/numcheck/adversarial.txt

Both must say ALL PASS before a changed block goes anywhere. Why this design
won over two others: `PROJECT_LOG.md`, 2026-10-06.
