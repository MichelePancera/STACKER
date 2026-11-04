"""Common test battery for the shared number checks real_number_p / exactly_zero_p / equal_p.

Usage:
  python bank_tools/numcheck/run_battery.py bank_tools/numcheck/numcheck.mac [--cases cases.txt|adversarial.txt] [--modes algebraic,matrix] [-j 8] [-v] [--only SUBSTR]

DEFS.mac is a plain text file of Maxima code defining
    real_number_p(t), exactly_zero_p(t), equal_p(a, b)
It is pasted verbatim into the PRT feedback variables of a scratch STACK question
(simp:true, as in the bank), unless it contains a line  /* @place: qv */  in which
case it goes into the question variables instead.
Optional header lines in DEFS.mac (inside comments, anywhere in the file):
    /* @forbidwords: inf,minf,infinity,und,ind */   -> forbidwords of the input(s)
    /* @options: ... */                             -> <options> of the input(s)
    /* @place: qv */                                -> defs in question variables

Each case is TYPED as a student would, through the local STACK-API /grade:
  algebraic : one algebraic input per number (ans1, and ans2 for equality cases)
  matrix    : one matrix input, 1x1 (or 1x2 for equality cases), like the bank's questions
  literal   : (diagnostic only) the expression written directly in the feedback
              variables, no input at all; forbidwords cannot apply here.

Per case and mode the result is:
  PASS / FAIL                      helper outputs compared with the expectation
  rejected by input                counts as PASS for 'nan' cases (the PRT never sees it),
                                   FAIL for anything else (a correct number refused)
  CRASH                            Maxima error, or a helper returned something that is not
                                   literally true/false: always FAIL
"""
import argparse
import concurrent.futures as cf
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # bank_tools/
from stackcheck import post, strip_lang, with_seed  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
MARK = re.compile(r"BATTERYRES\[(.*?)\]ENDRES", re.S)


def maxima_string_literal(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def input_xml(name, kind, tans, forbid, options):
    return f"""<input>
<name>{name}</name><type>{kind}</type><tans>{tans}</tans><boxsize>20</boxsize>
<strictsyntax>1</strictsyntax><insertstars>0</insertstars><syntaxhint></syntaxhint><syntaxattribute>0</syntaxattribute>
<forbidwords>{forbid}</forbidwords><allowwords></allowwords><forbidfloat>0</forbidfloat>
<requirelowestterms>0</requirelowestterms><checkanswertype>0</checkanswertype>
<mustverify>0</mustverify><showvalidation>0</showvalidation><options>{options}</options>
</input>"""


def build_question(defs, place, mode, is_pair, literal_exprs, forbid, options):
    """Scratch question: helpers + the case value(s) in the feedback variables, one PRT
    node that always takes its true branch and prints the helper outputs with {#...#}."""
    # where the case value(s) come from
    if mode == "algebraic":
        inputs = [input_xml("ans1", "algebraic", "0", forbid, options)]
        get = ["ans1"]
        if is_pair:
            inputs.append(input_xml("ans2", "algebraic", "0", forbid, options))
            get.append("ans2")
        qtext = "".join(f"[[input:{n}]] [[validation:{n}]]" for n in (["ans1", "ans2"] if is_pair else ["ans1"]))
    elif mode == "matrix":
        tans = "matrix([0,0])" if is_pair else "matrix([0])"
        inputs = [input_xml("ans1", "matrix", "zzbat_tm", forbid, options)]
        get = ["ans1[1,1]", "ans1[1,2]"] if is_pair else ["ans1[1,1]"]
        qtext = "[[input:ans1]] [[validation:ans1]]"
    else:  # literal: a dummy input the harness always fills with 0
        inputs = [input_xml("ans1", "algebraic", "0", "", "")]
        get = ["(" + e + ")" for e in literal_exprs]
        qtext = "[[input:ans1]] [[validation:ans1]]"
        tans = None

    # harness variables are all prefixed zzbat_ so they cannot clash with names in the defs
    qv = "zzbat_tm: " + ("matrix([0,0])" if is_pair else "matrix([0])") + ";\n"
    if place == "qv":
        qv = defs + "\n" + qv
    fv = (defs + "\n") if place == "fv" else ""
    fv += "/* ---- battery ---- */\n"
    if is_pair:
        fv += f"zzbat_ca: {get[0]};\nzzbat_cb: {get[1]};\n"
        fv += "zzbat_ra: real_number_p(zzbat_ca);\nzzbat_rb: real_number_p(zzbat_cb);\n"
        fv += "zzbat_eq: if zzbat_ra=true and zzbat_rb=true then equal_p(zzbat_ca, zzbat_cb) else skipped;\n"
        fv += 'zzbat_out: sconcat("ra=", string(zzbat_ra), ";rb=", string(zzbat_rb), ";eq=", string(zzbat_eq), ";seen=", string(zzbat_ca), " , ", string(zzbat_cb));\n'
    else:
        fv += f"zzbat_ca: {get[0]};\n"
        fv += "zzbat_r: real_number_p(zzbat_ca);\n"
        fv += "zzbat_z: if zzbat_r=true then exactly_zero_p(zzbat_ca) else skipped;\n"
        fv += 'zzbat_out: sconcat("r=", string(zzbat_r), ";z=", string(zzbat_z), ";seen=", string(zzbat_ca));\n'

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<quiz><question type="stack">
<name><text>battery</text></name>
<questiontext format="html"><text><![CDATA[<p>{qtext}</p>]]></text></questiontext>
<generalfeedback format="html"><text></text></generalfeedback>
<defaultgrade>1</defaultgrade><penalty>0</penalty><hidden>0</hidden><idnumber></idnumber>
<stackversion><text></text></stackversion>
<questionvariables><text><![CDATA[{qv}]]></text></questionvariables>
<specificfeedback format="html"><text><![CDATA[[[feedback:prt1]]]]></text></specificfeedback>
<questionnote format="moodle_auto_format"><text></text></questionnote>
<questiondescription format="moodle_auto_format"><text></text></questiondescription>
<questionsimplify>1</questionsimplify><assumepositive>0</assumepositive><assumereal>0</assumereal>
<prtcorrect format="html"><text></text></prtcorrect><prtpartiallycorrect format="html"><text></text></prtpartiallycorrect><prtincorrect format="html"><text></text></prtincorrect>
<decimals>.</decimals><scientificnotation>*10</scientificnotation><multiplicationsign>dot</multiplicationsign>
<sqrtsign>1</sqrtsign><complexno>i</complexno><inversetrig>cos-1</inversetrig><logicsymbol>lang</logicsymbol>
<matrixparens>[</matrixparens><variantsselectionseed></variantsselectionseed>
{''.join(inputs)}
<prt><name>prt1</name><value>1</value><autosimplify>1</autosimplify><feedbackstyle>1</feedbackstyle>
<feedbackvariables><text><![CDATA[{fv}]]></text></feedbackvariables>
<node><name>0</name><description></description><answertest>AlgEquiv</answertest><sans>1</sans><tans>1</tans>
<testoptions></testoptions><quiet>0</quiet>
<truescoremode>=</truescoremode><truescore>1</truescore><truepenalty></truepenalty><truenextnode>-1</truenextnode>
<trueanswernote>prt1-1-T</trueanswernote><truefeedback format="html"><text><![CDATA[BATTERYRES[{{#zzbat_out#}}]ENDRES]]></text></truefeedback>
<falsescoremode>=</falsescoremode><falsescore>0</falsescore><falsepenalty></falsepenalty><falsenextnode>-1</falsenextnode>
<falseanswernote>prt1-1-F</falseanswernote><falsefeedback format="html"><text><![CDATA[BATTERYRES[{{#zzbat_out#}}]ENDRES]]></text></falsefeedback>
</node></prt>
</question></quiz>
"""


def load_cases(path):
    cases = []
    for ln, line in enumerate(open(path, encoding="utf-8"), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split(" | ")]
        kind = parts[0]
        if kind in ("nan", "zero", "nonzero") and len(parts) == 2:
            cases.append({"id": len(cases) + 1, "expect": kind, "exprs": [parts[1]]})
        elif kind in ("equal", "nequal") and len(parts) == 3:
            cases.append({"id": len(cases) + 1, "expect": kind, "exprs": [parts[1], parts[2]]})
        else:
            raise SystemExit(f"{path}:{ln}: cannot parse case line: {line}")
    return cases


def answers_for(mode, exprs):
    if mode == "algebraic":
        return {f"ans{i+1}": e for i, e in enumerate(exprs)}
    if mode == "matrix":
        return {f"ans1_sub_0_{j}": e for j, e in enumerate(exprs)}
    return {"ans1": "0"}


def parse_out(s):
    d = {}
    if ";seen=" in s:  # the echoed value may itself contain ';' or '=': keep it whole
        s, d["seen"] = s.split(";seen=", 1)
    for part in s.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            d.setdefault(k.strip(), v.strip())
    return d


def judge(case, out):
    """Return (ok, why) from the parsed helper outputs."""
    e = case["expect"]
    if case["expect"] in ("equal", "nequal"):
        ra, rb, eq = out.get("ra"), out.get("rb"), out.get("eq")
        for k, v in (("real_number_p(a)", ra), ("real_number_p(b)", rb)):
            if v not in ("true", "false"):
                return False, f"CRASH: {k} returned {v!r}, not true/false"
        if ra != "true" or rb != "true":
            return False, f"real_number_p said false on a real number (a:{ra}, b:{rb})"
        if eq not in ("true", "false"):
            return False, f"CRASH: equal_p returned {eq!r}, not true/false"
        want = "true" if e == "equal" else "false"
        return (eq == want), f"equal_p={eq}, expected {want}"
    r, z = out.get("r"), out.get("z")
    if r not in ("true", "false"):
        return False, f"CRASH: real_number_p returned {r!r}, not true/false"
    if e == "nan":
        return (r == "false"), f"real_number_p={r}, expected false"
    if r != "true":
        return False, "real_number_p=false on a real number"
    if z not in ("true", "false"):
        return False, f"CRASH: exactly_zero_p returned {z!r}, not true/false"
    want = "true" if e == "zero" else "false"
    return (z == want), f"exactly_zero_p={z}, expected {want}"


def run_one(case, mode, defs, place, forbid, options):
    is_pair = len(case["exprs"]) == 2
    xml = build_question(defs, place, mode, is_pair, case["exprs"], forbid, options)
    xml = with_seed(strip_lang(xml), 1)
    try:
        res = post("grade", {"questionDefinition": xml, "seed": 1, "answers": answers_for(mode, case["exprs"])})
    except Exception as ex:  # network / timeout
        return {"ok": False, "status": "CRASH", "why": f"API call failed: {ex}", "seen": ""}
    fb = (res.get("prts") or {}).get("prt1") or ""
    m = MARK.search(fb)
    if m:
        raw = re.sub(r"<[^>]+>", "", m.group(1))
        raw = raw.replace("&quot;", '"').replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
        raw = raw.strip()
        if len(raw) >= 2 and raw[0] == raw[-1] == '"':  # {#...#} prints a string with its quotes
            raw = raw[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        out = parse_out(raw)
        ok, why = judge(case, out)
        # a Maxima runtime error inside the feedback variables leaves the variable unassigned
        # (printed as its own name, e.g. z=zzbat_z) and is reported in the response summary
        rt = re.search(r"\[RUNTIME_FV_ERROR\][^|]*\|\s*([^|]*)", res.get("responsesummary") or "")
        if rt:
            why += f"  (Maxima runtime error: {rt.group(1).strip()})"
            if ok:  # passed only by luck of an unassigned variable: not acceptable
                ok, why = False, "CRASH: " + why
        status = "PASS" if ok else ("CRASH" if why.startswith("CRASH") else "FAIL")
        return {"ok": ok, "status": status, "why": why, "seen": out.get("seen", "")}
    if "message" in res:  # the whole scratch question failed to compile: the defs are invalid
        return {"ok": False, "status": "CRASH", "why": "question invalid: " + str(res["message"])[:300], "seen": ""}
    if res.get("isgradable") is False and mode != "literal":  # the input refused the typed answer
        ok = case["expect"] == "nan"
        why = "rejected by the input (PRT never runs)" + ("" if ok else ": a real number was refused")
        return {"ok": ok, "status": "REJECTED" if ok else "FAIL", "why": why, "seen": ""}
    detail = re.sub(r"<[^>]+>", " ", fb).strip() or json.dumps(res)[:300]
    return {"ok": False, "status": "CRASH", "why": "no result printed: " + re.sub(r"\s+", " ", str(detail))[:300], "seen": ""}


def preflight(defs, place, forbid, options):
    """Grade the plain answer 1 once: if the scratch question does not even compile, the defs
    are invalid (STACK refuses some functions, e.g. error()), so stop with the API's message."""
    xml = with_seed(strip_lang(build_question(defs, place, "algebraic", False, ["1"], forbid, options)), 1)
    res = post("grade", {"questionDefinition": xml, "seed": 1, "answers": {"ans1": "1"}})
    if "message" in res:
        raise SystemExit("DEFINITIONS REJECTED BY STACK (nothing was tested): " + str(res["message"]))
    if not MARK.search((res.get("prts") or {}).get("prt1") or ""):
        raise SystemExit("PREFLIGHT FAILED, the answer 1 printed no result: " + json.dumps(res)[:800])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("defs")
    ap.add_argument("--cases", default=os.path.join(HERE, "cases.txt"))
    ap.add_argument("--modes", default="algebraic,matrix")
    ap.add_argument("-j", type=int, default=8)
    ap.add_argument("-v", action="store_true", help="print every case, not only failures")
    ap.add_argument("--only", default=None, help="run only cases whose expression contains this text")
    ap.add_argument("--json", default=None, help="also write all results to this JSON file")
    a = ap.parse_args()

    defs = open(a.defs, encoding="utf-8").read()
    if "]]>" in defs:
        raise SystemExit("definitions contain ']]>' which would break the CDATA block")
    mf = re.search(r"@forbidwords:\s*([^*]*?)\s*\*/", defs)
    mo = re.search(r"@options:\s*([^*]*?)\s*\*/", defs)
    mp = re.search(r"@place:\s*(qv|fv)", defs)
    forbid = mf.group(1) if mf else ""
    options = mo.group(1) if mo else ""
    place = mp.group(1) if mp else "fv"
    modes = [m.strip() for m in a.modes.split(",") if m.strip()]
    cases = load_cases(a.cases)
    if a.only:
        cases = [c for c in cases if any(a.only in e for e in c["exprs"])]

    print(f"defs: {a.defs}  place: {place}  forbidwords: {forbid or '(none)'}  options: {options or '(none)'}")
    print(f"cases: {len(cases)}  modes: {', '.join(modes)}\n")
    preflight(defs, place, forbid, options)

    jobs = {}
    with cf.ThreadPoolExecutor(max_workers=a.j) as ex:
        for c in cases:
            for m in modes:
                jobs[(c["id"], m)] = ex.submit(run_one, c, m, defs, place, forbid, options)
    results = {k: f.result() for k, f in jobs.items()}

    totals = {m: [0, 0] for m in modes}
    all_rows = []
    for c in cases:
        label = " | ".join(c["exprs"])
        for m in modes:
            r = results[(c["id"], m)]
            totals[m][0] += r["ok"]
            totals[m][1] += 1
            all_rows.append({"id": c["id"], "expect": c["expect"], "exprs": c["exprs"], "mode": m, **r})
            if a.v or not r["ok"]:
                seen = f"   [helpers saw: {r['seen']}]" if r["seen"] else ""
                print(f"{r['status']:8} #{c['id']:<3} {m:9} {c['expect']:7} {label:55} {r['why']}{seen}")
    print()
    allpass = True
    for m in modes:
        ok, n = totals[m]
        allpass &= ok == n
        print(f"TOTAL {m:9}: {ok}/{n} passed")
    print("ALL PASS" if allpass else "SOME FAILURES")
    if a.json:
        json.dump(all_rows, open(a.json, "w", encoding="utf-8"), indent=1)
    sys.exit(0 if allpass else 1)


if __name__ == "__main__":
    main()
