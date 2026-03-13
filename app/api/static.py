from fastapi import APIRouter
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import os
from pathlib import Path

router = APIRouter()

# Get the directory where this file is located
app_dir = Path(__file__).parent.parent
static_dir = app_dir / "static"

# Create static directory if it doesn't exist
static_dir.mkdir(exist_ok=True)

@router.get("/")
async def serve_index():
    """Serve the main interface"""
    index_path = static_dir / "index.html"
    if index_path.exists():
        return FileResponse(index_path)
    else:
        return {"message": "Interface not found. Please create index.html in static folder."}

@router.get("/multi-camera")
async def serve_multi_camera():
    """Serve the multi-camera interface"""
    multi_camera_path = static_dir / "multi_camera.html"
    if multi_camera_path.exists():
        return FileResponse(multi_camera_path)
    else:
        return {"message": "Multi-camera interface not found. Please create multi_camera.html in static folder."}

@router.get("/area-management")
async def serve_area_management():
    """Serve the area management interface"""
    area_management_path = static_dir / "area_management.html"
    if area_management_path.exists():
        return FileResponse(area_management_path)
    else:
        return {"message": "Area management interface not found. Please create area_management.html in static folder."}