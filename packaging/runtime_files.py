"""
What the packaged server needs beside its Python code (docs/desktop_plan.md,
step 4): every folder and file the server and the agents READ from this
project while they run. packaging/build_server.py copies each into the app,
at the same path under PyInstaller's folder, so the code's own
os.path.join(<project folder>, ...) paths find them unchanged.

tests/test_packaging.py reads every such path in the code and fails when one
is neither listed here nor in NOT_BUNDLED: a new folder of prompts or
reference material can't be forgotten in the app.
"""

# Folders and files copied into the app, as paths from the project folder.
RUNTIME_DATA = [
    "definitions",          # the agents' instructions, a folder of parts per agent (agents/definitions.py)
    "reference",            # the agents' reference sheets, examples and docs (agents/reference_loader.py, retriever.py, reference_rules.py)
    "webapp/web/dist",      # the built pages, MathJax included (webapp/server/desktop.py serves them)
    "documentation/docs",   # the app's documentation, which the assistants read (agents/reference_files.py, app_docs.py)
    "documentation/mkdocs.yml",  # its menu, the order the assistants' menu follows (agents/app_docs.py)
    "documentation/site",   # the same, built: the help ? opens under /help/ (webapp/server/app.py)
    # The checks whose code a person may change: their source, shown as "ours" (agents/my_code.py; the bundle
    # itself carries only compiled code). Kept in step with my_code.code_steps() by tests/test_my_code.py.
    "agents/author_scope_check.py", "agents/forbidden_names.py", "agents/call_arity.py",
    "agents/integration_constant.py", "agents/silent_marks.py", "agents/form_only_marks.py",
    "agents/matrix_feedback.py", "agents/answers_too_early.py", "agents/promised_values.py", "agents/answer_forms.py",
]

# Libraries installed on a developer's machine that PyInstaller would pull in
# through other libraries' optional imports, though the server never loads them
# (checked by importing the server and the agents: tests/test_packaging.py).
# Left in, the first build was 1004 MB, 378 MB of it torch.
EXCLUDED_MODULES = [
    "torch", "transformers", "tokenizers", "safetensors", "hf_xet", "faiss",
    "pyarrow", "pandas", "numpy", "scipy", "sklearn", "PIL", "matplotlib",
    "streamlit", "pytest", "_pytest", "IPython", "playwright",
]

# Things the code names under the project folder that the app must NOT carry, and why.
NOT_BUNDLED = {
    ".env": "a developer's settings; the app reads the person's settings.env and turns load_dotenv off (desktop.py)",
    "experiments": "records; the app moves them to the person's folder (webapp/server/log_folder.py)",
    "question_banks.json": "the person's own banks list, in their folder (desktop.py)",
    "bank_tools": "the checker the hook runs is bundled as a module of the server program (packaging/entry.py)",
    "sandbox": ("the Docker image of the variant_lists tool's Python sandbox; installed copies use the hosted STACK "
                "engine and have no Docker, so there the variants are written by hand (agents/python_sandbox.py)"),
    "moodle_exports": "files for Moodle; the app moves them to the person's folder (desktop.py)",
    "my_rules.md": "a developer's own rules; the app keeps the person's in their folder (desktop.py)",
    "moodles.json": "a developer's own Moodles; the app keeps the person's in their folder (desktop.py, MOODLES_FILE)",
    "my_agents": "a developer's own copies of the agents' instructions; the app keeps the person's in their folder (desktop.py)",
    "my_pipelines": "a developer's own pipelines; the app keeps the person's in their folder (desktop.py)",
    "my_checks": "a developer's own copies of the checks' lists; the app keeps the person's in their folder (desktop.py)",
    "my_code": "a developer's own code for checks; the app keeps the person's in their folder (desktop.py)",
    "my_reference": "a developer's own reference pages; the app keeps the person's in their folder (desktop.py)",
    "materials_private": "a developer's private materials; the app keeps the person's in their folder (desktop.py)",
}
