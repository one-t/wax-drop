"""Keep every test away from the real settings folder.

auto_dj resolves its settings folder at import time, so AUTO_DJ_HOME must be set before
any test module imports it.
"""
import os
import tempfile

os.environ["AUTO_DJ_HOME"] = tempfile.mkdtemp(prefix="auto-dj-test-home-")
os.environ.pop("AUTO_DJ_TOOLS_DIR", None)
