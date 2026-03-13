import json
import logging
from datetime import datetime
from typing import List, Dict, Tuple, Optional
from shapely.geometry import Point, Polygon

logger = logging.getLogger(__name__)


class AreaChecker:
    """Service for checking area violations and authorizations"""

    def __init__(self):
        self.restricted_areas: Dict[str, List[Dict]] = {}  # camera_id -> list of areas
        self.area_authorizations: Dict[int, Dict[int, bool]] = {}  # person_id -> {area_id -> authorized}
        self.camera_authorizations: Dict[int, List[str]] = {}  # person_id -> list of authorized camera_ids
        # person_id -> list of schedule dicts
        self.authorization_schedules: List[Dict] = []

    def load_restricted_areas(self, camera_id: str, areas: List[Dict]):
        """Load restricted areas for a specific camera"""
        self.restricted_areas[camera_id] = areas

    def load_all_restricted_areas(self):
        """Load all restricted areas from database"""
        try:
            from app.database.database import SessionLocal
            from app.database.models import RestrictedArea

            db = SessionLocal()
            try:
                areas = db.query(RestrictedArea).filter(RestrictedArea.is_active == 1).all()

                # Group by camera_id
                areas_by_camera = {}
                for area in areas:
                    camera_id = area.camera_id
                    if camera_id not in areas_by_camera:
                        areas_by_camera[camera_id] = []

                    area_dict = {
                        'id': area.id,
                        'area_name': area.area_name,
                        'camera_id': area.camera_id,
                        'polygon_coordinates': area.polygon_coordinates,
                        'is_active': bool(area.is_active)
                    }
                    areas_by_camera[camera_id].append(area_dict)

                # Load areas for each camera
                self.restricted_areas = areas_by_camera
                total_areas = sum(len(areas) for areas in areas_by_camera.values())
                logger.debug(f"Loaded {total_areas} restricted areas across {len(areas_by_camera)} cameras")

            finally:
                db.close()
        except Exception as e:
            logger.error(f"Error loading restricted areas: {e}")
            self.restricted_areas = {}

    def load_area_authorizations(self):
        """Load area authorizations from database"""
        try:
            from app.database.database import SessionLocal
            from app.database.models import AreaAuthorization

            db = SessionLocal()
            try:
                authorizations = db.query(AreaAuthorization).all()

                # Group by person_id with authorization status
                auth_dict = {}
                for auth in authorizations:
                    if auth.person_id not in auth_dict:
                        auth_dict[auth.person_id] = {}
                    # Store area_id -> authorization status (True/False)
                    auth_dict[auth.person_id][auth.area_id] = bool(auth.authorized)

                self.area_authorizations = auth_dict
            finally:
                db.close()
        except Exception as e:
            logger.error(f"Error loading area authorizations: {e}")
            self.area_authorizations = {}

    def load_camera_authorizations(self):
        """Load camera authorizations from database"""
        try:
            from app.database.database import SessionLocal
            from app.database.models import CameraAuthorization

            db = SessionLocal()
            try:
                authorizations = db.query(CameraAuthorization).all()

                # Group by person_id
                auth_dict = {}
                for auth in authorizations:
                    if auth.person_id not in auth_dict:
                        auth_dict[auth.person_id] = []
                    if auth.authorized:
                        auth_dict[auth.person_id].append(auth.camera_id)

                self.camera_authorizations = auth_dict
            finally:
                db.close()
        except Exception as e:
            logger.error(f"Error loading camera authorizations: {e}")
            self.camera_authorizations = {}

    def load_authorization_schedules(self):
        """Load all active authorization schedules from database into memory"""
        try:
            from app.database.database import SessionLocal
            from app.database.models import AuthorizationSchedule

            db = SessionLocal()
            try:
                rows = db.query(AuthorizationSchedule).filter(
                    AuthorizationSchedule.is_active == 1
                ).all()

                schedules = []
                for r in rows:
                    schedules.append({
                        "person_id": r.person_id,
                        "camera_id": r.camera_id,
                        "area_id": r.area_id,
                        "start_time": r.start_time,   # "HH:MM"
                        "end_time": r.end_time,        # "HH:MM"
                    })
                self.authorization_schedules = schedules
                logger.debug(f"Loaded {len(schedules)} authorization schedules")
            finally:
                db.close()
        except Exception as e:
            logger.error(f"Error loading authorization schedules: {e}")
            self.authorization_schedules = []

    # ---------- schedule helpers ----------

    @staticmethod
    def _time_str_to_minutes(t: str) -> int:
        """Convert 'HH:MM' to minutes since midnight."""
        h, m = int(t[:2]), int(t[3:])
        return h * 60 + m

    def _is_within_schedule(self, start_time: str, end_time: str) -> bool:
        """Check if the current time falls within [start_time, end_time).

        Supports overnight ranges (e.g. 22:00 - 06:00).
        """
        now = datetime.now()
        now_minutes = now.hour * 60 + now.minute

        start = self._time_str_to_minutes(start_time)
        end = self._time_str_to_minutes(end_time)

        if start <= end:
            # Normal range, e.g. 11:00 – 19:00
            return start <= now_minutes < end
        else:
            # Overnight range, e.g. 22:00 – 06:00
            return now_minutes >= start or now_minutes < end

    def _check_schedule_for_person_camera(self, person_id: int, camera_id: str) -> Optional[bool]:
        """Check camera-level schedule for a person.

        Returns:
            True  – schedule exists and current time is inside the window (authorized)
            False – schedule exists but current time is outside the window (unauthorized)
            None  – no schedule applies (fall back to static authorization)
        """
        for s in self.authorization_schedules:
            if s["person_id"] != person_id:
                continue
            # Camera-level schedule: camera_id matches, area_id is None
            if s["camera_id"] == camera_id and s["area_id"] is None:
                return self._is_within_schedule(s["start_time"], s["end_time"])
        return None

    def _check_schedule_for_person_area(self, person_id: int, area_id: int, camera_id: Optional[str] = None) -> Optional[bool]:
        """Check area-level schedule for a person.

        Checks in order:
        1. Schedule scoped to person + area + camera
        2. Schedule scoped to person + area (any camera)

        Returns:
            True  – authorized by schedule
            False – unauthorized by schedule (outside time window)
            None  – no schedule found
        """
        # First try exact match (person + area + camera)
        if camera_id:
            for s in self.authorization_schedules:
                if (s["person_id"] == person_id
                        and s["area_id"] == area_id
                        and s["camera_id"] == camera_id):
                    return self._is_within_schedule(s["start_time"], s["end_time"])

        # Then try area-only match (person + area, camera_id is None)
        for s in self.authorization_schedules:
            if (s["person_id"] == person_id
                    and s["area_id"] == area_id
                    and s["camera_id"] is None):
                return self._is_within_schedule(s["start_time"], s["end_time"])

        return None

    def point_in_polygon(self, point: Tuple[float, float], polygon_coords: List[Dict]) -> bool:
        """Check if a point is inside a polygon using shapely"""
        try:
            # Convert polygon coordinates to shapely Polygon
            polygon_points = [(coord['x'], coord['y']) for coord in polygon_coords]
            polygon = Polygon(polygon_points)
            point_obj = Point(point[0], point[1])
            return polygon.contains(point_obj)
        except Exception as e:
            logger.error(f"Error in point_in_polygon: {e}")
            return False

    def get_face_center_point(self, bbox: List[int], image_width: int = 640, image_height: int = 480) -> Tuple[float, float]:
        """Calculate the center point of a face bounding box as percentage coordinates"""
        x1, y1, x2, y2 = bbox
        center_x = (x1 + x2) / 2
        center_y = (y1 + y2) / 2

        # Convert pixel coordinates to percentage
        center_x_pct = (center_x / image_width) * 100
        center_y_pct = (center_y / image_height) * 100

        return (center_x_pct, center_y_pct)

    def check_area_violations(self, camera_id: str, face_bbox: List[int], person_id: Optional[int],
                               image_width: int = 640, image_height: int = 480) -> Dict:
        """Check if a person's face is in a restricted area and if they're authorized"""
        result = {
            'is_area_violator': False,
            'area_violations': [],
            'areas_detected': []  # List of all areas the person is in
        }

        # Calculate face center point in percentage coordinates
        face_center = self.get_face_center_point(face_bbox, image_width, image_height)

        # Check each restricted area for this camera
        if camera_id in self.restricted_areas:
            for area in self.restricted_areas[camera_id]:
                if not area.get('is_active', True):
                    continue

                # Parse polygon coordinates
                try:
                    polygon_coords = json.loads(area['polygon_coordinates']) if isinstance(area['polygon_coordinates'], str) else area['polygon_coordinates']
                except (json.JSONDecodeError, TypeError):
                    logger.error(f"Invalid polygon coordinates for area {area.get('id', 'unknown')}")
                    continue

                # Check if face is in this area
                if self.point_in_polygon(face_center, polygon_coords):
                    area_id = area['id']
                    area_name = area.get('area_name', 'Unknown Area')

                    # Get authorization status from database
                    authorization_status = self._get_area_authorization_status(person_id, area_id, camera_id)

                    # Add to areas detected with authorization status
                    result['areas_detected'].append({
                        'area_id': area_id,
                        'area_name': area_name,
                        'authorization_status': authorization_status
                    })

                    # If person is restricted or has no authorization record, mark as violator
                    if authorization_status in ['restricted', 'no_record']:
                        violation_type = 'unauthorized_access' if authorization_status == 'restricted' else 'no_authorization_record'
                        result['area_violations'].append({
                            'area_id': area_id,
                            'area_name': area_name,
                            'violation_type': violation_type,
                            'authorization_status': authorization_status
                        })
                        result['is_area_violator'] = True

        return result

    def _get_area_authorization_status(self, person_id: Optional[int], area_id: int, camera_id: Optional[str] = None) -> str:
        """Get authorization status for a person in a specific area from database.

        Also checks time-based schedules. If a schedule exists for this
        person/area combination the time window takes precedence over the
        static authorization record.

        Returns:
            'authorized': Person is authorized for this area right now
            'restricted': Person is explicitly restricted / outside schedule window
            'no_record': No authorization record exists for this person/area combination
        """
        if not person_id:
            return 'no_record'

        # ---- Check time schedule first (takes precedence) ----
        schedule_result = self._check_schedule_for_person_area(person_id, area_id, camera_id)
        if schedule_result is not None:
            return 'authorized' if schedule_result else 'restricted'

        # ---- Fall back to static authorization ----
        try:
            from app.database.database import SessionLocal
            from app.database.models import AreaAuthorization

            db = SessionLocal()
            try:
                # Query for specific authorization record
                auth_record = db.query(AreaAuthorization).filter(
                    AreaAuthorization.person_id == person_id,
                    AreaAuthorization.area_id == area_id
                ).first()

                if auth_record:
                    return 'authorized' if auth_record.authorized == 1 else 'restricted'
                else:
                    return 'no_record'

            finally:
                db.close()

        except Exception as e:
            logger.error(f"Error checking area authorization for person {person_id} in area {area_id}: {e}")
            return 'no_record'

    def check_camera_authorization(self, camera_id: str, person_id: Optional[int]) -> bool:
        """Check if a person is authorized for a specific camera.

        Time schedules (camera-level) take precedence over static records.
        """
        if not person_id:
            return True  # Unknown persons default to authorized

        # ---- Check time schedule first ----
        schedule_result = self._check_schedule_for_person_camera(person_id, camera_id)
        if schedule_result is not None:
            return schedule_result

        # ---- Fall back to static authorization ----
        if person_id in self.camera_authorizations:
            return camera_id in self.camera_authorizations[person_id]

        return True  # Default to authorized

    def get_authorization_status(self, camera_id: str, face_bbox: List[int], person_id: Optional[int],
                                  image_width: int = 640, image_height: int = 480) -> Dict:
        """Get complete authorization status for a person.

        Checks:
        1. Camera-level authorization (static + time schedule)
        2. Area violations (static + time schedule)
        """
        # Check camera authorization (includes time schedule)
        is_camera_authorized = self.check_camera_authorization(camera_id, person_id)

        # Check area violations (includes time schedule)
        area_result = self.check_area_violations(camera_id, face_bbox, person_id, image_width, image_height)

        # Determine overall authorization status
        authorization_status = 'restricted' if area_result['is_area_violator'] else 'authorized'

        return {
            'is_camera_authorized': is_camera_authorized,
            'is_area_violator': area_result['is_area_violator'],
            'area_violations': area_result['area_violations'],
            'areas_detected': area_result['areas_detected'],
            'authorization_status': authorization_status,
            'person_id': person_id
        }


# Global instance
area_checker = AreaChecker()
