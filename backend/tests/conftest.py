"""Shared test setup: isolate the tests from the developer's environment."""

import os
import tempfile

# app.config reads DATA_DIR at import time: point it to a throwaway directory
# before any application module is imported, so no test touches real data.
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="portalcrane-tests-")
