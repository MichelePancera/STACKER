"""
Every billed run of the benches and of the test servers is on Haiku, unless Michele named another model for
that run (2026-12-29: one night's measures on Opus and Sonnet cost $16; "fai tutto con Haiku ... solo quando te
lo specifico io usi Sonnet o Opus"). A default can be forgotten, so the code holds the rule: another model is
refused without --dear, and what a bench doesn't name (the Retriever, the students) goes on Haiku too.
"""
HAIKU = "claude-haiku-5-5"


def add_option(parser) -> None:
    parser.add_argument("--dear", action="store_true",
                        help="Michele named the model for this run: allow others than Haiku, and leave each assistant on its own")


def keep(parser, args, models) -> None:
    """Refuse a model that isn't Haiku, and put every assistant on Haiku; nothing with --dear or in a dry run."""
    if args.dear or getattr(args, "dry_run", False):
        return
    others = sorted({m for m in models if m and m not in (HAIKU, "recommended")})
    if others:
        parser.error(f"{', '.join(others)}: every billed run is on Haiku, unless Michele named the model for this one (--dear)")
    from agents.agent_settings import recommend_only
    recommend_only(HAIKU)
