from pydantic_settings import BaseSettings
from typing import List, Optional
import os
from pathlib import Path

class Settings(BaseSettings):
    # API Configuration
    API_V1_STR: str = "/api/v1"
    PROJECT_NAME: str = "Multi-Object Detection & Face Recognition API"
    VERSION: str = "2.0.0"
    DESCRIPTION: str = "FastAPI backend for person detection and face recognition"
    
    # Server Configuration
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    DEBUG: bool = True
    RELOAD: bool = True
    
    # CORS Configuration
    ALLOWED_ORIGINS: List[str] = ["*"]
    ALLOWED_METHODS: List[str] = ["*"]
    ALLOWED_HEADERS: List[str] = ["*"]
    
    # Model Configuration
    YOLO_MODEL_PATH: str = "yolov8n.pt"
    CONFIDENCE_THRESHOLD: float = 0.5
    DEVICE: str = "cuda"  # "cpu" or "cuda"
    
    # Face Recognition Configuration
    FACE_CONFIDENCE_THRESHOLD: float = 0.9
    FACE_DATABASE_PATH: str = "data/database/face_database.pkl"
    FACE_ENCODINGS_PATH: str = "data/database/face_encodings/"
    MTCNN_WEIGHTS_PATH: str = "data/models/mtcnn_weights/"
    FACE_DETECTION_THRESHOLD: float = 0.7
    MAX_FACES_PER_IMAGE: int = 10
    FACE_MODEL_NAME: str = "buffalo_l"  # buffalo_l (accurate), buffalo_s (balanced), buffalo_sc (fast)
    FACE_DET_SIZE: int = 640  # Detection resolution: 320 (fast), 480 (balanced), 640 (accurate)
    FACE_USE_TENSORRT: bool = True  # Use TensorRT for 2-5x faster inference (auto-falls back to CUDA if unavailable)
    
    # Database Configuration
    DATABASE_URL: str = "sqlite:///data/database/app.db"
    
    # Security Configuration
    SECRET_KEY: str = "your-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    VALID_API_KEYS: List[str] = []
    
    # File Upload Configuration
    MAX_FILE_SIZE: int = 10 * 1024 * 1024  # 10MB
    ALLOWED_IMAGE_TYPES: List[str] = ["image/jpeg", "image/png", "image/jpg"]
    UPLOAD_PATH: str = "data/uploads/"
    UPLOAD_DIR: str = "data/uploads"  # Alternative name for upload directory
    ALLOWED_EXTENSIONS: str = "jpg,jpeg,png,bmp"  # Comma-separated string
    
    # Logging Configuration
    LOG_LEVEL: str = "INFO"
    LOG_FILE: str = "data/logs/app.log"
    
    # Performance Configuration
    MAX_WORKERS: int = 4
    BATCH_SIZE: int = 1
    
    class Config:
        env_file = ".env"
        case_sensitive = True
        extra = "allow"  # Allow extra fields from .env file
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Create necessary directories
        self.create_directories()
    
    def create_directories(self):
        """Create necessary directories if they don't exist"""
        directories = [
            os.path.dirname(self.FACE_DATABASE_PATH),
            self.FACE_ENCODINGS_PATH,
            self.MTCNN_WEIGHTS_PATH,
            os.path.dirname(self.DATABASE_URL.replace("sqlite:///", "")),
            self.UPLOAD_PATH,
            self.UPLOAD_DIR,
            os.path.dirname(self.LOG_FILE)
        ]
        
        for directory in directories:
            if directory:
                Path(directory).mkdir(parents=True, exist_ok=True)
    
    def get_allowed_extensions_list(self) -> List[str]:
        """Convert comma-separated extensions string to list"""
        return [ext.strip() for ext in self.ALLOWED_EXTENSIONS.split(',')]

settings = Settings()
