# my_code: your own code for a check

A check the build runs (listed in `agents/pipeline_steps.py`) can be replaced by
your own version: `my_code/<module>.py`, whose function runs in place of ours.
An assistant's suggested change goes in `my_code/proposed/` and runs only after
you read it and accept it.

IMPORTANT: from the repo this folder is NOT used until `.env` has
`MY_CODE_DIR=<this folder's full path>`. Your code only runs where that is set.
The desktop app sets it for you.

Details: the top of `agents/my_code.py`.
