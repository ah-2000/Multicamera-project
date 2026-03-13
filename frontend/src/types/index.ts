// API Types
export interface Person {
  id: number;
  name: string;
  employee_id: string;
  person_identifier: string;
  created_at?: string;
  updated_at?: string;
}

export interface Camera {
  id: number;
  camera_id: string;
  camera_name: string;
  camera_url: string;
  is_active: number;
  created_at?: string;
  updated_at?: string;
}

export interface RestrictedArea {
  id: number;
  area_name: string;
  camera_id: string;
  polygon_coordinates: PolygonPoint[];
  is_active?: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface PolygonPoint {
  x: number;
  y: number;
}

export interface AreaAuthorization {
  id: number;
  person_id: number;
  person_name: string;
  area_id: number;
  area_name: string;
  camera_id?: string;
  authorized: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface CameraAuthorization {
  id: number;
  person_id: number;
  person_name: string;
  camera_id: string;
  camera_name?: string;
  authorized: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface AuthorizationSchedule {
  id: number;
  person_id: number;
  person_name?: string;
  camera_id?: string | null;
  area_id?: number | null;
  area_name?: string | null;
  start_time: string; // "HH:MM" 24h
  end_time: string;   // "HH:MM" 24h
  is_active: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface DetectionLog {
  id: number;
  camera_id: string;
  person_id?: number;
  person_name?: string;
  detection_type: string;
  confidence?: number;
  timestamp: string;
  area_name?: string;
  authorized?: boolean;
  bbox?: string;
  additional_info?: string;
}

export interface CameraInfo {
  camera_id: string;
  camera_name: string;
  is_active: boolean;
  is_connected: boolean;
  running: boolean;
  connected: boolean;
  has_frame: boolean;
  last_error: string;
  fps?: number;
  total_detections?: number;
  [key: string]: any;
}

export interface DetectionResult {
  camera_id: string;
  camera_name: string;
  frame: string;
  detections: Array<{
    person_id?: number;
    person_name?: string;
    confidence: number;
    bbox: number[];
    area_violations?: Array<{
      area_name: string;
      authorized: boolean;
    }>;
  }>;
  timestamp: string;
}

// Request types
export interface PersonCreateRequest {
  name: string;
  employee_id: string;
  files: File[];
}

export interface CameraAddRequest {
  camera_id: string;
  name: string;
  url: string;
}

export interface AreaCreateRequest {
  area_name: string;
  camera_id: string;
  polygon_coordinates: PolygonPoint[];
}

export interface AuthorizationRequest {
  person_id: number;
  camera_id?: string;
  area_id?: number;
  authorized: boolean;
}

// Report types
export interface DailyRecord {
  date: string;
  first_seen: string;
  last_seen: string;
  total_time: string;
  total_seconds: number;
  total_detections: number;
  authorized_count: number;
  unauthorized_count: number;
  cameras: string[];
  detection_times?: string[];
}

export interface PersonReport {
  person_name: string;
  total_days: number;
  total_time_all_days: string;
  total_seconds_all_days: number;
  daily_records: DailyRecord[];
}

export interface ReportSummary {
  total_persons: number;
  total_records: number;
  date_range?: { from: string; to: string };
}

export interface PersonPresenceReport {
  persons: PersonReport[];
  summary: ReportSummary;
}

// Chart data types
export interface DailyActivity {
  date: string;
  total_detections: number;
  authorized_count: number;
  unauthorized_count: number;
  unique_persons: number;
}

export interface CameraActivity {
  camera_id: string;
  camera_name: string;
  total_detections: number;
  authorized_count: number;
  unauthorized_count: number;
  unique_persons: number;
  avg_confidence: number;
}

export interface HourlyHeatmapCell {
  day_of_week: number;
  day_name: string;
  hour: number;
  detection_count: number;
}
