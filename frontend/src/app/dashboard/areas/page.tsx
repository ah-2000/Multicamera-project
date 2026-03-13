'use client';

import { useEffect, useState, useRef, useCallback } from 'react';
import { areasAPI, camerasAPI, areaAuthAPI, personsAPI } from '@/lib/api';
import type { RestrictedArea, Camera, PolygonPoint, AreaAuthorization, Person } from '@/types';
import { Trash2, MapPin, ShieldCheck, ShieldX, Eye, EyeOff, Pencil, Check, X, Play, Square } from 'lucide-react';
import toast from 'react-hot-toast';

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

export default function AreasPage() {
  // Data states
  const [areas, setAreas] = useState<RestrictedArea[]>([]);
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [persons, setPersons] = useState<Person[]>([]);
  const [authorizations, setAuthorizations] = useState<AreaAuthorization[]>([]);
  const [loading, setLoading] = useState(true);

  // Selected states
  const [selectedCamera, setSelectedCamera] = useState<string>('');
  const [selectedPerson, setSelectedPerson] = useState<number | null>(null);
  const [selectedArea, setSelectedArea] = useState<number | null>(null);

  // Drawing states
  const [isDrawing, setIsDrawing] = useState(false);
  const [currentPoints, setCurrentPoints] = useState<PolygonPoint[]>([]);
  const [areaName, setAreaName] = useState('');
  const [showAreas, setShowAreas] = useState(true);

  // Video states - use refs for frame data to avoid re-renders
  const [isStreaming, setIsStreaming] = useState(false);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const videoContainerRef = useRef<HTMLDivElement>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const videoFrameRef = useRef<string | null>(null);
  const latestBitmapRef = useRef<ImageBitmap | null>(null);

  // Tab state
  const [activeTab, setActiveTab] = useState<'drawing' | 'restrictions'>('drawing');

  useEffect(() => {
    fetchData();
    return () => {
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, []);

  useEffect(() => {
    if (selectedCamera && activeTab === 'drawing') {
      connectWebSocket(selectedCamera);
    }
    return () => {
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, [selectedCamera, activeTab]);

  useEffect(() => {
    if (selectedCamera) {
      refreshAreasAndAuthorizations(selectedCamera);
    }
  }, [selectedCamera]);

  const fetchData = async () => {
    try {
      setLoading(true);
      const [camerasData, personsData, areasData, authsData] = await Promise.all([
        camerasAPI.getAll(),
        personsAPI.getAll(),
        areasAPI.getAll(),
        areaAuthAPI.getAll(),
      ]);
      setCameras(Array.isArray(camerasData) ? camerasData : []);
      setPersons(Array.isArray(personsData) ? personsData : []);
      setAreas(Array.isArray(areasData) ? areasData : []);
      setAuthorizations(Array.isArray(authsData) ? authsData : []);

      if (camerasData && camerasData.length > 0) {
        setSelectedCamera(camerasData[0].camera_id);
      }
    } catch (error) {
      toast.error('Failed to fetch data');
      console.error(error);
    } finally {
      setLoading(false);
    }
  };

  const fetchAreasForCamera = async (cameraId: string) => {
    try {
      const data = await areasAPI.getByCamera(cameraId);
      setAreas(Array.isArray(data) ? data : []);
    } catch (error) {
      console.error('Failed to fetch areas for camera:', error);
    }
  };

  const fetchAuthorizationsForCamera = async (cameraId: string) => {
    try {
      // Fetch all authorizations - don't filter here, filter in render
      // This avoids race condition with stale areas state
      const allAuths = await areaAuthAPI.getAll();
      setAuthorizations(Array.isArray(allAuths) ? allAuths : []);
    } catch (error) {
      console.error('Failed to fetch authorizations:', error);
    }
  };

  // Refresh both areas and authorizations together
  const refreshAreasAndAuthorizations = async (cameraId: string) => {
    try {
      const [areasData, authsData] = await Promise.all([
        areasAPI.getAll(),  // Get all areas for proper display
        areaAuthAPI.getAll(),
      ]);
      setAreas(Array.isArray(areasData) ? areasData : []);
      setAuthorizations(Array.isArray(authsData) ? authsData : []);
    } catch (error) {
      console.error('Failed to refresh data:', error);
    }
  };

  const connectWebSocket = (cameraId: string) => {
    if (wsRef.current) {
      wsRef.current.close();
    }

    const wsUrl = `${API_BASE_URL.replace('http', 'ws')}/ws/camera/${encodeURIComponent(cameraId)}`;
    const ws = new WebSocket(wsUrl);

    ws.onopen = () => {
      setIsStreaming(true);
      console.log('WebSocket connected for camera:', cameraId);
    };

    ws.binaryType = 'blob';  // Receive binary frames as Blob (fast, no copy)

    ws.onmessage = (event) => {
      try {
        if (event.data instanceof Blob) {
          // Decode JPEG off the main thread
          createImageBitmap(event.data).then((bitmap) => {
            // Close previous bitmap to free memory
            if (latestBitmapRef.current) latestBitmapRef.current.close();
            latestBitmapRef.current = bitmap;
            videoFrameRef.current = '__bitmap__'; // Signal that we have a frame
            drawCanvasDirect('__bitmap__');
          }).catch(() => {});
        } else {
          // Text frame: JSON messages (status, error, detection_result)
          const data = JSON.parse(event.data);
          if (data.type === 'status') {
            console.log(`Camera status:`, data.status, data.message);
          }
        }
      } catch (e) {
        console.error('Error parsing WebSocket message:', e);
      }
    };

    ws.onerror = (error) => {
      console.error('WebSocket error:', error);
      setIsStreaming(false);
    };

    ws.onclose = () => {
      setIsStreaming(false);
      console.log('WebSocket disconnected');
    };

    wsRef.current = ws;
  };

  const handleCanvasClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!isDrawing) return;

    const canvas = canvasRef.current;
    if (!canvas) return;

    // Get the bounding rectangle of the canvas
    const rect = canvas.getBoundingClientRect();

    // Get click position relative to canvas element
    const clickX = e.clientX - rect.left;
    const clickY = e.clientY - rect.top;

    // Calculate percentage based on displayed canvas size
    // Since canvas now maintains aspect ratio, this maps correctly to internal coordinates
    const x = (clickX / rect.width) * 100;
    const y = (clickY / rect.height) * 100;

    // Clamp values to valid range
    const clampedX = Math.max(0, Math.min(100, x));
    const clampedY = Math.max(0, Math.min(100, y));

    setCurrentPoints([...currentPoints, { x: clampedX, y: clampedY }]);
  };

  const startDrawing = () => {
    setIsDrawing(true);
    setCurrentPoints([]);
  };

  const finishArea = async () => {
    if (currentPoints.length < 3) {
      toast.error('Please draw at least 3 points');
      return;
    }

    if (!areaName.trim()) {
      toast.error('Please enter an area name');
      return;
    }

    try {
      await areasAPI.create({
        area_name: areaName,
        camera_id: selectedCamera,
        polygon_coordinates: currentPoints,
      });
      toast.success('Area created successfully');
      setCurrentPoints([]);
      setAreaName('');
      setIsDrawing(false);
      refreshAreasAndAuthorizations(selectedCamera);
    } catch (error: any) {
      toast.error(error.response?.data?.detail || 'Failed to create area');
    }
  };

  const clearDrawing = () => {
    setCurrentPoints([]);
  };

  const deleteArea = async (areaId: number) => {
    if (!confirm('Delete this area and all its authorizations?')) return;

    try {
      await areasAPI.delete(areaId);
      toast.success('Area deleted');
      refreshAreasAndAuthorizations(selectedCamera);
    } catch (error) {
      toast.error('Failed to delete area');
    }
  };

  const authorizePersonForArea = async () => {
    if (!selectedPerson || !selectedArea) {
      toast.error('Please select both a person and an area');
      return;
    }

    try {
      await areaAuthAPI.create({
        person_id: selectedPerson,
        area_id: selectedArea,
        authorized: true,
      });
      toast.success('Person authorized for area');
      // Refresh all authorizations immediately
      const allAuths = await areaAuthAPI.getAll();
      setAuthorizations(Array.isArray(allAuths) ? allAuths : []);
    } catch (error: any) {
      toast.error(error.response?.data?.detail || 'Failed to authorize');
    }
  };

  const revokePersonFromArea = async () => {
    if (!selectedPerson || !selectedArea) {
      toast.error('Please select both a person and an area');
      return;
    }

    try {
      // Check if authorization exists
      const existing = authorizations.find(
        a => a.person_id === selectedPerson && a.area_id === selectedArea
      );

      if (existing) {
        await areaAuthAPI.update(existing.id, false);
        toast.success('Person access revoked');
      } else {
        await areaAuthAPI.create({
          person_id: selectedPerson,
          area_id: selectedArea,
          authorized: false,
        });
        toast.success('Person restricted from area');
      }
      // Refresh all authorizations immediately
      const allAuths = await areaAuthAPI.getAll();
      setAuthorizations(Array.isArray(allAuths) ? allAuths : []);
    } catch (error) {
      toast.error('Failed to revoke access');
    }
  };

  const deleteAuthorization = async (authId: number) => {
    try {
      await areaAuthAPI.delete(authId);
      toast.success('Authorization removed');
      // Refresh all authorizations immediately
      const allAuths = await areaAuthAPI.getAll();
      setAuthorizations(Array.isArray(allAuths) ? allAuths : []);
    } catch (error) {
      toast.error('Failed to remove authorization');
    }
  };

  // Draw area overlays and current drawing points
  const drawOverlays = useCallback((ctx: CanvasRenderingContext2D, canvas: HTMLCanvasElement) => {
      // Draw existing areas if showAreas is true
      if (showAreas) {
        const cameraAreas = areas.filter(a => a.camera_id === selectedCamera);
        cameraAreas.forEach((area, index) => {
          if (area.polygon_coordinates && area.polygon_coordinates.length > 0) {
            ctx.beginPath();
            const firstPoint = area.polygon_coordinates[0];
            ctx.moveTo((firstPoint.x / 100) * canvas.width, (firstPoint.y / 100) * canvas.height);

            area.polygon_coordinates.forEach((point) => {
              ctx.lineTo((point.x / 100) * canvas.width, (point.y / 100) * canvas.height);
            });
            ctx.closePath();

            const colors = ['rgba(255, 0, 0, 0.3)', 'rgba(255, 255, 0, 0.3)', 'rgba(0, 255, 255, 0.3)', 'rgba(255, 0, 255, 0.3)'];
            const strokeColors = ['rgb(255, 0, 0)', 'rgb(255, 255, 0)', 'rgb(0, 255, 255)', 'rgb(255, 0, 255)'];
            ctx.fillStyle = colors[index % colors.length];
            ctx.fill();
            ctx.strokeStyle = strokeColors[index % strokeColors.length];
            ctx.lineWidth = 2;
            ctx.stroke();

            const labelX = (firstPoint.x / 100) * canvas.width;
            const labelY = (firstPoint.y / 100) * canvas.height - 5;

            ctx.fillStyle = strokeColors[index % strokeColors.length];
            ctx.fillRect(labelX, labelY - 15, ctx.measureText(area.area_name).width + 20, 20);
            ctx.fillStyle = 'white';
            ctx.font = '12px Arial';
            ctx.fillText(area.area_name, labelX + 5, labelY - 2);

            ctx.fillStyle = 'red';
            ctx.fillRect(labelX + ctx.measureText(area.area_name).width + 10, labelY - 15, 15, 15);
            ctx.fillStyle = 'white';
            ctx.font = '10px Arial';
            ctx.fillText('x', labelX + ctx.measureText(area.area_name).width + 14, labelY - 5);
          }
        });
      }

      // Draw current drawing points
      if (currentPoints.length > 0) {
        ctx.beginPath();
        ctx.moveTo((currentPoints[0].x / 100) * canvas.width, (currentPoints[0].y / 100) * canvas.height);

        currentPoints.forEach((point) => {
          ctx.lineTo((point.x / 100) * canvas.width, (point.y / 100) * canvas.height);
        });

        if (currentPoints.length > 2) {
          ctx.closePath();
          ctx.fillStyle = 'rgba(0, 255, 0, 0.3)';
          ctx.fill();
        }

        ctx.strokeStyle = 'rgb(0, 255, 0)';
        ctx.lineWidth = 2;
        ctx.stroke();

        currentPoints.forEach((point) => {
          ctx.beginPath();
          ctx.arc((point.x / 100) * canvas.width, (point.y / 100) * canvas.height, 5, 0, 2 * Math.PI);
          ctx.fillStyle = 'rgb(0, 128, 255)';
          ctx.fill();
          ctx.strokeStyle = 'white';
          ctx.lineWidth = 2;
          ctx.stroke();
        });
      }
  }, [areas, currentPoints, showAreas, selectedCamera]);

  // Direct canvas drawing function - called from WebSocket handler, NOT from React state
  const drawCanvasDirect = useCallback((frameSrc: string) => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    // Use the pre-decoded ImageBitmap (decoded off main thread) if available
    const bitmap = latestBitmapRef.current;
    if (bitmap) {
      if (canvas.width !== bitmap.width || canvas.height !== bitmap.height) {
        canvas.width = bitmap.width;
        canvas.height = bitmap.height;
      }
      ctx.drawImage(bitmap, 0, 0);
      drawOverlays(ctx, canvas);
    }
  }, [drawOverlays]);

  useEffect(() => {
    if (videoFrameRef.current) {
      drawCanvasDirect(videoFrameRef.current);
    }
  }, [areas, currentPoints, showAreas, selectedCamera, drawCanvasDirect]);

  const getAreaAuthorizations = (areaId: number) => {
    return authorizations.filter(a => a.area_id === areaId);
  };

  const cameraAreas = areas.filter(a => a.camera_id === selectedCamera);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96">
        <div className="animate-spin w-8 h-8 border-4 border-primary-600 border-t-transparent rounded-full"></div>
      </div>
    );
  }

  return (
    <div className="flex gap-4 h-[calc(100vh-8rem)]">
      {/* Left Sidebar */}
      <div className="w-72 bg-white rounded-lg shadow overflow-y-auto flex-shrink-0">
        <div className="p-4 bg-primary-600 text-white">
          <div className="flex items-center gap-2">
            <MapPin className="w-5 h-5" />
            <span className="font-semibold">Area Restrictions</span>
          </div>
        </div>

        {/* How to Use */}
        <div className="p-4 border-b">
          <h3 className="font-medium text-gray-900 text-sm mb-2">How to Use</h3>
          <ol className="text-xs text-gray-600 space-y-1 list-decimal list-inside">
            <li>Select a camera from the dropdown</li>
            <li>Click "Start Drawing" to begin</li>
            <li>Click on the video to create polygon points</li>
            <li>Click "Finish Area" to complete the polygon</li>
            <li>Enter area name and save</li>
            <li>Manage authorizations for each area</li>
          </ol>
        </div>

        {/* Area Name Input */}
        <div className="p-4 border-b">
          <input
            type="text"
            value={areaName}
            onChange={(e) => setAreaName(e.target.value)}
            placeholder="Enter area name..."
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm text-gray-900"
          />
          <button
            onClick={finishArea}
            disabled={currentPoints.length < 3 || !areaName.trim()}
            className="w-full mt-2 px-4 py-2 bg-green-600 text-white text-sm font-medium rounded-lg hover:bg-green-700 disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2"
          >
            <ShieldCheck className="w-4 h-4" />
            Save Restricted Area
          </button>
        </div>

        {/* Existing Areas */}
        <div className="p-4 border-b">
          <h3 className="font-medium text-gray-900 text-sm mb-2">Areas on this Camera</h3>
          {cameraAreas.length === 0 ? (
            <p className="text-xs text-gray-500">No areas defined</p>
          ) : (
            <div className="space-y-3">
              {cameraAreas.map((area, index) => {
                const areaAuths = getAreaAuthorizations(area.id);
                const authorizedCount = areaAuths.filter(a => a.authorized).length;
                const revokedCount = areaAuths.filter(a => !a.authorized).length;
                const colors = ['border-red-400', 'border-yellow-400', 'border-cyan-400', 'border-purple-400'];
                const bgColors = ['bg-red-50', 'bg-yellow-50', 'bg-cyan-50', 'bg-purple-50'];

                return (
                  <div key={area.id} className={`p-3 rounded-lg border-2 ${colors[index % colors.length]} ${bgColors[index % bgColors.length]}`}>
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-sm font-bold text-gray-900">{area.area_name}</span>
                      <button
                        onClick={() => deleteArea(area.id)}
                        className="p-1 text-red-500 hover:bg-red-100 rounded"
                        title="Delete Area"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                    <div className="flex gap-2 text-xs mb-2">
                      <span className="text-gray-500">{area.polygon_coordinates?.length || 0} points</span>
                      <span className="text-green-600 font-medium">{authorizedCount} authorized</span>
                      <span className="text-red-600 font-medium">{revokedCount} revoked</span>
                    </div>
                    {areaAuths.length > 0 ? (
                      <div className="space-y-1">
                        {areaAuths.map(auth => (
                          <div
                            key={auth.id}
                            className={`flex items-center justify-between p-1.5 rounded ${
                              auth.authorized ? 'bg-green-100' : 'bg-red-100'
                            }`}
                          >
                            <div className="flex items-center gap-1.5">
                              {auth.authorized ? (
                                <ShieldCheck className="w-3.5 h-3.5 text-green-600" />
                              ) : (
                                <ShieldX className="w-3.5 h-3.5 text-red-600" />
                              )}
                              <span className={`text-xs font-medium ${auth.authorized ? 'text-green-800' : 'text-red-800'}`}>
                                {auth.person_name}
                              </span>
                              <span className={`text-xs px-1.5 py-0.5 rounded ${
                                auth.authorized ? 'bg-green-200 text-green-700' : 'bg-red-200 text-red-700'
                              }`}>
                                {auth.authorized ? 'AUTHORIZED' : 'REVOKED'}
                              </span>
                            </div>
                            <div className="flex gap-1">
                              <button
                                onClick={async () => {
                                  try {
                                    await areaAuthAPI.update(auth.id, !auth.authorized);
                                    toast.success(auth.authorized ? 'Access revoked' : 'Access authorized');
                                    const allAuths = await areaAuthAPI.getAll();
                                    setAuthorizations(Array.isArray(allAuths) ? allAuths : []);
                                  } catch (error) {
                                    toast.error('Failed to update');
                                  }
                                }}
                                className={`p-1 rounded text-xs ${
                                  auth.authorized
                                    ? 'bg-red-200 text-red-700 hover:bg-red-300'
                                    : 'bg-green-200 text-green-700 hover:bg-green-300'
                                }`}
                                title={auth.authorized ? 'Revoke access' : 'Authorize access'}
                              >
                                {auth.authorized ? <X className="w-3 h-3" /> : <Check className="w-3 h-3" />}
                              </button>
                              <button
                                onClick={() => deleteAuthorization(auth.id)}
                                className="p-1 rounded bg-gray-200 text-gray-600 hover:bg-gray-300"
                                title="Remove from area"
                              >
                                <Trash2 className="w-3 h-3" />
                              </button>
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="text-xs text-gray-400 italic">No persons assigned to this area</p>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Authorization Controls */}
        <div className="p-4">
          <h3 className="font-medium text-gray-900 text-sm mb-2">Manage Authorization</h3>
          <div className="space-y-2">
            <select
              value={selectedPerson || ''}
              onChange={(e) => setSelectedPerson(Number(e.target.value) || null)}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm text-gray-900"
            >
              <option value="">Select Person</option>
              {persons.map(person => (
                <option key={person.id} value={person.id}>
                  {person.name} ({person.employee_id})
                </option>
              ))}
            </select>

            <select
              value={selectedArea || ''}
              onChange={(e) => setSelectedArea(Number(e.target.value) || null)}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm text-gray-900"
            >
              <option value="">Select Area</option>
              {cameraAreas.map(area => (
                <option key={area.id} value={area.id}>
                  {area.area_name}
                </option>
              ))}
            </select>

            <div className="flex gap-2">
              <button
                onClick={authorizePersonForArea}
                disabled={!selectedPerson || !selectedArea}
                className="flex-1 px-3 py-2 bg-green-600 text-white text-sm font-medium rounded-lg hover:bg-green-700 disabled:opacity-50 flex items-center justify-center gap-1"
              >
                <Check className="w-4 h-4" />
                Authorize
              </button>
              <button
                onClick={revokePersonFromArea}
                disabled={!selectedPerson || !selectedArea}
                className="flex-1 px-3 py-2 bg-red-600 text-white text-sm font-medium rounded-lg hover:bg-red-700 disabled:opacity-50 flex items-center justify-center gap-1"
              >
                <X className="w-4 h-4" />
                Revoke
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Main Content */}
      <div className="flex-1 flex flex-col">
        {/* Header */}
        <div className="bg-white rounded-lg shadow p-4 mb-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-xl font-bold text-gray-900">Restricted Area Management</h2>
              <p className="text-sm text-gray-500">Define and manage restricted areas on camera feeds</p>
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => setActiveTab('drawing')}
                className={`px-4 py-2 text-sm font-medium rounded-lg flex items-center gap-2 ${
                  activeTab === 'drawing' ? 'bg-primary-600 text-white' : 'bg-gray-100 text-gray-700'
                }`}
              >
                <Pencil className="w-4 h-4" />
                Area Drawing
              </button>
              <button
                onClick={() => setActiveTab('restrictions')}
                className={`px-4 py-2 text-sm font-medium rounded-lg flex items-center gap-2 ${
                  activeTab === 'restrictions' ? 'bg-primary-600 text-white' : 'bg-gray-100 text-gray-700'
                }`}
              >
                <ShieldCheck className="w-4 h-4" />
                View Restrictions
              </button>
            </div>
          </div>
        </div>

        {activeTab === 'drawing' ? (
          <>
            {/* Camera Selector */}
            <div className="bg-white rounded-lg shadow p-4 mb-4">
              <select
                value={selectedCamera}
                onChange={(e) => setSelectedCamera(e.target.value)}
                className="w-full px-4 py-2 border border-gray-300 rounded-lg text-gray-900"
              >
                {cameras.map(camera => (
                  <option key={camera.camera_id} value={camera.camera_id}>
                    {camera.camera_name}
                  </option>
                ))}
              </select>
            </div>

            {/* Video Canvas */}
            <div className="flex-1 bg-white rounded-lg shadow overflow-hidden" ref={videoContainerRef}>
              <div className="relative w-full h-full bg-gray-900 flex items-center justify-center">
                {isStreaming ? (
                  <canvas
                    ref={canvasRef}
                    onClick={handleCanvasClick}
                    style={{ maxWidth: '100%', maxHeight: '100%', width: 'auto', height: 'auto' }}
                    className={`${isDrawing ? 'cursor-crosshair' : 'cursor-default'}`}
                  />
                ) : (
                  <div className="flex items-center justify-center h-full text-gray-400">
                    <div className="text-center">
                      <MapPin className="w-12 h-12 mx-auto mb-2" />
                      <p>Connecting to camera...</p>
                    </div>
                  </div>
                )}
              </div>
            </div>

            {/* Detection Info - shown on video overlay by backend */}

            {/* Drawing Controls */}
            <div className="bg-white rounded-lg shadow p-4 mt-4 flex items-center gap-4">
              <button
                onClick={startDrawing}
                disabled={isDrawing}
                className="px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-lg hover:bg-blue-700 disabled:opacity-50 flex items-center gap-2"
              >
                <Pencil className="w-4 h-4" />
                Start Drawing
              </button>
              <button
                onClick={finishArea}
                disabled={currentPoints.length < 3 || !areaName.trim()}
                className="px-4 py-2 bg-green-600 text-white text-sm font-medium rounded-lg hover:bg-green-700 disabled:opacity-50 flex items-center gap-2"
              >
                <Check className="w-4 h-4" />
                Finish Area
              </button>
              <button
                onClick={clearDrawing}
                disabled={currentPoints.length === 0}
                className="px-4 py-2 bg-red-600 text-white text-sm font-medium rounded-lg hover:bg-red-700 disabled:opacity-50 flex items-center gap-2"
              >
                <Trash2 className="w-4 h-4" />
                Clear Drawing
              </button>
              <button
                onClick={() => setShowAreas(!showAreas)}
                className={`px-4 py-2 text-sm font-medium rounded-lg flex items-center gap-2 ${
                  showAreas ? 'bg-primary-600 text-white' : 'bg-gray-200 text-gray-700'
                }`}
              >
                {showAreas ? <Eye className="w-4 h-4" /> : <EyeOff className="w-4 h-4" />}
                Toggle Areas
              </button>

              <div className="ml-auto flex items-center gap-2 text-sm">
                <span className="text-gray-500">
                  {isDrawing ? `Drawing: ${currentPoints.length} points` : 'Ready to draw'}
                </span>
                <span className={`w-3 h-3 rounded-full ${isStreaming ? 'bg-green-500' : 'bg-red-500'}`}></span>
              </div>
            </div>
          </>
        ) : (
          /* Restrictions View */
          <div className="flex-1 bg-white rounded-lg shadow p-6 overflow-y-auto">
            <h3 className="text-lg font-semibold text-gray-900 mb-4">All Area Authorizations</h3>

            {cameras.map(camera => {
              const cameraSpecificAreas = areas.filter(a => a.camera_id === camera.camera_id);
              if (cameraSpecificAreas.length === 0) return null;

              return (
                <div key={camera.camera_id} className="mb-6">
                  <h4 className="font-medium text-gray-700 mb-3 flex items-center gap-2 pb-2 border-b">
                    <MapPin className="w-5 h-5 text-primary-600" />
                    {camera.camera_name}
                  </h4>
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                    {cameraSpecificAreas.map(area => {
                      const areaAuths = authorizations.filter(a => a.area_id === area.id);
                      const authorizedCount = areaAuths.filter(a => a.authorized).length;
                      const revokedCount = areaAuths.filter(a => !a.authorized).length;

                      return (
                        <div key={area.id} className="border-2 rounded-lg p-4 bg-gray-50">
                          <div className="flex items-center justify-between mb-2">
                            <span className="font-bold text-gray-900">{area.area_name}</span>
                            <button
                              onClick={() => deleteArea(area.id)}
                              className="p-1 text-red-500 hover:bg-red-100 rounded"
                              title="Delete Area"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          </div>

                          <div className="flex gap-3 text-xs mb-3">
                            <span className="px-2 py-1 bg-green-100 text-green-700 rounded font-medium">
                              {authorizedCount} Authorized
                            </span>
                            <span className="px-2 py-1 bg-red-100 text-red-700 rounded font-medium">
                              {revokedCount} Revoked
                            </span>
                          </div>

                          {areaAuths.length === 0 ? (
                            <p className="text-sm text-gray-400 italic">No persons assigned</p>
                          ) : (
                            <div className="space-y-2">
                              {areaAuths.map(auth => (
                                <div
                                  key={auth.id}
                                  className={`flex items-center justify-between p-2 rounded-lg border ${
                                    auth.authorized
                                      ? 'bg-green-50 border-green-200'
                                      : 'bg-red-50 border-red-200'
                                  }`}
                                >
                                  <div className="flex items-center gap-2">
                                    {auth.authorized ? (
                                      <ShieldCheck className="w-5 h-5 text-green-600" />
                                    ) : (
                                      <ShieldX className="w-5 h-5 text-red-600" />
                                    )}
                                    <div>
                                      <span className={`text-sm font-medium ${auth.authorized ? 'text-green-800' : 'text-red-800'}`}>
                                        {auth.person_name}
                                      </span>
                                      <span className={`ml-2 text-xs px-2 py-0.5 rounded ${
                                        auth.authorized
                                          ? 'bg-green-200 text-green-700'
                                          : 'bg-red-200 text-red-700'
                                      }`}>
                                        {auth.authorized ? 'AUTHORIZED' : 'REVOKED'}
                                      </span>
                                    </div>
                                  </div>
                                  <div className="flex gap-1">
                                    <button
                                      onClick={async () => {
                                        try {
                                          await areaAuthAPI.update(auth.id, !auth.authorized);
                                          toast.success(auth.authorized ? 'Access revoked' : 'Access authorized');
                                          const allAuths = await areaAuthAPI.getAll();
                                          setAuthorizations(Array.isArray(allAuths) ? allAuths : []);
                                        } catch (error) {
                                          toast.error('Failed to update');
                                        }
                                      }}
                                      className={`p-1.5 rounded ${
                                        auth.authorized
                                          ? 'bg-red-200 text-red-700 hover:bg-red-300'
                                          : 'bg-green-200 text-green-700 hover:bg-green-300'
                                      }`}
                                      title={auth.authorized ? 'Click to Revoke' : 'Click to Authorize'}
                                    >
                                      {auth.authorized ? <X className="w-4 h-4" /> : <Check className="w-4 h-4" />}
                                    </button>
                                    <button
                                      onClick={() => deleteAuthorization(auth.id)}
                                      className="p-1.5 rounded bg-gray-200 text-gray-600 hover:bg-gray-300"
                                      title="Remove from area"
                                    >
                                      <Trash2 className="w-4 h-4" />
                                    </button>
                                  </div>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
