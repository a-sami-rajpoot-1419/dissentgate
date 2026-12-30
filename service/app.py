"""Where Vercel starts the model service. The container does not need this file."""

import os
from pathlib import Path

from dissentgate.api import create_app

os.environ.setdefault("DISSENTGATE_FILES_DIR", str(Path(__file__).with_name("files")))
app = create_app()
