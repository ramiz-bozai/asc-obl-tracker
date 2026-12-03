"""ASC / OBL Tracker: FastAPI backend + React frontend, designed for Databricks Apps."""
from __future__ import annotations

import logging
import os
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from server import config
from server.repo import make_repo
from server.service import AccessError, Tracker

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("tracker")

app = FastAPI(title="ASC/OBL Tracker", docs_url="/api/docs", openapi_url="/api/openapi.json")
tracker = Tracker(make_repo())


# --------------------------------------------------------------------------- identity
def current_email(request: Request) -> str:
    """Databricks Apps puts the signed-in user in forwarded headers; trust them only behind the proxy."""
    email = (
        request.headers.get("x-forwarded-email")
        or request.headers.get("x-forwarded-preferred-username")
        or ""
    ).strip().lower()
    if not email and not os.getenv("DATABRICKS_APP_NAME"):
        email = config.LOCAL_USER.lower()
    if config.DEMO_MODE:
        demo = request.headers.get("x-demo-user", "").strip().lower()
        if demo and any(p["user_email"] == demo for p in tracker.repo.personas()):
            return demo
    return email


def principal(request: Request) -> dict:
    email = current_email(request)
    p = tracker.principal(email) if email else None
    if not p:
        raise HTTPException(
            status_code=403,
            detail={"code": "not_configured", "email": email, "message": "You have not been configured for any facility."},
        )
    return p


@app.exception_handler(AccessError)
async def access_error(_: Request, exc: AccessError):
    return JSONResponse(status_code=403, content={"detail": {"code": "forbidden", "message": str(exc)}})


# --------------------------------------------------------------------------- models
class ActionBody(BaseModel):
    facility: str
    action: str
    confirmed: bool = False
    explanation: str | None = None
    as_of: str | None = None


class SignoffBody(BaseModel):
    facility: str
    comment: str | None = None
    confirmed: bool = False
    as_of: str | None = None


class ResetBody(BaseModel):
    facility: str
    as_of: str | None = None


# --------------------------------------------------------------------------- API
@app.get("/api/health")
def health():
    return {"ok": True, "demo_mode": config.DEMO_MODE, "store": config.STORE}


@app.get("/api/me")
def me(request: Request):
    email = current_email(request)
    p = tracker.principal(email) if email else None
    real_email = (request.headers.get("x-forwarded-email") or config.LOCAL_USER).lower()
    personas = []
    if config.DEMO_MODE:
        for u in tracker.repo.personas():
            pp = tracker.principal(u["user_email"])
            if pp:
                personas.append(
                    {
                        "email": u["user_email"],
                        "name": u["display_name"],
                        "role_label": u["role_label"],
                        "facilities": [f["facility_code"] for f in pp["facilities"]],
                        "can_signoff": any(f["can_signoff"] for f in pp["facilities"]),
                    }
                )
    return {
        "email": email,
        "real_email": real_email,
        "configured": p is not None,
        "user": p,
        "demo_mode": config.DEMO_MODE,
        "personas": personas,
    }


@app.get("/api/state")
def state(facility: str, as_of: str | None = None, p: dict = Depends(principal)):
    return tracker.state(p, facility, as_of)


@app.post("/api/actions")
def action(body: ActionBody, p: dict = Depends(principal)):
    try:
        return tracker.perform_action(p, body.facility, body.action, body.confirmed, body.explanation, body.as_of)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/signoff")
def signoff(body: SignoffBody, p: dict = Depends(principal)):
    return tracker.perform_signoff(p, body.facility, body.comment, body.confirmed, body.as_of)


@app.get("/api/board")
def board(as_of: str | None = None, p: dict = Depends(principal)):
    return tracker.board(p, as_of)


@app.get("/api/exceptions")
def exceptions(facility: str | None = None, days: int = 30, as_of: str | None = None, p: dict = Depends(principal)):
    return tracker.exceptions(p, facility, min(max(days, 1), 120), as_of)


@app.get("/api/notifications")
def notifications(facility: str, p: dict = Depends(principal)):
    return tracker.notifications(p, facility)


@app.get("/api/reference")
def reference(p: dict = Depends(principal)):
    return tracker.reference(p)


@app.post("/api/demo/reset")
def demo_reset(body: ResetBody, p: dict = Depends(principal)):
    if not config.DEMO_MODE:
        raise HTTPException(status_code=404, detail="Not available")
    fac = tracker._facility_for(p, body.facility)
    _, now_local = tracker.clock(fac, body.as_of)
    with tracker._lock(body.facility):
        tracker.repo.reset_day(body.facility, now_local.date())
    return {"ok": True, "state": tracker.state(p, body.facility, body.as_of)}


# --------------------------------------------------------------------------- frontend
DIST = Path(__file__).parent / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        candidate = DIST / full_path
        if full_path and candidate.is_file() and DIST in candidate.resolve().parents:
            return FileResponse(candidate)
        return FileResponse(DIST / "index.html")
