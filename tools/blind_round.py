"""
A round of blind testers on the free layer (docs/blind_test_plan.md, Michele 2026-10-31): each
persona gets its own stand-in (its own ports and folder, as webapp/web/e2e/browser_test.py starts
them), all the testers run at once, and the round ends with one summary of their reports.

Nothing is billed: the stand-in's AI is scripted. The testers themselves run as `claude -p` on the
person's Claude login (tools/blind_tester.py).

    python tools/blind_round.py --out C:/Users/ACER/blind-runs/free-1 \\
        tools/blind_personas/p5_stack_expert.md tools/blind_personas/p8_keyboard_only.md
"""

import argparse
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "webapp", "web", "e2e"))
sys.path.insert(0, REPO)

import blind_tester  # noqa: E402


def one(persona: str, index: int, out_root: str, base_port: int, results: dict, files: str) -> None:
    """One persona on its own stand-in: start it, run the tester, stop it whatever happens."""
    import browser_test as bt   # its server helpers read the ports from the environment, so each thread sets its own
    name = os.path.splitext(os.path.basename(persona))[0]
    standin_port, vite_port = base_port + 2 * index, base_port + 2 * index + 1
    folder = bt.own_standin_folder()
    started = time.time()
    processes = []
    try:
        with PORTS:   # start_servers reads the module's ports: one thread at a time
            bt.STANDIN_PORT, bt.VITE_PORT = standin_port, vite_port
            processes = bt.start_servers(folder)
        results[name] = blind_tester.run(persona, f"http://127.0.0.1:{vite_port}", os.path.join(out_root, name), files)
    except BaseException as e:  # noqa: BLE001 - one tester failing doesn't stop the others
        results[name] = {"error": str(e)[:500]}
    finally:
        if processes:
            bt.stop(processes, folder)
        results[name]["minutes"] = round((time.time() - started) / 60, 1)


PORTS = threading.Lock()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("personas", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--base-port", type=int, default=8800, help="tester i gets this + 2i (stand-in) and + 2i + 1 (Vite)")
    ap.add_argument("--files", default="", help="a folder of files the testers have, to attach")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    results: dict = {}
    threads = [threading.Thread(target=one, args=(p, i, a.out, a.base_port, results, a.files)) for i, p in enumerate(a.personas)]
    for t in threads:
        t.start()
        time.sleep(5)   # the Vite servers start one after another, not all at once
    for t in threads:
        t.join()
    with open(os.path.join(a.out, "round.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
