from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Form
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from typing import Optional, List
import logging
import os
import tempfile
import cv2
import numpy as np
from PIL import Image
import io

from ..database.database import get_db
from ..database.models import Person
from ..schemas.logs import PersonResponse, PersonCreate, PersonUpdate
from ..models.face_recognizer import FaceRecognizer

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/persons", tags=["persons"])

# Global face recognizer instance
face_recognizer: Optional[FaceRecognizer] = None

def set_face_recognizer(recognizer: FaceRecognizer):
    global face_recognizer
    face_recognizer = recognizer


ALLOWED_VIDEO_TYPES = {'video/mp4', 'video/webm', 'video/quicktime', 'video/x-msvideo', 'video/avi'}


def _extract_frames_from_video(video_bytes: bytes, max_frames: int = 20) -> List[bytes]:
    """Extract evenly-spaced frames from a video file for face enrollment.

    Skips the first and last 10% of the video to avoid blurry start/stop frames.
    Returns up to max_frames JPEG-encoded frame bytes.
    """
    tmp_path = None
    cap = None
    try:
        # Write video to temp file (OpenCV needs a file path)
        with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as tmp:
            tmp.write(video_bytes)
            tmp_path = tmp.name

        cap = cv2.VideoCapture(tmp_path)
        if not cap.isOpened():
            logger.error("Failed to open video file")
            return []

        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS) or 30

        if total_frames < 5:
            logger.error(f"Video too short: {total_frames} frames")
            return []

        logger.info(f"Video: {total_frames} frames, {fps:.1f} FPS, ~{total_frames/fps:.1f}s")

        # Skip first/last 10% to avoid blurry start/stop
        start_frame = int(total_frames * 0.10)
        end_frame = int(total_frames * 0.90)
        usable_frames = end_frame - start_frame

        # Calculate sample interval
        num_samples = min(max_frames, usable_frames)
        interval = usable_frames / num_samples if num_samples > 0 else 1

        extracted = []
        for i in range(num_samples):
            frame_idx = int(start_frame + i * interval)
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            ret, frame = cap.read()

            if not ret or frame is None:
                continue

            # Encode frame as JPEG bytes
            success, jpeg_bytes = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 95])
            if success:
                extracted.append(jpeg_bytes.tobytes())

        logger.info(f"Extracted {len(extracted)} frames from video")
        return extracted

    except Exception as e:
        logger.error(f"Error extracting frames from video: {str(e)}")
        return []
    finally:
        if cap is not None:
            cap.release()
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


async def _process_uploaded_files(files: List[UploadFile]) -> List[bytes]:
    """Process uploaded files: images are validated directly, videos have frames extracted."""
    processed_images = []

    for file in files:
        content_type = file.content_type or ''
        image_data = await file.read()

        if content_type.startswith('image/'):
            # Validate image
            try:
                img = Image.open(io.BytesIO(image_data))
                img.verify()
                processed_images.append(image_data)
            except Exception as e:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid image file {file.filename}: {str(e)}"
                )

        elif content_type in ALLOWED_VIDEO_TYPES:
            # Extract frames from video
            frames = _extract_frames_from_video(image_data)
            if not frames:
                raise HTTPException(
                    status_code=400,
                    detail=f"Could not extract frames from video {file.filename}. Ensure it contains visible faces."
                )
            logger.info(f"Extracted {len(frames)} frames from video {file.filename}")
            processed_images.extend(frames)

        else:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type for {file.filename}. Upload images (jpg/png) or videos (mp4/webm)."
            )

    return processed_images

@router.get("/", response_model=List[PersonResponse])
async def get_all_persons(
    db: Session = Depends(get_db),
    skip: int = 0,
    limit: int = 100
):
    """Get all persons with pagination"""
    try:
        persons = db.query(Person).offset(skip).limit(limit).all()
        return persons
    except Exception as e:
        logger.error(f"Error fetching persons: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to fetch persons")

@router.get("/{person_id}", response_model=PersonResponse)
async def get_person(
    person_id: int,
    db: Session = Depends(get_db)
):
    """Get a specific person by ID"""
    try:
        person = db.query(Person).filter(Person.id == person_id).first()
        if not person:
            raise HTTPException(status_code=404, detail="Person not found")
        return person
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching person: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to fetch person")

@router.get("/by-identifier/{person_identifier}", response_model=PersonResponse)
async def get_person_by_identifier(
    person_identifier: str,
    db: Session = Depends(get_db)
):
    """Get a specific person by identifier"""
    try:
        person = db.query(Person).filter(Person.person_identifier == person_identifier).first()
        if not person:
            raise HTTPException(status_code=404, detail="Person not found")
        return person
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching person: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to fetch person")

@router.post("/", response_model=PersonResponse)
async def create_person(
    name: str = Form(...),
    employee_id: str = Form(...),
    files: List[UploadFile] = File(...),
    db: Session = Depends(get_db)
):
    """Create a new person with face images and/or video"""
    if not face_recognizer:
        raise HTTPException(status_code=500, detail="Face recognizer not initialized")

    try:
        # Check if person already exists
        person_identifier = f"{name}_{employee_id}"
        existing_person = db.query(Person).filter(
            (Person.employee_id == employee_id) |
            (Person.person_identifier == person_identifier)
        ).first()

        if existing_person:
            raise HTTPException(status_code=400, detail="Person with this employee ID already exists")

        if not files or len(files) == 0:
            raise HTTPException(status_code=400, detail="At least one image or video is required")

        # Process images and videos
        processed_images = await _process_uploaded_files(files)

        if not processed_images:
            raise HTTPException(status_code=400, detail="No valid face data could be extracted from uploaded files")

        # STEP 1: Create person in database FIRST
        db_person = Person(
            name=name,
            employee_id=employee_id,
            person_identifier=person_identifier
        )

        db.add(db_person)
        db.commit()
        db.refresh(db_person)

        # STEP 2: Add person to face recognizer using the auto-generated person_id
        success = await face_recognizer.add_person_async(db_person.id, processed_images)
        if not success:
            db.delete(db_person)
            db.commit()
            raise HTTPException(status_code=400, detail="Failed to add person to face recognition system. Ensure uploaded files contain clear, visible faces.")

        logger.info(f"Created person '{name}' with {len(processed_images)} face images")
        return db_person

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error creating person: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to create person")

@router.put("/{person_id}", response_model=PersonResponse)
async def update_person(
    person_id: int,
    name: Optional[str] = Form(None),
    employee_id: Optional[str] = Form(None),
    files: Optional[List[UploadFile]] = File(None),
    db: Session = Depends(get_db)
):
    """Update a person's information and optionally add new face images/videos"""
    if not face_recognizer:
        raise HTTPException(status_code=500, detail="Face recognizer not initialized")

    try:
        person = db.query(Person).filter(Person.id == person_id).first()
        if not person:
            raise HTTPException(status_code=404, detail="Person not found")

        old_identifier = person.person_identifier

        # Update fields if provided
        if name is not None:
            person.name = name
        if employee_id is not None:
            if employee_id != person.employee_id:
                existing = db.query(Person).filter(
                    Person.employee_id == employee_id,
                    Person.id != person_id
                ).first()
                if existing:
                    raise HTTPException(status_code=400, detail="Employee ID already exists")
                person.employee_id = employee_id

        person.person_identifier = f"{person.name}_{person.employee_id}"

        # Process new files (images + videos) if provided
        has_files = files and len(files) > 0

        if name is not None or employee_id is not None:
            face_recognizer.remove_person(old_identifier)

            if has_files:
                processed_images = await _process_uploaded_files(files)
                success = await face_recognizer.add_person_async(person.id, processed_images)
                if not success:
                    raise HTTPException(status_code=400, detail="Failed to update person in face recognition system")

        elif has_files:
            processed_images = await _process_uploaded_files(files)
            success = await face_recognizer.add_person_async(person.id, processed_images)
            if not success:
                raise HTTPException(status_code=400, detail="Failed to add new face data to person")

        db.commit()
        db.refresh(person)
        return person

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error updating person: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to update person")

@router.put("/{person_id}/images", response_model=PersonResponse)
async def update_person_images(
    person_id: int,
    files: List[UploadFile] = File(...),
    db: Session = Depends(get_db)
):
    """Replace / add face images or videos for an existing person"""
    if not face_recognizer:
        raise HTTPException(status_code=500, detail="Face recognizer not initialized")

    try:
        person = db.query(Person).filter(Person.id == person_id).first()
        if not person:
            raise HTTPException(status_code=404, detail="Person not found")

        if not files or len(files) == 0:
            raise HTTPException(status_code=400, detail="At least one image or video is required")

        processed_images = await _process_uploaded_files(files)
        if not processed_images:
            raise HTTPException(status_code=400, detail="No valid face data could be extracted from uploaded files")

        success = await face_recognizer.add_person_async(person.id, processed_images)
        if not success:
            raise HTTPException(status_code=400, detail="Failed to update face data. Ensure uploaded files contain clear, visible faces.")

        db.refresh(person)
        return person

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating person images: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to update person images")


@router.delete("/{person_id}")
async def delete_person(
    person_id: int,
    db: Session = Depends(get_db)
):
    """Delete a person with improved synchronization handling"""
    if not face_recognizer:
        raise HTTPException(status_code=500, detail="Face recognizer not initialized")
    
    try:
        person = db.query(Person).filter(Person.id == person_id).first()
        if not person:
            raise HTTPException(status_code=404, detail="Person not found")
        
        # Delete related camera authorizations first (foreign key constraint)
        from ..database.models import CameraAuthorization
        db.query(CameraAuthorization).filter(CameraAuthorization.person_id == person_id).delete()
        
        # Try to remove from face recognizer using person_id (as string)
        face_removal_success = face_recognizer.remove_person(str(person_id))
        
        if not face_removal_success:
            # Person not in face DB, but exists in SQL DB (synchronization issue)
            logger.warning(f"Person ID '{person_id}' not found in face database but exists in SQL database")
            logger.warning("This indicates a database synchronization issue")
        
        # Always remove from SQL database regardless of face DB status
        db.delete(person)
        db.commit()
        
        # Save face database to ensure consistency
        from ..core.config import settings
        face_recognizer.save_database(settings.FACE_DATABASE_PATH)
        
        message = "Person deleted successfully"
        if not face_removal_success:
            message += " (Note: Person was not found in face database - synchronization issue resolved)"
        
        return {"message": message}
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error deleting person: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to delete person")

@router.delete("/by-identifier/{person_identifier}")
async def delete_person_by_identifier(
    person_identifier: str,
    db: Session = Depends(get_db)
):
    """Delete a person by identifier with improved synchronization handling"""
    if not face_recognizer:
        raise HTTPException(status_code=500, detail="Face recognizer not initialized")
    
    try:
        person = db.query(Person).filter(Person.person_identifier == person_identifier).first()
        if not person:
            raise HTTPException(status_code=404, detail="Person not found")
        
        # Delete related camera authorizations first (foreign key constraint)
        from ..database.models import CameraAuthorization
        db.query(CameraAuthorization).filter(CameraAuthorization.person_id == person.id).delete()
        
        # Try to remove from face recognizer using person_id (as string)
        face_removal_success = face_recognizer.remove_person(str(person.id))
        
        if not face_removal_success:
            # Person not in face DB, but exists in SQL DB (synchronization issue)
            logger.warning(f"Person ID '{person.id}' not found in face database but exists in SQL database")
            logger.warning("This indicates a database synchronization issue")
        
        # Always remove from SQL database regardless of face DB status
        db.delete(person)
        db.commit()
        
        # Save face database to ensure consistency
        from ..core.config import settings
        face_recognizer.save_database(settings.FACE_DATABASE_PATH)
        
        message = "Person deleted successfully"
        if not face_removal_success:
            message += " (Note: Person was not found in face database - synchronization issue resolved)"
        
        return {"message": message}
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error deleting person: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to delete person")

@router.get("/count")
async def get_persons_count(db: Session = Depends(get_db)):
    """Get total count of persons"""
    try:
        count = db.query(Person).count()
        return {"total_count": count}
    except Exception as e:
        logger.error(f"Error counting persons: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to count persons")