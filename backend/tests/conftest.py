import os
import tempfile

os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{os.environ['DATA_DIR']}/test.db"
os.environ["INIT_OWNER_USERNAME"] = "owner"
os.environ["INIT_OWNER_PASSWORD"] = "owner-pass-1"
os.environ["ALERTS_WORKER"] = "0"
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ["HRM_SSO_SECRET"] = "sso-test-secret"

import numpy as np  # noqa: E402

from app import vision  # noqa: E402


def _fake_embedder(img):
    small = img.convert("RGB").resize((4, 4))
    return np.asarray(small, dtype=np.float32).reshape(-1) - 127.5


vision.set_embedder(_fake_embedder)
