"""Configure an isolated SQLite database and ML artifact directory before any test module imports `database` or `main`."""
import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="edi_pytest_")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{os.path.join(_tmp, 'pytest.db')}")
os.environ.setdefault("ML_ARTIFACT_DIR", os.path.join(_tmp, "ml_artifacts"))
