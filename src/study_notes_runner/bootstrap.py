"""
bootstrap.py -- replicates study-notes-automation's own src/main.py sys.path
setup (sys.path.insert(ROOT_DIR/"config"); sys.path.insert(ROOT_DIR)), but
anchored at wherever pip installed the `study-notes-automation` dependency
(site-packages) instead of a git clone.

Why this is needed: that repo's code imports its config module as a BARE
top-level name ("import settings as config", not "from config import
settings") everywhere. That only resolves if the installed config/
directory itself is added to sys.path directly -- confirmed by building a
real wheel of study-notes-automation and installing it: `import config`
alone (dotted) works out of the box as an implicit namespace package
(config/ has no __init__.py, matching the original repo), and from THAT
we can find where pip put it (`config.__path__`) and derive the root that
also contains src/ and templates/ as siblings.

Must run before any `import settings` / `from src...` reaching into that
dependency.
"""

import sys
from pathlib import Path


def ensure_study_notes_on_path() -> None:
    import config as _study_notes_config_ns

    root = Path(list(_study_notes_config_ns.__path__)[0]).resolve().parent
    for entry in (str(root / "config"), str(root)):
        if entry not in sys.path:
            sys.path.insert(0, entry)
