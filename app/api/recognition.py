from fastapi import APIRouter, UploadFile, File, HTTPException, Form
from fastapi.responses import JSONResponse
import cv2
import numpy as np
from typing import Optional, List, Dict
import base64
import io
from PIL import Image
import logging

from ..models.face_recognizer import FaceRecognizer
# Remove PersonDetector import
from ..core.config import settings


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["recognition"])

# Global instances - Remove person_detector
face_recognizer: Optional[FaceRecognizer] = None

def set_face_recognizer(recognizer: FaceRecognizer):
    global face_recognizer
    face_recognizer = recognizer

# Remove set_person_detector function

def decode_image(image_data: bytes) -> np.ndarray:
    """Decode image from bytes"""
    try:
        nparr = np.frombuffer(image_data, np.uint8)
        image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        if image is None:
            logger.error("Failed to decode image - cv2.imdecode returned None")
            return None
            
        # Ensure image has correct shape
        if len(image.shape) != 3 or image.shape[2] != 3:
            logger.error(f"Invalid image shape: {image.shape}")
            return None
            
        return image
    except Exception as e:
        logger.error(f"Error decoding image: {str(e)}")
        return None

def decode_base64_image(base64_string: str) -> np.ndarray:
    """Decode base64 image"""
    try:
        # Remove data URL prefix if present
        if ',' in base64_string:
            base64_string = base64_string.split(',')[1]
        
        # Decode base64
        image_data = base64.b64decode(base64_string)
        image = decode_image(image_data)
        return image
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid base64 image: {str(e)}")

def encode_image_to_base64(image: np.ndarray) -> str:
    """Encode image to base64"""
    _, buffer = cv2.imencode('.jpg', image)
    image_base64 = base64.b64encode(buffer).decode('utf-8')
    return image_base64

@router.post("/recognize-faces")  # Renamed endpoint
async def recognize_faces_only(file: UploadFile = File(...)):
    """Recognize faces in uploaded image (no person detection)"""
    if not face_recognizer:
        raise HTTPException(status_code=503, detail="Face recognizer not initialized")
    
    try:
        # Read and decode image
        image_data = await file.read()
        image = decode_image(image_data)
        
        if image is None:
            raise HTTPException(status_code=400, detail="Invalid image format")
        
        # Only recognize faces - remove person detection
        face_results = face_recognizer.recognize_faces(image)
        
        # Draw results on image
        result_image = image.copy()
        
        # Draw face recognitions only
        for face in face_results:
            bbox = face['bbox']
            x1, y1, x2, y2 = map(int, bbox)
            cv2.rectangle(result_image, (x1, y1), (x2, y2), (255, 0, 0), 2)
            
            # Display name for UI
            display_name = face['name']
            if '_' in face['name'] and face['name'] != 'Unknown':
                display_name = face['name'].rsplit('_', 1)[0]
            
            label = f"{display_name}: {face['confidence']:.2f}"
            cv2.putText(result_image, label, (x1, y1 - 10), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 0, 0), 2)
        
        # Encode result image
        result_base64 = encode_image_to_base64(result_image)
        
        return {
            "status": "success",
            "face_recognitions": face_results,
            "total_faces": len(face_results),
            "result_image": result_base64
        }
    
    except Exception as e:
        logger.error(f"Error in recognize_faces_only: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/recognize-faces-base64")  # Renamed endpoint
async def recognize_faces_base64(
    image_data: str = Form(..., description="Base64 encoded image data"),
    return_image: bool = Form(False, description="Whether to return the image with annotations")
):
    """
    Recognize faces from base64 encoded image (no person detection)
    """
    if not face_recognizer:
        raise HTTPException(status_code=503, detail="Face recognizer not initialized")
    
    try:
        # Decode base64 image
        try:
            # Remove data URL prefix if present
            if image_data.startswith('data:image'):
                image_data = image_data.split(',')[1]
            
            image_bytes = base64.b64decode(image_data)
            image = Image.open(io.BytesIO(image_bytes))
            image_np = np.array(image.convert('RGB'))
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid base64 image data: {str(e)}")
        
        # Convert RGB to BGR for OpenCV
        image_bgr = cv2.cvtColor(image_np, cv2.COLOR_RGB2BGR)
        
        # Only recognize faces - remove person detection
        face_results = face_recognizer.recognize_faces(image_bgr)
        
        response_data = {
            "status": "success",
            "image_info": {
                "size": {
                    "width": image_np.shape[1],
                    "height": image_np.shape[0]
                }
            },
            "recognition_results": {
                "faces_count": len(face_results),
                "face_results": face_results
            }
        }
        
        # Optionally return image with annotations
        if return_image:
            result_image = image_bgr.copy()
            
            # Draw face recognitions only
            for face in face_results:
                bbox = face['bbox']
                x1, y1, x2, y2 = map(int, bbox)
                cv2.rectangle(result_image, (x1, y1), (x2, y2), (255, 0, 0), 2)
                
                # Display name for UI
                display_name = face['name']
                if '_' in face['name'] and face['name'] != 'Unknown':
                    display_name = face['name'].rsplit('_', 1)[0]
                
                label = f"{display_name}: {face['confidence']:.2f}"
                cv2.putText(result_image, label, (x1, y1 - 10), 
                           cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 0, 0), 2)
            
            # Convert back to RGB and encode as base64
            result_rgb = cv2.cvtColor(result_image, cv2.COLOR_BGR2RGB)
            result_pil = Image.fromarray(result_rgb)
            
            buffer = io.BytesIO()
            result_pil.save(buffer, format='JPEG')
            img_base64 = base64.b64encode(buffer.getvalue()).decode()
            
            response_data["result_image"] = f"data:image/jpeg;base64,{img_base64}"
        
        return JSONResponse(content=response_data)
        
    except HTTPException as he:
        raise he
    except Exception as e:
        logger.error(f"Error in recognize_faces_base64: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Recognition failed: {type(e).__name__}: {str(e)}")

# @router.post("/add-person-multiple")
# async def add_person(
#     name: str = Form(...),
#     employee_id: str = Form(...),
#     file: UploadFile = File(...)
# ):
#     """Add a new person to the face recognition database"""
#     if not face_recognizer:
#         raise HTTPException(status_code=503, detail="Face recognizer not initialized")
    
#     try:
#         # Read and decode image
#         image_data = await file.read()
#         image = decode_image(image_data)
        
#         if image is None:
#             raise HTTPException(status_code=400, detail="Invalid image format")
        
#         # Create person identifier with name and employee ID
#         person_identifier = f"{name}_{employee_id}"
        
#         # Add person to database
#         success = face_recognizer.add_person(person_identifier, image)
        
#         if success:
#             # Save database
#             face_recognizer.save_database(settings.FACE_DATABASE_PATH)
#             return {
#                 "status": "success",
#                 "message": f"Person '{name}' (ID: {employee_id}) added successfully",
#                 "name": name,
#                 "employee_id": employee_id,
#                 "person_identifier": person_identifier,
#                 "database_info": face_recognizer.get_database_info()
#             }
#         else:
#             raise HTTPException(status_code=400, detail="Could not add person. No face detected or embedding failed.")
    
#     except Exception as e:
#         logger.error(f"Error adding person {name} (ID: {employee_id}): {str(e)}")
#         raise HTTPException(status_code=500, detail=str(e))

@router.post("/add-person-multiple")
async def add_person_multiple(
    name: str = Form(...),
    employee_id: str = Form(...),
    files: List[UploadFile] = File(...)
):
    """Add a new person with multiple photos to the face recognition database"""
    if not face_recognizer:
        raise HTTPException(status_code=503, detail="Face recognizer not initialized")
    
    if len(files) == 0:
        raise HTTPException(status_code=400, detail="At least one image is required")
    
    try:
        person_identifier = f"{name}_{employee_id}"
        images = []
        
        # Process each image
        for i, file in enumerate(files):
            try:
                # Read and decode image
                image_data = await file.read()
                image = decode_image(image_data)
                
                if image is None:
                    logger.warning(f"Invalid image format for file {i+1}")
                    continue
                
                images.append(image)
                # logger.info(f"Successfully processed photo {i+1} for {name}")
                    
            except Exception as e:
                logger.error(f"Error processing photo {i+1} for {name}: {str(e)}")
                continue
        
        if images:
            # Add person with multiple embeddings using the person identifier
            success = face_recognizer.add_person_multiple_embeddings(person_identifier, images)
            
            if success:
                # Save database
                face_recognizer.save_database(settings.FACE_DATABASE_PATH)
                
                # Also add to SQL database for consistency
                try:
                    from ..database.database import SessionLocal
                    from ..database.models import Person
                    
                    db = SessionLocal()
                    try:
                        # Check if person already exists in SQL DB
                        existing_person = db.query(Person).filter(
                            (Person.employee_id == employee_id) | 
                            (Person.person_identifier == person_identifier)
                        ).first()
                        
                        if not existing_person:
                            db_person = Person(
                                name=name,
                                employee_id=employee_id,
                                person_identifier=person_identifier
                            )
                            db.add(db_person)
                            db.commit()
                            # logger.info(f"Added person '{person_identifier}' to SQL database")
                        else:
                            logger.info(f"Person '{person_identifier}' already exists in SQL database")
                    finally:
                        db.close()
                except Exception as sql_error:
                    logger.error(f"Error adding person to SQL database: {str(sql_error)}")
                    # Don't fail the entire operation if SQL insert fails
                
                return {
                    "status": "success",
                    "message": f"Person '{name}' (ID: {employee_id}) added successfully with {len(images)} photos",
                    "name": name,
                    "employee_id": employee_id,
                    "person_identifier": person_identifier,
                    "total_photos": len(files),
                    "successful_photos": len(images),
                    "database_info": face_recognizer.get_database_info()
                }
            else:
                raise HTTPException(status_code=400, detail="Could not add person. No faces detected in any of the provided images.")
        else:
            raise HTTPException(status_code=400, detail="No valid images provided")
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error adding person: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@router.post("/add-person-base64")
async def add_person_base64(
    name: str = Form(...),
    employee_id: str = Form(...),
    image_base64: str = Form(...)
):
    """Add a new person using base64 image"""
    if not face_recognizer:
        raise HTTPException(status_code=503, detail="Face recognizer not initialized")
    
    try:
        # Decode base64 image
        image = decode_base64_image(image_base64)
        
        # Create person identifier with name and employee ID
        person_identifier = f"{name}_{employee_id}"
        
        # Add person to database
        success = face_recognizer.add_person(person_identifier, image)
        
        if success:
            # Save database
            face_recognizer.save_database(settings.FACE_DATABASE_PATH)
            return {
                "status": "success",
                "message": f"Person '{name}' (ID: {employee_id}) added successfully",
                "name": name,
                "employee_id": employee_id,
                "person_identifier": person_identifier,
                "database_info": face_recognizer.get_database_info()
            }
        else:
            raise HTTPException(status_code=400, detail="Could not add person. No face detected or embedding failed.")
    
    except Exception as e:
        logger.error(f"Error adding person {name} (ID: {employee_id}): {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))



@router.delete("/remove-person/{person_id}")
async def remove_person(person_id: int):
    """Remove a person from the face database"""
    if not face_recognizer:
        raise HTTPException(status_code=503, detail="Face recognizer not initialized")
    
    try:
        from ..database.database import SessionLocal
        from ..database.models import Person
        
        db = SessionLocal()
        try:
            # Find person by ID
            person = db.query(Person).filter(Person.id == person_id).first()
            if not person:
                raise HTTPException(status_code=404, detail=f"Person with ID {person_id} not found")
            
            # Remove from face recognizer using person_identifier
            success = face_recognizer.remove_person(person.person_identifier)
            
            if success:
                # Save database
                face_recognizer.save_database(settings.FACE_DATABASE_PATH)
                
                # Remove from SQL database
                db.delete(person)
                db.commit()
                # logger.info(f"Removed person '{person.name}' (ID: {person_id}) from database")
                
                return {
                    "status": "success",
                    "message": f"Person '{person.name}' (ID: {person_id}) removed successfully",
                    "database_info": face_recognizer.get_database_info()
                }
            else:
                raise HTTPException(status_code=404, detail=f"Person not found in face database")
        finally:
            db.close()
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error removing person with ID {person_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# Add these new endpoints after the existing ones

@router.get("/get-all-persons")
async def get_all_persons():
    """Get all persons from the face database"""
    if not face_recognizer:
        raise HTTPException(status_code=503, detail="Face recognizer not initialized")
    
    try:
        database_info = face_recognizer.get_database_info()
        persons_list = []
        
        for person_identifier in database_info['persons']:
            # Extract name and employee ID
            if '_' in person_identifier:
                parts = person_identifier.rsplit('_', 1)
                if len(parts) == 2:
                    name, employee_id = parts
                else:
                    name, employee_id = person_identifier, "N/A"
            else:
                name, employee_id = person_identifier, "N/A"
            
            persons_list.append({
                "person_identifier": person_identifier,
                "name": name,
                "employee_id": employee_id
            })
        
        return {
            "status": "success",
            "total_persons": len(persons_list),
            "persons": persons_list,
            "database_info": database_info
        }
    
    except Exception as e:
        logger.error(f"Error getting all persons: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/update-person/{person_identifier}")
async def update_person(
    person_identifier: str,
    new_name: str = Form(...),
    new_employee_id: str = Form(...),
    file: UploadFile = File(None)
):
    """Update person information"""
    if not face_recognizer:
        raise HTTPException(status_code=503, detail="Face recognizer not initialized")
    
    try:
        # Check if person exists
        if person_identifier not in face_recognizer.face_database:
            raise HTTPException(status_code=404, detail=f"Person '{person_identifier}' not found")
        
        # Create new identifier
        new_identifier = f"{new_name}_{new_employee_id}"
        
        # If image is provided, update with new image
        if file:
            image_data = await file.read()
            image = decode_image(image_data)
            
            if image is None:
                raise HTTPException(status_code=400, detail="Invalid image format")
            
            # Remove old entry
            face_recognizer.remove_person(person_identifier)
            
            # Add new entry with new image
            success = face_recognizer.add_person(new_identifier, image)
            
            if not success:
                raise HTTPException(status_code=400, detail="Could not update person. No face detected or embedding failed.")
        else:
            # Just update the identifier (keep same embedding)
            old_embedding = face_recognizer.face_database[person_identifier]
            face_recognizer.remove_person(person_identifier)
            face_recognizer.face_database[new_identifier] = old_embedding
        
        # Save database
        face_recognizer.save_database(settings.FACE_DATABASE_PATH)
        
        return {
            "status": "success",
            "message": f"Person updated successfully",
            "old_identifier": person_identifier,
            "new_identifier": new_identifier,
            "name": new_name,
            "employee_id": new_employee_id,
            "database_info": face_recognizer.get_database_info()
        }
    
    except Exception as e:
        logger.error(f"Error updating person {person_identifier}: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/remove-person-by-identifier/{person_identifier}")
async def remove_person_by_identifier(person_identifier: str):
    """Remove a person from the face database by full identifier"""
    if not face_recognizer:
        raise HTTPException(status_code=503, detail="Face recognizer not initialized")
    
    success = face_recognizer.remove_person(person_identifier)
    
    if success:
        # Save database
        face_recognizer.save_database(settings.FACE_DATABASE_PATH)
        
        # Also remove from SQL database for consistency
        try:
            from ..database.database import SessionLocal
            from ..database.models import Person
            
            db = SessionLocal()
            try:
                # Find person by person_identifier
                person = db.query(Person).filter(Person.person_identifier == person_identifier).first()
                if person:
                    db.delete(person)
                    db.commit()
                    # logger.info(f"Removed person '{person_identifier}' from SQL database")
            finally:
                db.close()
        except Exception as sql_error:
            logger.error(f"Error removing person from SQL database: {str(sql_error)}")
            # Don't fail the entire operation if SQL delete fails
        
        return {
            "status": "success",
            "message": f"Person '{person_identifier}' removed successfully",
            "database_info": face_recognizer.get_database_info()
        }
    else:
        raise HTTPException(status_code=404, detail=f"Person '{person_identifier}' not found in database")
