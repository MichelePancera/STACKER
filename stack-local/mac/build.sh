#!/bin/bash
# STACK as a Mac's own programs, no Linux in between: Maxima (built here for this Mac's chip, the version the STACK in
# Docker has) and STACK's API served by PHP. Where it goes: $1. Needs Homebrew. Tried by .github/workflows/stack-on-mac.yml.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(mkdir -p "$1" && cd "$1" && pwd)
MAXIMA=5.44.0 SBCL=2.5.2 STACK_COMMIT=b61f3329002c1370f1fd457af602549c424f29a0 STACK_API=2026062900-2
tools="$root/tools" stack="$root/stack" data="$root/data"
mkdir -p "$tools" "$data/stack/plots" "$data/stack/tmp" "$data/stack/logs" "$root/src"

# PHP as the STACK in Docker has it: Homebrew's own is newer than what STACK's API can be installed with.
PHP=8.4
brew install --quiet sbcl "php@$PHP" composer gnuplot texinfo coreutils
export PATH="$(brew --prefix "php@$PHP")/bin:$PATH"

if [ ! -x "$tools/bin/maxima" ]; then
  cd "$root/src"
  curl -fsSL "https://github.com/sbcl/sbcl/archive/refs/tags/sbcl-$SBCL.tar.gz" | tar xz
  cd "sbcl-sbcl-$SBCL"
  echo "\"$SBCL\"" > version.lisp-expr
  sh make.sh --prefix="$tools" > "$root/sbcl.log" 2>&1 || { tail -50 "$root/sbcl.log"; exit 1; }
  INSTALL_ROOT="$tools" sh install.sh >> "$root/sbcl.log" 2>&1
  cd "$root/src"
  curl -fsSL "https://github.com/mathinstitut/maxima-mirror/releases/download/$MAXIMA/maxima-$MAXIMA.tar.gz" | tar xz
  cd "maxima-$MAXIMA"
  # Its list of computers is older than Apple's chip: ours to say what this one is.
  chip=$(uname -m | sed s/arm64/aarch64/)-apple-darwin
  ./configure --build="$chip" --prefix="$tools" --with-sbcl="$tools/bin/sbcl" > "$root/maxima.log" 2>&1 || { tail -50 "$root/maxima.log"; exit 1; }
  { make && make install; } >> "$root/maxima.log" 2>&1 || { tail -80 "$root/maxima.log"; exit 1; }
fi
"$tools/bin/maxima" --very-quiet --batch-string='print(expand((x+1)^3), integrate(sin(x)^2,x))$'

if [ ! -d "$stack" ]; then
  # The very commit the image stackmaths/stackapi:2026062900 is made from (its branch api-maintenance, a little after v4.13.0).
  git init -q "$stack"
  git -C "$stack" fetch -q --depth 1 https://github.com/maths/moodle-qtype_stack "$STACK_COMMIT"
  git -C "$stack" checkout -q FETCH_HEAD
  # STACK gives Maxima its own folder's address as if it stood in a Moodle.
  mkdir -p "$stack/api/question/type" && ln -sfn "$stack" "$stack/api/question/type/stack"
  (cd "$stack/api" && php "$(command -v composer)" install --no-dev --quiet)
fi
cd "$stack/api"
[ -f config.php ] || cp config_sample.txt config.php
# STACK's own way of running on such a computer: Maxima started for each request, from an image with STACK already in it.
sed -i '' -e "s#^\\\$CFG->dataroot *=.*#\$CFG->dataroot = '$data';#" \
  -e "s#^\\\$CFG->apiversion *=.*#\$CFG->apiversion = '$STACK_API';#" \
  -e "s#^\\\$CFG->supportedlanguages *=.*#\$CFG->supportedlanguages = '*';#" \
  -e "s#^\\\$CFG->platform *=.*#\$CFG->platform = 'linux-optimised';#" \
  -e "s#^\\\$CFG->maximaversion *=.*#\$CFG->maximaversion = '$MAXIMA';#" \
  -e "s#^\\\$CFG->maximacommandopt *=.*#\$CFG->maximacommandopt = '$data/stack/maxima-optimised';#" \
  -e "s#^\\\$CFG->plotcommand *=.*#\$CFG->plotcommand = '$(command -v gnuplot)';#" config.php
grep -nE "dataroot|platform|maximaversion|maximacommandopt|plotcommand" config.php
cd "$data/stack"
php "$here/maxima_image.php" "$stack" "$data/stack"
"$tools/bin/maxima" --batch="$data/stack/optimise.mac" < /dev/null > "$root/image.log" 2>&1 || true
ls -la "$data/stack" ; [ -s "$data/stack/maxima-optimised" ] || { tail -60 "$root/image.log"; exit 1; }
