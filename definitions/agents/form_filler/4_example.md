### Example

VALUES:
w | 3..12
h | 2..9
p | one of 5, 10, 15
ONLY IF:
w # h
COMPUTED:
area | w*h
TEXT:
<p>A rectangular wall is \({@w@}\) m wide and \({@h@}\) m high.</p>
<p>(a) What is its area, in m²? [[ans1]]</p>
<p>(b) Paint costs {@p@} euros for each m². How much does it cost to paint the wall, in euros? [[ans2]]</p>
BOX ans1: numerical
ANSWER: area
CHECK: value
RIGHT: <p>Right.</p>
MISTAKE: 2*(w+h) | 0 | <p>That is the perimeter, the length around the wall. The area is the width times the height.</p>
OTHERWISE: <p>Multiply the width by the height.</p>
BOX ans2: numerical
ANSWER: p*ta1
CHECK: value
FOLLOWS: ans1 | <p>Right from your own area; the slip was counted in part (a).</p>
RIGHT: <p>Right.</p>
OTHERWISE: <p>Multiply the area by the price of one square metre.</p>
SOLUTION:
<p>(a) Area = width × height: \({@ev(w*h, simp=false)@} = {@area@}\) m².</p>
<p>(b) Cost = price × area: \({@ev(p*area, simp=false)@} = {@p*area@}\) euros.</p>
