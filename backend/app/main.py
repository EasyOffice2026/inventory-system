import logging
import mimetypes
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.auth import hash_password
from app.alerts import start_worker, stop_worker
from app.db import Base, SessionLocal, UPLOAD_DIR, engine, migrate
from app.companies import new_company
from app.models import Company, User
from app.routes import alerts, auth, dashboard, imports, items, reports, requests, reservations, scan, settings, stock
from app.vision import start_backfill

log = logging.getLogger("inventory")

@asynccontextmanager
async def lifespan(_app):
    Base.metadata.create_all(bind=engine)
    migrate()
    seed()
    start_worker()
    start_backfill()
    yield
    stop_worker()


mimetypes.add_type("application/manifest+json", ".webmanifest")
app = FastAPI(title="Nexera Inventory", lifespan=lifespan)
origins = [o for o in os.environ.get("CORS_ORIGINS", "").split(",") if o]
if origins:
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])

for module in (auth, settings, imports, items, stock, requests, reservations, reports, alerts, dashboard, scan):
    app.include_router(module.router)



def seed():
    """Creates the first company and its owner from environment variables when the database is empty."""
    db = SessionLocal()
    try:
        if db.query(Company).first():
            return
        username = os.environ.get("INIT_OWNER_USERNAME")
        password = os.environ.get("INIT_OWNER_PASSWORD")
        if not username or not password:
            log.warning("Empty database: set INIT_OWNER_USERNAME and INIT_OWNER_PASSWORD to create the owner")
            return
        company = new_company(db, os.environ.get("INIT_COMPANY_NAME", "Yas Couture"),
                              os.environ.get("INIT_COMPANY_NAME_AR", "ياس كوتور"))
        db.add(User(company_id=company.id, username=username.lower(), name=os.environ.get("INIT_OWNER_NAME", "Owner"),
                    role="owner", password_hash=hash_password(password)))
        db.commit()
    finally:
        db.close()


@app.get("/api/health")
def health():
    return {"status": "ok"}


app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static_frontend")
if os.path.isdir(STATIC_DIR):
    app.mount("/assets", StaticFiles(directory=os.path.join(STATIC_DIR, "assets")), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        file = os.path.normpath(os.path.join(STATIC_DIR, path))
        if path and file.startswith(STATIC_DIR) and os.path.isfile(file):
            return FileResponse(file)
        return FileResponse(os.path.join(STATIC_DIR, "index.html"))
