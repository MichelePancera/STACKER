"""
A Word document's own equations as LaTeX. Word keeps them apart from the text (OMML, the m: elements), so a sheet of
exercises read by its text alone came out as "Solve  = 0" (2026-12-29). What teachers use is here: fractions, powers and
indices, roots, brackets, sums and integrals, matrices, functions, accents. Anything else keeps the text inside it.

CONTRACT: latex_of(an m:oMath element) -> LaTeX, with no \\( \\) around it.
"""

from xml.etree.ElementTree import Element

M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"

_NARY = {"∑": r"\sum", "∏": r"\prod", "∫": r"\int", "∬": r"\iint", "∮": r"\oint", "⋃": r"\bigcup", "⋂": r"\bigcap"}
_ACCENTS = {"̂": r"\hat", "̃": r"\tilde", "̄": r"\bar", "̅": r"\overline", "⃗": r"\vec", "̇": r"\dot", "̈": r"\ddot"}
_SYMBOLS = {"×": r"\times ", "⋅": r"\cdot ", "·": r"\cdot ", "÷": r"\div ", "±": r"\pm ", "∓": r"\mp ", "≤": r"\le ", "≥": r"\ge ",
            "≠": r"\ne ", "≈": r"\approx ", "≡": r"\equiv ", "∞": r"\infty ", "→": r"\to ", "⇒": r"\Rightarrow ", "⇔": r"\Leftrightarrow ",
            "∈": r"\in ", "∉": r"\notin ", "⊂": r"\subset ", "⊆": r"\subseteq ", "∪": r"\cup ", "∩": r"\cap ", "∅": r"\emptyset ",
            "∀": r"\forall ", "∃": r"\exists ", "∂": r"\partial ", "∇": r"\nabla ", "ℝ": r"\mathbb{R}", "ℕ": r"\mathbb{N}", "ℤ": r"\mathbb{Z}",
            "ℚ": r"\mathbb{Q}", "ℂ": r"\mathbb{C}", "α": r"\alpha ", "β": r"\beta ", "γ": r"\gamma ", "δ": r"\delta ", "ε": r"\varepsilon ",
            "θ": r"\theta ", "λ": r"\lambda ", "μ": r"\mu ", "π": r"\pi ", "ρ": r"\rho ", "σ": r"\sigma ", "τ": r"\tau ", "φ": r"\varphi ",
            "ω": r"\omega ", "Δ": r"\Delta ", "Σ": r"\Sigma ", "Ω": r"\Omega ", "−": "-", "…": r"\ldots ", "⋯": r"\cdots ",
            "{": r"\{", "}": r"\}", "%": r"\%", "\u2061": ""}
_FUNCTIONS = {"sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan", "sinh", "cosh", "tanh", "ln", "log", "exp", "lim", "max", "min", "det"}


def latex_of(node: Element) -> str:
    return "".join(_one(child) for child in node).strip()


def _part(node: Element, name: str) -> str:
    found = node.find(M + name)
    return latex_of(found) if found is not None else ""


def _said(node: Element, properties: str, name: str, usual: str) -> str:
    """A property's m:val, else Word's own default."""
    found = node.find(f"{M}{properties}/{M}{name}")
    return usual if found is None else found.get(M + "val", "")


def _based(text: str) -> str:
    return text if len(text) == 1 or text.startswith("\\left") else f"{{{text}}}"


def _one(node: Element) -> str:
    kind = node.tag.removeprefix(M)
    if kind == "r":
        text = "".join(t.text or "" for t in node.iter(M + "t"))
        if text.strip() in _FUNCTIONS:
            return f"\\{text.strip()} "
        return "".join(_SYMBOLS.get(c, c) for c in text)
    if kind == "f":
        over, under = _part(node, "num"), _part(node, "den")
        return f"\\binom{{{over}}}{{{under}}}" if _said(node, "fPr", "type", "bar") == "noBar" else f"\\frac{{{over}}}{{{under}}}"
    if kind in ("sSup", "sSub", "sSubSup"):
        down = f"_{{{_part(node, 'sub')}}}" if kind != "sSup" else ""
        up = f"^{{{_part(node, 'sup')}}}" if kind != "sSub" else ""
        return _based(_part(node, "e")) + down + up
    if kind == "rad":
        index = _part(node, "deg")
        return f"\\sqrt{f'[{index}]' if index else ''}{{{_part(node, 'e')}}}"
    if kind == "d":
        left, right = _said(node, "dPr", "begChr", "("), _said(node, "dPr", "endChr", ")")
        middle = _said(node, "dPr", "sepChr", "|")
        inside = f" {middle} ".join(latex_of(e) for e in node.findall(M + "e"))
        edge = {"": ".", "{": r"\{", "}": r"\}", "⌊": r"\lfloor", "⌋": r"\rfloor", "‖": r"\|", "⟨": r"\langle", "⟩": r"\rangle"}
        return f"\\left{edge.get(left, left)}{inside}\\right{edge.get(right, right)}"
    if kind == "nary":
        sign = _NARY.get(_said(node, "naryPr", "chr", "∫"), r"\int")
        down, up = _part(node, "sub"), _part(node, "sup")
        return sign + (f"_{{{down}}}" if down else "") + (f"^{{{up}}}" if up else "") + " " + _part(node, "e")
    if kind == "m":
        rows = (" & ".join(latex_of(e) for e in row.findall(M + "e")) for row in node.findall(M + "mr"))
        return r"\begin{matrix}" + r" \\ ".join(rows) + r"\end{matrix}"
    if kind == "eqArr":
        return r"\begin{aligned}" + r" \\ ".join(latex_of(e) for e in node.findall(M + "e")) + r"\end{aligned}"
    if kind == "func":
        return f"{_part(node, 'fName').strip()} {_part(node, 'e')}"
    if kind in ("limLow", "limUpp"):
        return f"{_part(node, 'e').strip()}{'_' if kind == 'limLow' else '^'}{{{_part(node, 'lim')}}}"
    if kind == "acc":
        return f"{_ACCENTS.get(_said(node, 'accPr', 'chr', '̂'), chr(92) + 'hat')}{{{_part(node, 'e')}}}"
    if kind == "bar":
        return f"\\{'overline' if _said(node, 'barPr', 'pos', 'bot') == 'top' else 'underline'}{{{_part(node, 'e')}}}"
    if kind.endswith("Pr"):
        return ""   # how it looks
    return latex_of(node)   # a box, a phantom, a group: what is inside
