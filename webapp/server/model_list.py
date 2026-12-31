"""The models a person chooses from, as the pages' lists show them: by whose key, with today's price, the earlier ones apart.

choices() -> [{"id", "name", "key", "efforts", "group", "price", "gone"}], in agents/model_registry.py's order (strongest first).
`key`: the .env name of the key it needs. `price`: dollars per million tokens, read and written. `gone`: its provider's own
list no longer has it (agents/live_prices.py).

typical(models) -> what one question usually costs in each way of working, in dollars, on these models: a price for a million
tokens says nothing to a lecturer, and the list of forty of them was the first thing a new user opened (Michele, 2026-12-31).
suggested(keys) -> the two or three choices most people need, before the whole list.
"""
from agents import agent_settings, live_prices, model_registry, pipelines, pricing

GROUPS = {"ANTHROPIC_API_KEY": "Anthropic", "OPENAI_API_KEY": "OpenAI", "XAI_API_KEY": "xAI",
          "OPENROUTER_API_KEY": "OpenRouter: many makers, one key", "DEEPSEEK_API_KEY": "DeepSeek"}
OWN, EARLIER = "On a computer of your own", "Earlier models"
RECOMMENDED = "recommended"

# What one question took, by assistant: (new input, output, cache written, cache read) tokens, the medians of the blind testers'
# runs of 2026-12 on Claude Haiku 5.5 (52 questions made by Quick, 25 by Careful, 3 by Small steps). Another model writes more
# or less than Haiku for the same question, so the figure is an "about".
TYPICAL_TOKENS = {
    "lightning": {"author": (3300, 8900, 0, 14100), "concierge": (0, 1700, 5200, 100800),
                  "breaker": (300, 800, 2100, 2900), "student": (300, 1000, 2100, 2800)},
    "standard": {"docs_finder": (4100, 1500, 0, 15500), "docs_reader": (28900, 12200, 0, 0), "planner": (0, 15600, 36600, 151700),
                 "author": (10300, 14900, 14100, 24200), "breaker": (500, 1400, 3400, 5800), "student": (500, 1900, 3300, 5600)},
    "small_steps": {"plan_drafter": (3400, 1400, 0, 0), "plan_voice": (1600, 300, 0, 0), "plan_router": (1100, 0, 0, 0),
                    "plan_listener": (1400, 400, 0, 0), "form_filler": (2900, 3700, 4700, 2400), "breaker": (300, 700, 3400, 2900),
                    "student": (300, 1000, 3100, 6100), "planner": (0, 4300, 11600, 61700)},
    # Analyze with the AI, for each question looked at: Michele's category of 28 (2026-12-31), its whole cost shared among them.
    "analysis": {"bank_organizer": (143, 45, 19, 0), "gaps_reader": (361, 307, 0, 0), "group_reviewer": (6546, 668, 82, 41),
                 "analysis_reviewer": (6754, 3155, 0, 444), "marking_judge": (1033, 139, 0, 0), "teaching_reader": (704, 329, 35, 0)},
    # Improve, for each question: what looking takes, and what making the changes takes, with its description (14 runs of the testers, 2026-12-29 to 31).
    "improve_look": {"analysis_reviewer": (380, 1600, 0, 830), "marking_judge": (840, 400, 0, 0)},
    "improve": {"author": (1100, 4000, 0, 7000), "description_keeper": (1550, 1100, 0, 0)},
}

# For each key: the model that costs least and still writes good questions, and the strongest one.
_SUGGESTED = {"ANTHROPIC_API_KEY": ("claude-haiku-5-5", "claude-opus-5-6"), "OPENAI_API_KEY": (None, "gpt-6.3-astra"),
              "XAI_API_KEY": (None, "grok-4.7"), "OPENROUTER_API_KEY": ("gpt-6-luna-openrouter", "gpt-6.3-astra-openrouter")}


def choices() -> list:
    listed = []
    for model in model_registry.selectable_ids():
        spec = model_registry.spec(model)
        key = live_prices.key_of(model)
        listed.append({"id": model, "name": spec.display_name, "key": key, "efforts": list(spec.effort_levels),
                       "group": EARLIER if spec.older else GROUPS.get(key, OWN), "price": list(pricing.price_of(model)),
                       "gone": live_prices.gone(model)})
    return listed


def typical(models: dict) -> dict:
    """{way of working: {"usd": dollars for one question, "models": [ids, the one that costs most first]}}, on `models` ({assistant: id}).
    A model a pipeline fixes for itself (Small steps' form filler) is the one it runs on, whatever is chosen."""
    found = {}
    for mode, agents in TYPICAL_TOKENS.items():
        fixed = {name: own["model"] for name, own in pipelines.assistants_of(mode).items() if own.get("model")}
        cost: dict = {}
        for agent, (new, out, written, read) in agents.items():
            model = fixed.get(agent) or models.get(agent)
            if model not in pricing.PRICE_PER_MILLION_TOKENS:
                break
            if pricing.CACHE_STYLE_BY_MODEL[model] != pricing.ANTHROPIC_CACHE_STYLE:
                new, written = new + written, 0
            cost[model] = cost.get(model, 0.0) + pricing.estimate_cost_usd(model, new, out, written, read)
        else:
            found[mode] = {"usd": round(sum(cost.values()), 5), "models": sorted(cost, key=lambda m: -cost[m])}
    return found


def suggested(env) -> list:
    """[{"id", "kind", "typical"}]: the recommended mix, the cheapest and the strongest, for the first key that is set."""
    recommended = {name: choice.model for name, choice in agent_settings.recommended_for_keys(env).items()}
    listed = [{"id": RECOMMENDED, "kind": RECOMMENDED, "typical": typical(recommended)}]
    main = live_prices.key_of(recommended["author"])
    if not (env.get(main) or "").strip():
        return listed
    for kind, model in zip(("cheapest", "strongest"), _SUGGESTED.get(main, ())):
        if model and not live_prices.gone(model):
            listed.append({"id": model, "kind": kind, "typical": typical({name: model for name in recommended})})
    return listed
