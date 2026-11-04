QUESTIONTEXT:
<p>Differentiate \(f(x) = {@fx@}\) with respect to \(x\).</p>
[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]

QUESTIONVARIABLES:
a: rand_with_prohib(-5, 5, [0]);
b: rand(10)+1;
fx: a*x^2+b*x;
ta1: 2*a*x+b;

GENERALFEEDBACK:
<p>The derivative of \({@fx@}\) is \({@ta1@}\), using the power rule.</p>

QUESTIONNOTE:
\(a={@a@}, b={@b@}\)

INPUT ans1:
TYPE: algebraic
TANS: ta1
FORBIDWORDS: diff

PRT prt_ans1:
NODE 0:
DESCRIPTION: Is the derivative right?
TANS: ta1
TRUESCORE: 1
FALSESCORE: 0
FALSEFEEDBACK: <p>Not quite — differentiate each term separately, and remember the power rule brings the exponent down as a coefficient.</p>

QTEST 1:
DESCRIPTION: A correct answer in another order
INPUT ans1: b+2*a*x

QTEST 2:
DESCRIPTION: The power rule forgotten
INPUT ans1: a*x+b
