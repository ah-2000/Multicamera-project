'use client';

import { useEffect, useState, useRef, useCallback } from 'react';
import { camerasAPI } from '@/lib/api';
import type { CameraInfo } from '@/types';
import { MonitorPlay, Play, Square, AlertCircle, Maximize2, X, FlipHorizontal2, FlipVertical2 } from 'lucide-react';
import toast from 'react-hot-toast';

const WS_URL = process.env.NEXT_PUBLIC_API_URL?.replace('http', 'ws') || 'ws://localhost:8000';

export default function LivePage() {
  const [cameras, setCameras] = useState<CameraInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [previewCamera, setPreviewCamera] = useState<string | null>(null);
  const [flipSettings, setFlipSettings] = useState<Map<string, { horizontal: boolean; vertical: boolean }>>(new Map());
  const [connectionCount, setConnectionCount] = useState(0);

  const wsRefs = useRef<Map<string, WebSocket>>(new Map());
  // Store canvas element refs per camera — direct DOM updates bypass React
  const canvasRefs = useRef<Map<string, HTMLCanvasElement>>(new Map());
  const previewCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const previewCameraRef = useRef<string | null>(null);
  const connectedCamerasRef = useRef<Set<string>>(new Set());
  // Pending decoded bitmaps — drawn on next requestAnimationFrame for vsync-smooth rendering
  const pendingBitmaps = useRef<Map<string, ImageBitmap>>(new Map());
  const rafIdRef = useRef<number>(0);

  // Keep previewCameraRef in sync with state
  useEffect(() => {
    previewCameraRef.current = previewCamera;
  }, [previewCamera]);

  // ── requestAnimationFrame render loop ────────────────────────────────
  // Draws the latest decoded bitmap for each camera on vsync boundaries.
  // This syncs with the monitor refresh rate for tear-free, smooth video.
  useEffect(() => {
    const drawPending = () => {
      pendingBitmaps.current.forEach((bitmap, camId) => {
        // Grid canvas
        const canvas = canvasRefs.current.get(camId);
        if (canvas) {
          const ctx = canvas.getContext('2d', { alpha: false });
          if (canvas.width !== bitmap.width || canvas.height !== bitmap.height) {
            canvas.width = bitmap.width;
            canvas.height = bitmap.height;
          }
          if (ctx) ctx.drawImage(bitmap, 0, 0);
        }
        // Fullscreen preview canvas
        const pc = previewCanvasRef.current;
        if (pc && previewCameraRef.current === camId) {
          const pctx = pc.getContext('2d', { alpha: false });
          if (pc.width !== bitmap.width || pc.height !== bitmap.height) {
            pc.width = bitmap.width;
            pc.height = bitmap.height;
          }
          if (pctx) pctx.drawImage(bitmap, 0, 0);
        }
        bitmap.close(); // Free GPU memory immediately
      });
      pendingBitmaps.current.clear();
      rafIdRef.current = requestAnimationFrame(drawPending);
    };
    rafIdRef.current = requestAnimationFrame(drawPending);
    return () => cancelAnimationFrame(rafIdRef.current);
  }, []);

  const toggleFlip = (cameraId: string, direction: 'horizontal' | 'vertical') => {
    setFlipSettings(prev => {
      const newMap = new Map(prev);
      const current = newMap.get(cameraId) || { horizontal: false, vertical: false };
      newMap.set(cameraId, {
        ...current,
        [direction]: !current[direction]
      });
      return newMap;
    });
  };

  const getFlipStyle = (cameraId: string) => {
    const settings = flipSettings.get(cameraId) || { horizontal: false, vertical: false };
    const transforms = [];
    if (settings.horizontal) transforms.push('scaleX(-1)');
    if (settings.vertical) transforms.push('scaleY(-1)');
    return transforms.length > 0 ? { transform: transforms.join(' ') } : {};
  };

  // Register canvas element ref for a camera — direct DOM updates bypass React
  const setCanvasRef = useCallback((cameraId: string, el: HTMLCanvasElement | null) => {
    if (el) {
      canvasRefs.current.set(cameraId, el);
    } else {
      canvasRefs.current.delete(cameraId);
    }
  }, []);

  useEffect(() => {
    const initializeCameras = async () => {
      await fetchCameras();

      // Auto-start all cameras after initial fetch
      const status = await camerasAPI.getStatus();
      for (const camera of status) {
        if (!camera.is_running) {
          try {
            console.log(`Auto-starting camera: ${camera.camera_id}`);
            await handleStartCamera(camera.camera_id);
          } catch (error) {
            console.error(`Failed to auto-start ${camera.camera_id}:`, error);
          }
        }
      }
    };

    initializeCameras();
    const interval = setInterval(fetchCamerasQuiet, 10000);

    // Close WebSockets only on actual page unload (browser close/refresh),
    // NOT on React navigation between pages
    const handleBeforeUnload = () => {
      wsRefs.current.forEach((ws) => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.close();
        }
      });
      wsRefs.current.clear();
    };
    window.addEventListener('beforeunload', handleBeforeUnload);

    return () => {
      clearInterval(interval);
      window.removeEventListener('beforeunload', handleBeforeUnload);
      // Close WebSockets on unmount to prevent duplicate connections on remount.
      // Detection still continues in the backend background thread.
      wsRefs.current.forEach((ws) => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.close();
        }
      });
      wsRefs.current.clear();
    };
  }, []);

  // Handle ESC key to close preview
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && previewCamera) {
        setPreviewCamera(null);
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [previewCamera]);

  const fetchCameras = async () => {
    try {
      setLoading(true);
      const status = await camerasAPI.getStatus();
      setCameras(status);
      connectRunningCameras(status);
    } catch (error) {
      toast.error('Failed to fetch camera status');
      console.error(error);
    } finally {
      setLoading(false);
    }
  };

  // Quiet version: no loading spinner, used for periodic polling
  const fetchCamerasQuiet = async () => {
    try {
      const status = await camerasAPI.getStatus();
      setCameras(status);
      connectRunningCameras(status);
    } catch (error) {
      console.error('Failed to fetch camera status:', error);
    }
  };

  const connectRunningCameras = (status: CameraInfo[]) => {
    status.forEach(async (camera) => {
      if (camera.is_running) {
        if (!wsRefs.current.has(camera.camera_id)) {
          connectCameraWebSocket(camera.camera_id);
        }
        try {
          await camerasAPI.toggleDetection(camera.camera_id, true);
        } catch (error) {
          console.error(`Failed to enable detection for ${camera.camera_id}:`, error);
        }
      } else if (!camera.is_running && wsRefs.current.has(camera.camera_id)) {
        disconnectCameraWebSocket(camera.camera_id);
      }
    });
  };

  const connectCameraWebSocket = (cameraId: string, retryCount: number = 0) => {
    if (wsRefs.current.has(cameraId)) return;

    try {
      const ws = new WebSocket(`${WS_URL}/ws/camera/${encodeURIComponent(cameraId)}`);

      // Timeout: if connection doesn't open within 10 seconds, close and retry
      const connectionTimeout = setTimeout(() => {
        if (ws.readyState !== WebSocket.OPEN) {
          console.warn(`[WS] Connection timeout for ${cameraId}, retrying...`);
          ws.close();
        }
      }, 10000);

      ws.onopen = () => {
        clearTimeout(connectionTimeout);
        console.log(`WebSocket connected for camera ${cameraId}`);
        connectedCamerasRef.current.add(cameraId);
        setConnectionCount(connectedCamerasRef.current.size);
      };

      ws.binaryType = 'blob';  // Receive binary frames as Blob (fast, no copy)

      ws.onmessage = (event) => {
        try {
          if (event.data instanceof Blob) {
            // Decode JPEG OFF the main thread using browser worker thread.
            // Result is stored in pendingBitmaps and drawn on next rAF (vsync).
            createImageBitmap(event.data).then((bitmap) => {
              // Close any previous un-drawn bitmap for this camera
              const prev = pendingBitmaps.current.get(cameraId);
              if (prev) prev.close();
              pendingBitmaps.current.set(cameraId, bitmap);
            }).catch(() => { /* ignore decode errors on stale frames */ });
          } else {
            // Text frame: JSON messages (status, error, detection_result)
            const data = JSON.parse(event.data);

            if (data.type === 'status') {
              console.log(`Camera ${cameraId} status:`, data.status, data.message);
              if (data.status === 'disconnected') {
                toast.error(`Camera ${cameraId}: ${data.message}`, { id: `camera-status-${cameraId}` });
              }
            } else if (data.type === 'error') {
              console.error(`Camera ${cameraId} error:`, data.message);
              toast.error(`Camera error: ${data.message}`, { id: `camera-error-${cameraId}` });
            }
          }
        } catch (error) {
          console.error(`Failed to parse WebSocket message for ${cameraId}:`, error);
        }
      };

      ws.onerror = (error) => {
        console.error(`WebSocket error for ${cameraId}:`, error);
        connectedCamerasRef.current.delete(cameraId);
        setConnectionCount(connectedCamerasRef.current.size);
      };

      ws.onclose = (event) => {
        clearTimeout(connectionTimeout);
        console.log(`WebSocket disconnected for ${cameraId} (code: ${event.code})`);
        connectedCamerasRef.current.delete(cameraId);
        setConnectionCount(connectedCamerasRef.current.size);
        wsRefs.current.delete(cameraId);

        // Auto-reconnect with backoff, but respect browser visibility.
        // When browser tab is hidden (minimized), use longer delays to avoid
        // creating a storm of reconnect attempts that all fail.
        const isHidden = document.hidden;
        const baseDelay = isHidden ? 5000 : 1000; // 5s if hidden, 1s if visible
        const maxDelay = isHidden ? 30000 : 10000; // 30s cap if hidden, 10s if visible
        const delay = Math.min(baseDelay * Math.pow(1.5, retryCount), maxDelay);
        
        console.log(`[AUTO-RECONNECT] Reconnecting ${cameraId} in ${Math.round(delay)}ms (attempt ${retryCount + 1}, hidden=${isHidden})`);
        setTimeout(() => {
          // Only reconnect if we haven't manually disconnected
          if (!wsRefs.current.has(cameraId)) {
            connectCameraWebSocket(cameraId, retryCount + 1);
          }
        }, delay);
      };

      wsRefs.current.set(cameraId, ws);
    } catch (error) {
      console.error(`Failed to connect WebSocket for ${cameraId}:`, error);
    }
  };

  const disconnectCameraWebSocket = (cameraId: string) => {
    const ws = wsRefs.current.get(cameraId);
    if (ws) {
      if (ws.readyState === WebSocket.OPEN) {
        ws.close();
      }
      wsRefs.current.delete(cameraId);
    }
  };

  const handleStartCamera = async (cameraId: string) => {
    try {
      console.log(`Starting camera: ${cameraId}`);
      const result: any = await camerasAPI.start(cameraId);
      console.log(`Camera start result:`, result);

      if (result?.status === 'error') {
        toast.error(result.message || 'Connection failed');
        fetchCamerasQuiet();
        return;
      }

      // Even if connection returned a warning, still attempt detection + streaming
      if (result?.status === 'warning') {
        toast.error(result.message || 'Camera could not connect');
      }

      console.log(`Enabling detection for: ${cameraId}`);
      await camerasAPI.toggleDetection(cameraId, true);

      // Connection is already complete when start() returns.
      // A short delay lets the capture thread deliver the first frames.
      await new Promise(resolve => setTimeout(resolve, 1000));
      const cameras = await camerasAPI.getAll();
      const camera = cameras.find((c: any) => c.camera_id === cameraId);

      console.log('Camera status after start:', camera);

      // Backend returns 'running' (not 'is_running') and 'is_connected'
      if ((camera as any)?.is_connected || (camera as any)?.running) {
        if ((camera as any)?.is_connected) {
          toast.success('Camera started with detection enabled');
        }
        connectCameraWebSocket(cameraId);
      } else {
        const lastErr = (camera as any)?.last_error;
        if (lastErr) {
          toast.error(lastErr);
        }
      }

      fetchCamerasQuiet();
    } catch (error: any) {
      console.error('Failed to start camera:', error);
      toast.error(`Failed to start camera: ${error.response?.data?.detail || error.message || 'Unknown error'}`);
    }
  };

  const handleStopCamera = async (cameraId: string) => {
    try {
      await camerasAPI.stop(cameraId);
      toast.success('Camera stopped');
      disconnectCameraWebSocket(cameraId);
      setTimeout(fetchCamerasQuiet, 1000);
    } catch (error) {
      toast.error('Failed to stop camera');
    }
  };

  const handleStartAll = async () => {
    try {
      const startPromises = cameras.map(async (camera) => {
        if (!camera.is_running) {
          try {
            await camerasAPI.start(camera.camera_id);
            await camerasAPI.toggleDetection(camera.camera_id, true);
            connectCameraWebSocket(camera.camera_id);
          } catch (error) {
            console.error(`Failed to start camera ${camera.camera_id}:`, error);
            throw error;
          }
        }
      });

      await Promise.all(startPromises);
      toast.success('All cameras started with detection enabled');
      setTimeout(fetchCamerasQuiet, 1000);
    } catch (error: any) {
      console.error('Failed to start all cameras:', error);
      toast.error(`Failed to start all cameras: ${error.message || 'Unknown error'}`);
    }
  };

  const handleStopAll = async () => {
    try {
      const stopPromises = cameras.map(async (camera) => {
        if (camera.is_running) {
          try {
            await camerasAPI.stop(camera.camera_id);
            disconnectCameraWebSocket(camera.camera_id);
          } catch (error) {
            console.error(`Failed to stop camera ${camera.camera_id}:`, error);
            throw error;
          }
        }
      });

      await Promise.all(stopPromises);
      toast.success('All cameras stopped');
      setTimeout(fetchCamerasQuiet, 1000);
    } catch (error: any) {
      console.error('Failed to stop all cameras:', error);
      toast.error(`Failed to stop all cameras: ${error.message || 'Unknown error'}`);
    }
  };

  const totalRunning = cameras.filter(c => c.is_running).length;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">Live Monitor</h2>
          <p className="mt-1 text-sm text-gray-600">
            Real-time multi-camera feed with face detection
          </p>
        </div>
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 px-3 py-2 bg-white border border-gray-300 rounded-lg">
            <div className={`w-2 h-2 rounded-full ${connectionCount > 0 ? 'bg-green-500' : 'bg-red-500'} animate-pulse`}></div>
            <span className="text-sm text-gray-700">
              {connectionCount}/{totalRunning} Connected
            </span>
          </div>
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
        </div>
      </div>

      {/* Connection Warning */}
      {totalRunning > 0 && connectionCount === 0 && (
        <div className="bg-yellow-50 border border-yellow-200 rounded-lg p-4">
          <div className="flex items-center">
            <AlertCircle className="w-5 h-5 text-yellow-600 mr-3" />
            <div>
              <p className="text-sm font-medium text-yellow-800">
                No Live Connections
              </p>
              <p className="text-sm text-yellow-700">
                Cameras are running but streams are not connected. Try refreshing the page.
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Camera Grid */}
      {loading ? (
        <div className="text-center py-12">
          <div className="animate-spin w-8 h-8 border-4 border-primary-600 border-t-transparent rounded-full mx-auto"></div>
        </div>
      ) : cameras.length === 0 ? (
        <div className="text-center py-12 bg-white rounded-lg shadow">
          <MonitorPlay className="w-12 h-12 mx-auto text-gray-400" />
          <h3 className="mt-4 text-lg font-medium text-gray-900">No cameras available</h3>
          <p className="mt-2 text-sm text-gray-500">Add cameras to start monitoring</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {cameras.map((camera) => {
            const isRunning = camera.is_running;

            return (
              <div key={camera.camera_id} className="bg-white rounded-lg shadow overflow-hidden">
                {/* Camera Feed */}
                <div className="relative bg-gray-900 aspect-video overflow-hidden">
                  {isRunning ? (
                    <canvas
                      ref={(el) => setCanvasRef(camera.camera_id, el)}
                      className="w-full h-full object-contain"
                      style={getFlipStyle(camera.camera_id)}
                    />
                  ) : (
                    <div className="absolute inset-0 flex items-center justify-center">
                      <div className="text-center">
                        <MonitorPlay className="w-12 h-12 mx-auto text-gray-600 mb-2" />
                        <p className="text-sm text-gray-400">Camera stopped</p>
                      </div>
                    </div>
                  )}

                  {/* Status Badge */}
                  <div className="absolute top-3 left-3">
                    <span className={`inline-flex items-center px-2.5 py-1 rounded text-xs font-medium ${
                      isRunning ? 'bg-green-500 text-white' : 'bg-gray-500 text-white'
                    }`}>
                      {isRunning ? (
                        <>
                          <span className="w-2 h-2 bg-white rounded-full mr-1.5 animate-pulse"></span>
                          LIVE
                        </>
                      ) : (
                        'OFFLINE'
                      )}
                    </span>
                  </div>

                  {/* Control Buttons (Flip & Preview) */}
                  {isRunning && (
                    <div className="absolute top-3 right-3 flex gap-2">
                      <button
                        onClick={() => toggleFlip(camera.camera_id, 'horizontal')}
                        className={`p-2 rounded-lg transition-all ${
                          flipSettings.get(camera.camera_id)?.horizontal
                            ? 'bg-primary-600 hover:bg-primary-700'
                            : 'bg-black bg-opacity-50 hover:bg-opacity-70'
                        }`}
                        title="Flip Horizontal"
                      >
                        <FlipHorizontal2 className="w-5 h-5 text-white" />
                      </button>
                      <button
                        onClick={() => toggleFlip(camera.camera_id, 'vertical')}
                        className={`p-2 rounded-lg transition-all ${
                          flipSettings.get(camera.camera_id)?.vertical
                            ? 'bg-primary-600 hover:bg-primary-700'
                            : 'bg-black bg-opacity-50 hover:bg-opacity-70'
                        }`}
                        title="Flip Vertical"
                      >
                        <FlipVertical2 className="w-5 h-5 text-white" />
                      </button>
                      <button
                        onClick={() => setPreviewCamera(camera.camera_id)}
                        className="p-2 bg-black bg-opacity-50 hover:bg-opacity-70 rounded-lg transition-all"
                        title="Fullscreen Preview"
                      >
                        <Maximize2 className="w-5 h-5 text-white" />
                      </button>
                    </div>
                  )}
                </div>

                {/* Camera Info */}
                <div className="p-4">
                  <div className="flex items-start justify-between mb-3">
                    <div>
                      <h3 className="text-base font-semibold text-gray-900">
                        {camera.camera_name}
                      </h3>
                      <p className="text-xs text-gray-500">{camera.camera_id}</p>
                    </div>
                  </div>

                  {/* Controls */}
                  <div className="flex gap-2">
                    {isRunning ? (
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
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Fullscreen Preview Modal */}
      {previewCamera && (
        <div
          className="fixed inset-0 z-50 bg-black"
          onClick={() => setPreviewCamera(null)}
        >
          {/* Close Button */}
          <button
            onClick={() => setPreviewCamera(null)}
            className="absolute top-4 right-4 z-10 p-3 bg-white bg-opacity-20 hover:bg-opacity-30 rounded-full transition-all"
            title="Close Preview"
          >
            <X className="w-6 h-6 text-white" />
          </button>

          {/* Camera Info */}
          <div className="absolute top-4 left-4 z-10">
            <div className="flex items-center gap-3">
              <span className="inline-flex items-center px-3 py-1.5 rounded-lg text-sm font-medium bg-green-500 text-white">
                <span className="w-2 h-2 bg-white rounded-full mr-2 animate-pulse"></span>
                LIVE
              </span>
              <span className="text-white text-lg font-semibold">
                {cameras.find(c => c.camera_id === previewCamera)?.camera_name || previewCamera}
              </span>
            </div>
          </div>

          {/* Fullscreen Video */}
          <div
            className="w-full h-full flex items-center justify-center"
            onClick={(e) => e.stopPropagation()}
          >
            <canvas
              ref={(el) => { previewCanvasRef.current = el; }}
              className="max-w-full max-h-full object-contain"
              style={getFlipStyle(previewCamera)}
              onClick={() => setPreviewCamera(null)}
            />
          </div>

          {/* Flip Controls in Fullscreen */}
          <div className="absolute bottom-16 left-1/2 transform -translate-x-1/2 flex gap-3">
            <button
              onClick={(e) => { e.stopPropagation(); toggleFlip(previewCamera, 'horizontal'); }}
              className={`p-3 rounded-lg transition-all ${
                flipSettings.get(previewCamera)?.horizontal
                  ? 'bg-primary-600 hover:bg-primary-700'
                  : 'bg-white bg-opacity-20 hover:bg-opacity-30'
              }`}
              title="Flip Horizontal"
            >
              <FlipHorizontal2 className="w-6 h-6 text-white" />
            </button>
            <button
              onClick={(e) => { e.stopPropagation(); toggleFlip(previewCamera, 'vertical'); }}
              className={`p-3 rounded-lg transition-all ${
                flipSettings.get(previewCamera)?.vertical
                  ? 'bg-primary-600 hover:bg-primary-700'
                  : 'bg-white bg-opacity-20 hover:bg-opacity-30'
              }`}
              title="Flip Vertical"
            >
              <FlipVertical2 className="w-6 h-6 text-white" />
            </button>
          </div>

          {/* Keyboard hint */}
          <div className="absolute bottom-4 left-1/2 transform -translate-x-1/2">
            <span className="text-gray-400 text-sm">
              Press ESC or click anywhere to close
            </span>
          </div>
        </div>
      )}
    </div>
  );
}
