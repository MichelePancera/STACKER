#!/bin/bash
# STACK as a Mac's own programs, in one folder that needs nothing else on the computer: no Linux, no Homebrew.
#   bash build.sh WORK_FOLDER      makes WORK_FOLDER/stack-mac.tar.gz
# What is in it: Maxima (built here for Apple's chip, the version the STACK in Docker has) saved with STACK already loaded; PHP
# and gnuplot as one file each; STACK's API. It is built where it will stand on every Mac, HOME_OF_IT, since Maxima and STACK write
# their own address in what they save. Needs Homebrew, only here. Run by .github/workflows/stack-on-mac.yml.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$(mkdir -p "$1" && cd "$1" && pwd)
root=/Users/Shared/STACKER/stack                    # HOME in agents/local_stack.py
MAXIMA=5.44.0 SBCL=2.5.2 GNUPLOT=6.0.2 PHP=8.4 SPC=3.0.1
STACK_COMMIT=b61f3329002c1370f1fd457af602549c424f29a0 STACK_API=2026062900-2
export MACOSX_DEPLOYMENT_TARGET=13.0                # what it is built on is newer than what people have
mkdir -p "$root/bin" "$work/src" "$work/bin"

sbcl="$work/bin/sbcl"   # what Maxima runs on: its script names it, so it is kept with it
have_maxima() { [ -x "$work/maxima/bin/maxima" ] && [ -x "$sbcl/bin/sbcl" ]; }
if ! have_maxima; then
  brew install --quiet sbcl texinfo
  cd "$work/src"
  curl -fsSL "https://github.com/sbcl/sbcl/archive/refs/tags/sbcl-$SBCL.tar.gz" | tar xz
  cd "sbcl-sbcl-$SBCL"
  echo "\"$SBCL\"" > version.lisp-expr
  sh make.sh --prefix="$sbcl" > "$work/sbcl.log" 2>&1 || { tail -50 "$work/sbcl.log"; exit 1; }
  INSTALL_ROOT="$sbcl" sh install.sh >> "$work/sbcl.log" 2>&1
  cd "$work/src"
  curl -fsSL "https://github.com/mathinstitut/maxima-mirror/releases/download/$MAXIMA/maxima-$MAXIMA.tar.gz" | tar xz
  cd "maxima-$MAXIMA"
  # Its list of computers is older than Apple's chip: ours to say what this one is.
  chip=$(uname -m | sed s/arm64/aarch64/)-apple-darwin
  ./configure --build="$chip" --prefix="$root/maxima" --with-sbcl="$sbcl/bin/sbcl" > "$work/maxima.log" 2>&1 || { tail -50 "$work/maxima.log"; exit 1; }
  { make && make install; } >> "$work/maxima.log" 2>&1 || { tail -80 "$work/maxima.log"; exit 1; }
  rm -rf "$work/maxima" && cp -R "$root/maxima" "$work/maxima"   # kept between runs (the workflow's cache)
fi

if [ ! -x "$work/bin/gnuplot" ]; then
  cd "$work/src"
  curl -fsSL "https://downloads.sourceforge.net/project/gnuplot/gnuplot/$GNUPLOT/gnuplot-$GNUPLOT.tar.gz" | tar xz
  cd "gnuplot-$GNUPLOT"
  # Only what draws SVG, which is all STACK asks: Homebrew's comes with 250 MB of windows and fonts.
  PKG_CONFIG=false ./configure --with-qt=no --without-cairo --without-lua --without-gd --without-latex --without-libcerf --without-x \
    --with-readline=builtin --disable-wxwidgets --without-aquaterm > "$work/gnuplot.log" 2>&1 || { tail -50 "$work/gnuplot.log"; exit 1; }
  make -C src -j4 gnuplot >> "$work/gnuplot.log" 2>&1 || { tail -50 "$work/gnuplot.log"; exit 1; }
  cp src/gnuplot "$work/bin/"
fi

# intl: STACK asks it which language to answer in, at every question. Without it no question worked (2026-12-31).
if ! "$work/bin/php" -n -m 2>/dev/null | grep -x intl > /dev/null; then
  brew install --quiet pkgconf autoconf automake libtool cmake re2c bison   # else it fetches some itself, and that failed
  rm -rf "$work/src/php" && mkdir -p "$work/src/php" && cd "$work/src/php"
  curl -fsSL -o spc "https://dl.static-php.dev/v3/spc-bin/$SPC/spc-macos-aarch64" && chmod +x spc
  cat > craft.yml <<YML
php-version: $PHP
extensions: "ctype,curl,dom,fileinfo,filter,iconv,intl,mbstring,mbregex,opcache,openssl,phar,session,simplexml,tokenizer,xml,xmlreader,xmlwriter,zip,zlib"
sapi:
  - cli
YML
  { ./spc doctor --auto-fix -vv && ./spc craft -vv; } > "$work/php.log" 2>&1 || { tail -80 "$work/php.log"; exit 1; }
  cp buildroot/bin/php "$work/bin/"
fi
cp "$work/bin/php" "$work/bin/gnuplot" "$root/bin/"
[ -d "$root/maxima" ] || cp -R "$work/maxima" "$root/maxima"
"$root/maxima/bin/maxima" --very-quiet --batch-string='print(expand((x+1)^3), integrate(sin(x)^2,x))$'

stack="$root/stack" data="$root/data"
rm -rf "$stack" "$data" && mkdir -p "$data/stack/plots" "$data/stack/tmp" "$data/stack/logs"
# The very commit the image stackmaths/stackapi:2026062900 is made from (its branch api-maintenance, a little after v4.13.0).
git init -q "$stack"
git -C "$stack" fetch -q --depth 1 https://github.com/maths/moodle-qtype_stack "$STACK_COMMIT"
git -C "$stack" checkout -q FETCH_HEAD
rm -rf "$work/questions" && mv "$stack/samplequestions" "$work/questions"   # what it is tried with, not for people
(cd "$stack" && rm -rf .git .github dev tests doc jmeter backup)
curl -fsSL -o "$work/composer.phar" https://getcomposer.org/download/latest-2.x/composer.phar
(cd "$stack/api" && "$root/bin/php" -n -d memory_limit=1G -d curl.cainfo=/etc/ssl/cert.pem -d openssl.cafile=/etc/ssl/cert.pem "$work/composer.phar" install --no-dev --quiet)
# STACK gives Maxima its own folder's address as if it stood in a Moodle.
mkdir -p "$stack/api/question/type" && ln -sfn ../../.. "$stack/api/question/type/stack"
# Each question compiled once, not at every request: as in our STACK in Docker.
"$root/bin/php" -n "$here/../../stack-api/compiled_cache/install.php" "$stack"
cp "$here/router.php" "$root/" && cp "$here/stack-start" "$root/bin/" && chmod +x "$root/bin/stack-start"

cd "$stack/api"
cp config_sample.txt config.php
# STACK's own way of running on such a computer: Maxima started for each request, from an image with STACK already in it.
sed -i '' -e "s#^\\\$CFG->dataroot *=.*#\$CFG->dataroot = '$data';#" \
  -e "s#^\\\$CFG->apiversion *=.*#\$CFG->apiversion = '$STACK_API';#" \
  -e "s#^\\\$CFG->supportedlanguages *=.*#\$CFG->supportedlanguages = '*';#" \
  -e "s#^\\\$CFG->platform *=.*#\$CFG->platform = 'linux-optimised';#" \
  -e "s#^\\\$CFG->maximaversion *=.*#\$CFG->maximaversion = '$MAXIMA';#" \
  -e "s#^\\\$CFG->maximacommandopt *=.*#\$CFG->maximacommandopt = '$data/stack/maxima-optimised';#" \
  -e "s#^\\\$CFG->plotcommand *=.*#\$CFG->plotcommand = '$root/bin/gnuplot';#" config.php
grep -nE "dataroot|platform|maximaversion|maximacommandopt|plotcommand" config.php
"$root/bin/php" -n "$here/maxima_image.php" "$stack" "$data/stack"
"$root/maxima/bin/maxima" --batch="$data/stack/optimise.mac" < /dev/null > "$work/image.log" 2>&1 || true
[ -s "$data/stack/maxima-optimised" ] || { tail -60 "$work/image.log"; exit 1; }

# What only the building needed. Maxima's own programs are in the image; its packages stay, for a question that loads one.
rm -rf "$root/maxima/bin" "$root/maxima/lib" "$root/maxima/libexec" "$root"/maxima/share/{info,man,emacs} "$root"/maxima/share/maxima/*/{doc,tests,src,xmaxima}
# Two empty files. At every start Maxima looks for a person's own maxima-init.mac in each of its 200 folders, 2,500 questions to
# the disk, until it finds one; and complains of its help's index, which isn't here. STACK starts it 56 times for one check.
echo > "$root/maxima/share/maxima/$MAXIMA/share/maxima-init.mac"
mkdir -p "$root/maxima/share/info" && echo > "$root/maxima/share/info/maxima-index.lisp"
echo "Each program, the oldest macOS it runs on, and what it leans on that isn't in every Mac (nothing, if all is well):"
for program in "$root/bin/php" "$root/bin/gnuplot" "$data/stack/maxima-optimised"; do
  echo "$program: $(otool -l "$program" | awk '/minos/{print $2; exit}')"
  if otool -L "$program" | tail -n +2 | grep -vE '^\s+(/usr/lib/|/System/)'; then echo "It leans on a library people don't have." ; exit 1; fi
done
du -sh "$root"/* "$data/stack/maxima-optimised"
tar czf "$work/stack-mac.tar.gz" -C "$(dirname "$root")" stack
ls -la "$work/stack-mac.tar.gz"; shasum -a 256 "$work/stack-mac.tar.gz"
