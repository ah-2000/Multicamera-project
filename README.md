# Multi-Camera Face Recognition & Authorization System

A real-time multi-camera face recognition system with camera-level and area-level authorization management. Built with FastAPI (Python) backend and Next.js (React) frontend.

## Features

- **Multi-Camera Support**: Connect and monitor multiple cameras simultaneously
- **Real-time Face Recognition**: Detect and recognize faces using InsightFace and FaceNet
- **Camera Authorization**: Control which persons are authorized for specific cameras
- **Area Authorization**: Define restricted areas with polygon drawing and manage per-area access
- **Unknown Person Detection**: Detect and alert when unknown persons appear
- **Live Monitoring**: Real-time video feed with face detection overlays
- **Fullscreen Preview**: View any camera in fullscreen mode
- **Detection Logs**: Track all detection events with filtering capabilities
- **GPU Acceleration**: CUDA support for high-performance inference

## System Requirements

### Hardware
- **CPU**: Intel i5/AMD Ryzen 5 or better
- **RAM**: 8GB minimum, 16GB recommended
- **GPU**: NVIDIA GPU with CUDA support (GTX 1060 or better recommended)
- **Camera**: USB webcam, IP camera, or RTSP stream

### Software
- **OS**: Windows 10/11, Ubuntu 20.04+
- **Python**: 3.9 - 3.11
- **Node.js**: 18.x or higher
- **CUDA**: 11.8 (for GPU acceleration)
- **cuDNN**: 8.x (compatible with CUDA 11.8)

## Installation

### 1. Clone the Repository

```bash
git clone <repository-url>
cd multicam_area_auhorization_done1
```

### 2. Backend Setup

#### Create Python Virtual Environment

```bash
# Windows
python -m venv venv
venv\Scripts\activate

# Linux/Mac
python3 -m venv venv
source venv/bin/activate
```

#### Install PyTorch with CUDA Support

```bash
# For CUDA 11.8
pip install torch==2.2.0+cu118 torchvision==0.17.0+cu118 torchaudio==2.2.0+cu118 --extra-index-url https://download.pytorch.org/whl/cu118
```

#### Install Python Dependencies

```bash
pip install -r requirements.txt
```

#### Initialize Database

```bash
# The database is automatically initialized on first run
# Or manually run:
alembic upgrade head
```

### 3. Frontend Setup

```bash
cd frontend

# Install Node.js dependencies
npm install

# Create environment file
echo "NEXT_PUBLIC_API_URL=http://localhost:8005" > .env.local
```

## Running the Application

### Start Backend Server

```bash
# From project root directory
# Activate virtual environment first
venv\Scripts\activate  # Windows
source venv/bin/activate  # Linux/Mac

# Run the server
python -m uvicorn app.main:app --host 0.0.0.0 --port 8005 --reload
```

Or simply:

```bash
python -m app.main
```

The backend will be available at: `http://localhost:8005`
- API Documentation: `http://localhost:8005/docs`
- Alternative Docs: `http://localhost:8005/redoc`

### Start Frontend Server

```bash
# From frontend directory
cd frontend

# Development mode
npm run dev

# Or production mode
npm run build
npm start
```

The frontend will be available at: `http://localhost:3015`

## Quick Start Guide

### 1. Add a Camera

1. Go to **Cameras** page
2. Click **Add Camera**
3. Enter camera details:
   - **Name**: e.g., "Front Entrance"
   - **URL**:
     - For webcam: `0` (or `1`, `2` for additional webcams)
     - For IP camera: `rtsp://username:password@ip:port/stream`
     - For HTTP stream: `http://ip:port/video`

### 2. Register Persons

1. Go to **Persons** page
2. Click **Add Person**
3. Enter person details:
   - Name
   - Employee ID
   - Upload face images (multiple angles recommended)

### 3. Set Camera Authorizations

1. Go to **Camera Auth** page
2. Click **Add Authorization**
3. Select person, camera, and authorization status (Authorized/Denied)

### 4. Define Restricted Areas (Optional)

1. Go to **Area Auth** page
2. Select a camera
3. Click **Start Drawing Area**
4. Draw polygon points on the video feed
5. Name the area and save
6. Assign persons to the area with Authorize/Revoke

### 5. Monitor Live Feed

1. Go to **Live Monitor** page
2. Cameras auto-start and show live feed
3. Click the maximize icon for fullscreen view
4. Face detection shows:
   - **Green box**: Authorized person
   - **Red box**: Unauthorized person
   - **Orange box**: Unknown person

## Project Structure

```
multicam_area_auhorization_done1/
├── app/                          # Backend (FastAPI)
│   ├── api/                      # API endpoints
│   │   ├── areas.py              # Area management API
│   │   ├── camera.py             # Camera & authorization API
│   │   ├── logs.py               # Detection logs API
│   │   ├── persons.py            # Person management API
│   │   └── recognition.py        # Face recognition API
│   ├── core/                     # Core configurations
│   │   ├── config.py             # App settings
│   │   └── security.py           # Security utilities
│   ├── database/                 # Database layer
│   │   ├── database.py           # Database connection
│   │   └── models.py             # SQLAlchemy models
│   ├── models/                   # ML models
│   │   └── face_recognizer.py    # Face recognition logic
│   ├── services/                 # Business logic
│   │   ├── area_checker.py       # Area authorization checker
│   │   ├── detection_logger.py   # Detection logging service
│   │   └── multi_camera_service.py # Multi-camera management
│   ├── schemas/                  # Pydantic schemas
│   └── main.py                   # Application entry point
├── frontend/                     # Frontend (Next.js)
│   ├── src/
│   │   ├── app/                  # Next.js pages
│   │   │   ├── dashboard/        # Dashboard pages
│   │   │   │   ├── areas/        # Area authorization page
│   │   │   │   ├── authorizations/ # Camera authorization page
│   │   │   │   ├── cameras/      # Camera management page
│   │   │   │   ├── live/         # Live monitoring page
│   │   │   │   ├── logs/         # Detection logs page
│   │   │   │   └── persons/      # Person management page
│   │   │   └── layout.tsx        # Root layout
│   │   ├── lib/                  # Utilities
│   │   │   └── api.ts            # API client
│   │   └── types/                # TypeScript types
│   └── package.json
├── data/                         # Data storage
├── alembic/                      # Database migrations
├── requirements.txt              # Python dependencies
└── README.md                     # This file
```

## Environment Variables

### Backend (.env)

```env
# Server
HOST=0.0.0.0
PORT=8000
RELOAD=true

# Device (cuda or cpu)
DEVICE=cuda

# Database
DATABASE_URL=sqlite:///./face_recognition.db

# Face Recognition
FACE_CONFIDENCE_THRESHOLD=0.4

# CORS
ALLOWED_ORIGINS=["http://localhost:3015", "http://127.0.0.1:3015"]
```

### Frontend (.env.local)

```env
NEXT_PUBLIC_API_URL=http://localhost:8005
```

## API Endpoints

### Cameras
- `GET /api/v1/multi-camera/cameras` - List all cameras
- `POST /api/v1/multi-camera/add` - Add camera
- `DELETE /api/v1/multi-camera/remove/{camera_id}` - Remove camera
- `POST /api/v1/multi-camera/connect/{camera_id}` - Connect camera
- `POST /api/v1/multi-camera/disconnect/{camera_id}` - Disconnect camera

### Persons
- `GET /api/v1/persons/` - List all persons
- `POST /api/v1/persons/` - Create person with face images
- `PUT /api/v1/persons/{id}` - Update person
- `DELETE /api/v1/persons/{id}` - Delete person

### Camera Authorization
- `GET /api/v1/multi-camera/authorization/list` - List authorizations
- `POST /api/v1/multi-camera/authorization/add` - Add authorization
- `DELETE /api/v1/multi-camera/authorization/remove` - Remove authorization

### Area Authorization
- `GET /api/v1/areas/` - List all areas
- `POST /api/v1/areas/` - Create area
- `DELETE /api/v1/areas/{id}` - Delete area
- `GET /api/v1/areas/authorizations/` - List area authorizations
- `POST /api/v1/areas/authorizations/` - Create area authorization

### Detection Logs
- `GET /api/v1/logs/detection-logs` - Get detection logs
- `GET /api/v1/logs/stats` - Get detection statistics
- `DELETE /api/v1/logs/detection-logs` - Clear all logs

### WebSocket
- `ws://localhost:8005/ws/camera/{camera_id}` - Camera video stream

## Troubleshooting

### Camera Not Connecting
1. Verify camera URL is correct
2. Check if camera is accessible on the network
3. For webcams, try different indices (0, 1, 2)
4. Check firewall settings for IP cameras

### Face Recognition Not Working
1. Ensure CUDA is properly installed (`nvidia-smi`)
2. Verify face database has been loaded
3. Check confidence threshold in settings
4. Ensure good lighting and face visibility

### Frontend Not Loading
1. Verify backend is running on port 8005
2. Check NEXT_PUBLIC_API_URL in .env.local
3. Clear browser cache and retry
4. Check browser console for errors

### Database Errors
1. Delete `face_recognition.db` and restart
2. Run `alembic upgrade head` to apply migrations
3. Check database permissions

## License

This project is proprietary software. All rights reserved.

## Support

For issues and support, please contact the development team or create an issue in the repository.
