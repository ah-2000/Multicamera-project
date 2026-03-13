from pydantic import BaseModel, Field
from typing import Optional

class CameraAddRequest(BaseModel):
    """Schema for adding a new camera"""
    url: str = Field(..., description="Camera URL or IP address")
    name: Optional[str] = Field(None, description="Human readable camera name")

class CameraResponse(BaseModel):
    """Schema for camera response"""
    camera_id: str
    url: str
    name: str
    connected: bool
    is_connected: bool
    has_frame: bool