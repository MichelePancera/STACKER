"""
Questions in the banks close to one the Guide writes at once (Quick).

WHY. The planned road has always looked for similar questions; Quick never did. Michele asked it for "simplifying
fractions with radicals" and it wrote one from nothing, in almost four minutes, while the open bank held "Simplifying
surds, rationalise denominator" (2026-12-29).

HOW. The same index as the Planner's (agents/similar_questions.py), kept ready by the server, so a look costs no AI and
no wait. Its scores are relative (the best of a bad lot scores 1), so a question counts only when it holds at least
half of the request's own words, and two of them when there are two: for "Vertex of a parabola" one word brought a
question on where a parabola crosses the axis, and the Author wrote that one (T08 on Haiku, 2026-12-29). The Author gets the closest one whole, to start from where it fits; the chat names
what was found. Nothing found, or no index yet: the question is written as before.
"""

from agents.examples_search import _words, goal_words

MOST = 3
LEAST_SHARE = 0.5
FIELDS_LIMIT = 6000  # the closest question's fields, as the Author reads them


def close_to(name: str, bank=None) -> list:
    """The banks' questions (plan library entries) that ask for much the same as `name`, the closest first."""
    from agents.plan_search import search_text
    from agents.similar_questions import default_index
    wanted = set(_words(goal_words(name)))
    index = default_index() if wanted else None
    if index is None:
        return []

    least = max(min(2, len(wanted)), LEAST_SHARE * len(wanted))
    return [entry for entry, _ in index.propose(name, k=3 * MOST)
            if len(wanted & set(_words(f"{entry.title} {search_text(entry)}"))) >= least][:MOST]


def fields_of(entry) -> str:
    """The question itself, as the Author writes one; "" when its file isn't on this computer or is too long to be a start."""
    from agents.human_edit import fields_text_from_xml
    from agents.plan_origin import origin_from_entry, origin_question
    xml = origin_question(origin_from_entry(entry, ""), entry.title)
    fields = fields_text_from_xml(xml) if xml.strip() else ""
    return fields if len(fields) <= FIELDS_LIMIT else ""


def look(name: str, say=None) -> str:
    """What the Author reads of them ("" for none), told in the chat (`say`, the progress log's emit)."""
    try:
        found = close_to(name)
        fields = next(((entry, text) for entry in found for text in [fields_of(entry)] if text), None)
    except Exception:  # noqa: BLE001 - a help, never what stops a question
        return ""
    if not found:
        return ""
    if say:
        from agents.similar_questions import where_from
        say("pipeline", "close_by", f"Looked in the banks: {len(found)} close to it", console=False,
            found=[f"{entry.title} ({where_from(entry).split(' (')[0]})" for entry in found],
            used=fields[0].title if fields else "",
            # For the work panel: what each asks, in its own first words.
            cards=[{"title": entry.title, "where": where_from(entry).split(" (")[0], "asks": entry.description[:240]} for entry in found])
    if not fields:
        return ""
    return (f"A QUESTION IN THE BANKS CLOSE TO THIS ONE, “{fields[0].title}”: it works in STACK. Where it fits the request, start "
            f"from how it draws its values, asks and marks; what the request asks for comes first, and what doesn't fit is left.\n\n{fields[1]}")
