from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
import logging
import json
import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import List
from datetime import datetime

import time as _time_module

from .core.config import settings
from .database.database import init_database
# Remove PersonDetector import
from .models.face_recognizer import FaceRecognizer
# Remove detection router import - not needed for multicam
from .api.recognition import router as recognition_router, set_face_recognizer
from .api.camera import router as camera_router, multi_camera_router, set_face_recognizer_only, initialize_multi_camera_service_with_face_recognizer
from .api.static import router as static_router
from .api.logs import router as logs_router
from .api.persons import router as persons_router, set_face_recognizer as set_persons_face_recognizer
from app.services.detection_logger import DetectionLogger
from app.api.camera import set_detection_logger
# Add this import
from .api.camera import set_broadcast_function
# Area authorization API
from .api.areas import router as areas_router
# Reports API
from .api.reports import router as reports_router
# Auth API
from .api.auth import router as auth_router

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(settings.LOG_FILE),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class BBoxSmoother:
    """Smooths bounding box positions using EMA + velocity prediction.

    Detection runs at ~5-10 FPS but frames stream at ~30 FPS.  Between detection
    updates the smoother *extrapolates* each box forward using its estimated
    velocity, so the box keeps moving in the direction of travel instead of
    freezing until the next detection.

    Tuned for low-spec systems where detection gaps can be 200-500ms.
    """

    def __init__(self, alpha: float = 0.35, vel_damping: float = 0.93):
        self.alpha = alpha            # EMA blend toward detection target (lower = smoother)
        self.vel_damping = vel_damping  # velocity retained per frame (higher = longer coast)
        self._pos: dict = {}          # key -> [x1, y1, x2, y2]  smoothed position
        self._vel: dict = {}          # key -> [vx1, vy1, vx2, vy2]  px per second
        self._last_target: dict = {}  # key -> last raw detection bbox
        self._last_det_t: dict = {}   # key -> timestamp of last NEW detection
        self._last_frame_t: dict = {} # key -> timestamp of last smooth() call
        self._last_seen: dict = {}    # key -> timestamp (for stale cleanup)
        self._next_uid: int = 0
        self._stale_timeout: float = 2.0

    def smooth(self, face_results: list, current_time: float | None = None) -> list:
        if current_time is None:
            current_time = _time_module.time()
        if not face_results:
            self._cleanup(current_time)
            return face_results

        smoothed = []
        used_keys: set = set()

        unmatched = []
        for result in face_results:
            pid = result.get('person_id')
            if pid:
                key = f"p_{pid}"
                smoothed.append(self._smooth_one(key, result, current_time))
                used_keys.add(key)
            else:
                unmatched.append(result)

        for result in unmatched:
            bbox = result['bbox']
            best_key = None
            best_iou = 0.20
            for key, pos in self._pos.items():
                if key.startswith("u_") and key not in used_keys:
                    iou = self._iou(bbox, pos)
                    if iou > best_iou:
                        best_iou = iou
                        best_key = key
            if best_key is None:
                best_key = f"u_{self._next_uid}"
                self._next_uid += 1
            smoothed.append(self._smooth_one(best_key, result, current_time))
            used_keys.add(best_key)

        self._cleanup(current_time)
        return smoothed

    # ── internals ──────────────────────────────────────────────────────

    def _smooth_one(self, key: str, result: dict, current_time: float) -> dict:
        bbox = result['bbox']
        target = [float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])]

        if key not in self._pos:
            # First sighting — snap directly
            self._pos[key] = target[:]
            self._vel[key] = [0.0, 0.0, 0.0, 0.0]
            self._last_target[key] = target[:]
            self._last_det_t[key] = current_time
            self._last_frame_t[key] = current_time
            self._last_seen[key] = current_time
            out = dict(result)
            out['bbox'] = target
            return out

        prev = self._pos[key]
        vel = self._vel[key]
        dt = current_time - self._last_frame_t[key]
        dt = min(dt, 0.20)  # cap to avoid huge jumps after stalls

        # Check if this is a NEW detection target (coordinates actually changed)
        old_target = self._last_target[key]
        target_changed = any(abs(target[i] - old_target[i]) > 1.0 for i in range(4))

        if target_changed:
            # New detection arrived — update velocity estimate
            det_dt = current_time - self._last_det_t[key]
            if det_dt > 0.01:
                for i in range(4):
                    measured_vel = (target[i] - old_target[i]) / det_dt
                    # Smooth velocity update — heavier weight on new measurement
                    vel[i] = vel[i] * 0.2 + measured_vel * 0.8
            self._last_target[key] = target[:]
            self._last_det_t[key] = current_time

            # Adaptive alpha: bigger gap → smaller alpha (smoother catch-up)
            # Short gap (<100ms): alpha=0.45 (snappy)
            # Long gap (>300ms): alpha=0.20 (gradual, avoids visible jump)
            gap = min(det_dt, 0.5) if det_dt > 0.01 else 0.1
            alpha = max(0.18, self.alpha * (0.12 / max(gap, 0.05)))
            alpha = min(alpha, 0.50)  # never more aggressive than 0.50
        else:
            # Same cached detection — extrapolate using velocity (coast)
            alpha = 0.0  # don't pull toward stale target, just coast

        # Predict: advance position by velocity
        predicted = [prev[i] + vel[i] * dt for i in range(4)]

        # Blend predicted position toward detection target
        if alpha > 0:
            new_pos = [predicted[i] + alpha * (target[i] - predicted[i]) for i in range(4)]
        else:
            new_pos = predicted

        # Damp velocity each frame — high damping keeps box coasting smoothly
        # between detections (at 30 FPS with 0.93 damping, velocity retains
        # ~80% over 7 frames = 230ms, covering typical detection gaps)
        for i in range(4):
            vel[i] *= self.vel_damping

        self._pos[key] = new_pos
        self._vel[key] = vel
        self._last_frame_t[key] = current_time
        self._last_seen[key] = current_time

        out = dict(result)
        out['bbox'] = new_pos
        return out

    @staticmethod
    def _iou(a, b) -> float:
        xa, ya = max(a[0], b[0]), max(a[1], b[1])
        xb, yb = min(a[2], b[2]), min(a[3], b[3])
        inter = max(0, xb - xa) * max(0, yb - ya)
        if inter == 0:
            return 0.0
        area_a = max(1, (a[2] - a[0]) * (a[3] - a[1]))
        area_b = max(1, (b[2] - b[0]) * (b[3] - b[1]))
        return inter / (area_a + area_b - inter)

    def _cleanup(self, current_time: float):
        stale = [k for k, t in self._last_seen.items() if current_time - t > self._stale_timeout]
        for k in stale:
            self._pos.pop(k, None)
            self._vel.pop(k, None)
            self._last_target.pop(k, None)
            self._last_det_t.pop(k, None)
            self._last_frame_t.pop(k, None)
            self._last_seen.pop(k, None)

# Global instances for multicam - Remove detector
face_recognizer: FaceRecognizer = None

# Global detection logger
detection_logger = None

# Global WebSocket connections
active_connections: List[WebSocket] = []

@asynccontextmanager
async def lifespan(app: FastAPI):
    global detection_logger
    
    try:
        # Initialize detection logger
        detection_logger = DetectionLogger()
        set_detection_logger(detection_logger)
        # logger.info("Detection logger initialized")
        
        # Startup
        # logger.info("Starting up Face Recognition API...")
        
        try:
            # Initialize database
            init_database()
            # logger.info("Database initialized")
            
            # Initialize face recognizer
            global face_recognizer
            face_recognizer = FaceRecognizer(
                device=settings.DEVICE,
                confidence_threshold=settings.FACE_CONFIDENCE_THRESHOLD
            )
            
            # Load existing face database if available
            if Path(settings.FACE_DATABASE_PATH).exists():
                face_recognizer.load_database(settings.FACE_DATABASE_PATH)
                # logger.info("Face database loaded")

            # Camera authorizations are now checked in real-time during detection
            
            set_face_recognizer(face_recognizer)
            set_persons_face_recognizer(face_recognizer)
            # logger.info("Face recognizer initialized")
            
            # Initialize multicam service only
            set_face_recognizer_only(face_recognizer)  # Only pass face recognizer
            # logger.info("Multicam service configured")
            
            # Initialize multi-camera service with face recognizer
            initialize_multi_camera_service_with_face_recognizer()
            # logger.info("Multi-camera service initialized with face recognition")
            
            # Load cameras from database first
            from .api.camera import multi_camera_service, load_cameras_from_database
            if multi_camera_service:
                # logger.info("Loading cameras from database...")
                loaded_cameras = await load_cameras_from_database()
                
                if loaded_cameras:
                    logger.info(f"Loaded {len(loaded_cameras)} cameras from database")
                else:
                    # logger.info("No cameras found in database, discovering available cameras...")
                    discovered_cameras = await multi_camera_service.discover_cameras()
                    
                    if discovered_cameras:
                        # logger.info(f"Found {len(discovered_cameras)} cameras, adding them to the service and database...")
                        # Import database dependencies
                        from .database.database import SessionLocal
                        from .database.models import Camera
                        
                        db = SessionLocal()
                        try:
                            for camera_info in discovered_cameras:
                                try:
                                    camera_id = await multi_camera_service.add_camera(
                                        url=camera_info['url'],
                                        name=camera_info['name']
                                    )
                                    
                                    # Save to database
                                    db_camera = db.query(Camera).filter(Camera.camera_id == camera_id).first()
                                    if not db_camera:
                                        db_camera = Camera(
                                            camera_id=camera_id,
                                            camera_name=camera_info['name'],
                                            camera_url=camera_info['url'],
                                            is_active=1
                                        )
                                        db.add(db_camera)
                                        db.commit()
                                        # logger.info(f"Added camera: {camera_id} ({camera_info['name']}) to service and database")
                                    
                                except Exception as add_error:
                                    logger.warning(f"Failed to add camera {camera_info['name']}: {add_error}")
                        finally:
                            db.close()
                    else:
                        logger.warning("No cameras discovered during startup")
            else:
                logger.error("Multi-camera service not properly initialized!")
            
            # logger.info("Face recognition system loaded successfully!")
            
        except Exception as e:
            logger.error(f"Error during startup: {str(e)}")
            raise
        
        # Set the broadcast function
        set_broadcast_function(broadcast_detection_results)
        # logger.info("WebSocket broadcasting configured")
        
        # Start background detection thread so detection persists across page navigation
        if multi_camera_service:
            multi_camera_service.start_background_detection()
            logger.info("Background detection thread started")
        
        yield
        
        # Cleanup code here if needed
        # logger.info("Application shutdown")
    finally:
        # Shutdown
        # logger.info("Shutting down...")
        
        # Stop background detection
        if multi_camera_service:
            multi_camera_service.stop_background_detection()
            logger.info("Background detection stopped")
        
        if face_recognizer:
            face_recognizer.save_database(settings.FACE_DATABASE_PATH)
            # logger.info("Face database saved")
        
        # Camera cleanup handled by multicam service
        # logger.info("Multicam service cleanup completed")

# Create FastAPI app
app = FastAPI(
    title="Face Recognition API",  # Updated title
    version=settings.VERSION,
    description="Face Detection and Recognition System",  # Updated description
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=settings.ALLOWED_METHODS,
    allow_headers=settings.ALLOWED_HEADERS,
)

# Mount static files
static_path = Path(__file__).parent / "static"
static_path.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=static_path), name="static")

# Include routers - Remove detection_router
# app.include_router(detection_router)  # Remove this line
app.include_router(recognition_router)
app.include_router(camera_router)
app.include_router(multi_camera_router)
app.include_router(static_router)
app.include_router(logs_router)
app.include_router(persons_router)
app.include_router(areas_router)
app.include_router(reports_router)
app.include_router(auth_router)

# Add WebSocket endpoint
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    active_connections.append(websocket)
    # logger.info(f"WebSocket connected. Total connections: {len(active_connections)}")
    
    try:
        while True:
            # Keep connection alive and listen for messages
            await websocket.receive_text()
    except WebSocketDisconnect:
        active_connections.remove(websocket)
        # logger.info(f"WebSocket disconnected. Total connections: {len(active_connections)}")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        if websocket in active_connections:
            active_connections.remove(websocket)

# Multi-camera WebSocket endpoint
@app.websocket("/ws/multi-camera")
async def multi_camera_websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    # logger.info("Multi-camera WebSocket connected")
    
    try:
        while True:
            # Send camera status updates and frames
            from .api.camera import multi_camera_service
            if multi_camera_service:
                cameras_info = multi_camera_service.get_all_cameras_info()
                message = {
                    "type": "camera_status",
                    "cameras": cameras_info,
                    "timestamp": datetime.now().isoformat()
                }
                await websocket.send_text(json.dumps(message))
            
            await asyncio.sleep(1)  # Send updates every second
    except WebSocketDisconnect:
        logger.info("Multi-camera WebSocket disconnected")
    except Exception as e:
        logger.error(f"Multi-camera WebSocket error: {e}")

# Individual camera WebSocket endpoint for video streaming
@app.websocket("/ws/camera/{camera_id}")
async def camera_websocket_endpoint(websocket: WebSocket, camera_id: str):
    await websocket.accept()
    # URL decode the camera_id in case it contains special characters
    from urllib.parse import unquote
    decoded_camera_id = unquote(camera_id)
    logger.info(f"[WS] Camera WebSocket connected for camera {decoded_camera_id}")
    camera_id = decoded_camera_id

    # Thread pool for CPU-heavy frame work (resize, JPEG encode)
    # so the async event loop stays free for consistent frame timing
    _frame_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ws_frame")

    try:
        from .api.camera import multi_camera_service, camera_detection_states
        import cv2
        import time as _time

        frame_count = 0
        no_frame_count = 0
        max_no_frame_warnings = 5
        target_interval = 1.0 / 30  # 30 FPS target

        # Bounding box smoother — interpolates + predicts cached detection positions
        # so boxes glide smoothly at 30 FPS instead of jumping at ~6 FPS.
        _bbox_smoother = BBoxSmoother(alpha=0.35, vel_damping=0.93)

        # Track last sent frame timestamp to avoid re-encoding unchanged frames.
        # When capture stalls (TCP retransmission, network hiccup), the WebSocket
        # used to re-encode the SAME frame 30x/sec — wasting CPU that the capture
        # thread desperately needs to recover.  Now we skip unchanged frames entirely.
        _last_sent = [0.0]  # Mutable container so closure can update it

        # ── Sync helper: runs ENTIRELY in thread pool ──────────────────────
        # Combines frame copy + draw boxes + flip + resize + JPEG encode
        # into one sync call so the async event loop never blocks.
        def _get_and_encode(cam_id: str, with_det: bool):
            """All CPU work in one shot — returns (jpeg_bytes, detection_results) or (None, None).

            - Acquires frame_lock to safely read last_frame
            - Skips if frame hasn't changed since last send
            - Draws cached detection boxes
            - Never touches FFmpeg/VideoCapture
            """
            svc = multi_camera_service
            if not svc or cam_id not in svc.cameras:
                return None, None

            camera = svc.cameras[cam_id]
            if not camera.is_connected:
                return None, None

            # Acquire frame lock to safely read the latest frame
            with camera.frame_lock:
                if camera.last_frame is None:
                    return None, None
                # Skip if this is the same frame we already sent
                if camera.last_frame_time <= _last_sent[0]:
                    return None, None
                frame = camera.last_frame.copy()
                _last_sent[0] = camera.last_frame_time

            face_results = None

            # Draw cached detection boxes (from background detection thread)
            if with_det and svc.face_recognizer:
                cached = svc.cached_detection_results.get(cam_id)
                if cached and (_time.time() - cached[2]) < 1.0:
                    face_results = cached[0]
                    if face_results:
                        # Smooth bbox positions so they glide between detection updates
                        smoothed = _bbox_smoother.smooth(face_results, _time.time())
                        frame = svc.face_recognizer.draw_face_boxes_with_authorizations(
                            frame, smoothed, cam_id
                        )

            # Flip in-place (saves ~1.3MB allocation per flip per frame)
            if svc.flip_vertical:
                cv2.flip(frame, 0, frame)
            if svc.flip_horizontal:
                cv2.flip(frame, 1, frame)

            # Resize for streaming (detection stays at full-res)
            _, w = frame.shape[:2]
            if w > 854:
                frame = cv2.resize(frame, (854, 480), interpolation=cv2.INTER_AREA)

            # JPEG encode
            ret, buf = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 65])
            if not ret:
                return None, face_results
            return buf.tobytes(), face_results

        loop = asyncio.get_event_loop()

        # ── Clock-based pacing ─────────────────────────────────────────────
        # Use monotonic clock so frame interval stays exactly target_interval
        # regardless of how long processing takes.
        next_frame_time = loop.time()

        while True:
            # ── Pace to next frame slot ────────────────────────────────────
            now = loop.time()
            sleep_dur = next_frame_time - now
            if sleep_dur > 0:
                await asyncio.sleep(sleep_dur)
            # If we fell behind (processing took too long), skip missed slots
            now = loop.time()
            if now - next_frame_time > target_interval * 2:
                next_frame_time = now  # Reset — don't try to catch up
            next_frame_time += target_interval

            if not multi_camera_service:
                continue

            # ── Status checks via get_camera_info ───────────────────────────
            cam_info = multi_camera_service.get_camera_info(camera_id)
            if not cam_info:
                await websocket.send_text(json.dumps({
                    "type": "error",
                    "camera_id": camera_id,
                    "message": "Camera not found",
                    "timestamp": datetime.now().isoformat()
                }))
                await asyncio.sleep(2)
                next_frame_time = loop.time()
                continue

            if not cam_info.get('is_connected'):
                # Distinguish manual stop from unexpected disconnect / still connecting
                if not cam_info.get('running'):
                    # Explicitly stopped by user — stop streaming
                    await websocket.send_text(json.dumps({
                        "type": "status",
                        "camera_id": camera_id,
                        "status": "stopped",
                        "message": "Camera stopped",
                        "timestamp": datetime.now().isoformat()
                    }))
                    break  # Exit the loop — no auto-reconnect for manual stop
                else:
                    # Still connecting or unexpected disconnect — keep waiting
                    await websocket.send_text(json.dumps({
                        "type": "status",
                        "camera_id": camera_id,
                        "status": "connecting",
                        "message": "Camera connecting… please wait",
                        "timestamp": datetime.now().isoformat()
                    }))
                await asyncio.sleep(2)
                next_frame_time = loop.time()
                continue

            # Check stale frame
            frame_age = cam_info.get('frame_age', 0)
            if frame_age > 5.0 and cam_info.get('has_frame'):
                await websocket.send_text(json.dumps({
                    "type": "status",
                    "camera_id": camera_id,
                    "status": "reconnecting",
                    "message": f"Camera stream recovering (frame age: {frame_age:.1f}s)",
                    "timestamp": datetime.now().isoformat()
                }))
                await asyncio.sleep(1)
                next_frame_time = loop.time()
                continue

            # ── Detection toggle ───────────────────────────────────────────
            with_detection = camera_detection_states.get(camera_id, False)
            if multi_camera_service:
                with_detection = with_detection or multi_camera_service.is_detection_enabled(camera_id)

            # ── Fast path: skip if frame hasn't changed ──────────────────
            # Avoids executor overhead (context switch + lock) when capture is stalled.
            # Reading a float is atomic in CPython, safe without lock.
            cam_obj = multi_camera_service.cameras.get(camera_id)
            if cam_obj and cam_obj.last_frame_time <= _last_sent[0]:
                continue  # Same frame — clock pacing handles sleep

            # ── ALL CPU work runs in thread pool (event loop stays free) ───
            try:
                jpeg_bytes, detection_results = await loop.run_in_executor(
                    _frame_executor, _get_and_encode, camera_id, with_detection
                )
            except Exception as frame_err:
                logger.warning(f"Error processing frame for {camera_id}: {frame_err}")
                continue

            if jpeg_bytes is not None:
                frame_count += 1
                if frame_count % 300 == 0:
                    logger.info(f"[WS] Sent {frame_count} frames for camera {camera_id}")

                # Send raw JPEG bytes as binary
                try:
                    await asyncio.wait_for(
                        websocket.send_bytes(jpeg_bytes),
                        timeout=2.0
                    )
                except asyncio.TimeoutError:
                    logger.debug(f"[WS] Send timeout for {camera_id}, client slow")
                    await asyncio.sleep(1)
                    next_frame_time = loop.time()
                    continue

                # Send detection metadata separately (less critical)
                if detection_results and len(detection_results) > 0:
                    try:
                        await asyncio.wait_for(
                            websocket.send_text(json.dumps({
                                "type": "detection_result",
                                "camera_id": camera_id,
                                "results": detection_results,
                                "timestamp": datetime.now().isoformat()
                            })),
                            timeout=2.0
                        )
                    except asyncio.TimeoutError:
                        pass

                no_frame_count = 0
            else:
                no_frame_count += 1
                if no_frame_count <= max_no_frame_warnings:
                    logger.warning(f"No frame available for camera {camera_id} (attempt {no_frame_count})")
                elif no_frame_count == max_no_frame_warnings + 1:
                    logger.warning(f"Suppressing further no-frame warnings for camera {camera_id}")

    except WebSocketDisconnect:
        logger.info(f"[WS] Camera WebSocket disconnected for camera {camera_id} (normal)")
    except Exception as e:
        logger.info(f"[WS] Camera WebSocket closed for {camera_id}: {type(e).__name__}: {e}")
    finally:
        _frame_executor.shutdown(wait=False)

# Function to broadcast detection results
async def broadcast_detection_results(detection_data):
    if active_connections:
        message = {
            "type": "detection_result",
            "results": detection_data.get("results", []),
            "stats": detection_data.get("stats", {
                "personsDetected": 0,
                "facesRecognized": len(detection_data.get("results", [])),
                "fps": detection_data.get("fps", 0),
                "detectionTime": detection_data.get("detection_time", 0)
            })
        }
        
        # Send to all connected clients
        disconnected = []
        for connection in active_connections:
            try:
                await connection.send_text(json.dumps(message))
            except Exception as e:
                logger.error(f"Error sending WebSocket message: {e}")
                disconnected.append(connection)
        
        # Remove disconnected clients
        for conn in disconnected:
            active_connections.remove(conn)

@app.get("/")
async def root():
    return {
        "message": "Face Recognition API",  # Updated message
        "version": settings.VERSION,
        "status": "running",
        "docs": "/docs",
        "redoc": "/redoc",
        "interface": "/static/"
    }

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        # Remove person_detector status
        "face_recognizer": "loaded" if face_recognizer else "not loaded",
        "database": "connected"
    }

@app.get("/system-info")
async def system_info():
    # Get camera info from multicam service
    from .api.camera import multi_camera_service
    camera_info = multi_camera_service.get_all_cameras_info() if multi_camera_service else None
    
    return {
        "project_name": "Face Recognition System",  # Updated name
        "version": settings.VERSION,
        "device": settings.DEVICE,
        # Remove YOLO model info
        "face_confidence_threshold": settings.FACE_CONFIDENCE_THRESHOLD,
        "database_url": settings.DATABASE_URL,
        "face_database_info": face_recognizer.get_database_info() if face_recognizer else None,
        "camera_info": camera_info
    }



if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.RELOAD
    )
# Remove these lines:
# app.include_router(area_router)
# app.include_router(area_auth_router)
