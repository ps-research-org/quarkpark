from pathlib import Path
import os
import re
import json

from fastapi import FastAPI
from fastapi import HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="QuarkPark API", version="0.1.0")
project_root = Path(__file__).resolve().parents[2]
data_root = Path(os.getenv("QUARKPARK_DATA_DIR", project_root / "data" / "sources" / "cern" / "processed" / "dimuon-2010"))


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/events")
def events() -> dict:
    index_path = data_root / "events.json"
    if not index_path.is_file():
        raise HTTPException(status_code=503, detail="Processed event index is not available")
    return json.loads(index_path.read_text())


@app.get("/api/histogram")
def histogram() -> dict:
    histogram_path = data_root / "mass-histogram.json"
    if not histogram_path.is_file():
        raise HTTPException(status_code=503, detail="Processed histogram is not available")
    return json.loads(histogram_path.read_text())


@app.get("/api/events/{event_id}")
def event(event_id: str) -> Response:
    if not re.fullmatch(r"run-\d+-event-\d+", event_id):
        raise HTTPException(status_code=400, detail="Invalid event identifier")
    event_path = data_root / "events" / f"{event_id}.json.gz"
    if not event_path.is_file():
        raise HTTPException(status_code=404, detail="Event not found")
    return Response(event_path.read_bytes(), media_type="application/json", headers={"Content-Encoding": "gzip"})


web_dist = project_root / "web" / "dist"
if web_dist.is_dir():
    assets = web_dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def web_app(path: str) -> FileResponse:
        requested = web_dist / path
        if path and requested.is_file() and requested.resolve().is_relative_to(web_dist.resolve()):
            return FileResponse(requested)
        return FileResponse(web_dist / "index.html")
