from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from db import (
    ack_command,
    get_pending_command,
    init_db,
    list_sorters,
    request_command,
    upsert_sorter_status,
)

BASE_DIR = Path(__file__).parent

app = FastAPI(title="MonkeyPeek")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


@app.on_event("startup")
def on_startup() -> None:
    init_db()


class TelemetryPayload(BaseModel):
    device_id: str
    motor_running: bool
    fault: bool
    item_count: int = 0


class CommandAck(BaseModel):
    device_id: str
    command: str
    status: str


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    return templates.TemplateResponse(
        "dashboard.html", {"request": request, "sorters": list_sorters()}
    )


@app.get("/partials/sorters-table", response_class=HTMLResponse)
def sorters_table(request: Request):
    return templates.TemplateResponse(
        "_sorters_table.html", {"request": request, "sorters": list_sorters()}
    )


@app.post("/api/telemetry")
def post_telemetry(payload: TelemetryPayload):
    upsert_sorter_status(
        payload.device_id, payload.motor_running, payload.fault, payload.item_count
    )
    command = get_pending_command(payload.device_id)
    return {"command": command}


@app.post("/api/sorters/{device_id}/reset", response_class=HTMLResponse)
def trigger_reset(device_id: str, request: Request):
    request_command(device_id, "reset")
    return templates.TemplateResponse(
        "_sorters_table.html", {"request": request, "sorters": list_sorters()}
    )


@app.post("/api/commands/ack")
def command_ack(payload: CommandAck):
    ack_command(payload.device_id, payload.command, payload.status)
    return {"ok": True}
