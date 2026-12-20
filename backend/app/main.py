import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from app.config import STORAGE_DIR, SAMPLE_DIR, CORS_ALLOWED_ORIGINS
from app.core.security import require_user, websocket_user
from app.database.seed import seed_database
from app.routers import vehicles, events, stream, stats, inspect
from app.routers import visitor_pass, auth
from app.core.ingestion import pipeline
from app.utils.cleanup_scheduler import cleanup_scheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("anpr_app")

# Plate evaluation trace: shown in the console and also kept in backend/logs/plates.log
from logging.handlers import RotatingFileHandler
from pathlib import Path
_log_dir = Path(__file__).resolve().parent.parent / "logs"
_log_dir.mkdir(exist_ok=True)
_plate_file = RotatingFileHandler(_log_dir / "plates.log", maxBytes=5_000_000, backupCount=3, encoding="utf-8")
_plate_file.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
logging.getLogger("anpr.plate").addHandler(_plate_file)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Seed database and set asyncio loop for pipeline broadcasts
    logger.info("Initializing ANPR & Vehicle Authorization Engine...")
    seed_database()
    loop = asyncio.get_running_loop()
    pipeline.set_event_loop(loop)
    cleanup_scheduler.start()
    # Stream stays standby by default - user chooses webcam, RTSP, or uploads real video/photos
    yield
    # Shutdown
    logger.info("Shutting down ANPR video pipeline and background tasks...")
    cleanup_scheduler.stop()
    pipeline.stop()

app = FastAPI(
    title="Smart Vehicle ANPR & Organization Authorization System",
    description="Real-world Automated Number Plate Recognition and Access Control System",
    version="1.0.0",
    lifespan=lifespan
)

# Enable restricted CORS for local React / Vite dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Bundled sample car photos are public demo material
app.mount("/static/samples", StaticFiles(directory=str(SAMPLE_DIR)), name="samples")


# Snapshots show real vehicles and plates, so they require a logged-in user
@app.get("/static/snapshots/{filename}", include_in_schema=False, dependencies=[Depends(require_user)])
def get_snapshot(filename: str):
    path = (STORAGE_DIR / filename).resolve()
    if path.parent != STORAGE_DIR.resolve() or not path.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path)


# Include API Routers (everything except login requires a session)
app.include_router(auth.router)
_protected = [Depends(require_user)]
app.include_router(vehicles.router, dependencies=_protected)
app.include_router(events.router, dependencies=_protected)
app.include_router(stream.router, dependencies=_protected)
app.include_router(stats.router, dependencies=_protected)
app.include_router(inspect.router, dependencies=_protected)
app.include_router(visitor_pass.router, dependencies=_protected)

@app.get("/")
def root():
    return {
        "status": "online",
        "service": "Smart Vehicle ANPR & Organization Authorization System",
        "version": "1.0.0",
        "endpoints": {
            "docs": "/docs",
            "video_stream": "/api/stream/video_feed",
            "vehicles": "/api/vehicles",
            "events": "/api/events",
            "stats": "/api/stats",
            "ws": "/ws/live",
            "login": "/api/auth/login"
        }
    }

@app.websocket("/ws/live")
async def websocket_live_endpoint(websocket: WebSocket):
    """Real-time WebSocket connection for live camera detections, alerts, and gate telemetry."""
    # Reject other websites (cross-site WebSocket hijacking) and anonymous clients
    origin = websocket.headers.get("origin")
    if origin and origin not in CORS_ALLOWED_ORIGINS:
        await websocket.close(code=4403)
        return
    if websocket_user(websocket) is None:
        await websocket.close(code=4401)
        return
    await websocket.accept()
    pipeline.register_websocket(websocket)
    try:
        # Send initial status packet
        gate_state = pipeline.get_gate_state()
        await websocket.send_json({
            "type": "CONNECTION_READY",
            "gate_status": gate_state["status"],
            "gate_open_until": gate_state["gate_open_until"],
            "source_type": pipeline.source_type,
            "is_running": pipeline.is_running
        })
        while True:
            # Keep connection alive; can receive client pings
            data = await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        pipeline.unregister_websocket(websocket)
