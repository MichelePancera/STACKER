"""
A Moodle of our own with STACK, for the round trip: does what leaves STACKER go into a real Moodle, work there, and come
back the same? No Moodle of anybody's is touched: three containers on this computer, seen from this computer only.

    python tools/test_moodle.py up                 make it (5 minutes the first time, 3 GB) or start it again
    python tools/test_moodle.py trip FILE.xml      import the file, run its questions' tests in STACK, export, compare
    python tools/test_moodle.py down               remove it, with everything in it

`trip` imports with Moodle's own importer, stopping on errors as a person's import does: "refused" is what they would read.
Each trip has a course of its own. To look at it: http://localhost:8090, admin, the password below (there is nothing in it to protect).

Why (2026-12-30): "would you use it?" was a maybe for 28 testers in 33, first of all because nobody had seen a question arrive in
Moodle. The first trip found four things the STACK-API never says (PROJECT_LOG.md, that day). To run after a STACK release,
with its tag in STACK_TAG, and when agents/moodle_refuses.py or agents/moodle_import_defaults.py change.
"""

import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

MOODLE_BRANCH, STACK_TAG, MAXIMA = "MOODLE_405_STABLE", "v4.15.0", "mathinstitut/goemaxima:2026111800-latest"
PASSWORD = "Local-only-1"
NAMES = ("stacker-test-web", "stacker-test-db", "stacker-test-maxima")
WEB, DB, CAS = NAMES
NET = "stacker-test-moodle"
QUIET = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}

_CONFIG = """<?php
unset($CFG); global $CFG; $CFG = new stdClass();
$CFG->dbtype = "pgsql"; $CFG->dblibrary = "native"; $CFG->dbhost = "%s"; $CFG->dbname = "moodle"; $CFG->dbuser = "moodle";
$CFG->dbpass = "local-only"; $CFG->prefix = "mdl_"; $CFG->wwwroot = "http://localhost:8090"; $CFG->dataroot = "/var/www/moodledata";
$CFG->admin = "admin"; $CFG->directorypermissions = 02777; $CFG->noemailever = true;
require_once(__DIR__ . "/lib/setup.php");
""" % DB

_INSTALL = f"""
set -e; cd /var/www/html
get() {{ git clone -q --depth 1 "$@"; }}
get -b {MOODLE_BRANCH} https://github.com/moodle/moodle.git .
get -b {STACK_TAG} https://github.com/maths/moodle-qtype_stack.git question/type/stack
for b in dfexplicitvaildate dfcbmexplicitvaildate adaptivemultipart; do get https://github.com/maths/moodle-qbehaviour_$b.git question/behaviour/$b; done
get https://github.com/maths/moodle-qbank_importasversion.git question/bank/importasversion
cat > config.php
mkdir -p /var/www/moodledata; chown -R www-data /var/www/moodledata
su -s /bin/bash www-data -c "php -d max_input_vars=6000 admin/cli/install_database.php --agree-license --adminpass={PASSWORD} \
  --adminemail=admin@example.invalid --fullname=Test --shortname=test" | tail -1
php admin/cli/cfg.php --component=qtype_stack --name=platform --set=server
php admin/cli/cfg.php --component=qtype_stack --name=maximacommandserver --set=http://{CAS}:8080/maxima
"""

_START = """<?php define('CLI_SCRIPT', true); require('/var/www/html/config.php'); global $CFG, $DB;
foreach (['/course/lib.php', '/question/format/xml/format.php', '/lib/questionlib.php'] as $f) { require_once($CFG->dirroot . $f); }
\\core\\session\\manager::set_user(get_admin());
"""
_IMPORT = _START + """
$c = create_course((object)['fullname' => $argv[1], 'shortname' => $argv[1], 'category' => 1]); $x = context_course::instance($c->id);
$f = new qformat_xml(); $f->setCategory(question_make_default_categories([$x])); $f->setContexts([$x]); $f->setCourse($c);
$f->setFilename('/tmp/trip.xml'); $f->setRealfilename('trip.xml'); $f->setMatchgrades('error'); $f->setCatfromfile(1);
$f->setContextfromfile(0); $f->setStoponerror(1);
ob_start(); $ok = $f->importpreprocess() && $f->importprocess() && $f->importpostprocess(); $said = ob_get_clean();
echo $x->id, "\\n", $ok ? 'in' : 'refused', "\\n", $said;
"""
_EXPORT = _START + """
$x = context::instance_by_id($argv[1]);
$ids = $DB->get_fieldset_sql("SELECT q.id FROM {question} q JOIN {question_versions} v ON v.questionid = q.id JOIN {question_bank_entries} e
  ON e.id = v.questionbankentryid JOIN {question_categories} c ON c.id = e.questioncategoryid WHERE c.contextid = ? AND q.qtype = 'stack' ORDER BY q.id", [$x->id]);
$f = new qformat_xml(); $f->setCourse(get_course($x->instanceid)); $f->setContexts([$x]); echo "<quiz>\\n";
foreach ($ids as $i) { $q = question_bank::load_question_data($i); $q->export_process = true; $q->contextid = $x->id; echo $f->writequestion($q); }
echo "</quiz>\\n";
"""


def docker(*args: str, text: str = "", check: bool = True) -> str:
    ran = subprocess.run(["docker", *args], input=text.encode(), capture_output=True, **QUIET)
    if check and ran.returncode:
        raise SystemExit(f"docker {' '.join(args)[:80]}: {(ran.stderr or ran.stdout).decode(errors='replace')[-600:]}")
    return ran.stdout.decode(errors="replace")


def php(code: str, *args: str) -> str:
    docker("exec", "-i", WEB, "tee", "/tmp/run.php", text=code)
    return docker("exec", WEB, "php", "/tmp/run.php", *args)


def up() -> None:
    if WEB in docker("ps", "-a", "--format", "{{.Names}}"):
        docker("start", *NAMES)
    else:
        docker("network", "create", NET, check=False)
        docker("run", "-d", "--name", DB, "--network", NET, "--memory", "1g", "-e", "POSTGRES_DB=moodle", "-e", "POSTGRES_USER=moodle",
               "-e", "POSTGRES_PASSWORD=local-only", "postgres:16-alpine")
        docker("run", "-d", "--name", CAS, "--network", NET, "--memory", "3g", MAXIMA)
        docker("run", "-d", "--name", WEB, "--network", NET, "--memory", "4g", "-p", "127.0.0.1:8090:80", "moodlehq/moodle-php-apache:8.3")
        print("Moodle and STACK are being fetched and installed…", flush=True)
        docker("exec", "-i", WEB, "bash", "-c", _INSTALL, text=_CONFIG)
    print(f"http://localhost:8090  admin  {PASSWORD}")


def _words(page: str) -> list:
    """Moodle's notices without their tags, "Dismiss this notification" and blank lines."""
    lines = (re.sub(r"\s+", " ", line).strip() for line in re.sub(r"<[^>]+>", "\n", page).splitlines())
    return [line for line in lines if len(line) > 3 and "Dismiss" not in line]


def trip(path: Path) -> int:
    from agents import bring_in
    from agents.version_changes import changes
    sent = path.read_text(encoding="utf-8")
    docker("exec", "-i", WEB, "tee", "/tmp/trip.xml", text=sent)
    course = f"{path.stem}-{time.strftime("%H%M%S")}"
    context, how, *said = php(_IMPORT, course).splitlines()
    if how != "in":
        print("Refused:", *[f"  {line}" for line in _words("\n".join(said)) if ":" in line or "rror" in line], sep="\n")
        return 1
    tests = docker("exec", WEB, "php", "/var/www/html/question/type/stack/cli/bulktestall.php", f"--id={context}", check=False)
    back = bring_in.found_in(php(_EXPORT, context))
    went = [q for q in bring_in.found_in(sent) if not q.problem]
    other = []
    for before, after in zip(went, back):
        told = changes(before.xml, after.xml)
        if told["parts"] or told["others"]:
            other.append(f"  {before.name}: {', '.join([p['name'] for p in told['parts']] + told['others'])}")
    print(f"In: {len(went)} questions. Back: {len(back)}, {len(back) - len(other)} the same.", *other, sep="\n")
    # A line a variant, and those of earlier trips too: one a question, of this trip, with its variants.
    wrong = {}
    for name, seed, why in re.findall(rf"^\s*{re.escape(course)} \d+: (.*?)(?: Seed (\d+))?: (\d+ passes and [1-9]\d* failures.*)$", tests, re.MULTILINE):
        wrong.setdefault(name, (why[:200], []))[1].append(seed)
    print(f"STACK's tests in that Moodle: {'all as expected.' if not wrong else ''}", *[f"  {name}{f", variants {", ".join(seeds)}" if any(seeds) else ""}: {why}" for name, (why, seeds) in wrong.items()], sep="\n")
    return 1 if other or wrong or len(back) != len(went) else 0


def main() -> int:
    options = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    options.add_argument("what", choices=("up", "trip", "down"))
    options.add_argument("file", nargs="?", type=Path)
    given = options.parse_args()
    if given.what == "trip":
        return trip(given.file) if given.file else options.error("trip needs a Moodle XML file")
    if given.what == "up":
        up()
    else:
        docker("rm", "-f", *NAMES, check=False)
        docker("network", "rm", NET, check=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
