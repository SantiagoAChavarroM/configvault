"""Allow `python -m configvault`."""

import sys

from .cli import main

sys.exit(main())
