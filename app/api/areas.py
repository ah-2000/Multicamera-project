from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from typing import List
import json
import logging

from ..database.database import get_db
from ..database.models import RestrictedArea, AreaAuthorization, Person, AuthorizationSchedule
from ..schemas.area import (
    RestrictedAreaCreate, RestrictedAreaUpdate, RestrictedAreaResponse,
    AreaAuthorizationCreate, AreaAuthorizationUpdate, AreaAuthorizationResponse,
    PolygonPoint,
    AuthorizationScheduleCreate, AuthorizationScheduleUpdate, AuthorizationScheduleResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/areas", tags=["areas"])


# ============== Restricted Areas CRUD ==============

@router.get("/", response_model=List[RestrictedAreaResponse])
async def get_all_areas(db: Session = Depends(get_db)):
    """Get all restricted areas"""
    try:
        areas = db.query(RestrictedArea).all()
        result = []
        for area in areas:
            # Parse polygon coordinates from JSON string
            try:
                coords = json.loads(area.polygon_coordinates) if isinstance(area.polygon_coordinates, str) else area.polygon_coordinates
            except:
                coords = []

            result.append({
                "id": area.id,
                "area_name": area.area_name,
                "camera_id": area.camera_id,
                "polygon_coordinates": coords,
                "is_active": bool(area.is_active),
                "created_at": area.created_at,
                "updated_at": area.updated_at
            })
        return result
    except Exception as e:
        logger.error(f"Error getting areas: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/camera/{camera_id}", response_model=List[RestrictedAreaResponse])
async def get_areas_by_camera(camera_id: str, db: Session = Depends(get_db)):
    """Get all restricted areas for a specific camera"""
    try:
        areas = db.query(RestrictedArea).filter(RestrictedArea.camera_id == camera_id).all()
        result = []
        for area in areas:
            try:
                coords = json.loads(area.polygon_coordinates) if isinstance(area.polygon_coordinates, str) else area.polygon_coordinates
            except:
                coords = []

            result.append({
                "id": area.id,
                "area_name": area.area_name,
                "camera_id": area.camera_id,
                "polygon_coordinates": coords,
                "is_active": bool(area.is_active),
                "created_at": area.created_at,
                "updated_at": area.updated_at
            })
        return result
    except Exception as e:
        logger.error(f"Error getting areas for camera {camera_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{area_id:int}", response_model=RestrictedAreaResponse)
async def get_area(area_id: int, db: Session = Depends(get_db)):
    """Get a specific restricted area"""
    try:
        area = db.query(RestrictedArea).filter(RestrictedArea.id == area_id).first()
        if not area:
            raise HTTPException(status_code=404, detail="Area not found")

        try:
            coords = json.loads(area.polygon_coordinates) if isinstance(area.polygon_coordinates, str) else area.polygon_coordinates
        except:
            coords = []

        return {
            "id": area.id,
            "area_name": area.area_name,
            "camera_id": area.camera_id,
            "polygon_coordinates": coords,
            "is_active": bool(area.is_active),
            "created_at": area.created_at,
            "updated_at": area.updated_at
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting area {area_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/", response_model=RestrictedAreaResponse)
async def create_area(area_data: RestrictedAreaCreate, db: Session = Depends(get_db)):
    """Create a new restricted area"""
    try:
        # Convert polygon coordinates to JSON string
        coords_json = json.dumps([{"x": p.x, "y": p.y} for p in area_data.polygon_coordinates])

        area = RestrictedArea(
            area_name=area_data.area_name,
            camera_id=area_data.camera_id,
            polygon_coordinates=coords_json,
            is_active=1
        )
        db.add(area)
        db.commit()
        db.refresh(area)

        # Reload area checker
        from ..services.area_checker import area_checker
        area_checker.load_all_restricted_areas()

        return {
            "id": area.id,
            "area_name": area.area_name,
            "camera_id": area.camera_id,
            "polygon_coordinates": [{"x": p.x, "y": p.y} for p in area_data.polygon_coordinates],
            "is_active": bool(area.is_active),
            "created_at": area.created_at,
            "updated_at": area.updated_at
        }
    except Exception as e:
        db.rollback()
        logger.error(f"Error creating area: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{area_id:int}", response_model=RestrictedAreaResponse)
async def update_area(area_id: int, area_data: RestrictedAreaUpdate, db: Session = Depends(get_db)):
    """Update a restricted area"""
    try:
        area = db.query(RestrictedArea).filter(RestrictedArea.id == area_id).first()
        if not area:
            raise HTTPException(status_code=404, detail="Area not found")

        if area_data.area_name is not None:
            area.area_name = area_data.area_name

        if area_data.polygon_coordinates is not None:
            area.polygon_coordinates = json.dumps([{"x": p.x, "y": p.y} for p in area_data.polygon_coordinates])

        if area_data.is_active is not None:
            area.is_active = 1 if area_data.is_active else 0

        db.commit()
        db.refresh(area)

        # Reload area checker
        from ..services.area_checker import area_checker
        area_checker.load_all_restricted_areas()

        try:
            coords = json.loads(area.polygon_coordinates) if isinstance(area.polygon_coordinates, str) else area.polygon_coordinates
        except:
            coords = []

        return {
            "id": area.id,
            "area_name": area.area_name,
            "camera_id": area.camera_id,
            "polygon_coordinates": coords,
            "is_active": bool(area.is_active),
            "created_at": area.created_at,
            "updated_at": area.updated_at
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error updating area {area_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{area_id:int}")
async def delete_area(area_id: int, db: Session = Depends(get_db)):
    """Delete a restricted area"""
    try:
        area = db.query(RestrictedArea).filter(RestrictedArea.id == area_id).first()
        if not area:
            raise HTTPException(status_code=404, detail="Area not found")

        db.delete(area)
        db.commit()

        # Reload area checker
        from ..services.area_checker import area_checker
        area_checker.load_all_restricted_areas()

        return {"status": "success", "message": "Area deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error deleting area {area_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============== Area Authorizations CRUD ==============

@router.get("/authorizations", response_model=List[AreaAuthorizationResponse])
@router.get("/authorizations/", response_model=List[AreaAuthorizationResponse])
async def get_all_area_authorizations(db: Session = Depends(get_db)):
    """Get all area authorizations"""
    try:
        authorizations = db.query(AreaAuthorization).all()
        result = []
        for auth in authorizations:
            person = db.query(Person).filter(Person.id == auth.person_id).first()
            area = db.query(RestrictedArea).filter(RestrictedArea.id == auth.area_id).first()

            result.append({
                "id": auth.id,
                "person_id": auth.person_id,
                "area_id": auth.area_id,
                "authorized": bool(auth.authorized),
                "person_name": person.name if person else None,
                "area_name": area.area_name if area else None,
                "camera_id": area.camera_id if area else None,
                "created_at": auth.created_at,
                "updated_at": auth.updated_at
            })
        return result
    except Exception as e:
        logger.error(f"Error getting area authorizations: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/authorizations/person/{person_id}", response_model=List[AreaAuthorizationResponse])
async def get_person_area_authorizations(person_id: int, db: Session = Depends(get_db)):
    """Get all area authorizations for a specific person"""
    try:
        authorizations = db.query(AreaAuthorization).filter(
            AreaAuthorization.person_id == person_id
        ).all()

        result = []
        for auth in authorizations:
            person = db.query(Person).filter(Person.id == auth.person_id).first()
            area = db.query(RestrictedArea).filter(RestrictedArea.id == auth.area_id).first()

            result.append({
                "id": auth.id,
                "person_id": auth.person_id,
                "area_id": auth.area_id,
                "authorized": bool(auth.authorized),
                "person_name": person.name if person else None,
                "area_name": area.area_name if area else None,
                "camera_id": area.camera_id if area else None,
                "created_at": auth.created_at,
                "updated_at": auth.updated_at
            })
        return result
    except Exception as e:
        logger.error(f"Error getting authorizations for person {person_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/authorizations/area/{area_id}", response_model=List[AreaAuthorizationResponse])
async def get_area_authorizations(area_id: int, db: Session = Depends(get_db)):
    """Get all authorizations for a specific area"""
    try:
        authorizations = db.query(AreaAuthorization).filter(
            AreaAuthorization.area_id == area_id
        ).all()

        result = []
        for auth in authorizations:
            person = db.query(Person).filter(Person.id == auth.person_id).first()
            area = db.query(RestrictedArea).filter(RestrictedArea.id == auth.area_id).first()

            result.append({
                "id": auth.id,
                "person_id": auth.person_id,
                "area_id": auth.area_id,
                "authorized": bool(auth.authorized),
                "person_name": person.name if person else None,
                "area_name": area.area_name if area else None,
                "camera_id": area.camera_id if area else None,
                "created_at": auth.created_at,
                "updated_at": auth.updated_at
            })
        return result
    except Exception as e:
        logger.error(f"Error getting authorizations for area {area_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/authorizations/", response_model=AreaAuthorizationResponse)
async def create_area_authorization(auth_data: AreaAuthorizationCreate, db: Session = Depends(get_db)):
    """Create or update area authorization"""
    try:
        # Check if person exists
        person = db.query(Person).filter(Person.id == auth_data.person_id).first()
        if not person:
            raise HTTPException(status_code=404, detail="Person not found")

        # Check if area exists
        area = db.query(RestrictedArea).filter(RestrictedArea.id == auth_data.area_id).first()
        if not area:
            raise HTTPException(status_code=404, detail="Area not found")

        # Check if authorization already exists
        existing = db.query(AreaAuthorization).filter(
            AreaAuthorization.person_id == auth_data.person_id,
            AreaAuthorization.area_id == auth_data.area_id
        ).first()

        if existing:
            # Update existing
            existing.authorized = 1 if auth_data.authorized else 0
            db.commit()
            db.refresh(existing)
            auth = existing
        else:
            # Create new
            auth = AreaAuthorization(
                person_id=auth_data.person_id,
                area_id=auth_data.area_id,
                authorized=1 if auth_data.authorized else 0
            )
            db.add(auth)
            db.commit()
            db.refresh(auth)

        # Reload area checker
        from ..services.area_checker import area_checker
        area_checker.load_area_authorizations()

        return {
            "id": auth.id,
            "person_id": auth.person_id,
            "area_id": auth.area_id,
            "authorized": bool(auth.authorized),
            "person_name": person.name,
            "area_name": area.area_name,
            "camera_id": area.camera_id,
            "created_at": auth.created_at,
            "updated_at": auth.updated_at
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error creating area authorization: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/authorizations/{auth_id}", response_model=AreaAuthorizationResponse)
async def update_area_authorization(auth_id: int, auth_data: AreaAuthorizationUpdate, db: Session = Depends(get_db)):
    """Update area authorization"""
    try:
        auth = db.query(AreaAuthorization).filter(AreaAuthorization.id == auth_id).first()
        if not auth:
            raise HTTPException(status_code=404, detail="Authorization not found")

        auth.authorized = 1 if auth_data.authorized else 0
        db.commit()
        db.refresh(auth)

        person = db.query(Person).filter(Person.id == auth.person_id).first()
        area = db.query(RestrictedArea).filter(RestrictedArea.id == auth.area_id).first()

        # Reload area checker
        from ..services.area_checker import area_checker
        area_checker.load_area_authorizations()

        return {
            "id": auth.id,
            "person_id": auth.person_id,
            "area_id": auth.area_id,
            "authorized": bool(auth.authorized),
            "person_name": person.name if person else None,
            "area_name": area.area_name if area else None,
            "camera_id": area.camera_id if area else None,
            "created_at": auth.created_at,
            "updated_at": auth.updated_at
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error updating authorization {auth_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/authorizations/{auth_id}")
async def delete_area_authorization(auth_id: int, db: Session = Depends(get_db)):
    """Delete area authorization"""
    try:
        auth = db.query(AreaAuthorization).filter(AreaAuthorization.id == auth_id).first()
        if not auth:
            raise HTTPException(status_code=404, detail="Authorization not found")

        db.delete(auth)
        db.commit()

        # Reload area checker
        from ..services.area_checker import area_checker
        area_checker.load_area_authorizations()

        return {"status": "success", "message": "Authorization deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error deleting authorization {auth_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============== Authorization Schedules CRUD ==============

def _validate_time_format(t: str) -> bool:
    """Return True if *t* looks like HH:MM (24-h)."""
    if not t or len(t) != 5 or t[2] != ':':
        return False
    try:
        h, m = int(t[:2]), int(t[3:])
        return 0 <= h <= 23 and 0 <= m <= 59
    except ValueError:
        return False


@router.get("/schedules", response_model=List[AuthorizationScheduleResponse])
@router.get("/schedules/", response_model=List[AuthorizationScheduleResponse])
async def get_all_schedules(db: Session = Depends(get_db)):
    """Get all authorization schedules"""
    try:
        schedules = db.query(AuthorizationSchedule).all()
        result = []
        for s in schedules:
            person = db.query(Person).filter(Person.id == s.person_id).first()
            area = db.query(RestrictedArea).filter(RestrictedArea.id == s.area_id).first() if s.area_id else None
            result.append({
                "id": s.id,
                "person_id": s.person_id,
                "camera_id": s.camera_id,
                "area_id": s.area_id,
                "start_time": s.start_time,
                "end_time": s.end_time,
                "is_active": bool(s.is_active),
                "person_name": person.name if person else None,
                "area_name": area.area_name if area else None,
                "created_at": s.created_at,
                "updated_at": s.updated_at,
            })
        return result
    except Exception as e:
        logger.error(f"Error getting schedules: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/schedules/person/{person_id}", response_model=List[AuthorizationScheduleResponse])
async def get_person_schedules(person_id: int, db: Session = Depends(get_db)):
    """Get all schedules for a specific person"""
    try:
        schedules = db.query(AuthorizationSchedule).filter(
            AuthorizationSchedule.person_id == person_id
        ).all()
        result = []
        for s in schedules:
            person = db.query(Person).filter(Person.id == s.person_id).first()
            area = db.query(RestrictedArea).filter(RestrictedArea.id == s.area_id).first() if s.area_id else None
            result.append({
                "id": s.id,
                "person_id": s.person_id,
                "camera_id": s.camera_id,
                "area_id": s.area_id,
                "start_time": s.start_time,
                "end_time": s.end_time,
                "is_active": bool(s.is_active),
                "person_name": person.name if person else None,
                "area_name": area.area_name if area else None,
                "created_at": s.created_at,
                "updated_at": s.updated_at,
            })
        return result
    except Exception as e:
        logger.error(f"Error getting schedules for person {person_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/schedules/camera/{camera_id}", response_model=List[AuthorizationScheduleResponse])
async def get_camera_schedules(camera_id: str, db: Session = Depends(get_db)):
    """Get all schedules for a specific camera"""
    try:
        schedules = db.query(AuthorizationSchedule).filter(
            AuthorizationSchedule.camera_id == camera_id
        ).all()
        result = []
        for s in schedules:
            person = db.query(Person).filter(Person.id == s.person_id).first()
            area = db.query(RestrictedArea).filter(RestrictedArea.id == s.area_id).first() if s.area_id else None
            result.append({
                "id": s.id,
                "person_id": s.person_id,
                "camera_id": s.camera_id,
                "area_id": s.area_id,
                "start_time": s.start_time,
                "end_time": s.end_time,
                "is_active": bool(s.is_active),
                "person_name": person.name if person else None,
                "area_name": area.area_name if area else None,
                "created_at": s.created_at,
                "updated_at": s.updated_at,
            })
        return result
    except Exception as e:
        logger.error(f"Error getting schedules for camera {camera_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/schedules/", response_model=AuthorizationScheduleResponse)
async def create_schedule(data: AuthorizationScheduleCreate, db: Session = Depends(get_db)):
    """Create or update a time-based authorization schedule"""
    try:
        # Validate time format
        if not _validate_time_format(data.start_time):
            raise HTTPException(status_code=400, detail=f"Invalid start_time format: '{data.start_time}'. Use HH:MM (24-hour).")
        if not _validate_time_format(data.end_time):
            raise HTTPException(status_code=400, detail=f"Invalid end_time format: '{data.end_time}'. Use HH:MM (24-hour).")

        # Check person exists
        person = db.query(Person).filter(Person.id == data.person_id).first()
        if not person:
            raise HTTPException(status_code=404, detail="Person not found")

        # Check area exists (if provided)
        area = None
        if data.area_id:
            area = db.query(RestrictedArea).filter(RestrictedArea.id == data.area_id).first()
            if not area:
                raise HTTPException(status_code=404, detail="Area not found")

        # Check for duplicate schedule
        q = db.query(AuthorizationSchedule).filter(
            AuthorizationSchedule.person_id == data.person_id,
        )
        if data.camera_id:
            q = q.filter(AuthorizationSchedule.camera_id == data.camera_id)
        else:
            q = q.filter(AuthorizationSchedule.camera_id.is_(None))
        if data.area_id:
            q = q.filter(AuthorizationSchedule.area_id == data.area_id)
        else:
            q = q.filter(AuthorizationSchedule.area_id.is_(None))

        existing = q.first()
        if existing:
            # Update existing schedule
            existing.start_time = data.start_time
            existing.end_time = data.end_time
            existing.is_active = 1
            db.commit()
            db.refresh(existing)
            schedule = existing
        else:
            schedule = AuthorizationSchedule(
                person_id=data.person_id,
                camera_id=data.camera_id,
                area_id=data.area_id,
                start_time=data.start_time,
                end_time=data.end_time,
                is_active=1,
            )
            db.add(schedule)
            db.commit()
            db.refresh(schedule)

        # Reload area checker schedules
        from ..services.area_checker import area_checker
        area_checker.load_authorization_schedules()

        return {
            "id": schedule.id,
            "person_id": schedule.person_id,
            "camera_id": schedule.camera_id,
            "area_id": schedule.area_id,
            "start_time": schedule.start_time,
            "end_time": schedule.end_time,
            "is_active": bool(schedule.is_active),
            "person_name": person.name,
            "area_name": area.area_name if area else None,
            "created_at": schedule.created_at,
            "updated_at": schedule.updated_at,
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error creating schedule: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/schedules/{schedule_id}", response_model=AuthorizationScheduleResponse)
async def update_schedule(schedule_id: int, data: AuthorizationScheduleUpdate, db: Session = Depends(get_db)):
    """Update an authorization schedule"""
    try:
        schedule = db.query(AuthorizationSchedule).filter(AuthorizationSchedule.id == schedule_id).first()
        if not schedule:
            raise HTTPException(status_code=404, detail="Schedule not found")

        if data.start_time is not None:
            if not _validate_time_format(data.start_time):
                raise HTTPException(status_code=400, detail=f"Invalid start_time: '{data.start_time}'")
            schedule.start_time = data.start_time
        if data.end_time is not None:
            if not _validate_time_format(data.end_time):
                raise HTTPException(status_code=400, detail=f"Invalid end_time: '{data.end_time}'")
            schedule.end_time = data.end_time
        if data.camera_id is not None:
            schedule.camera_id = data.camera_id
        if data.area_id is not None:
            schedule.area_id = data.area_id
        if data.is_active is not None:
            schedule.is_active = 1 if data.is_active else 0

        db.commit()
        db.refresh(schedule)

        person = db.query(Person).filter(Person.id == schedule.person_id).first()
        area = db.query(RestrictedArea).filter(RestrictedArea.id == schedule.area_id).first() if schedule.area_id else None

        # Reload area checker schedules
        from ..services.area_checker import area_checker
        area_checker.load_authorization_schedules()

        return {
            "id": schedule.id,
            "person_id": schedule.person_id,
            "camera_id": schedule.camera_id,
            "area_id": schedule.area_id,
            "start_time": schedule.start_time,
            "end_time": schedule.end_time,
            "is_active": bool(schedule.is_active),
            "person_name": person.name if person else None,
            "area_name": area.area_name if area else None,
            "created_at": schedule.created_at,
            "updated_at": schedule.updated_at,
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error updating schedule {schedule_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/schedules/{schedule_id}")
async def delete_schedule(schedule_id: int, db: Session = Depends(get_db)):
    """Delete an authorization schedule"""
    try:
        schedule = db.query(AuthorizationSchedule).filter(AuthorizationSchedule.id == schedule_id).first()
        if not schedule:
            raise HTTPException(status_code=404, detail="Schedule not found")

        db.delete(schedule)
        db.commit()

        # Reload area checker schedules
        from ..services.area_checker import area_checker
        area_checker.load_authorization_schedules()

        return {"status": "success", "message": "Schedule deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error deleting schedule {schedule_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))
