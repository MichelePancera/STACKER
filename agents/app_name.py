"""
The app's name as people see it: STACKER, a working name (Michele, 2026-11-05).

To rename the app, change APP_NAME here and its copies where code can't
import it: webapp/web/src/shell/appName.ts (the pages), desktop/package.json's
productName (the window, the installer, the shortcut), desktop/src/start.html
and start.js (the page shown while the server starts), the two index.html
titles, and the help (documentation/mkdocs.yml and its pages).

Some names stay "STACK Authoring" on purpose, because an installed copy finds
its things by them, and a new name would make it start empty: the person's
folder (APP_FOLDER_NAME in webapp/server/desktop.py and desktop/src/main.js),
the stored AI keys (WindowsKeyStore.SERVICE in webapp/server/settings.py), the
installer's appId and package name (desktop/package.json), the server
program's file name (stack-authoring-server.exe), and the pages' saved
preferences (the stack-authoring.* keys).
"""

APP_NAME = "STACKER"
