from sqlalchemy import Column, Integer, String, DateTime, LargeBinary, Float, Text, func, ForeignKey, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime

Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(200), unique=True, nullable=True)
    hashed_password = Column(String(200), nullable=False)
    role = Column(String(20), nullable=False, default="user")  # "admin" or "user"
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    def __repr__(self):
        return f"<User(id={self.id}, username='{self.username}', role='{self.role}')>"


class Person(Base):
    __tablename__ = "persons"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    employee_id = Column(String(50), unique=True, nullable=False)
    person_identifier = Column(String(200), unique=True, nullable=False)  # name_employeeid format
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationship with detection logs
    detection_logs = relationship("DetectionLog", back_populates="person")
    # Relationship with camera authorizations
    camera_authorizations = relationship("CameraAuthorization", back_populates="person")
    # Relationship with area authorizations
    area_authorizations = relationship("AreaAuthorization", back_populates="person")
    # Relationship with authorization schedules
    authorization_schedules = relationship("AuthorizationSchedule", back_populates="person", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Person(id={self.id}, name='{self.name}', employee_id='{self.employee_id}')>"

class DetectionLog(Base):
    __tablename__ = "detection_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())
    camera_id = Column(String(100), nullable=False)  # Camera identifier
    camera_name = Column(String(200), nullable=True)  # Human readable camera name
    detection_type = Column(String(50), nullable=False)  # face_detection, face_recognition, unknown_face
    person_id = Column(Integer, ForeignKey("persons.id"), nullable=True)  # Link to recognized person
    person_name = Column(String(100), nullable=True)  # Person name for quick access
    confidence_score = Column(Float, nullable=True)  # Recognition confidence
    bounding_box = Column(Text, nullable=True)  # JSON string of face bounding box coordinates
    image_path = Column(String(255), nullable=True)  # Path to captured image
    processing_time_ms = Column(Float, nullable=True)
    additional_data = Column(Text, nullable=True)  # JSON string for additional metadata
    is_authorized = Column(Integer, default=1)  # 1 = authorized, 0 = unauthorized
    alert_type = Column(String(50), nullable=True)  # unauthorized_access, normal_detection, area_violation
    
    # Relationship with person
    person = relationship("Person", back_populates="detection_logs")
    
    def __repr__(self):
        return f"<DetectionLog(id={self.id}, camera='{self.camera_id}', person='{self.person_name}', timestamp='{self.timestamp}')>"

class Camera(Base):
    __tablename__ = "cameras"
    
    id = Column(Integer, primary_key=True, index=True)
    camera_id = Column(String(100), unique=True, nullable=False)  # Unique camera identifier
    camera_name = Column(String(200), nullable=False)  # Human readable camera name
    camera_url = Column(String(500), nullable=True)  # Camera URL/source
    is_active = Column(Integer, default=1)  # 1 = active, 0 = inactive
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationship with camera authorizations
    camera_authorizations = relationship("CameraAuthorization", back_populates="camera")
    
    def __repr__(self):
        return f"<Camera(id={self.id}, camera_id='{self.camera_id}', name='{self.camera_name}')>"

class CameraAuthorization(Base):
    __tablename__ = "camera_authorizations"

    id = Column(Integer, primary_key=True, index=True)
    person_id = Column(Integer, ForeignKey("persons.id"), nullable=False)
    camera_id = Column(String(100), ForeignKey("cameras.camera_id"), nullable=False)  # Reference to Camera table
    authorized = Column(Integer, default=1)  # 1 = authorized, 0 = not authorized
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    person = relationship("Person", back_populates="camera_authorizations")
    camera = relationship("Camera", back_populates="camera_authorizations")

    def __repr__(self):
        return f"<CameraAuthorization(id={self.id}, person_id={self.person_id}, camera_id='{self.camera_id}', authorized={self.authorized})>"


class RestrictedArea(Base):
    __tablename__ = "restricted_areas"

    id = Column(Integer, primary_key=True, index=True)
    area_name = Column(String(200), nullable=False)
    camera_id = Column(String(100), nullable=False)  # Camera where area is defined
    polygon_coordinates = Column(Text, nullable=False)  # JSON array of {x, y} points
    is_active = Column(Integer, default=1)  # 1 = active, 0 = inactive
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationship with area authorizations
    area_authorizations = relationship("AreaAuthorization", back_populates="area", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<RestrictedArea(id={self.id}, name='{self.area_name}', camera='{self.camera_id}')>"


class AreaAuthorization(Base):
    __tablename__ = "area_authorizations"

    id = Column(Integer, primary_key=True, index=True)
    person_id = Column(Integer, ForeignKey("persons.id"), nullable=False)
    area_id = Column(Integer, ForeignKey("restricted_areas.id"), nullable=False)
    authorized = Column(Integer, default=1)  # 1 = authorized, 0 = not authorized
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    person = relationship("Person", back_populates="area_authorizations")
    area = relationship("RestrictedArea", back_populates="area_authorizations")

    def __repr__(self):
        return f"<AreaAuthorization(id={self.id}, person_id={self.person_id}, area_id={self.area_id}, authorized={self.authorized})>"


class AuthorizationSchedule(Base):
    """Time-based authorization schedule.

    Defines a daily recurring time window during which a person is authorized.
    Outside this window the person is treated as unauthorized.

    Works at two levels (set ONE of camera_id / area_id, or both):
    - camera_id only  → camera-level schedule (no area needed)
    - area_id only    → area-level schedule (checks inside drawn zone)
    - both            → scoped to that area on that camera

    The schedule repeats every day until manually changed or deleted.
    start_time / end_time are stored as "HH:MM" (24-hour format).
    """
    __tablename__ = "authorization_schedules"

    id = Column(Integer, primary_key=True, index=True)
    person_id = Column(Integer, ForeignKey("persons.id"), nullable=False)
    camera_id = Column(String(100), nullable=True)   # nullable — can apply without zones
    area_id = Column(Integer, ForeignKey("restricted_areas.id"), nullable=True)
    start_time = Column(String(5), nullable=False)    # "HH:MM" 24h
    end_time = Column(String(5), nullable=False)      # "HH:MM" 24h
    is_active = Column(Integer, default=1)            # 1 = active, 0 = disabled
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    person = relationship("Person", back_populates="authorization_schedules")
    area = relationship("RestrictedArea")

    def __repr__(self):
        return (f"<AuthorizationSchedule(id={self.id}, person={self.person_id}, "
                f"camera={self.camera_id}, area={self.area_id}, "
                f"{self.start_time}-{self.end_time}, active={self.is_active})>")
