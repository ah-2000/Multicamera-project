from fastapi import APIRouter, HTTPException, Form, Depends
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel
import cv2
import numpy as np
from typing import Optional
import base64
import asyncio
import logging
import time
from io import BytesIO
from datetime import datetime
from sqlalchemy.orm import Session

from ..services.multi_camera_service import MultiCameraService
# Remove PersonDetector import - not needed for multicam
from ..models.face_recognizer import FaceRecognizer
from ..services.detection_logger import DetectionLogger
from ..schemas.camera import CameraAddRequest
from ..database.database import get_db
from ..database.models import Camera

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/camera", tags=["camera"])
multi_camera_router = APIRouter(prefix="/api/v1/multi-camera", tags=["multi-camera"])

# Global instances for multi-camera functionality
multi_camera_service: Optional[MultiCameraService] = None
face_recognizer: Optional[FaceRecognizer] = None
camera_detection_states = {}  # Track detection state per camera

async def load_cameras_from_database():
    """Load cameras from database and add them to multi-camera service"""
    if not multi_camera_service:
        logger.error("Multi-camera service not initialized")
        return []
    
    try:
        from ..database.database import SessionLocal
        db = SessionLocal()
        try:
            # Get all active cameras from database
            db_cameras = db.query(Camera).filter(Camera.is_active == 1).all()
            loaded_cameras = []
            
            for db_camera in db_cameras:
                try:
                    # Check if camera is already added to service
                    existing_camera = multi_camera_service.get_camera_info(db_camera.camera_id)
                    if not existing_camera:
                        # Add camera to multi-camera service (force add even if connection fails)
                        try:
                            camera_id = await multi_camera_service.add_camera(
                                url=db_camera.camera_url,
                                name=db_camera.camera_name
                            )
                            # logger.info(f"Successfully loaded and connected camera: {camera_id} ({db_camera.camera_name})")
                        except Exception as add_error:
                            # If add_camera fails due to connection issues, add camera without connection
                            logger.warning(f"Failed to connect camera {db_camera.camera_name} during startup: {add_error}")
                            # logger.info(f"Adding camera {db_camera.camera_id} to service without connection for later retry")
                            
                            # Manually add camera to service without connection
                            from ..services.multi_camera_service import CameraInfo
                            camera_info = CameraInfo(
                                id=db_camera.camera_id,
                                url=db_camera.camera_url,
                                name=db_camera.camera_name,
                                is_connected=False
                            )
                            multi_camera_service.cameras[db_camera.camera_id] = camera_info
                            camera_id = db_camera.camera_id
                            
                        loaded_cameras.append({
                            'camera_id': camera_id,
                            'name': db_camera.camera_name,
                            'url': db_camera.camera_url
                        })
                    else:
                        # Camera exists but might be disconnected, try to reconnect
                        if not existing_camera.get('connected', False):
                            # logger.info(f"Camera {db_camera.camera_id} exists but disconnected, attempting reconnection...")
                            try:
                                await multi_camera_service.connect_camera(db_camera.camera_id)
                                # logger.info(f"Successfully reconnected camera {db_camera.camera_id}")
                            except Exception as reconnect_error:
                                logger.warning(f"Failed to reconnect camera {db_camera.camera_id}: {reconnect_error}")
                        loaded_cameras.append({
                            'camera_id': db_camera.camera_id,
                            'name': db_camera.camera_name,
                            'url': db_camera.camera_url
                        })
                        # logger.info(f"Camera {db_camera.camera_id} already exists in service")
                except Exception as e:
                    logger.error(f"Critical error loading camera {db_camera.camera_name}: {e}")
                    # Still try to add the camera info for manual retry later
                    try:
                        from ..services.multi_camera_service import CameraInfo
                        camera_info = CameraInfo(
                            id=db_camera.camera_id,
                            url=db_camera.camera_url,
                            name=db_camera.camera_name,
                            is_connected=False
                        )
                        multi_camera_service.cameras[db_camera.camera_id] = camera_info
                        loaded_cameras.append({
                            'camera_id': db_camera.camera_id,
                            'name': db_camera.camera_name,
                            'url': db_camera.camera_url
                        })
                        # logger.info(f"Added camera {db_camera.camera_id} to service for manual retry")
                    except Exception as fallback_error:
                        logger.error(f"Failed to add camera {db_camera.camera_name} even as disconnected: {fallback_error}")
            
            return loaded_cameras
        finally:
            db.close()
    except Exception as e:
        logger.error(f"Error loading cameras from database: {e}")
        return []

# Single camera service setter removed - not needed for multicam

def set_multi_camera_service(service: MultiCameraService):
    global multi_camera_service
    multi_camera_service = service

def initialize_multi_camera_service_with_face_recognizer():
    """Initialize multi-camera service with face recognizer"""
    global multi_camera_service, face_recognizer
    if face_recognizer and not multi_camera_service:
        multi_camera_service = MultiCameraService(face_recognizer=face_recognizer)
    elif face_recognizer and multi_camera_service:
        multi_camera_service.face_recognizer = face_recognizer

def set_face_recognizer_only(recognizer: FaceRecognizer):  # Renamed function
    global face_recognizer
    face_recognizer = recognizer

# Single camera connect endpoint removed - use multi-camera endpoints instead

@multi_camera_router.post("/start-detection/{camera_id:path}")
async def start_camera_detection(camera_id: str):
    """Start face detection for specific camera"""
    if not multi_camera_service:
        raise HTTPException(status_code=503, detail="Multi-camera service not initialized")
    
    camera_info = multi_camera_service.get_camera_info(camera_id)
    if not camera_info:
        raise HTTPException(status_code=404, detail="Camera not found")
    
    # Try to reconnect if camera is disconnected
    if not camera_info.get('connected', False):
        logger.info(f"Attempting to reconnect camera {camera_id} for detection")
        reconnect_success = await multi_camera_service.reconnect_camera(camera_id)
        if not reconnect_success:
            logger.warning(f"Failed to reconnect camera {camera_id}, detection may not work")
            # Return warning status instead of silently continuing
            return {
                "status": "warning",
                "message": f"Camera {camera_id} could not be connected. Detection enabled but may not work.",
                "camera_id": camera_id,
                "detecting": True,
                "connected": False
            }
    
    # Enable detection in both service-level state AND legacy dict
    multi_camera_service.set_detection_enabled(camera_id, True)
    camera_detection_states[camera_id] = True
    
    # Start background detection if not already running
    multi_camera_service.start_background_detection()
    
    return {
        "status": "success",
        "message": f"Face detection started for camera {camera_id}",
        "camera_id": camera_id,
        "detecting": True,
        "connected": camera_info.get('connected', False)
    }

@multi_camera_router.post("/stop-detection/{camera_id:path}")
async def stop_camera_detection(camera_id: str):
    """Stop face detection for specific camera"""
    if not multi_camera_service:
        raise HTTPException(status_code=503, detail="Multi-camera service not initialized")
    
    # Disable detection in both service-level state AND legacy dict
    multi_camera_service.set_detection_enabled(camera_id, False)
    camera_detection_states[camera_id] = False
    
    return {
        "status": "success",
        "message": f"Face detection stopped for camera {camera_id}",
        "camera_id": camera_id,
        "detecting": False
    }

@multi_camera_router.get("/detection-status/{camera_id:path}")
async def get_camera_detection_status(camera_id: str):
    """Get detection status for specific camera"""
    detecting = False
    if multi_camera_service:
        detecting = multi_camera_service.is_detection_enabled(camera_id)
    else:
        detecting = camera_detection_states.get(camera_id, False)
    return {
        "status": "success",
        "camera_id": camera_id,
        "detecting": detecting
    }

# Single camera disconnect endpoint removed - use multi-camera endpoints instead

# Single camera info endpoint removed - use multi-camera endpoints instead

# Single camera frame endpoint removed - use multi-camera endpoints instead

# Single camera live detection endpoint removed - use multi-camera endpoints instead

# Add this import at the top
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from ..main import broadcast_detection_results

# Add this global variable
broadcast_function = None

def set_broadcast_function(func):
    global broadcast_function
    broadcast_function = func

# Single camera live recognition endpoint removed - use multi-camera endpoints instead

# Updated logging endpoints
# @router.get("/logs/recent")
# async def get_recent_detection_logs(limit: int = 50):
#     """Recent detection logs retrieve kare"""
#     if not detection_logger:
#         raise HTTPException(status_code=503, detail="Detection logger not initialized")
    
#     try:
#         logs = detection_logger.get_recent_logs(limit)
#         return {
#             "status": "success",
#             "logs": logs
#         }
#     except Exception as e:
#         logger.error(f"Error getting recent logs: {str(e)}")
#         raise HTTPException(status_code=500, detail=str(e))

@router.get("/logs/recent")
async def get_recent_detection_logs():
    """Recent detection logs retrieve kare"""
    if not detection_logger:
        raise HTTPException(status_code=503, detail="Detection logger not initialized")
    
    try:
        # Change this line to use get_tabular_logs instead of get_recent_logs
        logs = detection_logger.get_tabular_logs()
        
        # Convert the format to match frontend expectations
        formatted_logs = []
        for log in logs:
            # Convert custom timestamp format to ISO format
            try:
                # Parse '12:34:56 PM 20-01-2024' format
                time_str = log["time"]
                # Convert to datetime object
                dt = datetime.strptime(time_str, '%I:%M:%S %p %d-%m-%Y')
                # Convert to ISO format for JavaScript
                iso_timestamp = dt.isoformat()
            except ValueError:
                # Fallback to current time if parsing fails
                iso_timestamp = datetime.now().isoformat()
            
            formatted_logs.append({
                "name": log["name"],
                "employee_id": log["employee_id"],
                "timestamp": iso_timestamp
            })
        
        return {
            "status": "success",
            "logs": formatted_logs
        }
    except Exception as e:
        logger.error(f"Error getting recent logs: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
@router.get("/logs/stats")
async def get_detection_log_stats():
    """Detection log statistics"""
    if not detection_logger:
        raise HTTPException(status_code=503, detail="Detection logger not initialized")
    
    try:
        stats = detection_logger.get_log_stats()
        return {
            "status": "success",
            "stats": stats
        }
    except Exception as e:
        logger.error(f"Error getting log stats: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/logs/tabular")
async def get_detection_logs_tabular(limit: int = 100):
    """Get detection logs in tabular format"""
    if not detection_logger:
        raise HTTPException(status_code=503, detail="Detection logger not initialized")
    
    try:
        logs = detection_logger.get_tabular_logs(limit)
        return {
            "status": "success",
            "logs": logs,
            "total_count": len(logs)
        }
    except Exception as e:
        logger.error(f"Error getting tabular logs: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# Single camera stream endpoint removed - use multi-camera endpoints instead


# Single camera quality setting endpoint removed - use multi-camera endpoints instead

# Single camera enhancement settings endpoint removed - use multi-camera endpoints instead

# Global logger instance
detection_logger: Optional[DetectionLogger] = None

def set_detection_logger(logger: DetectionLogger):
    global detection_logger
    detection_logger = logger

@router.delete("/logs/clear")
async def clear_detection_logs():
    """Detection logs clear kare"""
    if not detection_logger:
        raise HTTPException(status_code=503, detail="Detection logger not initialized")
    
    try:
        success = detection_logger.clear_logs()
        if success:
            return {
                "status": "success",
                "message": "Detection logs cleared successfully"
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to clear logs")
    except Exception as e:
        logger.error(f"Error clearing logs: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# Single camera continuous detection loop removed - use multi-camera detection instead

# Single camera start detection endpoint removed - use multi-camera endpoints instead

# Single camera stop detection endpoint removed - use multi-camera endpoints instead

# Single camera detection status endpoint removed - use multi-camera endpoints instead

# Multi-Camera Endpoints
@multi_camera_router.get("/discover")
async def discover_cameras():
    """Discover available cameras"""
    if not multi_camera_service:
        raise HTTPException(status_code=503, detail="Multi-camera service not initialized")
    
    try:
        cameras = await multi_camera_service.discover_cameras()
        return {
            "status": "success",
            "cameras": cameras
        }
    except Exception as e:
        logger.error(f"Error discovering cameras: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@multi_camera_router.post("/add")
async def add_camera(camera_data: CameraAddRequest, db: Session = Depends(get_db)):
    """Add a new camera source"""
    if not multi_camera_service:
        raise HTTPException(status_code=503, detail="Multi-camera service not initialized")
    
    try:
        # Add camera to multi-camera service
        camera_id = await multi_camera_service.add_camera(
            url=camera_data.url, 
            name=camera_data.name
        )
        
        # Save URL exactly as provided by user without any formatting
        formatted_url = camera_data.url
        
        # Save camera to database
        db_camera = db.query(Camera).filter(Camera.camera_id == camera_id).first()
        if not db_camera:
            db_camera = Camera(
                camera_id=camera_id,
                camera_name=camera_data.name,
                camera_url=formatted_url,
                is_active=1
            )
            db.add(db_camera)
            db.commit()
            db.refresh(db_camera)
            # logger.info(f"Camera {camera_id} saved to database with URL: {formatted_url}")
        else:
            # Update existing camera
            db_camera.camera_name = camera_data.name
            db_camera.camera_url = formatted_url
            db_camera.is_active = 1
            db.commit()
            # logger.info(f"Camera {camera_id} updated in database with URL: {formatted_url}")
        
        camera_info = multi_camera_service.get_camera_info(camera_id)
        error_detail = camera_info.get("last_error", "") if camera_info else ""
        is_connected = camera_info.get("is_connected", False) if camera_info else False
        return {
            "status": "success" if is_connected else "warning",
            "message": "Camera added and connected" if is_connected else (error_detail or "Camera added but could not connect"),
            "camera_id": camera_id,
            "camera_info": camera_info
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error adding camera: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Authorization management endpoints
from pydantic import BaseModel

class AuthorizationAddRequest(BaseModel):
    person_id: int
    camera_id: str
    authorized: bool = True  # Default to True if not specified

@multi_camera_router.post("/authorization/add")
async def add_authorization(
    request: AuthorizationAddRequest,
    db: Session = Depends(get_db)
):
    """Add authorization for a person to access a specific camera"""
    try:
        person_id = request.person_id
        camera_id = request.camera_id
        authorized = request.authorized
        logger.info(f"Received authorization request: person_id={person_id}, camera_id={camera_id}, authorized={authorized}")
        from ..database.models import CameraAuthorization, Person

        # Check if person exists
        person = db.query(Person).filter(Person.id == person_id).first()
        if not person:
            logger.error(f"Person not found: {person_id}")
            raise HTTPException(status_code=404, detail="Person not found")

        # Check if camera exists
        camera = db.query(Camera).filter(Camera.camera_id == camera_id).first()
        if not camera:
            raise HTTPException(status_code=404, detail="Camera not found")

        # Check if authorization already exists
        existing_auth = db.query(CameraAuthorization).filter(
            CameraAuthorization.person_id == person_id,
            CameraAuthorization.camera_id == camera_id
        ).first()

        if existing_auth:
            # Update existing authorization instead of returning error
            existing_auth.authorized = 1 if authorized else 0
            db.commit()
            db.refresh(existing_auth)
            return {
                "id": existing_auth.id,
                "person_id": person_id,
                "person_name": person.name,
                "employee_id": person.employee_id,
                "camera_id": camera_id,
                "camera_name": camera.camera_name,
                "authorized": bool(existing_auth.authorized),
                "created_at": existing_auth.created_at.isoformat() if existing_auth.created_at else None
            }

        # Create new authorization
        authorization = CameraAuthorization(
            person_id=person_id,
            camera_id=camera_id,
            authorized=1 if authorized else 0
        )
        db.add(authorization)
        db.commit()
        db.refresh(authorization)

        return {
            "id": authorization.id,
            "person_id": person_id,
            "person_name": person.name,
            "employee_id": person.employee_id,
            "camera_id": camera_id,
            "camera_name": camera.camera_name,
            "authorized": bool(authorization.authorized),
            "created_at": authorization.created_at.isoformat() if authorization.created_at else None
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error adding authorization: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to add authorization: {str(e)}")

class AuthorizationUpdateRequest(BaseModel):
    authorized: bool

@multi_camera_router.put("/authorization/{auth_id}")
async def update_authorization_by_id(
    auth_id: int,
    request: AuthorizationUpdateRequest,
    db: Session = Depends(get_db)
):
    """Update authorization status by ID"""
    try:
        from ..database.models import CameraAuthorization
        
        authorization = db.query(CameraAuthorization).filter(
            CameraAuthorization.id == auth_id
        ).first()
        
        if not authorization:
            raise HTTPException(status_code=404, detail="Authorization not found")
        
        authorization.authorized = 1 if request.authorized else 0
        db.commit()
        db.refresh(authorization)
        
        return {
            "id": authorization.id,
            "person_id": authorization.person_id,
            "camera_id": authorization.camera_id,
            "authorized": bool(authorization.authorized),
            "message": "Authorization updated successfully"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating authorization: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to update authorization: {str(e)}")

@multi_camera_router.delete("/authorization/{auth_id}")
async def delete_authorization_by_id(
    auth_id: int,
    db: Session = Depends(get_db)
):
    """Delete authorization by ID"""
    try:
        from ..database.models import CameraAuthorization
        
        authorization = db.query(CameraAuthorization).filter(
            CameraAuthorization.id == auth_id
        ).first()
        
        if not authorization:
            raise HTTPException(status_code=404, detail="Authorization not found")
        
        db.delete(authorization)
        db.commit()
        
        return {"message": "Authorization deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting authorization: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to delete authorization: {str(e)}")

class AuthorizationRemoveRequest(BaseModel):
    person_id: int
    camera_id: str

@multi_camera_router.delete("/authorization/remove")
async def remove_authorization(
    request: AuthorizationRemoveRequest,
    db: Session = Depends(get_db)
):
    """Remove authorization for a person to access a specific camera"""
    person_id = request.person_id
    camera_id = request.camera_id
    try:
        from ..database.models import CameraAuthorization
        
        # Find and delete authorization
        authorization = db.query(CameraAuthorization).filter(
            CameraAuthorization.person_id == person_id,
            CameraAuthorization.camera_id == camera_id
        ).first()
        
        if not authorization:
            raise HTTPException(status_code=404, detail="Authorization not found")
        
        db.delete(authorization)
        db.commit()
        
        return JSONResponse(
            content={"message": "Authorization removed successfully"},
            status_code=200
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error removing authorization: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to remove authorization: {str(e)}")

@multi_camera_router.get("/authorization/list")
async def list_authorizations(db: Session = Depends(get_db)):
    """List all person-camera authorizations"""
    try:
        from ..database.models import CameraAuthorization, Person
        
        # Use outerjoin to handle cases where person or camera may not exist
        authorizations = db.query(CameraAuthorization).outerjoin(Person).outerjoin(Camera).all()
        
        result = []
        for auth in authorizations:
            # Safe access with fallbacks
            person_name = auth.person.name if auth.person else "Unknown"
            employee_id = auth.person.employee_id if auth.person else None
            camera_name = auth.camera.camera_name if auth.camera else auth.camera_id
            
            result.append({
                "id": auth.id,
                "person_id": auth.person_id,
                "person_name": person_name,
                "employee_id": employee_id,
                "camera_id": auth.camera_id,
                "camera_name": camera_name,
                "authorized": bool(auth.authorized) if auth.authorized is not None else True,
                "created_at": auth.created_at.isoformat() if auth.created_at else None
            })
        
        return result
    except Exception as e:
        logger.error(f"Error listing authorizations: {e}")
        import traceback
        logger.error(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Failed to list authorizations: {str(e)}")

@multi_camera_router.delete("/remove/{camera_id:path}")
async def remove_camera(camera_id: str, db: Session = Depends(get_db)):
    """Remove a camera"""
    if not multi_camera_service:
        raise HTTPException(status_code=503, detail="Multi-camera service not initialized")
    
    try:
        # Remove from multi-camera service first
        success = multi_camera_service.remove_camera(camera_id)
        
        # Remove from database with proper cleanup of related records
        db_camera = db.query(Camera).filter(Camera.camera_id == camera_id).first()
        if db_camera:
            # Remove all related records in correct order
            from ..database.models import CameraAuthorization, RestrictedArea, AreaAuthorization
            
            # First, remove area authorizations for areas linked to this camera
            area_ids = [area.id for area in db.query(RestrictedArea).filter(RestrictedArea.camera_id == camera_id).all()]
            if area_ids:
                db.query(AreaAuthorization).filter(AreaAuthorization.area_id.in_(area_ids)).delete(synchronize_session=False)
            
            # Then remove restricted areas
            db.query(RestrictedArea).filter(RestrictedArea.camera_id == camera_id).delete(synchronize_session=False)
            
            # Then remove camera authorizations
            db.query(CameraAuthorization).filter(CameraAuthorization.camera_id == camera_id).delete(synchronize_session=False)
            
            # Finally remove the camera record
            db.delete(db_camera)
            db.commit()
            # logger.info(f"Camera {camera_id} and related records removed from database")
        
        if success or db_camera:
            return {
                "status": "success",
                "message": f"Camera {camera_id} removed successfully"
            }
        else:
            raise HTTPException(status_code=404, detail="Camera not found")
    except Exception as e:
        logger.error(f"Error removing camera {camera_id}: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to remove camera: {str(e)}")

@multi_camera_router.post("/test-connection")
async def test_camera_connection(camera_data: dict):
    """Test camera connection without adding it"""
    if not multi_camera_service:
        raise HTTPException(status_code=503, detail="Multi-camera service not initialized")
    
    try:
        url = camera_data.get("url")
        if not url:
            raise HTTPException(status_code=400, detail="URL is required")
        
        # Format the URL
        formatted_url = multi_camera_service._format_camera_url(url)
        # logger.info(f"Testing connection to formatted URL: {formatted_url}")
        
        # Test connection
        success = multi_camera_service.test_camera_connection(formatted_url)
        
        return {
            "status": "success" if success else "failed",
            "message": f"Camera connection test {'successful' if success else 'failed'}",
            "url": url,
            "formatted_url": formatted_url,
            "connected": success
        }
    except Exception as e:
        logger.error(f"Error testing camera connection: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@multi_camera_router.get("/cameras")
async def list_cameras(db: Session = Depends(get_db)):
    """List all cameras from database with service status"""
    if not multi_camera_service:
        raise HTTPException(status_code=503, detail="Multi-camera service not initialized")
    
    # Get cameras from database
    db_cameras = db.query(Camera).all()
    
    cameras_list = []
    for db_cam in db_cameras:
        # Get service info if available
        service_info = multi_camera_service.get_camera_info(db_cam.camera_id)
        
        cameras_list.append({
            "id": db_cam.id,
            "camera_id": db_cam.camera_id,
            "camera_name": db_cam.camera_name,
            "camera_url": db_cam.camera_url,
            "is_active": db_cam.is_active,
            "created_at": db_cam.created_at.isoformat() if db_cam.created_at else None,
            "updated_at": db_cam.updated_at.isoformat() if db_cam.updated_at else None,
            # Service status
            "is_connected": service_info.get("is_connected", False) if service_info else False,
            "is_running": service_info.get("is_connected", False) if service_info else False,
            "has_frame": service_info.get("has_frame", False) if service_info else False,
        })
    
    return {
        "status": "success",
        "cameras": cameras_list
    }

@multi_camera_router.get("/frame/{camera_id:path}")
async def get_camera_frame(camera_id: str):
    """Get current frame from specific camera"""
    if not multi_camera_service:
        raise HTTPException(status_code=503, detail="Multi-camera service not initialized")
    
    frame = await multi_camera_service.get_frame(camera_id)
    if frame is None:
        raise HTTPException(status_code=404, detail="Camera not found or no frame available")
    
    # Convert frame to base64
    _, buffer = cv2.imencode('.jpg', frame)
    frame_base64 = base64.b64encode(buffer).decode('utf-8')
    
    return {
        "status": "success",
        "frame": frame_base64,
        "camera_id": camera_id
    }

@multi_camera_router.get("/frames/all")
async def get_all_frames():
    """Get current frames from all connected cameras"""
    if not multi_camera_service:
        raise HTTPException(status_code=503, detail="Multi-camera service not initialized")
    
    frames = await multi_camera_service.get_all_frames()
    result = {}
    
    for camera_id, frame in frames.items():
        _, buffer = cv2.imencode('.jpg', frame)
        frame_base64 = base64.b64encode(buffer).decode('utf-8')
        result[camera_id] = {
            "frame": frame_base64,
            "camera_info": multi_camera_service.get_camera_info(camera_id)
        }
    
    return {
        "status": "success",
        "frames": result
    }

@multi_camera_router.get("/stream/{camera_id:path}")
async def video_stream_camera(camera_id: str):
    """Stream video from specific camera"""
    if not multi_camera_service:
        raise HTTPException(status_code=503, detail="Multi-camera service not initialized")
    
    async def generate_frames():
        while True:
            try:
                # Check if detection is enabled for this camera
                with_detection = camera_detection_states.get(camera_id, False)
                frame = await multi_camera_service.get_frame(camera_id, with_face_detection=with_detection)
                if frame is None:
                    await asyncio.sleep(0.1)
                    continue
                
                # Encode frame as JPEG
                ret, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
                if not ret:
                    continue
                
                # Yield frame in multipart format
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
                
                await asyncio.sleep(1/30)  # 30 FPS
                
            except Exception as e:
                logger.error(f"Error in video stream for {camera_id}: {e}")
                break
    
    return StreamingResponse(
        generate_frames(),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )

@multi_camera_router.post("/connect/{camera_id:path}")
async def connect_specific_camera(camera_id: str):
    """Connect to a specific camera"""
    if not multi_camera_service:
        raise HTTPException(status_code=503, detail="Multi-camera service not initialized")
    
    try:
        # Mark camera as intended-running BEFORE attempting connection so
        # the WebSocket auto-reconnect loop activates even if first attempt fails.
        if camera_id in multi_camera_service.cameras:
            multi_camera_service.cameras[camera_id].running = True

        success = await multi_camera_service.connect_camera(camera_id)
        if success:
            camera_info = multi_camera_service.get_camera_info(camera_id)
            return {
                "status": "success",
                "message": f"Camera {camera_id} connected successfully",
                "camera_info": camera_info
            }
        else:
            camera_info = multi_camera_service.get_camera_info(camera_id)
            error_detail = camera_info.get("last_error", "") if camera_info else ""
            msg = error_detail or f"Camera {camera_id} could not connect"
            return {
                "status": "error",
                "message": msg,
                "camera_info": camera_info
            }
    except Exception as e:
        logger.error(f"Error connecting camera {camera_id}: {e}")
        # Still mark as running so the WebSocket loop keeps retrying
        if camera_id in multi_camera_service.cameras:
            multi_camera_service.cameras[camera_id].running = True
        return {
            "status": "error",
            "message": f"Failed to connect to camera {camera_id}: {str(e)}"
        }

@multi_camera_router.post("/disconnect/{camera_id:path}")
async def disconnect_specific_camera(camera_id: str):
    """Disconnect a specific camera"""
    if not multi_camera_service:
        raise HTTPException(status_code=503, detail="Multi-camera service not initialized")
    
    success = multi_camera_service.disconnect_camera(camera_id)
    if success:
        return {
            "status": "success",
            "message": f"Camera {camera_id} disconnected successfully"
        }
    else:
        raise HTTPException(status_code=404, detail="Camera not found")

@multi_camera_router.post("/test-connection")
async def test_camera_connection(request: dict):
    """Test camera connection"""
    if not multi_camera_service:
        raise HTTPException(status_code=503, detail="Multi-camera service not initialized")
    
    try:
        camera_url = request.get("url")
        if not camera_url:
            raise HTTPException(status_code=400, detail="Camera URL is required")
        
        is_connected = multi_camera_service.test_camera_connection(camera_url)
        
        return {
            "status": "success",
            "connected": is_connected,
            "url": camera_url
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@multi_camera_router.get("/debug/{camera_id:path}")
async def debug_camera(camera_id: str):
    """Debug camera connection and frame capture"""
    if not multi_camera_service:
        raise HTTPException(status_code=503, detail="Multi-camera service not initialized")
    
    try:
        camera_info = multi_camera_service.get_camera_info(camera_id)
        if not camera_info:
            raise HTTPException(status_code=404, detail="Camera not found")
        
        # Get current frame
        frame = await multi_camera_service.get_frame(camera_id, with_face_detection=False)
        has_frame = frame is not None
        
        return {
            "status": "success",
            "camera_info": camera_info,
            "has_current_frame": has_frame,
            "frame_shape": frame.shape if has_frame else None
        }
    except Exception as e:
        logger.error(f"Debug error for camera {camera_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@multi_camera_router.post("/reload-authorizations")
async def reload_authorizations():
    """Reload camera authorizations - authorizations are checked in real-time from database"""
    if not multi_camera_service:
        raise HTTPException(status_code=503, detail="Multi-camera service not initialized")

    # Camera authorizations are now checked in real-time during detection
    # by querying the database directly, so no explicit reload is needed
    return {"status": "success", "message": "Authorizations are checked in real-time from database"}