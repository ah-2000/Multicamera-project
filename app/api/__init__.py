# API routes package
from .recognition import router as recognition_router
from .camera import router as camera_router

__all__ = ["detection_router", "recognition_router", "camera_router"]