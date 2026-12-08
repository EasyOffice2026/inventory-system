import os
import tempfile

os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{os.environ['DATA_DIR']}/test.db"
os.environ["INIT_OWNER_USERNAME"] = "owner"
os.environ["INIT_OWNER_PASSWORD"] = "owner-pass-1"
