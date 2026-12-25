"""``python -m threo``: the same as the ``threo`` command."""

import sys

from .local.cli import main

sys.exit(main())
