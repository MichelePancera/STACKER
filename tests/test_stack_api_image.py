"""
The local STACK-API is STACK's own image plus our compiled-question cache
(stack-api/Dockerfile, stack-api/compiled_cache/; PROJECT_LOG.md, 2026-11-02).
These read the files only: no Docker. That the cache really answers the same
as STACK without it was checked against the real servers, with
tools/compare_stack_servers.py (the log, that day).
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STACK_API = os.path.join(ROOT, "stack-api")


def _read(*parts):
    with open(os.path.join(STACK_API, *parts), encoding="utf-8") as handle:
        return handle.read()


def test_the_local_stack_api_is_built_with_the_compiled_question_cache():
    compose = _read("docker-compose.yml")
    dockerfile = _read("Dockerfile")
    assert re.search(r"^\s+build:\s*$", compose, re.MULTILINE), "the stack service is built from stack-api/Dockerfile"
    assert "FROM ${STACK_API_IMAGE}" in dockerfile
    assert "php /tmp/compiled_cache/install.php" in dockerfile
    assert "class StackCompiledCache" in _read("compiled_cache", "StackCompiledCache.php")
    assert r"StackCompiledCache::attach(\$question, \$xml);" in _read("compiled_cache", "install.php")


def test_stack_and_maxima_are_the_same_build_and_our_image_names_it():
    compose = _read("docker-compose.yml")
    stack_tag = re.search(r"STACK_API_IMAGE:\s*stackmaths/stackapi:(\S+)", compose).group(1)
    maxima_tag = re.search(r"image:\s*mathinstitut/goemaxima:(\S+)", compose).group(1)
    our_image = re.search(r"image:\s*stack-agents/stackapi:(\S+)", compose).group(1)
    assert stack_tag == maxima_tag
    assert our_image.startswith(stack_tag.split("-")[0])


def test_a_new_stack_version_that_moved_the_loader_fails_the_build():
    # install.php must stop the build rather than run without the cache, or with the call misplaced.
    install = _read("compiled_cache", "install.php")
    assert "substr_count($code, $anchor) !== 1" in install
    assert "exit(1);" in install


def test_what_linux_and_macs_run_has_their_line_ends_whatever_the_checkout():
    # Built from a Windows checkout, a start.sh with Windows' line ends gives a STACK that never starts (2026-12-31).
    for folder in ("stack-local", os.path.join("stack-local", "mac"), os.path.join("stack-api", "compiled_cache")):
        for name in os.listdir(os.path.join(ROOT, folder)):
            path = os.path.join(ROOT, folder, name)
            if os.path.isfile(path):
                with open(path, "rb") as f:
                    assert b"\r\n" not in f.read(), path


def test_the_stack_on_windows_never_answers_without_its_maxima():
    # The app killed, Maxima went and Apache stayed: it answered, and could work out nothing (2026-12-31).
    with open(os.path.join(ROOT, "stack-local", "start.sh"), encoding="utf-8") as f:
        start = f.read()
    assert "exec apache2" not in start and "kill $maxima $web" in start.split("done")[-1]
