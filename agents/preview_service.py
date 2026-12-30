"""
The preview helpers the dev UI and the web app's server share: which seeds
a question deploys, its title, and the XML exactly as the preview renders
it (one forced random variant, one language of a multilingual question).
Pure functions over the XML, no Streamlit; moved out of
ui/interactive_preview.py for the web app's phase 0 (plan §0, 2026-10-07),
which keeps the HTML page builders.

A preview-only concern throughout: the STACK-API check and the Moodle
export keep seeing the question's real seeds and language codes.
"""

import re
from xml.etree import ElementTree

from agents.stack_api_client import ensure_deployed_seed


_DEPLOYED_SEED_TAG = re.compile(r"\s*<deployedseed>\s*(\d+)\s*</deployedseed>", re.IGNORECASE)


def deployed_seeds(xml: str) -> list:
    """
    The random seeds this question actually deploys, in document order —
    empty if it deploys none (which is the norm here: Author isn't asked to
    choose seeds, see agents/stack_api_client.py's ensure_deployed_seed).
    """
    return [int(seed) for seed in _DEPLOYED_SEED_TAG.findall(xml)]


def question_title(xml: str) -> str:
    """
    The question's name (its <name><text>), shown as the title above the
    preview (Michele, 2026-09-30) — "" when it has none or the XML doesn't
    parse. Same direct-child rule as agents/question_model.py's question_identity.
    """
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError:
        return ""
    question = root if root.tag == "question" else root.find("question")
    name_el = question.find("name/text") if question is not None else None
    return "".join(name_el.itertext()).strip() if name_el is not None else ""


def with_preview_seed(xml: str, seed: int) -> str:
    """
    The same question, deploying exactly one seed — `seed` — so the browser
    renders that specific random variant and no other.

    WHY THIS EXISTS (confirmed real, 2026-07-16): the vendored
    stackapicalls.js picks a seed with
    `seeds[Math.floor(Math.random()*seeds.length)]` — random, but only ever
    from the seeds present in the XML. ensure_deployed_seed() adds exactly
    ONE (`1`) when a question has none of its own, and 9 of the 10
    questions in the bank are randomized yet deploy none — so that random
    pick was always a pick from a list of one, and every preview of those
    questions showed variant 1, forever. Michele spotted it ("i think i
    either see the same seed in each subsequent preview"). The whole point
    of a STACK question is that it randomizes; the preview could never show
    that.

    Forcing a single seed rather than injecting several keeps WHICH variant
    is on screen deterministic and nameable, so the caller can offer "show
    me another one" and say which one you're looking at — injecting a list
    and letting the JS randomize would just replace "always variant 1" with
    "some variant, no idea which, changing under you on every rerun", which
    is worse for comparing two drafts of the same question.

    A preview-only concern, deliberately kept out of
    agents/stack_api_client.py: what the validator checks and what a human
    is looking at are different questions, and the check path must keep
    seeing the question's own real deployed seeds.
    """
    without_seeds = _DEPLOYED_SEED_TAG.sub("", xml)
    if "</question>" not in without_seeds:
        return without_seeds
    return without_seeds.replace(
        "</question>", f"<deployedseed>{seed}</deployedseed></question>", 1,
    )


# The language STACK-API renders [[lang]] blocks in when it isn't told one. A newer API (2026-06) takes `lang` and then
# says its own words in it too ("Votre dernière réponse…"); an older one ignores it, so the blocks are renamed as well.
STACK_API_LANGUAGE = "en"

# Opening tag of a Moodle/STACK multilang block: [[lang code='it']] or
# [[lang code="en,other"]]. Group 1 is everything up to the codes, group 2
# the comma-separated codes themselves.
_LANG_BLOCK_OPENING = re.compile(r"(\[\[\s*lang\s+code\s*=\s*['\"])([^'\"]*)", re.IGNORECASE)

# 'other' is not a language — it's the fallback block shown when no block
# matches the reader's language — so it's never offered as a choice.
_FALLBACK_CODE = "other"

# What the API's own language gets renamed to while another one is being
# previewed: any code no reader could have, so its blocks stop matching.
_HIDDEN_CODE_PREFIX = "hidden-"


def question_languages(xml: str) -> list:
    """
    The languages a multilingual question is written in, in order of first
    appearance — empty for a question with no [[lang]] blocks at all.
    """
    languages = []
    for match in _LANG_BLOCK_OPENING.finditer(xml):
        for code in match.group(2).split(","):
            code = code.strip().lower()
            if code and code != _FALLBACK_CODE and code not in languages:
                languages.append(code)
    return languages


def with_preview_language(xml: str, language: str) -> str:
    """
    The same question, rendered by STACK-API as a reader whose language is
    `language` would see it.

    HOW: the API is asked for that language and may render as an English-language
    reader all the same (see STACK_API_LANGUAGE), so the chosen language's codes
    get 'en' beside them and the real 'en' ones become a code nobody has. Renaming the codes, rather
    than cutting out the other languages' text here, leaves STACK's own
    [[lang]] logic in charge of what shows — including when an 'other'
    fallback block kicks in — so the preview can't drift from what Moodle
    would really display.

    A preview-only concern, like with_preview_seed(): the validator and the
    Moodle export keep seeing the question's real codes.
    """
    language = language.strip().lower()
    if language == STACK_API_LANGUAGE:
        return xml
    renamed = {language: f"{language},{STACK_API_LANGUAGE}", STACK_API_LANGUAGE: _HIDDEN_CODE_PREFIX + STACK_API_LANGUAGE}

    def rename(match):
        codes = [code.strip() for code in match.group(2).split(",")]
        return match.group(1) + ",".join(renamed.get(code.lower(), code) for code in codes)

    return _LANG_BLOCK_OPENING.sub(rename, xml)


# Words every text has some of, and most of them in one language only.
_COMMON = {
    "en": "the is of and to find with your what which are for that this from answer",
    "it": "la il di che della dei gli sono con una per trova calcola quale delle nel risposta è",
    "fr": "la de le les des est une du dans pour vous avec sur quelle trouvez calculez réponse et",
    "de": "der die das und ist sie eine den von mit für welche berechnen bestimmen antwort im",
    "es": "la de el los las del una es con por para calcula halla cuál respuesta su que y",
    "pt": "de os um uma do da em não com para calcule encontre qual resposta são que e",
}
_QUESTION_TEXT = re.compile(r"<questiontext\b[^>]*>\s*<text>(.*?)</text>", re.S)


def written_in(xml: str) -> str:
    """
    The language a question's own text is most likely in: "it" for "Trova la derivata di…". STACK's words around it
    ("Your last answer was interpreted…") are asked for in the same one, as a student of that course reads them in
    Moodle. English when nothing stands out.
    """
    found = _QUESTION_TEXT.search(xml)
    text = re.sub(r"\\\(.*?\\\)|\\\[.*?\\\]|\{[@#].*?[@#]\}|\[\[.*?\]\]|&\w+;|<[^>]+>", " ", found.group(1) if found else "", flags=re.S)
    words = re.findall(r"[^\W\d_]+", text.lower())
    counts = {code: sum(word in common.split() for word in words) for code, common in _COMMON.items()}
    best = max(counts, key=lambda code: counts[code])
    return best if counts[best] >= 2 and counts[best] > max(n for code, n in counts.items() if code != best) else STACK_API_LANGUAGE


def prepared_preview_xml(xml: str, seed: int = None, language: str = None) -> str:
    """
    The XML exactly as the preview renders it: `seed` forces one random
    variant (see with_preview_seed) — None keeps what the question deploys,
    adding the default single seed if it deploys nothing — and `language`
    picks the language of a multilingual question (see with_preview_language).
    """
    xml = with_preview_seed(xml, seed) if seed is not None else ensure_deployed_seed(xml)
    if language is not None:
        xml = with_preview_language(xml, language)
    return xml
