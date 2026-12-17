import os
import tempfile

os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{os.environ['DATA_DIR']}/test.db"
os.environ["INIT_OWNER_USERNAME"] = "owner"
os.environ["INIT_OWNER_PASSWORD"] = "owner-pass-1"
os.environ["ALERTS_WORKER"] = "0"
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ["HRM_SSO_SECRET"] = "sso-test-secret"
