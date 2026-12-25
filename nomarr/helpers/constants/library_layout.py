"""Fixed names Nomarr uses inside a library folder."""

#: Folder at the library root that several programs keep their own files in. Scans
#: never walk it; Nomarr only ever deletes inside its own subfolder.
SHARED_IGNORE_DIR_NAME = ".ignore"

#: Nomarr's own subfolder of the shared one: every temp file Nomarr makes goes here,
#: and it is emptied at startup.
NOMARR_WORK_DIR_NAME = "nomarr"

#: Inside the work folder: one flat folder of backup links of songs being replaced. It is
#: made once and never removed, so a tag write creates and removes no folder. Each link
#: ``<token>.nomarr-bak`` has a note ``<token>.nomarr-bak-note`` beside it holding the
#: original's library-relative path, so startup can tell whether the original survived.
WORK_BACKUP_DIR_NAME = "bak"
WORK_BACKUP_SUFFIX = ".nomarr-bak"
WORK_BACKUP_NOTE_SUFFIX = ".nomarr-bak-note"
