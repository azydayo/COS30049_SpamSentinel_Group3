"""SpamSentinel A3 back end; importing it makes the A2 library (ml/) importable."""

import sys
from pathlib import Path

# <repo>/backend/app/__init__.py -> <repo>/ml holds the spamsentinel_ml package.
ML_DIR = Path(__file__).resolve().parents[2] / "ml"
if str(ML_DIR) not in sys.path:
    sys.path.insert(0, str(ML_DIR))
