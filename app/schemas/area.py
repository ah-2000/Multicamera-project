from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime


class PolygonPoint(BaseModel):
    """Schema for polygon coordinate points"""
    x: float = Field(..., description="X coordinate (percentage 0-100)")
    y: float = Field(..., description="Y coordinate (percentage 0-100)")


class RestrictedAreaCreate(BaseModel):
    """Schema for creating a new restricted area"""
    area_name: str = Field(..., description="Name of the restricted area")
    camera_id: str = Field(..., description="Camera ID where the area is located")
    polygon_coordinates: List[PolygonPoint] = Field(..., description="Polygon coordinates defining the restricted area")


class RestrictedAreaUpdate(BaseModel):
    """Schema for updating a restricted area"""
    area_name: Optional[str] = Field(None, description="Name of the restricted area")
    polygon_coordinates: Optional[List[PolygonPoint]] = Field(None, description="Polygon coordinates")
    is_active: Optional[bool] = Field(None, description="Whether the area is active")


class RestrictedAreaResponse(BaseModel):
    """Schema for restricted area response"""
    id: int
    area_name: str
    camera_id: str
    polygon_coordinates: List[PolygonPoint]
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class AreaAuthorizationCreate(BaseModel):
    """Schema for creating area authorization"""
    person_id: int = Field(..., description="Person ID to authorize")
    area_id: int = Field(..., description="Restricted area ID")
    authorized: bool = Field(True, description="Authorization status")


class AreaAuthorizationUpdate(BaseModel):
    """Schema for updating area authorization"""
    authorized: bool = Field(..., description="Authorization status")


class AreaAuthorizationResponse(BaseModel):
    """Schema for area authorization response"""
    id: int
    person_id: int
    area_id: int
    authorized: bool
    person_name: Optional[str] = None
    area_name: Optional[str] = None
    camera_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class AreaViolationAlert(BaseModel):
    """Schema for area violation alerts"""
    camera_id: str
    area_id: int
    area_name: str
    person_id: Optional[int]
    person_name: Optional[str]
    timestamp: datetime
    bounding_box: List[float]
    confidence_score: Optional[float]


# --- Authorization Schedule schemas ---

class AuthorizationScheduleCreate(BaseModel):
    """Schema for creating a time-based authorization schedule"""
    person_id: int = Field(..., description="Person ID")
    camera_id: Optional[str] = Field(None, description="Camera ID (optional – works without zones)")
    area_id: Optional[int] = Field(None, description="Restricted area ID (optional)")
    start_time: str = Field(..., description="Start time in HH:MM 24-hour format, e.g. '11:00'")
    end_time: str = Field(..., description="End time in HH:MM 24-hour format, e.g. '19:00'")


class AuthorizationScheduleUpdate(BaseModel):
    """Schema for updating a schedule"""
    camera_id: Optional[str] = Field(None, description="Camera ID")
    area_id: Optional[int] = Field(None, description="Restricted area ID")
    start_time: Optional[str] = Field(None, description="Start time HH:MM")
    end_time: Optional[str] = Field(None, description="End time HH:MM")
    is_active: Optional[bool] = Field(None, description="Enable/disable the schedule")


class AuthorizationScheduleResponse(BaseModel):
    """Schema for schedule response"""
    id: int
    person_id: int
    camera_id: Optional[str] = None
    area_id: Optional[int] = None
    start_time: str
    end_time: str
    is_active: bool
    person_name: Optional[str] = None
    area_name: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
