from __future__ import annotations

import sys
from services import weather as _weather

# Preserve backwards-compatible module alias for external callers.
sys.modules[__name__] = _weather
