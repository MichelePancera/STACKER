# STACK for one computer

What the app puts on a lecturer's own computer (`agents/local_stack.py`): STACK's API and Maxima in one small Linux, run by Windows' WSL.

Build it, with the two images `stack-api/` uses already here, and write it as one file:

    docker build -t stack-small stack-local
    docker create --name stack-small-out stack-small
    docker export stack-small-out | gzip -9 > stack.tar.gz
    docker rm stack-small-out

Try it in the app: `LOCAL_STACK_FILE=C:/path/stack.tar.gz` in the app's environment, then Settings, STACK.

To publish it: put the file where anybody can download it, and its address and sha256 in `PUBLISHED` (`agents/local_stack.py`). Until then the app doesn't offer it. A new STACK version means a new file.

STACK (https://github.com/maths/moodle-qtype_stack) and Maxima (https://maxima.sourceforge.io), with goemaxima (https://github.com/mathinstitut/goemaxima), are free software under the GPL: whoever hands the file over links to their sources.
