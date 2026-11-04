; Extra NSIS for the installer (desktop/package.json, build.nsis.include).

; Always install for the current user only, never "Anyone using this
; computer": that choice needs administrator rights, and the app is installed
; per user (docs/desktop_plan.md, Michele's answer 4). With this, the assisted
; installer skips its "Who should this be installed for?" page and goes
; straight to the folder choice.
!macro customInstallMode
  StrCpy $isForceCurrentInstall "1"
!macroend
