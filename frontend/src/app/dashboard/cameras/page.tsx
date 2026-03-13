'use client';

import { useEffect, useState } from 'react';
import { camerasAPI } from '@/lib/api';
import type { Camera, CameraInfo } from '@/types';
import { Plus, Play, Square, Trash2, Video, VideoOff, Eye, EyeOff } from 'lucide-react';
import toast from 'react-hot-toast';

export default function CamerasPage() {
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [cameraStatus, setCameraStatus] = useState<CameraInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [showAddModal, setShowAddModal] = useState(false);

  useEffect(() => {
    fetchCameras();
    const interval = setInterval(fetchCameraStatus, 5000);
    return () => clearInterval(interval);
  }, []);

  const fetchCameras = async () => {
    try {
      setLoading(true);
      const data = await camerasAPI.getAll();
      setCameras(Array.isArray(data) ? data : []);
      await fetchCameraStatus();
    } catch (error) {
      toast.error('Failed to fetch cameras');
      console.error(error);
      setCameras([]);
    } finally {
      setLoading(false);
    }
  };

  const fetchCameraStatus = async () => {
    try {
      const status = await camerasAPI.getStatus();
      const newStatus = Array.isArray(status) ? status : [];
      // Only update state if data actually changed to prevent unnecessary re-renders
      setCameraStatus(prev => {
        const prevJson = JSON.stringify(prev);
        const newJson = JSON.stringify(newStatus);
        return prevJson === newJson ? prev : newStatus;
      });
    } catch (error) {
      console.error('Failed to fetch camera status:', error);
      setCameraStatus([]);
    }
  };

  const handleStartCamera = async (cameraId: string) => {
    try {
      await camerasAPI.start(cameraId);
      toast.success('Camera started');
      await fetchCameraStatus();
    } catch (error) {
      toast.error('Failed to start camera');
    }
  };

  const handleStopCamera = async (cameraId: string) => {
    try {
      await camerasAPI.stop(cameraId);
      toast.success('Camera stopped');
      await fetchCameraStatus();
    } catch (error) {
      toast.error('Failed to stop camera');
    }
  };

  const handleToggleDetection = async (cameraId: string, enable: boolean) => {
    try {
      await camerasAPI.toggleDetection(cameraId, enable);
      toast.success(`Detection ${enable ? 'enabled' : 'disabled'}`);
      await fetchCameraStatus();
    } catch (error) {
      toast.error('Failed to toggle detection');
    }
  };

  const handleRemoveCamera = async (cameraId: string) => {
    if (!confirm('Are you sure you want to remove this camera?')) return;

    try {
      await camerasAPI.remove(cameraId);
      toast.success('Camera removed');
      await fetchCameras();
    } catch (error) {
      toast.error('Failed to remove camera');
    }
  };

  const handleStartAll = async () => {
    try {
      await camerasAPI.startAll();
      toast.success('All cameras started');
      await fetchCameraStatus();
    } catch (error) {
      toast.error('Failed to start all cameras');
    }
  };

  const handleStopAll = async () => {
    try {
      await camerasAPI.stopAll();
      toast.success('All cameras stopped');
      await fetchCameraStatus();
    } catch (error) {
      toast.error('Failed to stop all cameras');
    }
  };

  const getCameraStatus = (cameraId: string) => {
    return cameraStatus.find(s => s.camera_id === cameraId);
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">Camera Management</h2>
          <p className="mt-1 text-sm text-gray-600">
            Manage and monitor all connected cameras
          </p>
        </div>
        <div className="flex gap-3">
          <button
            onClick={handleStopAll}
            className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50"
          >
            <Square className="w-4 h-4 inline mr-2" />
            Stop All
          </button>
          <button
            onClick={handleStartAll}
            className="px-4 py-2 text-sm font-medium text-white bg-green-600 rounded-lg hover:bg-green-700"
          >
            <Play className="w-4 h-4 inline mr-2" />
            Start All
          </button>
          <button
            onClick={() => setShowAddModal(true)}
            className="px-4 py-2 text-sm font-medium text-white bg-primary-600 rounded-lg hover:bg-primary-700"
          >
            <Plus className="w-4 h-4 inline mr-2" />
            Add Camera
          </button>
        </div>
      </div>

      {/* Cameras Grid */}
      {loading ? (
        <div className="text-center py-12">
          <div className="animate-spin w-8 h-8 border-4 border-primary-600 border-t-transparent rounded-full mx-auto"></div>
        </div>
      ) : cameras.length === 0 ? (
        <div className="text-center py-12 bg-white rounded-lg shadow">
          <Video className="w-12 h-12 mx-auto text-gray-400" />
          <h3 className="mt-4 text-lg font-medium text-gray-900">No cameras added</h3>
          <p className="mt-2 text-sm text-gray-500">Get started by adding your first camera</p>
          <button
            onClick={() => setShowAddModal(true)}
            className="mt-4 px-4 py-2 text-sm font-medium text-white bg-primary-600 rounded-lg hover:bg-primary-700"
          >
            Add Camera
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
          {cameras.map((camera) => {
            const status = getCameraStatus(camera.camera_id);
            const isConnected = status?.is_connected || status?.connected || false;
            const isRunning = status?.running || isConnected;
            const lastError = (status as any)?.last_error || '';

            return (
              <div key={camera.id} className="bg-white rounded-lg shadow hover:shadow-md transition-shadow">
                <div className="p-6">
                  <div className="flex items-start justify-between">
                    <div className="flex-1">
                      <div className="flex items-center gap-2">
                        <h3 className="text-lg font-semibold text-gray-900">
                          {camera.camera_name}
                        </h3>
                        <span className={`inline-flex items-center px-2 py-1 rounded-full text-xs font-medium ${
                          isConnected ? 'bg-green-100 text-green-800'
                          : isRunning ? 'bg-yellow-100 text-yellow-800'
                          : 'bg-gray-100 text-gray-800'
                        }`}>
                          {isConnected ? 'Connected' : isRunning ? 'Connecting…' : 'Stopped'}
                        </span>
                      </div>
                      <p className="mt-1 text-sm text-gray-500">ID: {camera.camera_id}</p>
                      <p className="mt-1 text-xs text-gray-400 truncate" title={camera.camera_url}>
                        {camera.camera_url}
                      </p>
                      {lastError && !isConnected && (
                        <p className="mt-2 text-xs text-red-600 bg-red-50 rounded px-2 py-1">
                          ⚠ {lastError}
                        </p>
                      )}
                      {status && isConnected && (
                        <div className="mt-3 space-y-1">
                          <p className="text-xs text-gray-600">FPS: {status.fps?.toFixed(1) || 'N/A'}</p>
                          <p className="text-xs text-gray-600">Detections: {status.total_detections || 0}</p>
                        </div>
                      )}
                    </div>
                  </div>

                  <div className="mt-4 flex gap-2">
                    {isConnected ? (
                      <button
                        onClick={() => handleStopCamera(camera.camera_id)}
                        className="flex-1 px-3 py-2 text-sm font-medium text-white bg-red-600 rounded-lg hover:bg-red-700"
                      >
                        <Square className="w-4 h-4 inline mr-1" />
                        Stop
                      </button>
                    ) : (
                      <button
                        onClick={() => handleStartCamera(camera.camera_id)}
                        className="flex-1 px-3 py-2 text-sm font-medium text-white bg-green-600 rounded-lg hover:bg-green-700"
                      >
                        <Play className="w-4 h-4 inline mr-1" />
                        Start
                      </button>
                    )}
                    <button
                      onClick={() => handleRemoveCamera(camera.camera_id)}
                      className="px-3 py-2 text-sm font-medium text-white bg-gray-600 rounded-lg hover:bg-gray-700"
                      title="Remove camera"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Add Camera Modal */}
      {showAddModal && (
        <AddCameraModal
          onClose={() => setShowAddModal(false)}
          onSuccess={() => {
            setShowAddModal(false);
            fetchCameras();
          }}
        />
      )}
    </div>
  );
}

function AddCameraModal({ onClose, onSuccess }: { onClose: () => void; onSuccess: () => void }) {
  const [cameraId, setCameraId] = useState('');
  const [cameraName, setCameraName] = useState('');
  const [urlMode, setUrlMode] = useState<'rtsp' | 'http' | 'webcam' | 'manual'>('rtsp');
  const [loading, setLoading] = useState(false);

  // RTSP fields
  const [rtspUser, setRtspUser] = useState('');
  const [rtspPass, setRtspPass] = useState('');
  const [rtspIp, setRtspIp] = useState('');
  const [rtspPort, setRtspPort] = useState('554');
  const [rtspPath, setRtspPath] = useState('/stream1');

  // HTTP fields
  const [httpIp, setHttpIp] = useState('');
  const [httpPort, setHttpPort] = useState('8080');
  const [httpPath, setHttpPath] = useState('/video');

  // Webcam field
  const [webcamIndex, setWebcamIndex] = useState('0');

  // Manual URL
  const [manualUrl, setManualUrl] = useState('');

  const buildUrl = (): string => {
    switch (urlMode) {
      case 'rtsp': {
        const cred = rtspUser
          ? `${encodeURIComponent(rtspUser)}:${encodeURIComponent(rtspPass)}@`
          : '';
        const port = rtspPort && rtspPort !== '554' ? `:${rtspPort}` : ':554';
        const path = rtspPath.startsWith('/') ? rtspPath : `/${rtspPath}`;
        return `rtsp://${cred}${rtspIp}${port}${path}`;
      }
      case 'http': {
        const port = httpPort ? `:${httpPort}` : '';
        const path = httpPath.startsWith('/') ? httpPath : `/${httpPath}`;
        return `http://${httpIp}${port}${path}`;
      }
      case 'webcam':
        return webcamIndex;
      case 'manual':
        return manualUrl;
    }
  };

  const generatedUrl = buildUrl();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setLoading(true);
      const result: any = await camerasAPI.add({ camera_id: cameraId, name: cameraName, url: generatedUrl });
      if (result?.status === 'warning' || result?.status === 'error') {
        toast.error(result.message || 'Camera added but could not connect');
      } else {
        toast.success('Camera added and connected');
      }
      onSuccess();
    } catch (error: any) {
      toast.error(error.response?.data?.detail || 'Failed to add camera');
      console.error(error);
    } finally {
      setLoading(false);
    }
  };

  const modes = [
    { key: 'rtsp' as const, label: 'RTSP' },
    { key: 'http' as const, label: 'HTTP / IP Webcam' },
    { key: 'webcam' as const, label: 'Webcam' },
    { key: 'manual' as const, label: 'Manual URL' },
  ];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black bg-opacity-50">
      <div className="bg-white rounded-lg shadow-xl w-full max-w-lg max-h-[90vh] overflow-y-auto">
        <div className="px-6 py-4 border-b border-gray-200">
          <h3 className="text-lg font-semibold text-gray-900">Add New Camera</h3>
        </div>
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          {/* Camera ID & Name */}
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-700">Camera ID</label>
              <input
                type="text"
                required
                value={cameraId}
                onChange={(e) => setCameraId(e.target.value)}
                className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-primary-500 focus:border-primary-500 text-gray-900"
                placeholder="cam_001"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700">Camera Name</label>
              <input
                type="text"
                required
                value={cameraName}
                onChange={(e) => setCameraName(e.target.value)}
                className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-primary-500 focus:border-primary-500 text-gray-900"
                placeholder="Main Entrance"
              />
            </div>
          </div>

          {/* Connection Type Tabs */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">Connection Type</label>
            <div className="flex gap-1 p-1 bg-gray-100 rounded-lg">
              {modes.map((m) => (
                <button
                  key={m.key}
                  type="button"
                  onClick={() => setUrlMode(m.key)}
                  className={`flex-1 px-3 py-1.5 text-xs font-medium rounded-md transition-colors ${
                    urlMode === m.key
                      ? 'bg-white text-primary-700 shadow-sm'
                      : 'text-gray-600 hover:text-gray-900'
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
          </div>

          {/* RTSP Fields */}
          {urlMode === 'rtsp' && (
            <div className="space-y-3 p-4 bg-gray-50 rounded-lg">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-gray-600">Username <span className="text-gray-400">(optional)</span></label>
                  <input
                    type="text"
                    value={rtspUser}
                    onChange={(e) => setRtspUser(e.target.value)}
                    className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg text-sm text-gray-900"
                    placeholder="admin"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-600">Password <span className="text-gray-400">(optional)</span></label>
                  <input
                    type="password"
                    value={rtspPass}
                    onChange={(e) => setRtspPass(e.target.value)}
                    className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg text-sm text-gray-900"
                    placeholder="••••••••"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-gray-600">IP Address</label>
                  <input
                    type="text"
                    required={urlMode === 'rtsp'}
                    value={rtspIp}
                    onChange={(e) => setRtspIp(e.target.value)}
                    className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg text-sm text-gray-900"
                    placeholder="192.168.18.203"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-600">Port</label>
                  <input
                    type="text"
                    value={rtspPort}
                    onChange={(e) => setRtspPort(e.target.value)}
                    className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg text-sm text-gray-900"
                    placeholder="554"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-600">Stream Path</label>
                <input
                  type="text"
                  value={rtspPath}
                  onChange={(e) => setRtspPath(e.target.value)}
                  className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg text-sm text-gray-900"
                  placeholder="/stream1"
                />
              </div>
            </div>
          )}

          {/* HTTP Fields */}
          {urlMode === 'http' && (
            <div className="space-y-3 p-4 bg-gray-50 rounded-lg">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-gray-600">IP Address</label>
                  <input
                    type="text"
                    required={urlMode === 'http'}
                    value={httpIp}
                    onChange={(e) => setHttpIp(e.target.value)}
                    className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg text-sm text-gray-900"
                    placeholder="192.168.0.105"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-600">Port</label>
                  <input
                    type="text"
                    value={httpPort}
                    onChange={(e) => setHttpPort(e.target.value)}
                    className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg text-sm text-gray-900"
                    placeholder="8080"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-600">Path</label>
                <input
                  type="text"
                  value={httpPath}
                  onChange={(e) => setHttpPath(e.target.value)}
                  className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg text-sm text-gray-900"
                  placeholder="/video"
                />
              </div>
            </div>
          )}

          {/* Webcam */}
          {urlMode === 'webcam' && (
            <div className="p-4 bg-gray-50 rounded-lg">
              <label className="block text-xs font-medium text-gray-600">Webcam Index</label>
              <select
                value={webcamIndex}
                onChange={(e) => setWebcamIndex(e.target.value)}
                className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg text-sm text-gray-900"
              >
                <option value="0">0 — Default camera</option>
                <option value="1">1 — Secondary camera</option>
                <option value="2">2 — Third camera</option>
              </select>
            </div>
          )}

          {/* Manual URL */}
          {urlMode === 'manual' && (
            <div className="p-4 bg-gray-50 rounded-lg">
              <label className="block text-xs font-medium text-gray-600">Full URL</label>
              <input
                type="text"
                required={urlMode === 'manual'}
                value={manualUrl}
                onChange={(e) => setManualUrl(e.target.value)}
                className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg text-sm text-gray-900"
                placeholder="rtsp://user:pass@ip:port/stream"
              />
            </div>
          )}

          {/* Generated URL Preview */}
          {generatedUrl && (
            <div className="p-3 bg-gray-50 border border-gray-200 rounded-lg">
              <p className="text-xs font-medium text-gray-500 mb-1">Generated URL</p>
              <p className="text-sm font-mono text-gray-800 break-all">{generatedUrl}</p>
            </div>
          )}

          <div className="flex gap-3 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="flex-1 px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={loading}
              className="flex-1 px-4 py-2 text-sm font-medium text-white bg-primary-600 rounded-lg hover:bg-primary-700 disabled:opacity-50"
            >
              {loading ? 'Adding...' : 'Add Camera'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
