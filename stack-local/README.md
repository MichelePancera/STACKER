# STACK for one computer

What the app puts on a lecturer's own computer (`agents/local_stack.py`): on Windows, STACK's API and Maxima in one small Linux, run by Windows' WSL (this folder); on a Mac with Apple's chip, the same as the Mac's own programs, no Linux (`mac/`).

## Windows

Build it, with the two images `stack-api/` uses already here, and write it as one file:

    docker build -t stack-small stack-local
    docker create --name stack-small-out stack-small
    docker export stack-small-out | gzip -9 > stack.tar.gz
    docker rm stack-small-out

## Mac

`mac/build.sh` makes `stack-mac.tar.gz` on a Mac with Homebrew; nobody needs Homebrew to use it. GitHub does it on its own Macs, then tries it on one without Homebrew: the workflow "STACK on a Mac" (`.github/workflows/stack-on-mac.yml`). It always stands in `/Users/Shared/STACKER/stack`, since Maxima and STACK write their own address in what they save.

## Both

Try it whole: `LOCAL_STACK_FILE=C:/path/stack.tar.gz python tools/try_local_stack.py QUESTIONS` puts it on this computer with the app's own code, compares its answers, pictures and widgets with those of the STACK in Docker (`tools/same_answers.py`), runs Analyze on it, turns it off and takes it away. A file goes out only when all of them are alike.

Try it in the app: `LOCAL_STACK_FILE=C:/path/stack.tar.gz` in the app's environment, then Settings, STACK.

To publish it: put the file where anybody can download it, and its address and sha256 in `PUBLISHED` (`agents/local_stack.py`), under its system. Until then the app doesn't offer it. A new STACK version means a new file.

STACK (https://github.com/maths/moodle-qtype_stack) and Maxima (https://maxima.sourceforge.io), with goemaxima (https://github.com/mathinstitut/goemaxima), are free software under the GPL: whoever hands the file over links to their sources.
