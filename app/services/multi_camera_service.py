import os

# Suppress FFmpeg H264 decode warnings — these are non-fatal warnings from
# corrupted/incomplete network packets on IP camera streams.
# Set BEFORE importing cv2 so FFmpeg picks them up on initialization.
os.environ["OPENCV_FFMPEG_LOGLEVEL"] = "-8"        # AV_LOG_QUIET
os.environ["OPENCV_LOG_LEVEL"] = "ERROR"            # OpenCV's own logging

import cv2
import numpy as np
import asyncio
from typing import Optional, Dict, Any, List
import logging
from concurrent.futures import ThreadPoolExecutor
import time
from urllib.parse import urlparse
import threading
from dataclasses import dataclass, field
from ..models.face_recognizer import OptimizedFaceRecognizer

logger = logging.getLogger(__name__)

# Suppress OpenCV's internal logging
try:
    cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
except Exception:
    pass

@dataclass
class CameraInfo:
    id: str
    url: str
    name: str
    is_connected: bool
    last_frame: Optional[np.ndarray] = None
    last_frame_time: float = 0.0  # Timestamp of last successful frame capture
    cap: Optional[cv2.VideoCapture] = None
    thread: Optional[threading.Thread] = None
    running: bool = False
    frame_lock: threading.Lock = field(default_factory=threading.Lock)
    consecutive_reconnect_failures: int = 0  # Track reconnection attempts
    needs_reconnect: bool = False  # Signal from watchdog to capture thread (thread-safe reconnection)
    last_error: str = ""  # Human-readable reason for last connection failure

class MultiCameraService:
    def __init__(self, face_recognizer: Optional[OptimizedFaceRecognizer] = None):
        self.cameras: Dict[str, CameraInfo] = {}
        self.executor = ThreadPoolExecutor(max_workers=10)
        self.running = True
        self.face_recognizer = face_recognizer
        self.frame_rate = 15  # Reduced from 30 for efficiency
        self.processing_resolution = (1280, 720)
        self.display_resolution = (1280, 720)
        self.flip_vertical = False
        self.flip_horizontal = True
        self.target_fps = 15  # Reduced from 30
        self.frame_skip = 1  # Store every frame for smooth streaming (detection runs separately)

        # === PERFORMANCE OPTIMIZATIONS ===
        # Detection runs at lower frequency than display
        self.detection_interval = 3  # Run detection every 3 frames (faster response with vectorized matching)
        self.detection_frame_counters: Dict[str, int] = {}
        self.cached_detection_results: Dict[str, tuple] = {}  # camera_id -> (results, annotated_frame, timestamp)
        self.detection_cache_ttl = 0.5  # Cache results for 0.5 seconds (tolerates slow detection on low-spec)

        # Logging rate limiting - prevent spamming database
        self.last_log_time: Dict[str, float] = {}  # "camera_id:person_id" -> last log timestamp
        self.log_cooldown = 5.0  # Only log same person every 5 seconds

        # Camera authorizations are checked in real-time during detection

        # === BACKGROUND DETECTION ===
        # Detection states tracked per camera - persists across WebSocket connections
        self.detection_enabled: Dict[str, bool] = {}
        # Background detection thread runs independently of WebSocket
        self._bg_detection_thread: Optional[threading.Thread] = None
        self._bg_detection_running = False
        
    def _format_camera_url(self, url: str) -> str:
        """Return camera URL exactly as provided without any formatting"""
        return url

    def start_background_detection(self):
        """Start the background detection thread that runs independently of WebSocket connections"""
        if self._bg_detection_running:
            logger.info("[BG_DETECT] Background detection already running")
            return
        self._bg_detection_running = True
        self._bg_detection_thread = threading.Thread(
            target=self._background_detection_loop,
            daemon=True,
            name="background_detection"
        )
        self._bg_detection_thread.start()
        logger.info(f"[BG_DETECT] Background detection thread started. Detection enabled for: {list(self.detection_enabled.keys())}")

    def stop_background_detection(self):
        """Stop the background detection thread"""
        self._bg_detection_running = False
        if self._bg_detection_thread and self._bg_detection_thread.is_alive():
            self._bg_detection_thread.join(timeout=5.0)
        logger.info("[BG_DETECT] Background detection thread stopped")

    def set_detection_enabled(self, camera_id: str, enabled: bool):
        """Enable or disable detection for a specific camera (persists across page navigation)"""
        self.detection_enabled[camera_id] = enabled
        logger.info(f"[BG_DETECT] Detection {'enabled' if enabled else 'disabled'} for camera {camera_id}")

    def is_detection_enabled(self, camera_id: str) -> bool:
        """Check if detection is enabled for a specific camera"""
        return self.detection_enabled.get(camera_id, False)

    def _background_detection_loop(self):
        """Background loop that continuously runs face detection on cameras with detection enabled.
        This runs independently of WebSocket connections, so detection continues even when
        the user navigates away from the live page.
        
        Also acts as a WATCHDOG: restarts dead capture threads and detects stale frames."""
        logger.info("[BG_DETECT] Background detection loop started")
        detection_interval_active = 1.0 / 10  # ~10 FPS loop rate when faces are present
        detection_interval_idle = 1.0 / 3     # ~3 FPS when no faces (saves GPU)
        loop_count = 0
        stale_frame_threshold = 5.0  # Frame older than 5s = stale (camera likely frozen)
        watchdog_interval = 30  # Check capture threads every 30 loops (~5 seconds)
        last_face_seen_time: Dict[str, float] = {}  # camera_id -> timestamp of last face detection
        prev_detection_frames: Dict[str, np.ndarray] = {}  # camera_id -> previous grayscale thumbnail for motion detection
        motion_threshold = 1.5  # Pixel difference threshold for static frame detection (lowered to catch slow face movements)

        # Face tracking: run heavy detection every Nth loop, reuse results between
        # This cuts actual GPU inference by ~66% while keeping smooth visual output
        full_detection_counter: Dict[str, int] = {}  # camera_id -> loop counter
        tracked_faces: Dict[str, List] = {}  # camera_id -> last full detection results
        FULL_DETECTION_EVERY = 1  # Run full detection+recognition every cycle for smooth tracking

        while self._bg_detection_running and self.running:
            try:
                loop_count += 1
                any_detection_active = False
                current_time = time.time()
                
                # === WATCHDOG: Restart dead capture threads ===
                if loop_count % watchdog_interval == 0:
                    for camera_id, camera in list(self.cameras.items()):
                        # Skip cameras that were manually stopped (running=False AND is_connected=False)
                        if not camera.running and not camera.is_connected:
                            continue
                        
                        thread_alive = camera.thread is not None and camera.thread.is_alive()

                        if not camera.is_connected and camera.running and not thread_alive:
                            # Camera intended to run but never connected (or lost connection without a thread)
                            # Try connecting it now — happens for cameras that fail on first add
                            logger.info(f"[WATCHDOG] Camera {camera.id} not connected but running=True, attempting connect...")
                            import asyncio as _asyncio
                            try:
                                loop = _asyncio.get_event_loop()
                                if loop.is_running():
                                    _asyncio.ensure_future(self.connect_camera(camera.id))
                                else:
                                    loop.run_until_complete(self.connect_camera(camera.id))
                            except Exception as reconnect_err:
                                logger.warning(f"[WATCHDOG] Reconnect attempt failed for {camera.id}: {reconnect_err}")
                        elif not thread_alive and camera.is_connected:
                            # Thread died but camera should still be running
                            logger.warning(f"[WATCHDOG] Capture thread DEAD for camera {camera.id}, restarting...")
                            camera.running = True  # Ensure running flag is set
                            self._start_capture_thread(camera)
                        elif camera.last_frame_time > 0 and (current_time - camera.last_frame_time) > stale_frame_threshold and thread_alive:
                            # Thread is alive but frames are stale — signal capture thread to reconnect
                            # NOTE: We do NOT call cap.release() here because the capture thread may be
                            # blocking on cap.read(). Releasing from another thread causes FFmpeg's
                            # async_lock assertion failure (pthread_frame.c:173). Instead, we set a flag
                            # that the capture thread checks and handles the reconnection itself.
                            if not camera.needs_reconnect:
                                logger.warning(f"[WATCHDOG] Stale frame for camera {camera.id} ({current_time - camera.last_frame_time:.1f}s old), signaling capture thread to reconnect...")
                                camera.needs_reconnect = True
                
                # Log status every 100 loops
                if loop_count % 100 == 0:
                    enabled_cams = [cid for cid, en in self.detection_enabled.items() if en]
                    logger.info(f"[BG_DETECT] Loop {loop_count}, enabled cameras: {enabled_cams}")
                
                for camera_id, enabled in list(self.detection_enabled.items()):
                    if not enabled:
                        continue
                    if camera_id not in self.cameras:
                        continue
                    camera = self.cameras[camera_id]
                    if not camera.is_connected:
                        continue
                    if camera.last_frame is None:
                        continue
                    
                    # Skip detection if frame is stale (capture thread is reconnecting)
                    if camera.last_frame_time > 0 and (current_time - camera.last_frame_time) > stale_frame_threshold:
                        continue

                    any_detection_active = True

                    # Check if we already have a fresh cached result
                    cached = self.cached_detection_results.get(camera_id)
                    if cached and (current_time - cached[2]) < self.detection_cache_ttl:
                        continue

                    # Run face detection on the latest frame
                    try:
                        with camera.frame_lock:
                            if camera.last_frame is None:
                                continue
                            frame = camera.last_frame.copy()

                        # Frame differencing: skip detection on static frames (no motion)
                        current_gray_small = cv2.cvtColor(cv2.resize(frame, (160, 90)), cv2.COLOR_BGR2GRAY)
                        prev_gray = prev_detection_frames.get(camera_id)
                        if prev_gray is not None:
                            diff = cv2.absdiff(prev_gray, current_gray_small)
                            motion_score = float(np.mean(diff))
                            if motion_score < motion_threshold:
                                # Static frame — skip detection entirely
                                continue
                        prev_detection_frames[camera_id] = current_gray_small

                        # Face tracking: only run full detection every Nth cycle
                        # Between full detections, reuse cached results (faces don't move
                        # much at 6 FPS — a few pixels at most). This saves ~66% GPU.
                        counter = full_detection_counter.get(camera_id, 0)
                        has_tracks = camera_id in tracked_faces and tracked_faces[camera_id]
                        run_full = (counter % FULL_DETECTION_EVERY == 0) or not has_tracks

                        if run_full:
                            _, face_results = self.face_recognizer.detect_and_draw_faces_with_areas(frame, camera_id)
                            tracked_faces[camera_id] = face_results
                        else:
                            # Reuse tracked results — still update the cache timestamp so
                            # WebSocket clients get smooth output without running inference
                            face_results = tracked_faces.get(camera_id, [])

                        full_detection_counter[camera_id] = counter + 1

                        # Cache detection results
                        self.cached_detection_results[camera_id] = (face_results, None, current_time)

                        # Track last face detection time for adaptive frequency
                        if face_results:
                            last_face_seen_time[camera_id] = current_time
                            if run_full:
                                self._log_detection_results_rate_limited(camera_id, face_results, current_time)
                            if loop_count % 20 == 0:
                                logger.info(f"[BG_DETECT] Detected {len(face_results)} faces on camera {camera_id}")

                    except Exception as e:
                        logger.error(f"[BG_DETECT] Error detecting on camera {camera_id}: {e}")

                # Adaptive detection frequency: faster when faces present, slower when idle
                any_recent_faces = any(
                    (current_time - last_face_seen_time.get(cid, 0)) < 3.0
                    for cid in self.detection_enabled if self.detection_enabled.get(cid)
                )
                detection_interval = detection_interval_active if any_recent_faces else detection_interval_idle
                time.sleep(detection_interval if any_detection_active else 1.0)

            except Exception as e:
                logger.error(f"[BG_DETECT] Error in background detection loop: {e}")
                time.sleep(1.0)

        logger.info("[BG_DETECT] Background detection loop ended")
    
    def generate_camera_id(self, url: str) -> str:
        """Generate a unique camera ID based on URL"""
        # Check if it's a local camera first (before parsing)
        if url.isdigit():
            return f"cam_local_{url}"
        
        parsed = urlparse(url)
        if parsed.hostname:
            # Special case: if hostname is a single digit, treat as local camera
            if parsed.hostname.isdigit():
                return f"cam_local_{parsed.hostname}"
            return f"cam_{parsed.hostname}_{parsed.port or 80}"
        else:
            # For local cameras (0, 1, 2, etc.)
            return f"cam_local_{url}"
    
    def test_camera_connection(self, camera_url: str) -> bool:
        """Test if a camera URL is reachable and can provide video stream"""
        try:
            logger.info(f"Testing camera connection for URL: {camera_url}")
            
            # Handle different URL formats for testing
            if camera_url.isdigit():
                logger.info(f"Testing local camera: {camera_url}")
                cap = cv2.VideoCapture(int(camera_url))
            else:
                logger.info(f"Testing IP camera: {camera_url}")
                
                # For IP webcams, try common endpoints if base URL is provided
                urls_to_try = [camera_url]
                
                # If URL doesn't end with a video endpoint, try common ones
                if not any(camera_url.endswith(endpoint) for endpoint in ['/video', '/mjpeg', '/stream']):
                    logger.info(f"URL doesn't have video endpoint, trying common paths...")
                    urls_to_try.extend([
                        f"{camera_url.rstrip('/')}/video",
                        f"{camera_url.rstrip('/')}/mjpeg", 
                        f"{camera_url.rstrip('/')}/stream"
                    ])
                
                # Try each URL
                for test_url in urls_to_try:
                    try:
                        logger.info(f"Attempting: {test_url}")
                        cap = cv2.VideoCapture(test_url)
                        
                        if cap.isOpened():
                            ret, frame = cap.read()
                            if ret and frame is not None:
                                logger.info(f"✓ Camera connection successful with: {test_url}")
                                cap.release()
                                return True
                        cap.release()
                    except Exception as url_error:
                        logger.debug(f"Failed with {test_url}: {url_error}")
                        continue
                
                logger.warning(f"Could not connect to camera with any URL variant")
                return False
            
            if not cap.isOpened():
                logger.warning(f"Could not open camera at {camera_url}")
                return False
            
            logger.info(f"Camera opened successfully, testing frame capture...")
            
            # Try to read a frame to verify the stream is working
            ret, frame = cap.read()
            cap.release()
            
            if ret and frame is not None:
                logger.info(f"✓ Camera connection test successful, frame shape: {frame.shape}")
                return True
            else:
                logger.warning(f"Could not read frame from camera at {camera_url}")
                return False
                
        except Exception as e:
            logger.error(f"Error testing camera connection for {camera_url}: {e}")
            import traceback
            logger.error(f"Full traceback: {traceback.format_exc()}")
            return False
    
    async def discover_cameras(self) -> List[Dict[str, Any]]:
        """Discover available cameras (local and common IP webcam ports)"""
        discovered = []
        
        # Check local cameras (0-5) with proper backend testing
        for i in range(6):
            try:
                # logger.info(f"Testing local camera {i}...")
                
                # Try different backends for better compatibility
                backends = [
                    cv2.CAP_DSHOW,    # DirectShow (Windows)
                    cv2.CAP_MSMF,     # Microsoft Media Foundation
                    cv2.CAP_ANY       # Any available backend
                ]
                
                camera_working = False
                for backend in backends:
                    try:
                        cap = cv2.VideoCapture(i, backend)
                        if cap.isOpened():
                            ret, frame = cap.read()
                            if ret and frame is not None and frame.size > 0:
                                # logger.info(f"Local camera {i} working with backend {backend}")
                                discovered.append({
                                    "id": f"cam_local_{i}",
                                    "url": str(i),
                                    "name": f"Local Camera {i}",
                                    "type": "local",
                                    "backend": backend,
                                    "frame_shape": frame.shape
                                })
                                camera_working = True
                                cap.release()
                                break
                        cap.release()
                    except Exception as backend_error:
                        logger.debug(f"Backend {backend} failed for camera {i}: {backend_error}")
                        if cap:
                            cap.release()
                        continue
                
                if camera_working:
                    logger.info(f"✓ Camera {i} discovered and working")
                else:
                    logger.debug(f"✗ Camera {i} not available")
                    
            except Exception as e:
                logger.debug(f"Local camera {i} not available: {e}")
        
        # logger.info(f"Camera discovery complete. Found {len(discovered)} cameras.")
        return discovered
    
    async def add_camera(self, url: str, name: str = None) -> str:
        """Add a new camera source"""
        # Format URL for IP cameras
        formatted_url = self._format_camera_url(url)
        camera_id = self.generate_camera_id(formatted_url)
        
        if camera_id in self.cameras:
            raise ValueError(f"Camera {camera_id} already exists")
        
        if name is None:
            name = f"Camera {len(self.cameras) + 1}"
        
        camera_info = CameraInfo(
            id=camera_id,
            url=formatted_url,
            name=name,
            is_connected=False,
            running=True  # Mark intended-running so WebSocket auto-reconnect activates
        )
        
        self.cameras[camera_id] = camera_info
        
        # Try to connect
        success = await self.connect_camera(camera_id)
        if success:
            logger.info(f"Successfully added and connected camera: {camera_id}")
        else:
            logger.warning(f"Added camera {camera_id} but connection failed")
        
        return camera_id
    
    async def connect_camera(self, camera_id: str) -> bool:
        """Connect to a specific camera"""
        if camera_id not in self.cameras:
            return False
        
        camera = self.cameras[camera_id]
        
        try:
            # Run connection in thread pool
            loop = asyncio.get_event_loop()
            success = await loop.run_in_executor(
                self.executor,
                self._connect_camera_sync,
                camera
            )
            
            if success:
                camera.is_connected = True
                camera.last_error = ""  # Clear any previous error
                # Start frame capture thread
                self._start_capture_thread(camera)
                # Auto-enable detection for this camera so it persists across page navigation
                if camera_id not in self.detection_enabled:
                    self.detection_enabled[camera_id] = True
                    logger.info(f"[CAMERA] Auto-enabled detection for camera: {camera_id}")
                logger.info(f"[CAMERA] Successfully connected to camera: {camera_id}")
                return True
            else:
                camera.is_connected = False
                logger.error(f"Failed to connect to camera: {camera_id}")
                return False
                
        except Exception as e:
            logger.error(f"Error connecting to camera {camera_id}: {e}")
            camera.is_connected = False
            return False
    
    def _connect_camera_sync(self, camera: CameraInfo) -> bool:
        """Synchronous camera connection"""
        try:
            logger.info(f"Attempting to connect to camera {camera.id} with URL: {camera.url}")
            
            # Handle different URL formats
            if camera.url.isdigit():
                # Local camera - try different backends for better compatibility
                camera_index = int(camera.url)
                logger.info(f"Connecting to local camera: {camera_index}")
                
                # Try different backends for local cameras (Windows compatibility)
                backends = [
                    cv2.CAP_DSHOW,    # DirectShow (Windows)
                    cv2.CAP_MSMF,     # Microsoft Media Foundation
                    cv2.CAP_ANY       # Any available backend
                ]
                
                cap = None
                for backend in backends:
                    try:
                        logger.info(f"Trying local camera {camera_index} with backend {backend}")
                        cap = cv2.VideoCapture(camera_index, backend)
                        
                        if cap.isOpened():
                            # Test if we can actually read a frame
                            ret, test_frame = cap.read()
                            if ret and test_frame is not None:
                                logger.info(f"Local camera {camera_index} connected successfully with backend {backend}")
                                break
                        
                        cap.release()
                        cap = None
                        
                    except Exception as backend_error:
                        logger.warning(f"Backend {backend} failed for camera {camera_index}: {backend_error}")
                        if cap:
                            cap.release()
                            cap = None
                        continue
                
                if cap is None:
                    logger.error(f"Failed to connect to local camera {camera_index} with any backend")
                    camera.last_error = f"Local camera {camera_index} not found or in use by another app"
                    return False
                    
            else:
                # IP camera - try multiple URL variants for IP webcam compatibility
                logger.info(f"Connecting to IP camera: {camera.url}")
                
                urls_to_try = [camera.url]
                
                # If URL doesn't end with a video endpoint, try common IP webcam endpoints
                if not any(camera.url.endswith(endpoint) for endpoint in ['/video', '/mjpeg', '/stream', '/axis-cgi/mjpg/video.cgi']):
                    logger.info(f"No video endpoint detected, trying common IP webcam paths...")
                    base_url = camera.url.rstrip('/')
                    urls_to_try.extend([
                        f"{base_url}/video",      # IP Webcam (Android)
                        f"{base_url}/mjpeg",      # Common MJPEG
                        f"{base_url}/stream",     # Generic stream
                    ])
                
                cap = None
                successful_url = None
                
                for test_url in urls_to_try:
                    try:
                        logger.info(f"Trying: {test_url}")
                        
                        # Force RTSP over TCP + low-latency FFmpeg flags
                        # These eliminate the 2-5 second RTSP buffering delay:
                        #   rtsp_transport;tcp  = TCP (reliable, no UDP packet drops)
                        #   fflags;nobuffer     = Don't buffer input (read frames immediately)
                        #   flags;low_delay     = Enable low-delay decoding mode
                        #   max_delay;0         = Zero demuxer delay (was 500ms)
                        #   reorder_queue_size;0 = Don't queue packets for reordering
                        #   analyzeduration;500000 = Only analyze 0.5s of stream (faster startup)
                        #   probesize;500000    = 500KB probe (faster startup)
                        #   stimeout;5000000    = 5s socket timeout
                        if 'rtsp://' in test_url.lower():
                            os.environ['OPENCV_FFMPEG_CAPTURE_OPTIONS'] = (
                                'rtsp_transport;tcp'
                                '|fflags;nobuffer'
                                '|flags;low_delay'
                                '|max_delay;0'
                                '|reorder_queue_size;0'
                                '|analyzeduration;500000'
                                '|probesize;500000'
                                '|stimeout;5000000'
                            )
                            # Try hardware-accelerated H.264 decode (DXVA2/NVDEC)
                            # At 2304x1296, software decode takes ~30-40ms/frame (can't keep up at 30fps!)
                            # Hardware decode takes ~2ms — this is THE key difference vs AgentDVR
                            try:
                                test_cap = cv2.VideoCapture(test_url, cv2.CAP_FFMPEG, [
                                    cv2.CAP_PROP_HW_ACCELERATION, cv2.VIDEO_ACCELERATION_ANY
                                ])
                                if test_cap.isOpened():
                                    logger.info(f"[CAMERA] Hardware-accelerated decode enabled for {test_url}")
                                else:
                                    test_cap.release()
                                    test_cap = cv2.VideoCapture(test_url, cv2.CAP_FFMPEG)
                            except Exception:
                                test_cap = cv2.VideoCapture(test_url, cv2.CAP_FFMPEG)
                        else:
                            test_cap = cv2.VideoCapture(test_url)
                        
                        # Set properties for IP cameras - small buffer + timeouts to prevent freezing
                        try:
                            test_cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                            # Set open/read timeouts to prevent blocking forever on network issues
                            test_cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000)
                            test_cap.set(cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000)
                        except Exception as e:
                            logger.debug(f"Could not set buffer/timeout properties: {e}")
                        
                        if test_cap.isOpened():
                            # For IP cameras, accept isOpened() as sufficient.
                            # Some RTSP streams buffer for 1-2s before the first frame
                            # arrives — failing the test here would reject a valid camera.
                            # The capture thread will verify actual frames come through.
                            logger.info(f"✓ Successfully opened stream: {test_url}")
                            cap = test_cap
                            successful_url = test_url
                            camera.url = test_url
                            break

                        test_cap.release()
                        
                    except Exception as url_error:
                        logger.warning(f"Failed to connect with {test_url}: {url_error}")
                        if test_cap:
                            test_cap.release()
                        continue
                
                if cap is None:
                    # Check if port is reachable to give a specific error
                    import socket
                    from urllib.parse import urlparse
                    parsed = urlparse(camera.url)
                    host = parsed.hostname or ''
                    port = parsed.port or 554
                    port_open = False
                    try:
                        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                        s.settimeout(2)
                        port_open = s.connect_ex((host, port)) == 0
                        s.close()
                    except Exception:
                        pass

                    if not port_open:
                        camera.last_error = f"Connection refused — port {port} on {host} is closed. Check that the camera is powered on and RTSP is enabled."
                    else:
                        camera.last_error = f"Port {port} on {host} is open but stream could not be read. Check username/password and stream path."

                    logger.error(f"Failed to connect to IP camera: {camera.last_error}")
                    return False
                
                logger.info(f"Connected to IP camera using URL: {successful_url}")
            
            if not cap.isOpened():
                logger.error(f"Failed to open camera {camera.id} - VideoCapture could not be opened")
                return False
            
            # logger.info(f"VideoCapture opened for camera {camera.id}, testing frame capture...")
            
            # For IP cameras we already validated isOpened() above.
            # Skip the blocking test-frame read so RTSP streams that buffer
            # before their first frame don't falsely fail the connection test.
            # The capture thread will handle frame retrieval.
            if camera.url.isdigit():
                # Local/webcam: do a quick test read
                ret, frame = cap.read()
                if not ret or frame is None:
                    logger.error(f"Failed to read initial frame from local camera {camera.id}")
                    cap.release()
                    return False
            else:
                logger.info(f"[CAMERA] Skipping test-frame read for IP camera {camera.id} — capture thread will verify")
            
            # Set camera properties (with error handling)
            try:
                # Always set buffer size to 1 to prevent stale frame accumulation
                try:
                    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                except Exception:
                    pass
                
                # For local cameras, be more lenient with property setting
                if camera.url.isdigit():
                    try:
                        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.processing_resolution[0])
                        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.processing_resolution[1])
                        cap.set(cv2.CAP_PROP_FPS, self.target_fps)
                    except Exception as local_prop_error:
                        logger.warning(f"Could not set some properties for local camera {camera.id}: {local_prop_error}")
                else:
                    # For IP cameras, set properties + read timeout to prevent freeze
                    cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.processing_resolution[0])
                    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.processing_resolution[1])
                    cap.set(cv2.CAP_PROP_FPS, self.target_fps)
                    try:
                        cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000)
                        cap.set(cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000)
                    except Exception:
                        logger.debug(f"Could not set timeout properties for {camera.id}")
                
                # Verify properties were set (but don't fail if we can't read them)
                try:
                    actual_width = cap.get(cv2.CAP_PROP_FRAME_WIDTH)
                    actual_height = cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
                    actual_fps = cap.get(cv2.CAP_PROP_FPS)
                except Exception as read_error:
                    logger.warning(f"Could not read camera properties for {camera.id}: {read_error}")
                    
            except Exception as prop_error:
                logger.warning(f"Could not set camera properties for {camera.id}: {prop_error}")
                if not camera.url.isdigit():
                    logger.error(f"Property setting failed for IP camera {camera.id}, this might cause issues")
            
            camera.cap = cap
            # logger.info(f"Camera {camera.id} connected successfully")
            return True
            
        except Exception as e:
            logger.error(f"Error in sync connection for {camera.id}: {e}")
            import traceback
            logger.error(f"Full traceback: {traceback.format_exc()}")
            return False
    
    def _start_capture_thread(self, camera: CameraInfo):
        """Start frame capture thread for a camera"""
        if camera.thread and camera.thread.is_alive():
            logger.debug(f"[CAMERA] Thread already running for camera {camera.id}")
            return

        # Clean up any potentially corrupted capture from dead thread
        # Safe because we confirmed above that the old thread is NOT alive
        if camera.cap:
            try:
                camera.cap.release()
            except Exception:
                pass
            camera.cap = None

        camera.needs_reconnect = False  # Start clean
        camera.running = True
        camera.thread = threading.Thread(
            target=self._capture_frames,
            args=(camera,),
            daemon=True,
            name=f"camera_capture_{camera.id}"
        )
        camera.thread.start()
        logger.info(f"[CAMERA] Capture thread started for camera {camera.id}")
    
    def _capture_frames(self, camera: CameraInfo):
        """Continuously capture frames from camera.

        Key design decisions to prevent freezing:
        - No time.sleep() on success — let cap.read() pace naturally via camera FPS
        - Thread-safe frame updates via frame_lock
        - NEVER breaks out of the loop — always retries reconnection with backoff
        - Tracks last_frame_time so stale frames can be detected
        - Uses RTSP over TCP for IP cameras (more reliable than UDP)
        - Buffer drain: after TCP stall, skip buffered frames to stay real-time
        """
        frame_counter = 0
        consecutive_failures = 0
        max_consecutive_failures = 10  # Reconnect faster
        is_ip_camera = not camera.url.isdigit()
        max_reconnect_attempts = 5  # Per reconnection cycle
        last_read_time = time.perf_counter()  # Track read timing for burst detection

        logger.info(f"[CAMERA] Starting frame capture thread for camera {camera.id} (IP={is_ip_camera})")

        while camera.running:
            try:
                # Check if watchdog signaled a reconnect (thread-safe: only this thread touches cap)
                if camera.needs_reconnect:
                    logger.info(f"[CAMERA] Watchdog requested reconnect for {camera.id}, releasing capture safely...")
                    try:
                        if camera.cap:
                            camera.cap.release()
                            camera.cap = None
                    except Exception:
                        camera.cap = None
                    camera.needs_reconnect = False
                    consecutive_failures = 0
                    time.sleep(1.0)  # Brief pause before reconnection
                    continue  # Loop will hit the "cap is None" check below and call _reconnect_capture

                # Check if capture is valid
                if not camera.cap or not camera.cap.isOpened():
                    logger.warning(f"[CAMERA] Capture not open for {camera.id}, attempting reconnection...")
                    if self._reconnect_capture(camera, is_ip_camera, max_reconnect_attempts):
                        consecutive_failures = 0
                        last_read_time = time.perf_counter()
                        continue
                    else:
                        # All reconnection attempts failed — wait longer before trying again
                        logger.error(f"[CAMERA] All reconnection attempts failed for {camera.id}, waiting 5s before retry...")
                        camera.consecutive_reconnect_failures += 1
                        # Exponential backoff: 5s, 10s, 15s... up to 30s
                        backoff = min(5 * camera.consecutive_reconnect_failures, 30)
                        time.sleep(backoff)
                        continue

                ret, frame = camera.cap.read()
                now = time.perf_counter()
                read_elapsed = now - last_read_time
                last_read_time = now

                if not ret or frame is None:
                    consecutive_failures += 1
                    if consecutive_failures <= 3:
                        logger.warning(f"Failed to read frame from {camera.id} (attempt {consecutive_failures})")

                    if consecutive_failures >= max_consecutive_failures:
                        logger.error(f"[CAMERA] Too many failures ({consecutive_failures}) for {camera.id}, reconnecting...")
                        # Release current capture and let the loop reconnect
                        try:
                            if camera.cap:
                                camera.cap.release()
                                camera.cap = None
                        except Exception:
                            camera.cap = None
                        consecutive_failures = 0
                        time.sleep(1.0)  # Brief pause before reconnection attempt
                    else:
                        time.sleep(0.05)
                    continue

                # SUCCESS - reset all failure counters
                if consecutive_failures > 0:
                    logger.info(f"Frame capture resumed for camera {camera.id} after {consecutive_failures} failures")
                consecutive_failures = 0
                camera.consecutive_reconnect_failures = 0

                # ── Buffer drain: skip to latest frame after TCP burst ──────
                # After a TCP retransmission stall, multiple frames arrive at once.
                # A read completing in <8ms means it came from the buffer (normal read
                # blocks ~33ms waiting for the camera). grab() advances without decoding
                # (much cheaper than read()), so we skip stale buffered frames and only
                # decode the final one. This prevents the "ruk ruk ke" stutter pattern.
                if is_ip_camera and read_elapsed < 0.008:
                    drained = 0
                    while drained < 8:
                        t = time.perf_counter()
                        grabbed = camera.cap.grab()
                        dt = time.perf_counter() - t
                        if not grabbed:
                            break
                        drained += 1
                        if dt >= 0.008:
                            break  # This grab blocked — we've reached real-time
                    if drained > 0:
                        # Retrieve only the latest frame (single decode)
                        ret, latest = camera.cap.retrieve()
                        if ret and latest is not None:
                            frame = latest
                        last_read_time = time.perf_counter()
                        logger.debug(f"[CAMERA] Drained {drained} buffered frames for {camera.id}")

                # Frame skipping for performance
                frame_counter += 1
                if frame_counter % self.frame_skip != 0:
                    continue

                # Log every 500 frames to monitor activity
                if frame_counter % 500 == 0:
                    logger.info(f"Captured {frame_counter} frames from camera {camera.id}")

                # Resize frame only if needed
                h, w = frame.shape[:2]
                if (w, h) != self.processing_resolution:
                    frame = cv2.resize(frame, self.processing_resolution)

                # Thread-safe frame update
                with camera.frame_lock:
                    camera.last_frame = frame
                    camera.last_frame_time = time.time()

            except Exception as e:
                logger.error(f"Error capturing frame from {camera.id}: {e}")
                consecutive_failures += 1
                time.sleep(0.1)

        logger.info(f"[CAMERA] Frame capture thread ended for camera {camera.id} (running=False)")

    def _reconnect_capture(self, camera: CameraInfo, is_ip_camera: bool, max_attempts: int = 5) -> bool:
        """Reconnect camera capture with multiple retry attempts. Returns True on success."""
        for attempt in range(1, max_attempts + 1):
            if not camera.running:
                return False
            
            logger.info(f"[CAMERA] Reconnection attempt {attempt}/{max_attempts} for {camera.id}")
            try:
                # Release existing capture
                if camera.cap:
                    try:
                        camera.cap.release()
                    except Exception:
                        pass
                    camera.cap = None
                
                time.sleep(min(attempt, 3))  # Increasing backoff: 1s, 2s, 3s, 3s, 3s
                
                if not is_ip_camera:
                    # Local camera
                    camera_index = int(camera.url)
                    for backend in [cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY]:
                        try:
                            cap = cv2.VideoCapture(camera_index, backend)
                            if cap.isOpened():
                                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                                ret, test = cap.read()
                                if ret and test is not None:
                                    camera.cap = cap
                                    camera.needs_reconnect = False
                                    logger.info(f"[CAMERA] Reconnected local camera {camera.id} (backend={backend})")
                                    return True
                            cap.release()
                        except Exception:
                            continue
                else:
                    # IP camera — use RTSP over TCP + low-latency flags
                    url = camera.url
                    if 'rtsp://' in url.lower():
                        os.environ['OPENCV_FFMPEG_CAPTURE_OPTIONS'] = (
                            'rtsp_transport;tcp'
                            '|fflags;nobuffer'
                            '|flags;low_delay'
                            '|max_delay;0'
                            '|reorder_queue_size;0'
                            '|analyzeduration;500000'
                            '|probesize;500000'
                            '|stimeout;5000000'
                        )

                    # Try hardware-accelerated decode (same as initial connect)
                    cap = None
                    try:
                        cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG, [
                            cv2.CAP_PROP_HW_ACCELERATION, cv2.VIDEO_ACCELERATION_ANY
                        ])
                        if not cap.isOpened():
                            cap.release()
                            cap = None
                    except Exception:
                        cap = None
                    if cap is None:
                        cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
                    if cap.isOpened():
                        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                        try:
                            cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000)
                            cap.set(cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000)
                        except Exception:
                            pass
                        ret, test = cap.read()
                        if ret and test is not None:
                            camera.cap = cap
                            camera.needs_reconnect = False
                            logger.info(f"[CAMERA] Reconnected IP camera {camera.id} (attempt {attempt})")
                            return True
                    try:
                        cap.release()
                    except Exception:
                        pass
                    
            except Exception as e:
                logger.error(f"[CAMERA] Reconnection attempt {attempt} failed for {camera.id}: {e}")
        
        return False
    
    async def get_frame(self, camera_id: str, with_face_detection: bool = True) -> Optional[np.ndarray]:
        """Get the latest frame from a specific camera with optional face detection"""
        if camera_id not in self.cameras:
            return None
        
        camera = self.cameras[camera_id]
        if not camera.is_connected:
            return None

        # Thread-safe frame read
        with camera.frame_lock:
            if camera.last_frame is None:
                return None
            frame = camera.last_frame.copy()
        
        # Apply face detection if enabled and face recognizer is available
        if with_face_detection and self.face_recognizer is not None:
            try:
                # Perform face recognition with area violation checking (without drawing restricted areas)
                annotated_frame, face_results = self.face_recognizer.detect_and_draw_faces_with_areas(frame, camera_id)
                
                # Log detection results if there are any faces detected
                if face_results:
                    self._log_detection_results(camera_id, face_results)
                
                # Apply flips AFTER text rendering to keep text upright
                if self.flip_vertical:
                    annotated_frame = cv2.flip(annotated_frame, 0)
                if self.flip_horizontal:
                    annotated_frame = cv2.flip(annotated_frame, 1)
                
                return annotated_frame
            except Exception as e:
                logger.error(f"Error in face detection for camera {camera_id}: {e}")
                # Apply flips to non-annotated frame too
                if self.flip_vertical:
                    frame = cv2.flip(frame, 0)
                if self.flip_horizontal:
                    frame = cv2.flip(frame, 1)
                return frame
        
        # Apply flips even when face detection is disabled
        if self.flip_vertical:
            frame = cv2.flip(frame, 0)
        if self.flip_horizontal:
            frame = cv2.flip(frame, 1)
        
        return frame
    
    async def get_frame_with_results(self, camera_id: str, with_face_detection: bool = True) -> tuple[Optional[np.ndarray], Optional[list]]:
        """Get the latest frame and detection results from a specific camera."""
        if camera_id not in self.cameras:
            return None, None

        camera = self.cameras[camera_id]
        if not camera.is_connected:
            return None, None

        # Thread-safe frame read
        with camera.frame_lock:
            if camera.last_frame is None:
                return None, None
            frame = camera.last_frame.copy()

        # Check for stale frame (camera capture may be reconnecting)
        current_time = time.time()
        if camera.last_frame_time > 0 and (current_time - camera.last_frame_time) > 5.0:
            # Frame is stale — still show it but don't run detection
            if self.flip_vertical:
                frame = cv2.flip(frame, 0)
            if self.flip_horizontal:
                frame = cv2.flip(frame, 1)
            return frame, None

        # Apply face detection if enabled and face recognizer is available
        if with_face_detection and self.face_recognizer is not None:
            try:
                cached = self.cached_detection_results.get(camera_id)
                if cached and (current_time - cached[2]) < 1.0:
                    face_results = cached[0]
                    if face_results:
                        annotated_frame = self.face_recognizer.draw_face_boxes_with_authorizations(frame, face_results, camera_id)
                    else:
                        annotated_frame = frame
                else:
                    annotated_frame = frame
                    face_results = None

                # Apply flips AFTER text rendering
                if self.flip_vertical:
                    annotated_frame = cv2.flip(annotated_frame, 0)
                if self.flip_horizontal:
                    annotated_frame = cv2.flip(annotated_frame, 1)

                return annotated_frame, face_results
            except Exception as e:
                logger.error(f"Error in face detection for camera {camera_id}: {e}")
                if self.flip_vertical:
                    frame = cv2.flip(frame, 0)
                if self.flip_horizontal:
                    frame = cv2.flip(frame, 1)
                return frame, None
        
        # Apply flips even when face detection is disabled
        if self.flip_vertical:
            frame = cv2.flip(frame, 0)
        if self.flip_horizontal:
            frame = cv2.flip(frame, 1)
        
        return frame, None
    
    async def get_all_frames(self, with_face_detection: bool = True) -> Dict[str, np.ndarray]:
        """Get latest frames from all connected cameras with optional face detection"""
        frames = {}
        for camera_id, camera in self.cameras.items():
            if not camera.is_connected:
                continue
            with camera.frame_lock:
                if camera.last_frame is None:
                    continue
                frame = camera.last_frame.copy()

            # Apply face detection if enabled and face recognizer is available
            if with_face_detection and self.face_recognizer is not None:
                try:
                    # Perform face detection with area checking (without drawing restricted areas)
                    annotated_frame, _ = self.face_recognizer.detect_and_draw_faces_with_areas(frame, camera_id)
                    # Apply flips AFTER text rendering to keep text upright
                    if self.flip_vertical:
                        annotated_frame = cv2.flip(annotated_frame, 0)
                    if self.flip_horizontal:
                        annotated_frame = cv2.flip(annotated_frame, 1)
                    
                    frames[camera_id] = annotated_frame
                except Exception as e:
                    logger.error(f"Error in face detection for camera {camera_id}: {e}")
                    # Apply flips to non-annotated frame too
                    if self.flip_vertical:
                        frame = cv2.flip(frame, 0)
                    if self.flip_horizontal:
                        frame = cv2.flip(frame, 1)
                    frames[camera_id] = frame
            else:
                # Apply flips even when face detection is disabled
                if self.flip_vertical:
                    frame = cv2.flip(frame, 0)
                if self.flip_horizontal:
                    frame = cv2.flip(frame, 1)
                frames[camera_id] = frame
        return frames
    
    def disconnect_camera(self, camera_id: str) -> bool:
        """Disconnect a specific camera"""
        if camera_id not in self.cameras:
            return False
        
        camera = self.cameras[camera_id]
        
        # Stop capture thread
        camera.running = False
        if camera.thread and camera.thread.is_alive():
            camera.thread.join(timeout=2.0)
        
        # Release camera
        if camera.cap:
            camera.cap.release()
            camera.cap = None
        
        camera.is_connected = False
        camera.last_frame = None
        camera.needs_reconnect = False  # Clear any pending reconnect signal

        # logger.info(f"Disconnected camera: {camera_id}")
        return True
    
    async def reconnect_camera(self, camera_id: str) -> bool:
        """Reconnect a specific camera"""
        if camera_id not in self.cameras:
            logger.error(f"Camera {camera_id} not found for reconnection")
            return False
        
        camera = self.cameras[camera_id]
        
        # Disconnect first if connected
        if camera.is_connected:
            self.disconnect_camera(camera_id)
        
        # Attempt to reconnect
        # logger.info(f"Attempting to reconnect camera: {camera_id}")
        success = await self.connect_camera(camera_id)
        
        if success:
            logger.info(f"Successfully reconnected camera: {camera_id}")
        else:
            logger.warning(f"Failed to reconnect camera: {camera_id}")
        
        return success
    
    def remove_camera(self, camera_id: str) -> bool:
        """Remove a camera completely"""
        if camera_id not in self.cameras:
            return False
        
        # Disconnect first
        self.disconnect_camera(camera_id)
        
        # Remove from cameras dict
        del self.cameras[camera_id]
        
        # logger.info(f"Removed camera: {camera_id}")
        return True
    
    def get_camera_info(self, camera_id: str) -> Optional[Dict[str, Any]]:
        """Get information about a specific camera"""
        if camera_id not in self.cameras:
            return None

        camera = self.cameras[camera_id]
        thread_alive = camera.thread is not None and camera.thread.is_alive()
        frame_age = (time.time() - camera.last_frame_time) if camera.last_frame_time > 0 else 0

        return {
            "camera_id": camera.id,
            "id": camera.id,
            "url": camera.url,
            "name": camera.name,
            "connected": camera.is_connected,
            "is_connected": camera.is_connected,
            "has_frame": camera.last_frame is not None,
            "thread_alive": thread_alive,
            "capture_opened": camera.cap.isOpened() if camera.cap else False,
            "running": camera.running,
            "frame_age": round(frame_age, 1),
            "is_stale": frame_age > 5.0 if camera.last_frame_time > 0 else False,
            "last_error": camera.last_error,
        }
    
    def get_all_cameras_info(self) -> List[Dict[str, Any]]:
        """Get information about all cameras"""
        return [self.get_camera_info(camera_id) for camera_id in self.cameras.keys()]
    
    def get_connected_cameras(self) -> List[str]:
        """Get list of connected camera IDs"""
        return [camera_id for camera_id, camera in self.cameras.items() if camera.is_connected]
    
    def set_flip_settings(self, vertical: bool, horizontal: bool):
        """Set flip settings for all cameras"""
        self.flip_vertical = vertical
        self.flip_horizontal = horizontal
    
    def set_frame_rate(self, fps: int):
        """Set target frame rate for all cameras"""
        self.target_fps = max(1, min(fps, 60))
    
    def set_resolution(self, width: int, height: int):
        """Set processing resolution for all cameras"""
        self.processing_resolution = (width, height)
    
    def disconnect_all(self):
        """Disconnect all cameras"""
        self.stop_background_detection()
        for camera_id in list(self.cameras.keys()):
            self.disconnect_camera(camera_id)
    
    def __del__(self):
        """Cleanup when service is destroyed"""
        self.stop_background_detection()
        self.disconnect_all()
        if hasattr(self, 'executor'):
            self.executor.shutdown(wait=False)

    def _log_detection_results_rate_limited(self, camera_id: str, face_results: List[Dict], current_time: float) -> None:
        """Rate-limited logging to prevent database spam - only logs each person once per cooldown period"""
        faces_to_log = []

        for face in face_results:
            person_id = face.get('person_id')
            is_unknown = face.get('is_unknown', False)

            # Create unique key for this camera+person combination
            if is_unknown:
                log_key = f"{camera_id}:unknown"
            else:
                log_key = f"{camera_id}:{person_id}"

            # Check if we should log this detection
            last_logged = self.last_log_time.get(log_key, 0)
            if current_time - last_logged >= self.log_cooldown:
                faces_to_log.append(face)
                self.last_log_time[log_key] = current_time

        # Only log faces that passed rate limiting
        if faces_to_log:
            self._log_detection_results(camera_id, faces_to_log)

    def _log_detection_results(self, camera_id: str, face_results: List[Dict]) -> None:
        """Log face detection results with camera-level and area-level authorization status"""
        try:
            from app.database.database import SessionLocal
            from app.database.models import DetectionLog, Person, CameraAuthorization
            from datetime import datetime
            import json

            db = SessionLocal()
            try:
                for face in face_results:
                    person_id = face.get('person_id')
                    is_unknown = face.get('is_unknown', False) or not person_id

                    if is_unknown:
                        # Log unknown person detection
                        detection_log = DetectionLog(
                            timestamp=datetime.now(),
                            person_id=None,
                            person_name="Unknown Person",
                            camera_id=camera_id,
                            detection_type="face_recognition",
                            confidence_score=face.get('confidence', 0.0),
                            is_authorized=0,
                            alert_type="unknown_person",
                            additional_data=json.dumps({'is_unknown': True})
                        )
                        db.add(detection_log)
                        logger.info(f"UNKNOWN PERSON detected on camera {camera_id}")

                    elif person_id:
                        person = db.query(Person).filter(Person.id == person_id).first()
                        if person:
                            # Get authorization info from face results (already computed)
                            is_camera_authorized = face.get('is_camera_authorized', False)
                            is_area_violator = face.get('is_area_violator', False)
                            area_violations = face.get('area_violations', [])
                            authorization_status = face.get('authorization_status', 'unauthorized')

                            # Fall back to checking camera authorization if not in face results
                            if 'is_camera_authorized' not in face:
                                # Use area_checker which handles time schedules
                                try:
                                    from app.services.area_checker import area_checker
                                    is_camera_authorized = area_checker.check_camera_authorization(camera_id, person_id)
                                except Exception:
                                    camera_auth = db.query(CameraAuthorization).filter(
                                        CameraAuthorization.person_id == person_id,
                                        CameraAuthorization.camera_id == camera_id
                                    ).first()
                                    is_camera_authorized = camera_auth is not None and camera_auth.authorized == 1

                            # Determine is_authorized (1 for authorized, 0 for not)
                            is_authorized = 1 if (is_camera_authorized and not is_area_violator) else 0

                            # Determine alert type
                            if is_area_violator:
                                alert_type = "area_violation"
                            elif not is_camera_authorized:
                                alert_type = "unauthorized_access"
                            else:
                                alert_type = "normal_detection"

                            # Build additional data for area violations
                            additional_data = None
                            if area_violations:
                                additional_data = json.dumps({
                                    'area_violations': area_violations,
                                    'is_area_violator': is_area_violator
                                })

                            detection_log = DetectionLog(
                                timestamp=datetime.now(),
                                person_id=person.id,
                                person_name=person.name,
                                camera_id=camera_id,
                                detection_type="face_recognition",
                                confidence_score=face['confidence'],
                                is_authorized=is_authorized,
                                alert_type=alert_type,
                                additional_data=additional_data
                            )
                            db.add(detection_log)

                            # Log alerts
                            if is_area_violator:
                                area_names = [v.get('area_name', 'Unknown Area') for v in area_violations]
                                logger.warning(f"AREA VIOLATION: {person.name} (ID: {person_id}) detected in restricted area(s): {', '.join(area_names)} on camera {camera_id}")
                            elif not is_camera_authorized:
                                logger.warning(f"UNAUTHORIZED ACCESS: {person.name} (ID: {person_id}) detected on camera {camera_id}")

                db.commit()
            finally:
                db.close()
        except Exception as e:
            logger.error(f"Error logging detection results: {e}")