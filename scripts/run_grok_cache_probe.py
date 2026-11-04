"""
Standalone, BILLED probe of xAI's prompt caching on Grok 4.6 — a few cents.

WHY THIS EXISTS (2026-09-03):
xAI's docs say its cache is automatic but PER SERVER, and name two things
that decide whether a request actually hits it: the `x-grok-conv-id` header
(routes a conversation's requests to the same server) and, "for reasoning
models", sending the previous reply's `reasoning_content` back ("omitting it
is the top cause of cache misses"). Neither is documented with numbers, and
the second is only documented for xAI's newer Responses API — whether the
chat-completions endpoint this project speaks accepts the plain
`reasoning_content` it streams back to us is not written anywhere. So this
script measures instead of guessing. It answers four questions, each as one
small "arm" of a few calls:

  A. NO header — does a byte-identical repeat get cache hits by luck alone?
  B. WITH the header — same repeat; the difference vs A is the header's value.
  C. Changed system-prompt TAIL under the same header — does the static part
     of one system message still hit (token-level prefix matching), or is a
     message that differs at all a full miss (message-level matching)? This
     decides whether the Author's per-round reference tail costs the shared
     prefix on Grok, as it never does on Anthropic's two-block layout.
  D. A tool round replayed WITHOUT vs WITH `reasoning_content` on the
     assistant message — does the replay change the hit count, and does the
     endpoint even accept the field?
  E. Two calls through the project's own OpenAICompatibleBackend — the real
     path, confirming the header it now sends produces a cache read.

Arms A–D talk to the OpenAI SDK directly so the measurement is of xAI, not
of this codebase; arm E is the only one through the pipeline's backend.
Nothing here is wired into the pipeline, nothing is committed anywhere, and
the results are written to experiments/grok_cache_probe_<timestamp>.json
plus a printed summary. Cost is computed with agents/pricing.py's own rates.

Run it (costs real money — needs XAI_API_KEY in .env):
    python scripts/run_grok_cache_probe.py
"""

import datetime
import json
import os
import sys
import time
import uuid

from dotenv import load_dotenv

# This script lives in scripts/, one level below the project root: put the
# root on the import path so `from agents ...` works when it's run as
# `python scripts/run_grok_cache_probe.py`.
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from agents import model_registry  # noqa: E402
from agents.pricing import estimate_cost_usd  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

MODEL = "grok-4.6"
SPEC = model_registry.spec(MODEL)
HEADER_NAME = SPEC.cache_affinity_header  # "x-grok-conv-id", from the registry
EFFORT = "low"          # cheapest reasoning; the probe is about caching, not answers
MAX_TOKENS = 4000       # reasoning counts against this; low effort needs far less
PAUSE_SECONDS = 2       # let a just-written cache entry settle before re-reading it

rows = []               # every call's usage, in order — dumped to JSON at the end


def filler(tag: str, sentences: int = 120) -> str:
    """
    A deterministic ~2,400-token block of harmless text, distinct per `tag`,
    so each arm has its own prefix and can't be pre-warmed by another arm.
    Long enough that a hit is unmistakable in the numbers.
    """
    return " ".join(
        f"Fact {i} of corpus {tag}: reference sentence number {i} is deliberately "
        f"unremarkable and exists only to occupy tokens in a stable prefix."
        for i in range(sentences)
    )


def cached_tokens_of(usage) -> int:
    details = getattr(usage, "prompt_tokens_details", None)
    return (getattr(details, "cached_tokens", 0) if details else 0) or 0


def reasoning_of(message) -> str:
    """The reasoning text xAI attaches to a non-streamed message, if any (the SDK keeps unknown fields under model_extra)."""
    text = getattr(message, "reasoning_content", None)
    if text is None and getattr(message, "model_extra", None):
        text = message.model_extra.get("reasoning_content")
    return text or ""


def call(client, label: str, messages: list, headers: dict = None, tools: list = None):
    """One non-streamed call; records prompt/cached/completion tokens and its cost."""
    kwargs = {
        "model": MODEL,
        "messages": messages,
        "max_tokens": MAX_TOKENS,
        "reasoning_effort": EFFORT,
    }
    if tools:
        kwargs["tools"] = tools
    if headers:
        kwargs["extra_headers"] = headers
    started = time.time()
    response = client.chat.completions.create(**kwargs)
    seconds = round(time.time() - started, 1)
    usage = response.usage
    prompt = usage.prompt_tokens or 0
    cached = cached_tokens_of(usage)
    completion = usage.completion_tokens or 0
    cost = estimate_cost_usd(
        MODEL, input_tokens=max(prompt - cached, 0), output_tokens=completion,
        cache_read_input_tokens=cached,
    )
    message = response.choices[0].message
    row = {
        "label": label,
        "prompt_tokens": prompt,
        "cached_tokens": cached,
        "cached_fraction": round(cached / prompt, 3) if prompt else 0.0,
        "completion_tokens": completion,
        "finish_reason": response.choices[0].finish_reason,
        "seconds": seconds,
        "cost_usd": round(cost, 6),
        "reply": (message.content or "")[:80],
        "had_reasoning_content": bool(reasoning_of(message)),
        "tool_calls": [tc.function.name for tc in (message.tool_calls or [])],
    }
    rows.append(row)
    print(
        f"  {label:<26} prompt={prompt:>6}  cached={cached:>6} ({row['cached_fraction']:.0%})"
        f"  completion={completion:>5}  {seconds:>5}s  ${cost:.4f}  reply={row['reply']!r}"
    )
    time.sleep(PAUSE_SECONDS)
    return response


def main() -> None:
    import openai

    api_key = os.environ.get(SPEC.api_key_env)
    if not api_key:
        sys.exit(f"{SPEC.api_key_env} is not set in .env — nothing run, nothing billed.")
    base_url = os.environ.get(SPEC.base_url_env) or SPEC.default_base_url
    client = openai.OpenAI(api_key=api_key, base_url=base_url)
    print(f"Probing {MODEL} at {base_url}, effort={EFFORT}, header={HEADER_NAME!r}\n")

    # --- Arm A: identical repeats, NO affinity header ---------------------
    print("Arm A — three identical calls, no header:")
    system_a = filler("A") + "\n\nAnswer in at most five words."
    messages_a = [{"role": "system", "content": system_a},
                  {"role": "user", "content": "What is corpus A about?"}]
    for i in (1, 2, 3):
        call(client, f"A{i} no-header", messages_a)

    # --- Arm B: identical repeats, WITH the affinity header ---------------
    print("\nArm B — three identical calls, same conversation id in the header:")
    conv_b = uuid.uuid4().hex
    headers_b = {HEADER_NAME: conv_b}
    system_b = filler("B") + "\n\nAnswer in at most five words."
    messages_b = [{"role": "system", "content": system_b},
                  {"role": "user", "content": "What is corpus B about?"}]
    for i in (1, 2, 3):
        call(client, f"B{i} header", messages_b, headers=headers_b)

    # --- Arm C: same prefix, different system-prompt TAIL, same header ---
    print("\nArm C — corpus B's system prompt with a changed tail, same header:")
    system_c = filler("B") + "\n\nAnswer in at most seven words, in Italian."
    messages_c = [{"role": "system", "content": system_c},
                  {"role": "user", "content": "What is corpus B about?"}]
    call(client, "C1 changed-tail", messages_c, headers=headers_b)

    # --- Arm D: a tool round replayed without vs with reasoning_content ---
    print("\nArm D — one tool call, then its round replayed two ways, same header:")
    conv_d = uuid.uuid4().hex
    headers_d = {HEADER_NAME: conv_d}
    tools = [{
        "type": "function",
        "function": {
            "name": "get_secret_number",
            "description": "Returns today's secret number. Call it whenever asked for the secret number.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    }]
    system_d = filler("D") + "\n\nYou have one tool. Use it when the user asks for the secret number."
    base_d = [{"role": "system", "content": system_d},
              {"role": "user", "content": "Call get_secret_number, then reply with the number only."}]
    first = call(client, "D1 tool-call", base_d, headers=headers_d, tools=tools)
    first_message = first.choices[0].message
    if not first_message.tool_calls:
        print("  (the model answered without calling the tool — arm D cannot be measured this run)")
        arm_d = {"skipped": "no tool call on D1"}
    else:
        tool_call = first_message.tool_calls[0]
        reasoning = reasoning_of(first_message)
        print(f"  D1 returned reasoning_content of {len(reasoning)} characters")
        assistant_plain = {
            "role": "assistant",
            "content": first_message.content or None,
            "tool_calls": [{
                "id": tool_call.id, "type": "function",
                "function": {"name": tool_call.function.name, "arguments": tool_call.function.arguments},
            }],
        }
        tool_result = {"role": "tool", "tool_call_id": tool_call.id, "content": "42"}
        arm_d = {"reasoning_chars": len(reasoning)}
        call(client, "D2 replay no-reasoning", base_d + [assistant_plain, tool_result],
             headers=headers_d, tools=tools)
        assistant_with_reasoning = dict(assistant_plain, reasoning_content=reasoning)
        try:
            call(client, "D3 replay with-reasoning", base_d + [assistant_with_reasoning, tool_result],
                 headers=headers_d, tools=tools)
            arm_d["reasoning_content_accepted"] = True
        except openai.BadRequestError as error:
            arm_d["reasoning_content_accepted"] = False
            arm_d["error"] = str(error)[:300]
            print(f"  D3 REJECTED by the API: {str(error)[:300]}")

    # --- Arm E: the project's own backend, twice ---------------------------
    print("\nArm E — two calls through OpenAICompatibleBackend (the real path, streamed):")
    from agents.openai_backend import OpenAICompatibleBackend
    backend = OpenAICompatibleBackend(model=MODEL, effort=EFFORT)
    system_e = filler("E") + "\n\nAnswer in at most five words."
    for i in (1, 2):
        response = backend.generate(system_prompt=system_e, user_message="What is corpus E about?",
                                    agent_label="probe")
        cost = estimate_cost_usd(
            MODEL, input_tokens=response.input_tokens, output_tokens=response.output_tokens,
            cache_read_input_tokens=response.cache_read_input_tokens,
        )
        row = {
            "label": f"E{i} backend",
            "prompt_tokens": response.input_tokens + response.cache_read_input_tokens,
            "cached_tokens": response.cache_read_input_tokens,
            "completion_tokens": response.output_tokens,
            "cost_usd": round(cost, 6),
            "reply": response.text[:80],
            "conversation_id": backend.conversation_id,
        }
        rows.append(row)
        print(f"  {row['label']:<26} prompt={row['prompt_tokens']:>6}  cached={row['cached_tokens']:>6}"
              f"  completion={row['completion_tokens']:>5}  ${cost:.4f}")
        time.sleep(PAUSE_SECONDS)

    # --- Summary -----------------------------------------------------------
    total = sum(r["cost_usd"] for r in rows)
    print(f"\nTotal: {len(rows)} calls, ${total:.4f}")
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = os.path.join(PROJECT_ROOT, "experiments", f"grok_cache_probe_{stamp}.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({
            "model": MODEL, "effort": EFFORT, "header": HEADER_NAME, "base_url": base_url,
            "arm_d": arm_d, "rows": rows, "total_cost_usd": round(total, 6),
        }, f, indent=2)
    print(f"Written: {out_path}")


if __name__ == "__main__":
    main()
