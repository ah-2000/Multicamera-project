import cv2
import numpy as np
from PIL import Image, ImageEnhance
import pickle
import os
from typing import List, Tuple, Dict, Optional
import logging
import time
from insightface.app import FaceAnalysis
import threading
from concurrent.futures import ThreadPoolExecutor
import queue
from functools import lru_cache
from collections import deque
import torch

logger = logging.getLogger(__name__)

class FaceDatabaseManager:
    def __init__(self):
        self.face_database: Dict[str, List[np.ndarray]] = {}

    def add_person(self, name: str, embeddings: List[np.ndarray]):
        self.face_database[name] = embeddings
        # logger.info(f"Added person '{name}' with {len(embeddings)} embeddings.")

    def remove_person(self, name: str):
        if name in self.face_database:
            del self.face_database[name]
            # logger.info(f"Removed person '{name}' from database.")
        else:
            logger.warning(f"Person '{name}' not found in database.")

    def list_persons(self) -> List[str]:
        return list(self.face_database.keys())

    def save_database(self, filepath: str):
        try:
            with open(filepath, 'wb') as f:
                pickle.dump(self.face_database, f)
            # logger.info(f"Database saved to {filepath}.")
        except Exception as e:
            logger.error(f"Error saving database: {e}")

    def load_database(self, filepath: str):
        try:
            with open(filepath, 'rb') as f:
                self.face_database = pickle.load(f)
            # logger.info(f"Database loaded from {filepath}.")
        except Exception as e:
            logger.error(f"Error loading database: {e}")

class OptimizedFaceRecognizer:
    def __init__(self, device: str = 'cuda', confidence_threshold: float = 0.55):
        self.device = device if torch.cuda.is_available() else 'cpu'
        # logger.info(f'CUDA available: {torch.cuda.is_available()}')
        # logger.info(f'Using device: {self.device}')

        # Initialize InsightFace with GPU support
        # Model and detection size are configurable via config.py / .env
        from ..core.config import settings
        model_name = getattr(settings, 'FACE_MODEL_NAME', 'buffalo_l')
        det_size_val = getattr(settings, 'FACE_DET_SIZE', 640)
        use_tensorrt = getattr(settings, 'FACE_USE_TENSORRT', True)
        logger.info(f"Loading InsightFace model: {model_name}, det_size: {det_size_val}x{det_size_val}, device: {self.device}")

        # Build provider list — TensorRT > CUDA > CPU (auto-fallback)
        providers = self._build_providers(use_tensorrt)
        logger.info(f"ONNX Runtime providers: {[p if isinstance(p, str) else p[0] for p in providers]}")

        self.app = FaceAnalysis(
            name=model_name,
            providers=providers,
            allowed_modules=['detection', 'recognition']
        )
        self.app.prepare(ctx_id=0 if self.device == 'cuda' else -1, det_size=(det_size_val, det_size_val))

        # Detection threshold: 0.5 (default) to reduce false positives
        # Higher threshold = fewer false detections (hands, objects mistaken as faces)
        for model in self.app.models.values():
            if hasattr(model, 'det_thresh'):
                model.det_thresh = 0.40  # Balanced: catches real faces, skips noise
            if hasattr(model, 'nms_thresh'):
                model.nms_thresh = 0.4  # Standard NMS threshold
        
        self.confidence_threshold = confidence_threshold
        
        # Performance monitoring (bounded to prevent memory leak over hours of operation)
        self.performance_stats = {
            'detection_times': deque(maxlen=100),
            'recognition_times': deque(maxlen=100),
            'total_detections': 0,
            'successful_recognitions': 0
        }
        
        # Thread pool for async processing
        self.executor = ThreadPoolExecutor(max_workers=2)
        
        # Frame processing queue
        self.frame_queue = queue.Queue(maxsize=2)
        self.result_queue = queue.Queue(maxsize=5)
        
        # Processing parameters
        self.max_image_size = 1920  # Increased for better long-range detection (matches 1080p camera)
        
        # Initialize face database manager
        self.db_manager = FaceDatabaseManager()

        # Pre-computed flattened embedding matrix for fast vectorized matching
        self._db_embeddings = None  # np.ndarray of shape (N, 512)
        self._db_person_ids = []    # list of person_id strings

        # Per-person average embeddings for stable recognition
        self._person_avg_embeddings = None  # np.ndarray of shape (P, 512) where P = unique persons
        self._person_avg_ids = []           # list of person_id strings (unique)
        # Per-person index ranges in _db_embeddings for top-k matching
        self._person_embedding_ranges: Dict[str, List[int]] = {}  # person_id -> list of indices

        # Initialize face embeddings storage (for backward compatibility)
        self.face_embeddings_normalized = {}
        
        # logger.info(f"Optimized FaceRecognizer initialized with InsightFace on device: {self.device}")

    def _build_providers(self, use_tensorrt: bool) -> list:
        """Build ONNX Runtime execution provider list with auto-fallback.

        Priority: TensorRT (FP16) > CUDA > CPU
        TensorRT gives 2-5x speedup over plain CUDA with zero accuracy loss.
        First run builds engine cache (~1-3 min), subsequent runs are instant.
        """
        providers = []

        if use_tensorrt and self.device == 'cuda':
            try:
                import onnxruntime
                available = onnxruntime.get_available_providers()
                if 'TensorrtExecutionProvider' in available:
                    # Ensure TensorRT cache directory exists
                    trt_cache_dir = os.path.join('data', 'trt_cache')
                    os.makedirs(trt_cache_dir, exist_ok=True)

                    providers.append(('TensorrtExecutionProvider', {
                        'trt_max_workspace_size': 2 * 1024 * 1024 * 1024,  # 2GB
                        'trt_fp16_enable': True,  # FP16 = ~2x faster, negligible accuracy loss
                        'trt_engine_cache_enable': True,  # Cache compiled engines
                        'trt_engine_cache_path': trt_cache_dir,
                    }))
                    logger.info("TensorRT provider available — using FP16 acceleration")
                else:
                    logger.info("TensorRT not available, falling back to CUDA")
            except Exception as e:
                logger.warning(f"TensorRT check failed: {e}, falling back to CUDA")

        if self.device == 'cuda':
            providers.append(('CUDAExecutionProvider', {
                'arena_extend_strategy': 'kSameAsRequested',
            }))

        providers.append('CPUExecutionProvider')
        return providers

    def _rebuild_db_cache(self):
        """Pre-compute flattened embedding matrix AND per-person averages for robust matching"""
        all_embeddings = []
        all_person_ids = []
        person_embeddings_map: Dict[str, List[np.ndarray]] = {}
        self._person_embedding_ranges = {}  # Reset before rebuilding
        
        for person_id_str, embeddings_list in self.db_manager.face_database.items():
            for emb in embeddings_list:
                if isinstance(emb, dict):
                    continue
                if not isinstance(emb, np.ndarray):
                    try:
                        emb = np.array(emb)
                    except:
                        continue
                idx = len(all_embeddings)
                all_embeddings.append(emb)
                all_person_ids.append(person_id_str)
                
                if person_id_str not in person_embeddings_map:
                    person_embeddings_map[person_id_str] = []
                person_embeddings_map[person_id_str].append(emb)
                
                if person_id_str not in self._person_embedding_ranges:
                    self._person_embedding_ranges[person_id_str] = []
                self._person_embedding_ranges[person_id_str].append(idx)

        if all_embeddings:
            self._db_embeddings = np.array(all_embeddings)
            self._db_person_ids = all_person_ids
            
            # Build per-person average embeddings for stable matching
            avg_embeddings = []
            avg_ids = []
            for pid, embs in person_embeddings_map.items():
                avg_emb = np.mean(embs, axis=0)
                avg_emb = avg_emb / np.linalg.norm(avg_emb)  # Re-normalize
                avg_embeddings.append(avg_emb)
                avg_ids.append(pid)
            self._person_avg_embeddings = np.array(avg_embeddings)
            self._person_avg_ids = avg_ids
            
            logger.info(f"DB cache rebuilt: {len(all_embeddings)} embeddings for {len(avg_ids)} persons (with per-person averages)")
        else:
            self._db_embeddings = None
            self._db_person_ids = []
            self._person_avg_embeddings = None
            self._person_avg_ids = []
            self._person_embedding_ranges = {}

    def _calculate_iou(self, box1: List[float], box2: List[float]) -> float:
        """Calculate Intersection over Union between two bounding boxes [x1, y1, x2, y2]"""
        x1_1, y1_1, x2_1, y2_1 = box1
        x1_2, y1_2, x2_2, y2_2 = box2

        # Calculate intersection
        x1_i = max(x1_1, x1_2)
        y1_i = max(y1_1, y1_2)
        x2_i = min(x2_1, x2_2)
        y2_i = min(y2_1, y2_2)

        if x2_i <= x1_i or y2_i <= y1_i:
            return 0.0

        intersection = (x2_i - x1_i) * (y2_i - y1_i)

        # Calculate union
        area1 = (x2_1 - x1_1) * (y2_1 - y1_1)
        area2 = (x2_2 - x1_2) * (y2_2 - y1_2)
        union = area1 + area2 - intersection

        return intersection / union if union > 0 else 0.0

    def _calculate_overlap_ratio(self, box1: List[float], box2: List[float]) -> float:
        """Calculate overlap ratio - intersection over minimum area (catches contained boxes)"""
        x1_1, y1_1, x2_1, y2_1 = box1
        x1_2, y1_2, x2_2, y2_2 = box2

        # Calculate intersection
        x1_i = max(x1_1, x1_2)
        y1_i = max(y1_1, y1_2)
        x2_i = min(x2_1, x2_2)
        y2_i = min(y2_1, y2_2)

        if x2_i <= x1_i or y2_i <= y1_i:
            return 0.0

        intersection = (x2_i - x1_i) * (y2_i - y1_i)

        # Calculate areas
        area1 = (x2_1 - x1_1) * (y2_1 - y1_1)
        area2 = (x2_2 - x1_2) * (y2_2 - y1_2)
        min_area = min(area1, area2)

        # Return intersection over minimum area - catches when small box is inside large box
        return intersection / min_area if min_area > 0 else 0.0

    def _remove_overlapping_detections(self, results: List[Dict], overlap_threshold: float = 0.5) -> List[Dict]:
        """Remove overlapping detections, keeping the one with higher confidence.
        Uses overlap ratio (intersection/min_area) to catch contained boxes."""
        if len(results) <= 1:
            return results

        # Sort by confidence (highest first)
        sorted_results = sorted(results, key=lambda x: x.get('confidence', 0), reverse=True)

        filtered = []
        for result in sorted_results:
            bbox = result.get('bbox', [])
            if len(bbox) < 4:
                continue

            # Check if this detection overlaps with any already accepted detection
            is_duplicate = False
            for accepted in filtered:
                accepted_bbox = accepted.get('bbox', [])
                if len(accepted_bbox) >= 4:
                    # Use overlap ratio - catches when small box is inside large box
                    overlap = self._calculate_overlap_ratio(bbox, accepted_bbox)
                    if overlap > overlap_threshold:
                        is_duplicate = True
                        break

            if not is_duplicate:
                filtered.append(result)

        return filtered

    # In-memory authorization cache to avoid DB queries every frame
    _auth_cache: Dict[str, Dict[int, bool]] = {}  # camera_id -> {person_id: authorized}
    _auth_cache_time: float = 0
    _auth_cache_ttl: float = 10.0  # Refresh cache every 10 seconds

    def _refresh_auth_cache(self):
        """Reload authorization cache from database (called every ~10 seconds, not every frame)"""
        try:
            from ..database.database import SessionLocal
            from ..database.models import CameraAuthorization

            db = SessionLocal()
            try:
                all_auths = db.query(CameraAuthorization).all()
            finally:
                db.close()

            cache = {}
            for auth in all_auths:
                if auth.camera_id not in cache:
                    cache[auth.camera_id] = {}
                cache[auth.camera_id][auth.person_id] = (auth.authorized == 1)

            OptimizedFaceRecognizer._auth_cache = cache
            OptimizedFaceRecognizer._auth_cache_time = time.time()
        except Exception as e:
            logger.error(f"Error refreshing auth cache: {e}")

    def check_authorizations(self, camera_id: str, recognition_results: List[Dict], image_width: int = 640, image_height: int = 480) -> List[Dict]:
        """Check camera-level and area-level authorizations for detected persons"""
        enhanced_results = []

        # Refresh authorization cache if stale (every 10 seconds instead of every frame)
        current_time = time.time()
        if current_time - OptimizedFaceRecognizer._auth_cache_time > OptimizedFaceRecognizer._auth_cache_ttl:
            self._refresh_auth_cache()

        # Import area checker and refresh its data on same 10s cycle as auth cache
        # Previously: loaded from DB EVERY FRAME (6x/sec = 360 DB queries/min)
        # Now: cached in memory, refreshed every 10 seconds
        try:
            from ..services.area_checker import area_checker
            if not hasattr(OptimizedFaceRecognizer, '_area_cache_time'):
                OptimizedFaceRecognizer._area_cache_time = 0
            if current_time - OptimizedFaceRecognizer._area_cache_time > 10.0:
                area_checker.load_all_restricted_areas()
                area_checker.load_area_authorizations()
                area_checker.load_authorization_schedules()
                OptimizedFaceRecognizer._area_cache_time = current_time
        except Exception as e:
            logger.error(f"Error loading area checker: {e}")
            area_checker = None

        for result in recognition_results:
            enhanced_result = result.copy()
            person_id = result.get('person_id', None)
            bbox = result.get('bbox', [])

            # Check camera-level authorization
            # Uses area_checker which handles BOTH static auth records AND time schedules.
            # Falls back to memory cache if area_checker is unavailable.
            is_camera_authorized = False
            if person_id:
                if area_checker:
                    is_camera_authorized = area_checker.check_camera_authorization(camera_id, person_id)
                else:
                    camera_auths = OptimizedFaceRecognizer._auth_cache.get(camera_id, {})
                    is_camera_authorized = camera_auths.get(person_id, False)

            # Check area-level authorization
            is_area_violator = False
            area_violations = []
            areas_detected = []

            if area_checker and len(bbox) >= 4:
                try:
                    # Convert bbox to int list for area checking
                    bbox_int = [int(b) for b in bbox]
                    area_status = area_checker.check_area_violations(
                        camera_id=camera_id,
                        face_bbox=bbox_int,
                        person_id=person_id,
                        image_width=image_width,
                        image_height=image_height
                    )
                    is_area_violator = area_status.get('is_area_violator', False)
                    area_violations = area_status.get('area_violations', [])
                    areas_detected = area_status.get('areas_detected', [])
                except Exception as e:
                    logger.error(f"Error checking area authorization: {e}")

            # Determine overall authorization status
            # Unknown person (not in database) - special status
            if not person_id:
                authorization_status = 'unknown'
            # Person is unauthorized if they don't have camera authorization OR if they're an area violator
            elif not is_camera_authorized or is_area_violator:
                authorization_status = 'unauthorized'
            else:
                authorization_status = 'authorized'

            # Add all authorization info to result
            enhanced_result['is_camera_authorized'] = is_camera_authorized
            enhanced_result['is_area_violator'] = is_area_violator
            enhanced_result['area_violations'] = area_violations
            enhanced_result['areas_detected'] = areas_detected
            enhanced_result['authorization_status'] = authorization_status
            enhanced_result['is_unknown'] = not person_id

            enhanced_results.append(enhanced_result)

        return enhanced_results

    # In-memory person name cache — avoids DB query on every frame
    _person_name_cache: Dict[int, str] = {}
    _person_name_cache_time: float = 0
    _person_name_cache_ttl: float = 10.0  # Refresh every 10 seconds

    def _get_person_name_by_id(self, person_id: int) -> str:
        """Get person name — cached in memory, refreshed every 10 seconds.
        Previously this hit the database on EVERY FRAME (12x/sec per face = major lag)."""
        current_time = time.time()
        if current_time - OptimizedFaceRecognizer._person_name_cache_time > OptimizedFaceRecognizer._person_name_cache_ttl:
            try:
                from ..database.database import SessionLocal
                from ..database.models import Person
                db = SessionLocal()
                try:
                    all_persons = db.query(Person.id, Person.name).all()
                finally:
                    db.close()
                OptimizedFaceRecognizer._person_name_cache = {p.id: p.name for p in all_persons}
                OptimizedFaceRecognizer._person_name_cache_time = current_time
            except Exception as e:
                logger.error(f"Error refreshing person name cache: {e}")

        return OptimizedFaceRecognizer._person_name_cache.get(person_id, "Unknown")

    def draw_face_boxes_with_authorizations(self, image: np.ndarray, recognition_results: List[Dict], camera_id: str = None) -> np.ndarray:
        """Draw bounding boxes with authorization status indicators.
        Draws directly on the input image (caller should pass a copy if needed)."""
        annotated_image = image  # Draw in-place — caller already copied the frame

        # Note: authorizations are already checked before calling this method
        # No need to check again to avoid duplicates

        for result in recognition_results:
            bbox = result['bbox']
            person_id = result.get('person_id')
            confidence = result.get('confidence', 0.0)
            authorization_status = result.get('authorization_status', 'unknown')
            is_area_violator = result.get('is_area_violator', False)
            area_violations = result.get('area_violations', [])
            areas_detected = result.get('areas_detected', [])
            is_camera_authorized = result.get('is_camera_authorized', False)

            is_unknown = result.get('is_unknown', False) or not person_id
            if person_id and not is_unknown:
                person_name = self._get_person_name_by_id(person_id)
            else:
                person_name = "Unknown Person"

            # Extract coordinates
            x1, y1, x2, y2 = map(int, bbox)

            # Determine color and status text based on camera and area authorization
            if is_unknown or authorization_status == 'unknown':
                color = (0, 165, 255)  # Orange for unknown faces (BGR)
                status_text = "UNKNOWN PERSON"
            elif is_area_violator:
                color = (0, 0, 255)  # Red for area violation (same as unauthorized)
                status_text = "UNAUTHORIZED"
            elif is_camera_authorized or authorization_status == 'authorized':
                color = (0, 255, 0)  # Green for authorized
                status_text = "AUTHORIZED"
            else:
                color = (0, 0, 255)  # Red for unauthorized
                status_text = "UNAUTHORIZED"

            # Create main label with NAME and confidence (or just "Unknown Person" for unknowns)
            if is_unknown:
                main_label = "Unknown Person"
            else:
                main_label = f"{person_name} ({confidence:.0%})"
            
            # Create status label
            status_label = status_text

            thickness = 2
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.5

            # Draw bounding box
            cv2.rectangle(annotated_image, (x1, y1), (x2, y2), color, thickness)

            # Only show name label (status shown via color)
            labels = [main_label, status_label]
            
            # Calculate label sizes and positions
            label_height = 20
            total_height = len(labels) * label_height + 10
            
            # Position labels above the bounding box if there's space, otherwise below
            if y1 - total_height > 10:
                label_start_y = y1 - 10
                label_direction = -1  # Going up
            else:
                label_start_y = y2 + 25
                label_direction = 1   # Going down
            
            # Draw each label
            for i, label in enumerate(labels):
                label_y = label_start_y + (i * label_height * label_direction)
                label_size = cv2.getTextSize(label, font, font_scale, 2)[0]
                
                # Draw label background
                bg_y1 = label_y - label_height + 5 if label_direction == -1 else label_y - 15
                bg_y2 = label_y + 5 if label_direction == -1 else label_y + 5
                
                cv2.rectangle(annotated_image, 
                             (x1, bg_y1), 
                             (x1 + label_size[0] + 10, bg_y2), 
                             color, -1)
                
                # Draw label text
                text_y = label_y - 5 if label_direction == -1 else label_y - 2
                cv2.putText(annotated_image, label, (x1 + 5, text_y), 
                           font, font_scale, (255, 255, 255), 2)
        
        return annotated_image

    def detect_and_draw_faces_with_areas(self, image: np.ndarray, camera_id: str = None) -> Tuple[np.ndarray, List[Dict]]:
        """Enhanced detection with area restriction checking"""
        # Perform face recognition
        recognition_results = self.recognize_faces(image)

        # Get image dimensions for area checking
        image_height, image_width = image.shape[:2]

        # Check authorizations and get enhanced results with authorization status (including area checking)
        enhanced_results = self.check_authorizations(
            camera_id,
            recognition_results,
            image_width=image_width,
            image_height=image_height
        ) if camera_id else recognition_results

        # Draw enhanced bounding boxes using the enhanced results
        annotated_image = self.draw_face_boxes_with_authorizations(image, enhanced_results, camera_id)

        return annotated_image, enhanced_results

    def detect_faces_insightface(self, image: np.ndarray) -> List[Tuple[np.ndarray, np.ndarray]]:
        """Face detection using InsightFace only"""
        start_time = time.time()
        try:
            # Apply low-light enhancement if needed
            enhanced_image = self._enhance_low_light(image) if len(image.shape) == 3 else image

            # Use InsightFace for detection - it has built-in NMS
            faces = self.app.get(enhanced_image)
            
            logger.debug(f"InsightFace detected {len(faces)} faces")
            
            faces_data = []
            h, w = enhanced_image.shape[:2]
            image_area = h * w
            image_diagonal = (h**2 + w**2) ** 0.5
            
            for face in faces:
                # Extract bounding box
                bbox = face.bbox.astype(int)
                x1, y1, x2, y2 = bbox
                
                # Calculate face box area
                box_width = x2 - x1
                box_height = y2 - y1
                box_area = box_width * box_height
                box_diagonal = (box_width**2 + box_height**2) ** 0.5
                
                # Filter out unrealistically large detections (likely false positives)
                # Face should typically be less than 25% of image area
                if box_area > image_area * 0.25:
                    logger.debug(f"Skipping oversized detection: {box_width}x{box_height} (area: {box_area}, {(box_area/image_area)*100:.1f}% of image)")
                    continue
                
                # Filter out boxes that are too large relative to image dimensions
                if box_diagonal > image_diagonal * 0.6:
                    logger.debug(f"Skipping detection with large diagonal: {box_diagonal:.0f} vs image diagonal {image_diagonal:.0f}")
                    continue
                
                # Filter out detections that are too wide relative to height (not face-like proportions)
                # Relaxed range to handle tilted/angled faces
                aspect_ratio = box_width / box_height if box_height > 0 else 0
                if aspect_ratio > 2.0 or aspect_ratio < 0.5:
                    logger.debug(f"Skipping non-face-like aspect ratio: {aspect_ratio:.2f}")
                    continue
                
                # Filter out very small detections (likely noise)
                # Reduced threshold to 0.1% for maximum long-range detection
                if box_area < image_area * 0.001:
                    logger.debug(f"Skipping tiny detection: {box_width}x{box_height}")
                    continue
                
                # Add minimal padding
                padding = 10
                x1 = max(0, x1 - padding)
                y1 = max(0, y1 - padding)
                x2 = min(w, x2 + padding)
                y2 = min(h, y2 + padding)
                
                if x2 > x1 and y2 > y1:
                    # Extract face region
                    face_crop = enhanced_image[y1:y2, x1:x2]
                    
                    # Use original bounding box coordinates
                    original_box = bbox.astype(float)
                    
                    faces_data.append((face_crop, original_box))
            
            detection_time = time.time() - start_time
            self.performance_stats['detection_times'].append(detection_time)
            self.performance_stats['total_detections'] += len(faces_data)
            
            return faces_data
            
        except Exception as e:
            logger.error(f"Error in InsightFace detection: {str(e)}")
            return []

    def get_face_embedding_fast(self, face_image: np.ndarray) -> np.ndarray:
        """Fast face embedding generation using InsightFace"""
        start_time = time.time()
        try:
            # Use InsightFace for embedding generation
            faces = self.app.get(face_image)
            
            if len(faces) > 0:
                embedding = faces[0].embedding
                # Normalize embedding for faster comparison
                embedding = embedding / np.linalg.norm(embedding)
                
                embedding_time = time.time() - start_time
                logger.debug(f"Fast embedding generated in {embedding_time:.3f}s")
                return embedding
            else:
                return np.array([])
                
        except Exception as e:
            logger.error(f"Error in fast embedding generation: {str(e)}")
            return np.array([])
    
    def recognize_faces_batch(self, image: np.ndarray) -> List[Dict]:
        """Batch face recognition with InsightFace detection - OPTIMIZED single pass"""
        start_time = time.time()
        try:
            # Single InsightFace call - gets BOTH detection AND embeddings in one pass
            # Previously: detect_faces_insightface() called app.get() THEN get_face_embedding_fast()
            # called app.get() AGAIN on each cropped face = 2x GPU work. Now: single pass.
            enhanced_image = self._enhance_low_light(image) if len(image.shape) == 3 else image
            faces = self.app.get(enhanced_image)
            if not faces:
                return []
            
            # Extract embeddings directly from face objects (NO second app.get() call!)
            embeddings = []
            valid_faces = []
            
            for face in faces:
                if face.embedding is not None:
                    emb = face.embedding / np.linalg.norm(face.embedding)
                    embeddings.append(emb)
                    valid_faces.append((None, face.bbox.astype(float)))
            
            if not embeddings:
                return []
            
            # Vectorized similarity calculation using pre-computed cache
            results = []
            if self._db_embeddings is not None and len(self._db_embeddings) > 0:
                for i, (embedding, (_, bbox)) in enumerate(zip(embeddings, valid_faces)):
                    # === HYBRID MATCHING: average embeddings + best individual ===
                    best_match = None
                    best_confidence = 0
                    best_distance = float('inf')

                    # Strategy 1: Match against per-person average embeddings (stable)
                    if self._person_avg_embeddings is not None and len(self._person_avg_embeddings) > 0:
                        avg_similarities = np.dot(self._person_avg_embeddings, embedding)
                        avg_best_idx = np.argmax(avg_similarities)
                        avg_confidence = float(max(0, avg_similarities[avg_best_idx]))
                        avg_match = self._person_avg_ids[avg_best_idx]

                        # Strategy 2: Check top individual embeddings for this person
                        person_indices = self._person_embedding_ranges.get(avg_match, [])
                        if person_indices:
                            person_embs = self._db_embeddings[person_indices]
                            individual_sims = np.dot(person_embs, embedding)
                            # Get top 3 embeddings for robustness against angle/lighting changes
                            top_k = min(3, len(individual_sims))
                            if top_k > 0:
                                top_k_indices = np.argpartition(individual_sims, -top_k)[-top_k:]
                                top_k_sims = individual_sims[top_k_indices]
                                best_individual = float(max(0, np.max(top_k_sims)))
                                top_k_avg = float(max(0, np.mean(top_k_sims)))
                            else:
                                best_individual = avg_confidence
                                top_k_avg = avg_confidence
                        else:
                            best_individual = avg_confidence
                            top_k_avg = avg_confidence

                        # Hybrid formula: 45% average + 35% best + 20% top-k avg
                        # Balanced for passing people while preventing false positives
                        combined_confidence = 0.45 * avg_confidence + 0.35 * best_individual + 0.20 * top_k_avg

                        best_match = avg_match
                        best_confidence = combined_confidence
                        best_distance = float(1 - combined_confidence)

                    # Recognition threshold: 0.45 (relaxed for IP camera streams)
                    if best_match and best_confidence >= 0.45:
                        try:
                            person_id = int(best_match)
                            results.append({
                                'person_id': person_id,
                                'confidence': best_confidence,
                                'bbox': bbox.tolist(),
                                'distance': best_distance
                            })
                            self.performance_stats['successful_recognitions'] += 1
                        except ValueError:
                            logger.error(f"Invalid person_id format: {best_match}")
            
            recognition_time = time.time() - start_time
            self.performance_stats['recognition_times'].append(recognition_time)
            logger.debug(f"Batch recognition completed in {recognition_time:.3f}s")
            
            return results
        except Exception as e:
            logger.error(f"Error in batch recognition: {str(e)}")
            return []
    
    def recognize_faces(self, image: np.ndarray) -> List[Dict]:
        """Main recognition method using InsightFace for both detection and recognition"""
        return self.recognize_faces_multiple_embeddings(image)
    
    def draw_face_boxes(self, image: np.ndarray, recognition_results: List[Dict]) -> np.ndarray:
        """Draw bounding boxes around detected faces with labels"""
        annotated_image = image.copy()
        
        for result in recognition_results:
            bbox = result['bbox']
            name = result.get('name', 'Unknown')
            confidence = result.get('confidence', 0.0)
            
            # Skip unknown faces - only show recognized persons
            if name == 'Unknown' or confidence <= 0.2:
                continue
            
            # Extract coordinates
            x1, y1, x2, y2 = map(int, bbox)
            
            # Green for recognized faces only
            color = (0, 255, 0)
            label = f"{name} ({confidence:.2f})"
            
            # Draw bounding box
            cv2.rectangle(annotated_image, (x1, y1), (x2, y2), color, 2)
            
            # Calculate label position
            label_size = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)[0]
            label_y = y1 - 10 if y1 - 10 > 10 else y1 + 30
            
            # Draw label background
            cv2.rectangle(annotated_image, 
                         (x1, label_y - label_size[1] - 10), 
                         (x1 + label_size[0], label_y), 
                         color, -1)
            
            # Draw label text
            cv2.putText(annotated_image, label, (x1, label_y - 5), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        
        return annotated_image
    
    def detect_and_draw_faces(self, image: np.ndarray, camera_id: str = None) -> Tuple[np.ndarray, List[Dict]]:
        """Detect faces, recognize them, and draw bounding boxes"""
        # If camera_id is provided, use the enhanced method with area checking
        if camera_id is not None:
            return self.detect_and_draw_faces_with_areas(image, camera_id)
        
        # Perform face recognition
        recognition_results = self.recognize_faces(image)
        
        # Draw bounding boxes
        annotated_image = self.draw_face_boxes(image, recognition_results)
        
        return annotated_image, recognition_results
    
    def add_person_to_database(self, name: str, embeddings: List[np.ndarray]):
        """Add a person and their embeddings to the face database"""
        self.db_manager.add_person(name, embeddings)
        # Also update the legacy storage for backward compatibility
        self.face_embeddings_normalized[name] = embeddings
        # Rebuild vectorized cache for fast matching
        self._rebuild_db_cache()

    def remove_person_from_database(self, name: str):
        """Remove a person from the face database"""
        self.db_manager.remove_person(name)
        # Also update the legacy storage for backward compatibility
        if name in self.face_embeddings_normalized:
            del self.face_embeddings_normalized[name]
        # Rebuild vectorized cache for fast matching
        self._rebuild_db_cache()
    
    def list_persons_in_database(self) -> List[str]:
        """List all persons in the face database"""
        return self.db_manager.list_persons()
    
    def save_face_database(self, filepath: str):
        """Save the face database to a file"""
        self.db_manager.save_database(filepath)
    
    def migrate_old_database_format(self):
        """Migrate old database format (name_employee_id) to new format (person_id)"""
        from ..database.database import SessionLocal
        from ..database.models import Person
        
        migrated_database = {}
        migration_count = 0
        
        try:
            db = SessionLocal()
            
            for old_key, embeddings in self.db_manager.face_database.items():
                # Check if key is already a person_id (numeric string)
                try:
                    int(old_key)
                    # Already in new format, keep as is
                    migrated_database[old_key] = embeddings
                    continue
                except ValueError:
                    # Old format, need to migrate
                    pass
                
                # Try to find matching person in database by name_employee_id format
                if '_' in old_key:
                    # Split the old key to get name and employee_id
                    parts = old_key.rsplit('_', 1)  # Split from right to handle names with underscores
                    if len(parts) == 2:
                        name_part, employee_id_part = parts
                        
                        # Look for person with matching name and employee_id
                        person = db.query(Person).filter(
                            Person.name == name_part,
                            Person.employee_id == employee_id_part
                        ).first()
                        
                        if person:
                            migrated_database[str(person.id)] = embeddings
                            migration_count += 1
                            # logger.info(f"Migrated '{old_key}' to person_id '{person.id}'")
                        else:
                            logger.warning(f"Could not find matching person for '{old_key}', skipping")
                    else:
                        logger.warning(f"Invalid old key format '{old_key}', skipping")
                else:
                    logger.warning(f"Invalid old key format '{old_key}', skipping")
            
            # Update the database with migrated data
            self.db_manager.face_database = migrated_database
            self.face_embeddings_normalized = migrated_database.copy()
            
            if migration_count > 0:
                # logger.info(f"Successfully migrated {migration_count} persons from old format to new format")
                # Save the migrated database
                from ..core.config import settings
                self.save_database(settings.FACE_DATABASE_PATH)
                # logger.info("Migrated database saved successfully")
            
            db.close()
            return migration_count
            
        except Exception as e:
            logger.error(f"Error during database migration: {str(e)}")
            return 0

    def load_face_database(self, filepath: str):
        """Load the face database from a file"""
        try:
            self.db_manager.load_database(filepath)
            
            # Check if migration is needed
            needs_migration = False
            for key in self.db_manager.face_database.keys():
                try:
                    int(key)  # Try to convert to int
                except ValueError:
                    needs_migration = True
                    break
            
            if needs_migration:
                # logger.info("Old database format detected, starting migration...")
                migration_count = self.migrate_old_database_format()
                if migration_count > 0:
                    logger.info(f"Migration completed: {migration_count} persons migrated")
                else:
                    logger.warning("Migration completed but no persons were migrated")
            
            # Sync with legacy storage for backward compatibility
            self.face_embeddings_normalized = self.db_manager.face_database.copy()
            # logger.info(f"Face database loaded successfully. Persons: {list(self.db_manager.face_database.keys())}")
        except Exception as e:
            logger.error(f"Failed to load face database from {filepath}: {str(e)}")
            # Initialize empty database if loading fails
            self.db_manager.face_database = {}
            self.face_embeddings_normalized = {}
    
    def load_database(self, filepath: str):
        """Alias for load_face_database for backward compatibility"""
        self.load_face_database(filepath)
        self._rebuild_db_cache()

    def save_database(self, filepath: str):
        """Alias for save_face_database for backward compatibility"""
        self.save_face_database(filepath)
        self._rebuild_db_cache()
    
    def get_performance_stats(self) -> Dict:
        """Get performance statistics"""
        stats = self.performance_stats.copy()
        
        if stats['detection_times']:
            stats['avg_detection_time'] = sum(stats['detection_times']) / len(stats['detection_times'])
            stats['max_detection_time'] = max(stats['detection_times'])
            stats['min_detection_time'] = min(stats['detection_times'])
        
        if stats['recognition_times']:
            stats['avg_recognition_time'] = sum(stats['recognition_times']) / len(stats['recognition_times'])
            stats['max_recognition_time'] = max(stats['recognition_times'])
            stats['min_recognition_time'] = min(stats['recognition_times'])
        
        if stats['total_detections'] > 0:
            stats['recognition_rate'] = stats['successful_recognitions'] / stats['total_detections']
        else:
            stats['recognition_rate'] = 0
        
        return stats
    
    def _get_person_name_by_employee_id(self, employee_id: str) -> str:
        """Get person name from database by employee_id"""
        try:
            from ..database.database import get_db
            from ..database.models import Person
            
            db = next(get_db())
            person = db.query(Person).filter(Person.employee_id == employee_id).first()
            db.close()
            
            if person:
                return person.name
            else:
                return employee_id  # fallback to employee_id if not found
        except Exception as e:
            logger.error(f"Error getting person name for employee_id {employee_id}: {str(e)}")
            return employee_id  # fallback to employee_id on error
    
    def _get_person_id_by_employee_id(self, employee_id: str) -> Optional[int]:
        """Get person ID from database by employee_id"""
        try:
            from ..database.database import get_db
            from ..database.models import Person
            
            db = next(get_db())
            person = db.query(Person).filter(Person.employee_id == employee_id).first()
            db.close()

            if person:
                logger.debug(f"Found person ID {person.id} for employee_id {employee_id}")
                return person.id
            else:
                logger.warning(f"No person found in database for employee_id {employee_id}")
                return None  # person not found
        except Exception as e:
            logger.error(f"Error getting person ID for employee_id {employee_id}: {str(e)}")
            return None  # fallback on error
    
    def _enhance_low_light(self, image: np.ndarray) -> np.ndarray:
        """Enhance image for better face detection in dim/low-light conditions using CLAHE.
        Optimized: Quick brightness check on tiny sample before full processing."""
        # Quick brightness check on small 64x64 sample (avoids full LAB conversion if bright)
        small = cv2.resize(image, (64, 64))
        avg_brightness = np.mean(small)
        if avg_brightness >= 80:  # Image is bright enough, skip enhancement entirely
            return image

        # Image is dim - apply CLAHE on luminance channel
        lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
        l_channel, a_channel, b_channel = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))
        l_channel = clahe.apply(l_channel)
        lab = cv2.merge([l_channel, a_channel, b_channel])
        enhanced = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
        return enhanced

    def recognize_faces_multiple_embeddings(self, image: np.ndarray) -> List[Dict]:
        """Recognition method - single detection pass with low-light enhancement"""
        start_time = time.time()
        try:
            # Enhance image for low-light conditions
            enhanced_image = self._enhance_low_light(image)

            # Single detection call - InsightFace returns both bbox AND embedding
            faces = self.app.get(enhanced_image)

            if not faces:
                return []

            logger.debug(f"InsightFace detected {len(faces)} raw faces")

            # Apply custom NMS to remove overlapping detections at detection level
            # Sort by detection score (det_score) and filter overlapping boxes
            # Uses overlap ratio (intersection/min_area) to catch contained boxes
            if len(faces) > 1:
                sorted_faces = sorted(faces, key=lambda f: f.det_score if hasattr(f, 'det_score') else 0, reverse=True)
                filtered_faces = []
                for face in sorted_faces:
                    bbox = face.bbox.astype(float).tolist()
                    is_duplicate = False
                    for kept_face in filtered_faces:
                        kept_bbox = kept_face.bbox.astype(float).tolist()
                        # Use overlap ratio - catches when small box is inside large box
                        overlap = self._calculate_overlap_ratio(bbox, kept_bbox)
                        if overlap > 0.5:  # 50% overlap threshold
                            is_duplicate = True
                            logger.debug(f"Filtering duplicate face with {overlap:.2%} overlap")
                            break
                    if not is_duplicate:
                        filtered_faces.append(face)
                faces = filtered_faces
                logger.debug(f"After NMS filtering: {len(faces)} faces")

            # Filter and process faces
            results = []
            h, w = enhanced_image.shape[:2]
            image_area = h * w

            for face in faces:
                bbox = face.bbox.astype(float)
                x1, y1, x2, y2 = bbox

                # Basic size filtering
                box_width = x2 - x1
                box_height = y2 - y1
                box_area = box_width * box_height

                # Skip oversized detections (>50% of image) - allow close faces
                if box_area > image_area * 0.50:
                    continue

                # Skip tiny detections - 0.1% minimum (catch faces at distance)
                if box_area < image_area * 0.001:
                    continue

                # Skip non-face-like aspect ratios (relaxed for tilted faces)
                aspect_ratio = box_width / box_height if box_height > 0 else 0
                if aspect_ratio > 2.0 or aspect_ratio < 0.5:
                    continue

                # Validate face using detection score (lowered for IP camera streams)
                det_score = face.det_score if hasattr(face, 'det_score') else 0
                if det_score < 0.25:
                    logger.debug(f"Skipping low-confidence detection: {det_score:.2f}")
                    continue

                # Note: Removed strict landmark validation - it was filtering valid faces

                # Get embedding directly from face object (no second detection needed!)
                embedding = face.embedding
                if embedding is None:
                    continue

                # Normalize embedding
                embedding = embedding / np.linalg.norm(embedding)

                # Vectorized matching against entire database at once
                best_match = None
                best_confidence = 0
                best_distance = float('inf')

                # === HYBRID MATCHING: per-person average + best individual embedding ===
                # This is more stable than single-embedding matching because:
                # 1. Average embedding smooths out pose/lighting variations
                # 2. Best individual catches strong matches even if average is slightly off
                # 3. Combined score is more robust than either alone
                if self._person_avg_embeddings is not None and len(self._person_avg_embeddings) > 0:
                    # Step 1: Find best matching person via average embeddings
                    avg_similarities = np.dot(self._person_avg_embeddings, embedding)
                    
                    # Get top 2 matches to check margin (confidence gap between #1 and #2)
                    if len(avg_similarities) >= 2:
                        top2_indices = np.argsort(avg_similarities)[-2:][::-1]
                        avg_best_idx = top2_indices[0]
                        avg_second_idx = top2_indices[1]
                        margin = avg_similarities[avg_best_idx] - avg_similarities[avg_second_idx]
                    else:
                        avg_best_idx = np.argmax(avg_similarities)
                        margin = 1.0  # Only one person, full margin

                    avg_confidence = float(max(0, avg_similarities[avg_best_idx]))
                    avg_match = self._person_avg_ids[avg_best_idx]

                    # Step 2: Check best individual embedding for this person
                    person_indices = self._person_embedding_ranges.get(avg_match, [])
                    if person_indices:
                        person_embs = self._db_embeddings[person_indices]
                        individual_sims = np.dot(person_embs, embedding)
                        top_individual = float(max(0, np.max(individual_sims)))
                        # Also compute top-k average (top 3 or all if fewer)
                        k = min(3, len(individual_sims))
                        top_k_avg = float(np.mean(np.sort(individual_sims)[-k:]))
                    else:
                        top_individual = avg_confidence
                        top_k_avg = avg_confidence

                    # Step 3: Combined score - weighted blend for stability
                    # 45% average (stability) + 35% best individual (strong matches) + 20% top-k (consistency)
                    combined_confidence = 0.45 * avg_confidence + 0.35 * top_individual + 0.20 * top_k_avg

                    best_match = avg_match
                    best_confidence = combined_confidence
                    best_distance = float(1 - combined_confidence)

                elif self._db_embeddings is not None and len(self._db_embeddings) > 0:
                    # Fallback: single embedding matching if averages not available
                    similarities = np.dot(self._db_embeddings, embedding)
                    best_idx = np.argmax(similarities)
                    best_sim = similarities[best_idx]
                    best_distance = 1 - best_sim
                    best_confidence = max(0, best_sim)
                    best_match = self._db_person_ids[best_idx]

                # Recognition threshold: 0.45 (relaxed for IP camera streams with compression artifacts)
                if best_match and best_confidence >= 0.45:
                    # Known person matched
                    try:
                        person_id = int(best_match)
                        results.append({
                            'person_id': person_id,
                            'confidence': float(best_confidence),
                            'bbox': bbox.tolist(),
                            'distance': float(best_distance),
                            'is_unknown': False
                        })
                        self.performance_stats['successful_recognitions'] += 1
                    except ValueError:
                        logger.error(f"Invalid person_id format: {best_match}")
                else:
                    # Unknown person - face detected but not matched in database
                    results.append({
                        'person_id': None,
                        'confidence': float(best_confidence) if best_confidence > 0 else 0.0,
                        'bbox': bbox.tolist(),
                        'distance': float(best_distance) if best_distance != float('inf') else 1.0,
                        'is_unknown': True,
                        'name': 'Unknown'
                    })

            # Remove overlapping detections (keep highest confidence)
            results = self._remove_overlapping_detections(results, overlap_threshold=0.5)

            recognition_time = time.time() - start_time
            self.performance_stats['recognition_times'].append(recognition_time)
            logger.debug(f"Recognition completed: {len(results)} unique faces detected")

            return results
        except Exception as e:
            logger.error(f"Error in multiple embeddings recognition: {str(e)}")
            return []

    def add_person_multiple_embeddings(self, person_identifier: str, images: List[np.ndarray]) -> bool:
        """Add a person with multiple images to generate multiple embeddings"""
        try:
            all_embeddings = []

            for i, image in enumerate(images):
                try:
                    # Apply low-light enhancement if needed
                    enhanced_image = self._enhance_low_light(image) if len(image.shape) == 3 else image

                    # Use InsightFace directly to get both detection and embedding in one call
                    faces = self.app.get(enhanced_image)

                    if not faces:
                        logger.warning(f"No face detected in image {i+1} for {person_identifier}")
                        continue

                    # Get the largest/best face (sorted by detection score if available)
                    if len(faces) > 1:
                        faces = sorted(faces, key=lambda f: f.det_score if hasattr(f, 'det_score') else 0, reverse=True)

                    face = faces[0]
                    embedding = face.embedding

                    if embedding is not None and len(embedding) > 0:
                        # Normalize embedding for consistent comparison
                        embedding = embedding / np.linalg.norm(embedding)
                        all_embeddings.append(embedding)
                        logger.info(f"Generated embedding from image {i+1} for {person_identifier}")
                    else:
                        logger.warning(f"Failed to generate embedding from image {i+1} for {person_identifier}")

                except Exception as e:
                    logger.error(f"Error processing image {i+1} for {person_identifier}: {str(e)}")
                    continue

            if all_embeddings:
                # Add person to database with all embeddings
                self.add_person_to_database(person_identifier, all_embeddings)
                logger.info(f"Added {person_identifier} with {len(all_embeddings)} embeddings")
                return True
            else:
                logger.error(f"No valid embeddings generated for {person_identifier}")
                return False

        except Exception as e:
            logger.error(f"Error adding person {person_identifier} with multiple embeddings: {str(e)}")
            return False

    def remove_person(self, person_identifier: str) -> bool:
        """Remove a person from the face database"""
        try:
            if person_identifier in self.db_manager.face_database:
                self.remove_person_from_database(person_identifier)
                # logger.info(f"Successfully removed person '{person_identifier}' from database")
                return True
            else:
                logger.warning(f"Person '{person_identifier}' not found in database")
                return False
        except Exception as e:
            logger.error(f"Error removing person '{person_identifier}': {str(e)}")
            return False

    def get_database_info(self) -> Dict:
        """Get information about the face database"""
        try:
            total_persons = len(self.db_manager.face_database)
            total_embeddings = sum(len(embeddings) for embeddings in self.db_manager.face_database.values())
            persons_list = list(self.db_manager.face_database.keys())
            
            return {
                "total_persons": total_persons,
                "total_embeddings": total_embeddings,
                "persons": persons_list,
                "database_size": len(str(self.db_manager.face_database))
            }
        except Exception as e:
            logger.error(f"Error getting database info: {str(e)}")
            return {
                "total_persons": 0,
                "total_embeddings": 0,
                "persons": [],
                "database_size": 0,
                "error": str(e)
            }

    async def add_person_async(self, person_id: int, image_data_list: List[bytes]) -> bool:
        """Async method to add a person with multiple images using person_id"""
        try:
            images = []
            
            # Process each image
            for i, image_data in enumerate(image_data_list):
                try:
                    # Convert bytes to numpy array
                    import cv2
                    nparr = np.frombuffer(image_data, np.uint8)
                    image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                    
                    if image is not None:
                        images.append(image)
                        # logger.info(f"Successfully processed image {i+1} for person_id {person_id}")
                    else:
                        logger.warning(f"Failed to decode image {i+1} for person_id {person_id}")
                        
                except Exception as e:
                    logger.error(f"Error processing image {i+1} for person_id {person_id}: {str(e)}")
                    continue
            
            if images:
                # Add person with multiple embeddings using person_id as key
                success = self.add_person_multiple_embeddings(str(person_id), images)
                if success:
                    # Save database
                    from ..core.config import settings
                    self.save_database(settings.FACE_DATABASE_PATH)
                    # logger.info(f"Successfully added person_id '{person_id}' with {len(images)} images")
                    return True
                else:
                    logger.error(f"Failed to add person_id '{person_id}' - no faces detected")
                    return False
            else:
                logger.error(f"No valid images provided for person_id '{person_id}'")
                return False
                
        except Exception as e:
            logger.error(f"Error in add_person_async for person_id {person_id}: {str(e)}")
            return False

    def __del__(self):
        """Cleanup resources"""
        try:
            if hasattr(self, 'face_detection'):
                self.face_detection.close()
            if hasattr(self, 'executor'):
                self.executor.shutdown(wait=False)
        except:
            pass

# Alias for backward compatibility
FaceRecognizer = OptimizedFaceRecognizer





