# my_pipelines: pipelines you make

One folder per pipeline, holding a `pipeline.json`:

    my_pipelines/<name>/pipeline.json

- The easy way: **Make a copy to change** on the Assistants page. By hand:
- Start from a copy of one of ours in `definitions/pipelines/`. `standard` is the default.
- Your pipeline can't take the name of one of ours.
- To use it, set `PIPELINE=<name>` in `.env`.
- A pipeline only picks and sets pieces that exist in the code: agents, blocks
  (`author`, `small_steps`, ...), code tools. It can't add new code.

What each key means: `definitions/pipelines/README.md`.
This README is safe here: only `<folder>/pipeline.json` files are read.
