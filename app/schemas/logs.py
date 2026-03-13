from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List
from datetime import datetime, date

class DetectionLogBase(BaseModel):
    camera_id: str = Field(..., description="Camera identifier")
    camera_name: Optional[str] = Field(None, description="Human readable camera name")
    detection_type: str = Field(..., description="Type of detection: face_detection, face_recognition, unknown_face")
    person_id: Optional[int] = Field(None, description="ID of recognized person")
    person_name: Optional[str] = Field(None, description="Name of recognized person")
    confidence_score: Optional[float] = Field(None, ge=0.0, le=1.0, description="Recognition confidence score")
    bounding_box: Optional[str] = Field(None, description="Face bounding box coordinates as JSON string")
    image_path: Optional[str] = Field(None, description="Path to captured image")
    processing_time_ms: Optional[float] = Field(None, description="Processing time in milliseconds")
    additional_data: Optional[str] = Field(None, description="Additional metadata as JSON string")
    is_authorized: Optional[int] = Field(1, description="Authorization status: 1 = authorized, 0 = unauthorized")
    alert_type: Optional[str] = Field(None, description="Alert type: unauthorized_access, normal_detection")

class DetectionLogCreate(DetectionLogBase):
    """Schema for creating a new detection log"""
    pass

class DetectionLogResponse(DetectionLogBase):
    """Schema for detection log response"""
    id: int
    timestamp: datetime
    authorized: Optional[bool] = Field(None, description="Authorization status as boolean")

    class Config:
        from_attributes = True

    @classmethod
    def from_orm_with_authorized(cls, obj):
        """Create response with authorized boolean from is_authorized integer"""
        data = {
            "id": obj.id,
            "timestamp": obj.timestamp,
            "camera_id": obj.camera_id,
            "camera_name": obj.camera_name,
            "detection_type": obj.detection_type,
            "person_id": obj.person_id,
            "person_name": obj.person_name,
            "confidence_score": obj.confidence_score,
            "bounding_box": obj.bounding_box,
            "image_path": obj.image_path,
            "processing_time_ms": obj.processing_time_ms,
            "additional_data": obj.additional_data,
            "is_authorized": obj.is_authorized,
            "alert_type": obj.alert_type,
            "authorized": bool(obj.is_authorized) if obj.is_authorized is not None else None
        }
        return cls(**data)

class LogFilterParams(BaseModel):
    """Schema for log filtering parameters"""
    skip: int = Field(0, ge=0, description="Number of records to skip")
    limit: int = Field(100, ge=1, le=1000, description="Number of records to return")
    camera_id: Optional[str] = Field(None, description="Filter by camera ID")
    person_name: Optional[str] = Field(None, description="Filter by person name")
    detection_type: Optional[str] = Field(None, description="Filter by detection type")
    start_date: Optional[date] = Field(None, description="Filter from date")
    end_date: Optional[date] = Field(None, description="Filter to date")
    min_confidence: Optional[float] = Field(None, ge=0.0, le=1.0, description="Minimum confidence score")

class DetectionStatsResponse(BaseModel):
    """Schema for detection statistics response"""
    total_detections: int
    face_detections: int
    face_recognitions: int
    unknown_faces: int
    unique_cameras: int
    unique_persons: int
    avg_confidence: float

class PersonBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="Person's name")
    employee_id: str = Field(..., min_length=1, max_length=50, description="Employee ID")

class PersonCreate(PersonBase):
    """Schema for creating a new person"""
    pass

class PersonUpdate(BaseModel):
    """Schema for updating a person"""
    name: Optional[str] = Field(None, min_length=1, max_length=100, description="Person's name")
    employee_id: Optional[str] = Field(None, min_length=1, max_length=50, description="Employee ID")

class PersonResponse(PersonBase):
    """Schema for person response"""
    id: int
    person_identifier: str
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True