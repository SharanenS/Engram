"""Run local backend tests with socket-level outbound denial before third-party imports.

Invoke with the target virtualenv Python and -I -S. Native PostgreSQL integration
remains a separate CI check; this runner never loads .env or contacts providers.
"""

import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SITE = Path(sys.executable).resolve().parents[1] / "Lib/site-packages"
if not SITE.is_dir():
    raise RuntimeError("This offline runner expects the Windows project test environment")

# The existing Phase 00 guard allows only CPython's internal Windows socketpair.
spec = importlib.util.spec_from_file_location(
    "engram_offline_guard", ROOT / "scripts/validation/framework_backend/smoke.py"
)
if spec is None or spec.loader is None:
    raise RuntimeError("Offline network guard unavailable")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
sys.addaudithook(guard.block_network)
guard.network_guard_check()
os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"
os.environ.pop("ENGRAM_TEST_DATABASE_URL", None)
sys.path[:0] = [str(SITE), str(ROOT / "apps/backend/src")]
import pytest  # noqa: E402

raise SystemExit(pytest.main(["-c", str(ROOT / "apps/backend/pyproject.toml"),
                             str(ROOT / "apps/backend/tests")]))
