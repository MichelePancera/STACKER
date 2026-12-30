"""The models a person chooses from, as the pages' lists show them: by whose key, with their price, the earlier ones apart.

choices() -> [{"id", "name", "key", "efforts", "group", "price"}], in agents/model_registry.py's order (strongest first).
`key`: the .env name of the key it needs. `price`: dollars per million tokens, read and written.
"""
from agents import model_registry, pricing

GROUPS = {"ANTHROPIC_API_KEY": "Anthropic", "OPENAI_API_KEY": "OpenAI", "XAI_API_KEY": "xAI",
          "OPENROUTER_API_KEY": "OpenRouter: many makers, one key", "DEEPSEEK_API_KEY": "DeepSeek"}
OWN, EARLIER = "On a computer of your own", "Earlier models"


def choices() -> list:
    listed = []
    for model in model_registry.selectable_ids():
        spec = model_registry.spec(model)
        key = spec.api_key_env or "ANTHROPIC_API_KEY"
        listed.append({"id": model, "name": spec.display_name, "key": key, "efforts": list(spec.effort_levels),
                       "group": EARLIER if spec.older else GROUPS.get(key, OWN), "price": list(pricing.PRICE_PER_MILLION_TOKENS[model])})
    return listed
