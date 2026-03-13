import axios from 'axios';
import type {
  Person,
  Camera,
  RestrictedArea,
  AreaAuthorization,
  CameraAuthorization,
  AuthorizationSchedule,
  DetectionLog,
  CameraInfo,
  PersonCreateRequest,
  CameraAddRequest,
  AreaCreateRequest,
  AuthorizationRequest,
} from '@/types';

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

// ---- Axios interceptors ----

// Attach Authorization header automatically
apiClient.interceptors.request.use((config) => {
  if (typeof window !== 'undefined') {
    const token = localStorage.getItem('auth_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
  }
  return config;
});

// Handle 401 – force logout on expired / invalid token
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401 && typeof window !== 'undefined') {
      localStorage.removeItem('auth_token');
      localStorage.removeItem('auth_user');
      window.location.href = '/login';
    }
    return Promise.reject(error);
  },
);

// Persons API
export const personsAPI = {
  getAll: async (): Promise<Person[]> => {
    const { data } = await apiClient.get('/api/v1/persons/');
    return data;
  },

  getById: async (id: number): Promise<Person> => {
    const { data } = await apiClient.get(`/api/v1/persons/${id}`);
    return data;
  },

  create: async (personData: PersonCreateRequest): Promise<Person> => {
    const formData = new FormData();
    formData.append('name', personData.name);
    formData.append('employee_id', personData.employee_id);
    
    // Append all files
    personData.files.forEach((file) => {
      formData.append('files', file);
    });

    const { data } = await apiClient.post('/api/v1/persons/', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return data;
  },

  update: async (id: number, updates: { name?: string; employee_id?: string }): Promise<Person> => {
    const formData = new FormData();
    if (updates.name) formData.append('name', updates.name);
    if (updates.employee_id) formData.append('employee_id', updates.employee_id);
    
    const { data } = await apiClient.put(`/api/v1/persons/${id}`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return data;
  },

  updateImage: async (id: number, files: File[]): Promise<Person> => {
    const formData = new FormData();
    files.forEach((file) => {
      formData.append('files', file);
    });
    
    const { data } = await apiClient.put(`/api/v1/persons/${id}/images`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return data;
  },

  delete: async (id: number): Promise<void> => {
    await apiClient.delete(`/api/v1/persons/${id}`);
  },
};

// Cameras API
export const camerasAPI = {
  getAll: async (): Promise<Camera[]> => {
    try {
      const { data } = await apiClient.get('/api/v1/multi-camera/cameras');
      return data.cameras || [];
    } catch (error) {
      console.error('Failed to get cameras:', error);
      return [];
    }
  },

  add: async (cameraData: CameraAddRequest): Promise<Camera> => {
    const { data } = await apiClient.post('/api/v1/multi-camera/add', cameraData);
    return data.camera_info || data;
  },

  remove: async (cameraId: string): Promise<void> => {
    await apiClient.delete(`/api/v1/multi-camera/remove/${cameraId}`);
  },

  start: async (cameraId: string): Promise<any> => {
    const { data } = await apiClient.post(`/api/v1/multi-camera/connect/${cameraId}`);
    return data;
  },

  stop: async (cameraId: string): Promise<void> => {
    await apiClient.post(`/api/v1/multi-camera/disconnect/${cameraId}`);
  },

  getStatus: async (): Promise<CameraInfo[]> => {
    try {
      const { data } = await apiClient.get('/api/v1/multi-camera/cameras');
      return data.cameras || [];
    } catch (error) {
      console.error('Failed to get camera status:', error);
      return [];
    }
  },

  startAll: async (): Promise<void> => {
    // Not implemented in backend - could iterate through cameras
    throw new Error('Start all cameras not implemented');
  },

  stopAll: async (): Promise<void> => {
    // Not implemented in backend - could iterate through cameras
    throw new Error('Stop all cameras not implemented');
  },

  toggleDetection: async (cameraId: string, enable: boolean): Promise<void> => {
    const endpoint = enable ? 'start-detection' : 'stop-detection';
    await apiClient.post(`/api/v1/multi-camera/${endpoint}/${cameraId}`);
  },
};

// Areas API
export const areasAPI = {
  getAll: async (): Promise<RestrictedArea[]> => {
    const { data } = await apiClient.get('/api/v1/areas/');
    return data;
  },

  getByCamera: async (cameraId: string): Promise<RestrictedArea[]> => {
    const { data } = await apiClient.get(`/api/v1/areas/camera/${cameraId}`);
    return data;
  },

  create: async (areaData: AreaCreateRequest): Promise<RestrictedArea> => {
    const { data } = await apiClient.post('/api/v1/areas/', areaData);
    return data;
  },

  update: async (id: number, updates: Partial<RestrictedArea>): Promise<RestrictedArea> => {
    const { data } = await apiClient.put(`/api/v1/areas/${id}`, updates);
    return data;
  },

  delete: async (id: number): Promise<void> => {
    await apiClient.delete(`/api/v1/areas/${id}`);
  },
};

// Area Authorizations API
export const areaAuthAPI = {
  getAll: async (): Promise<AreaAuthorization[]> => {
    const { data } = await apiClient.get('/api/v1/areas/authorizations/');
    return data;
  },

  getByPerson: async (personId: number): Promise<AreaAuthorization[]> => {
    const { data } = await apiClient.get(`/api/v1/areas/authorizations/person/${personId}`);
    return data;
  },

  getByArea: async (areaId: number): Promise<AreaAuthorization[]> => {
    const { data } = await apiClient.get(`/api/v1/areas/authorizations/area/${areaId}`);
    return data;
  },

  create: async (authData: { person_id: number; area_id: number; authorized?: boolean }): Promise<AreaAuthorization> => {
    const { data } = await apiClient.post('/api/v1/areas/authorizations/', {
      person_id: authData.person_id,
      area_id: authData.area_id,
      authorized: authData.authorized ?? true
    });
    return data;
  },

  update: async (id: number, authorized: boolean): Promise<AreaAuthorization> => {
    const { data } = await apiClient.put(`/api/v1/areas/authorizations/${id}`, { authorized });
    return data;
  },

  delete: async (id: number): Promise<void> => {
    await apiClient.delete(`/api/v1/areas/authorizations/${id}`);
  },
};

// Authorization Schedules API
export const scheduleAPI = {
  getAll: async (): Promise<AuthorizationSchedule[]> => {
    const { data } = await apiClient.get('/api/v1/areas/schedules/');
    return data;
  },

  getByPerson: async (personId: number): Promise<AuthorizationSchedule[]> => {
    const { data } = await apiClient.get(`/api/v1/areas/schedules/person/${personId}`);
    return data;
  },

  getByCamera: async (cameraId: string): Promise<AuthorizationSchedule[]> => {
    const { data } = await apiClient.get(`/api/v1/areas/schedules/camera/${cameraId}`);
    return data;
  },

  create: async (scheduleData: {
    person_id: number;
    camera_id?: string | null;
    area_id?: number | null;
    start_time: string;
    end_time: string;
  }): Promise<AuthorizationSchedule> => {
    const { data } = await apiClient.post('/api/v1/areas/schedules/', scheduleData);
    return data;
  },

  update: async (id: number, updates: {
    camera_id?: string | null;
    area_id?: number | null;
    start_time?: string;
    end_time?: string;
    is_active?: boolean;
  }): Promise<AuthorizationSchedule> => {
    const { data } = await apiClient.put(`/api/v1/areas/schedules/${id}`, updates);
    return data;
  },

  delete: async (id: number): Promise<void> => {
    await apiClient.delete(`/api/v1/areas/schedules/${id}`);
  },
};

// Camera Authorizations API
export const cameraAuthAPI = {
  getAll: async (): Promise<CameraAuthorization[]> => {
    const { data } = await apiClient.get('/api/v1/multi-camera/authorization/list');
    return data;
  },

  getByPerson: async (personId: number): Promise<CameraAuthorization[]> => {
    const allAuths = await cameraAuthAPI.getAll();
    return allAuths.filter(auth => auth.person_id === personId);
  },

  getByCamera: async (cameraId: string): Promise<CameraAuthorization[]> => {
    const allAuths = await cameraAuthAPI.getAll();
    return allAuths.filter(auth => auth.camera_id === cameraId);
  },

  create: async (authData: AuthorizationRequest): Promise<CameraAuthorization> => {
    if (!authData.camera_id) {
      throw new Error('camera_id is required');
    }
    const { data } = await apiClient.post('/api/v1/multi-camera/authorization/add', {
      person_id: authData.person_id,
      camera_id: authData.camera_id,
      authorized: authData.authorized ?? true  // Send authorized status, default to true
    });
    return data;
  },

  update: async (id: number, authorized: boolean, person_id?: number, camera_id?: string): Promise<CameraAuthorization> => {
    // Update not directly supported - delete and recreate if needed
    throw new Error('Update authorization not implemented - use delete and create instead');
  },

  delete: async (id: number): Promise<void> => {
    // Need to get the authorization first to get person_id and camera_id
    const allAuths = await cameraAuthAPI.getAll();
    const auth = allAuths.find(a => a.id === id);
    if (!auth) {
      throw new Error('Authorization not found');
    }
    
    await apiClient.delete('/api/v1/multi-camera/authorization/remove', { 
      data: {
        person_id: auth.person_id,
        camera_id: auth.camera_id
      }
    });
  },
};

// Logs API
export const logsAPI = {
  getDetectionLogs: async (params?: {
    skip?: number;
    limit?: number;
    camera_id?: string;
    person_name?: string;
    start_date?: string;
    end_date?: string;
  }): Promise<DetectionLog[]> => {
    const { data } = await apiClient.get('/api/v1/logs/detection-logs', { params });
    return data;
  },

  getStats: async (params?: {
    camera_id?: string;
    start_date?: string;
    end_date?: string;
  }): Promise<any> => {
    const { data } = await apiClient.get('/api/v1/logs/stats', { params });
    return data;
  },

  deleteAll: async (): Promise<{ message: string }> => {
    const { data } = await apiClient.delete('/api/v1/logs/detection-logs');
    return data;
  },

  deleteByDateRange: async (startDate: string, endDate: string): Promise<{ message: string; deleted_count: number }> => {
    const { data } = await apiClient.delete('/api/v1/logs/detection-logs/by-date', {
      params: { start_date: startDate, end_date: endDate },
    });
    return data;
  },

  deleteByPerson: async (personName: string): Promise<{ message: string; deleted_count: number }> => {
    const { data } = await apiClient.delete('/api/v1/logs/detection-logs/by-person', {
      params: { person_name: personName },
    });
    return data;
  },

  exportToPDF: async (params?: {
    camera_id?: string;
    person_name?: string;
    start_date?: string;
    end_date?: string;
    authorization_status?: string;
  }): Promise<Blob> => {
    const { data } = await apiClient.get('/api/v1/logs/export/pdf', {
      params,
      responseType: 'blob',
    });
    return data;
  },
};

// Reports API
export const reportsAPI = {
  getPersonPresence: async (params?: {
    person_name?: string;
    start_date?: string;
    end_date?: string;
  }): Promise<any> => {
    const { data } = await apiClient.get('/api/v1/reports/person-presence', { params });
    return data;
  },

  exportPersonPresencePDF: async (params?: {
    person_name?: string;
    start_date?: string;
    end_date?: string;
  }): Promise<Blob> => {
    const { data } = await apiClient.get('/api/v1/reports/person-presence/pdf', {
      params,
      responseType: 'blob',
    });
    return data;
  },

  getDailyActivity: async (params?: {
    person_name?: string;
    start_date?: string;
    end_date?: string;
  }): Promise<any> => {
    const { data } = await apiClient.get('/api/v1/reports/charts/daily-activity', { params });
    return data;
  },

  getCameraActivity: async (params?: {
    person_name?: string;
    start_date?: string;
    end_date?: string;
  }): Promise<any> => {
    const { data } = await apiClient.get('/api/v1/reports/charts/camera-activity', { params });
    return data;
  },

  getHourlyHeatmap: async (params?: {
    person_name?: string;
    start_date?: string;
    end_date?: string;
  }): Promise<any> => {
    const { data } = await apiClient.get('/api/v1/reports/charts/hourly-heatmap', { params });
    return data;
  },
};

// Auth API
export const authAPI = {
  login: async (username: string, password: string) => {
    const { data } = await apiClient.post('/api/auth/login', { username, password });
    return data;
  },

  me: async () => {
    const { data } = await apiClient.get('/api/auth/me');
    return data;
  },

  getUsers: async () => {
    const { data } = await apiClient.get('/api/auth/users');
    return data;
  },

  register: async (body: { username: string; email?: string; password: string; role?: string }) => {
    const { data } = await apiClient.post('/api/auth/register', body);
    return data;
  },

  deleteUser: async (userId: number) => {
    const { data } = await apiClient.delete(`/api/auth/users/${userId}`);
    return data;
  },
};

export default apiClient;
