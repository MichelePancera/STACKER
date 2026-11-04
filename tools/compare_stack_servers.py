"""
Compare two STACK-APIs on real questions: by default IDEMS's STACK server
(the desktop app's) against our local one (docs/desktop_plan.md, step 1;
first run 2026-10-08, findings in that plan's "To tell IDEMS").

For each question: /render (its first deployed seed), /validate and /grade
with the render's own sample answers, /test (every deployed seed), and the
plot files the render names. Plot file names are hidden before comparing
(they change on every call). Prints, per question, the times and every
reply field that is missing on one side or differs. No API key, no bank
write: it only reads the files it is given.

    python tools/compare_stack_servers.py <question.xml> ... [--other URL] [--json report.json]
"""
import argparse
import json
import os
import re
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agents.stack_api_client import ensure_deployed_seed, explicit_specificfeedback  # noqa: E402
from webapp.server.preview import StackApiUpstream, StackFailed, StackUnreachable, _stack_body  # noqa: E402

SERVERS = {"local": "http://localhost:3080",
           "idems": "https://stackapi-1-43834256136.europe-west1.run.app"}
PLOT_NAME = re.compile(r"[0-9a-f]{20,}\.(svg|png)")
HEADERS = {"Accept-Language": "en"}


def post(server, route, body):
    start = time.time()
    try:
        r = requests.post(f"{SERVERS[server]}/{route}", json=body, timeout=120, headers=HEADERS)
        try:
            data = r.json()
        except ValueError:
            data = {"_non_json": f"status {r.status_code}: {r.text[:200]}"}
        return r.status_code, data, time.time() - start
    except requests.RequestException as exc:
        return None, {"_error": str(exc)}, time.time() - start


def norm(value):
    """Hide what changes on every call (plot file names)."""
    return json.loads(PLOT_NAME.sub("PLOT", json.dumps(value, sort_keys=True)))


def compare(label, a, b, out):
    """Record each top-level key that is missing on one side or differs."""
    a, b = norm(a), norm(b)
    for key in sorted(set(a) | set(b)):
        if key not in a:
            out.append(f"{label}: only the other returns '{key}'")
        elif key not in b:
            out.append(f"{label}: only local returns '{key}' (local value: {json.dumps(a[key])[:120]})")
        elif a[key] != b[key]:
            out.append(f"{label}: '{key}' differs\n      local: {json.dumps(a[key])[:300]}\n      other: {json.dumps(b[key])[:300]}")


def sample_answers(render_reply):
    """Every input filled with STACK's own sample answer, in /grade's key form."""
    answers = {}
    for name, info in (render_reply.get("questioninputs") or {}).items():
        sample = info.get("samplesolution") or {}
        if isinstance(sample, dict):
            has_cells = any(k.startswith("_sub_") for k in sample)
            for suffix, value in sample.items():
                if suffix == "_val" and has_cells:
                    continue
                answers[name + ("" if suffix in ("", "_val") else suffix)] = value
        else:
            answers[name] = sample
    return answers


def check(path):
    xml = open(path, encoding="utf-8").read()
    seeds = re.findall(r"<deployedseed>\s*(\d+)\s*</deployedseed>", xml)
    seed = int(seeds[0]) if seeds else 1
    diffs, timings = [], {}

    body = _stack_body(xml, seed, None, {})
    replies = {}
    for s in SERVERS:
        status, data, t = post(s, "render", body)
        replies[s] = data
        timings[f"render_{s}"] = round(t, 2)
        if status != 200:
            diffs.append(f"render on {s}: status {status}: {json.dumps(data)[:300]}")
    compare("render", replies["local"], replies["idems"], diffs)

    # validate each input, then grade, with the local render's sample answers
    answers = sample_answers(replies["local"])
    for name in (replies["local"].get("questioninputs") or {}):
        vbody = dict(_stack_body(xml, seed, None, answers), inputName=name)
        v = {s: post(s, "validate", vbody)[1] for s in SERVERS}
        compare(f"validate {name}", v["local"], v["idems"], diffs)
    gbody = _stack_body(xml, seed, None, answers)
    g = {}
    for s in SERVERS:
        status, g[s], t = post(s, "grade", gbody)
        timings[f"grade_{s}"] = round(t, 2)
    compare("grade (sample answers)", g["local"], g["idems"], diffs)

    # plots the render named
    for name in (replies["local"].get("questionassets") or {}):
        for s in SERVERS:
            fname = (replies[s].get("questionassets") or {}).get(name)
            if not fname:
                diffs.append(f"plot {name}: {s} names no file")
                continue
            # STACK 4.13 serves plots at plot.php/, older ones at plots/ (webapp/server/preview.py)
            try:
                StackApiUpstream(SERVERS[s], timeout_seconds=60).plot(fname)
            except (StackFailed, StackUnreachable) as exc:
                diffs.append(f"plot {name} on {s}: {exc}")

    # question tests, every deployed seed
    test_xml = explicit_specificfeedback(ensure_deployed_seed(xml))
    t_replies = {}
    for s in SERVERS:
        status, t_replies[s], t = post(s, "test", {"questionDefinition": test_xml})
        timings[f"test_{s}"] = round(t, 2)
    summary = {}
    for s, data in t_replies.items():
        per = {}
        results = data.get("results") or {}
        if isinstance(results, dict):
            for sd, res in results.items():
                for case, outcome in (res.get("outcomes") or {}).items():
                    per[f"{sd}/{case}"] = outcome.get("passed")
        summary[s] = {"passed_cases": per, "isupgradeerror": data.get("isupgradeerror"),
                      "keys": sorted(data)}
    compare("test summary", summary["local"], summary["idems"], diffs)
    compare("test (full reply)", t_replies["local"], t_replies["idems"], diffs)
    n_cases = len(summary["local"]["passed_cases"])
    n_pass = sum(1 for v in summary["local"]["passed_cases"].values() if v)
    return {"question": os.path.basename(path), "seed": seed, "answers_used": len(answers),
            "tests_local": f"{n_pass}/{n_cases} pass", "timings_s": timings, "diffs": diffs}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compare IDEMS's STACK server (or --other) with the local STACK-API.")
    parser.add_argument("questions", nargs="+", help="question .xml files")
    parser.add_argument("--other", default=SERVERS["idems"], help="the server to compare with the local one")
    parser.add_argument("--local", default=SERVERS["local"])
    parser.add_argument("--json", help="also write the report here")
    args = parser.parse_args()
    SERVERS.update(local=args.local, idems=args.other)
    report = [check(p) for p in args.questions]
    for r in report:
        print(f"\n### {r['question']}  (seed {r['seed']}, {r['answers_used']} answers, local tests {r['tests_local']})")
        print("   times:", r["timings_s"])
        for d in r["diffs"] or ["(no difference)"]:
            print("   -", d)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1)
