'use client';

import { useEffect, useState } from 'react';
import { scheduleAPI, personsAPI, camerasAPI, areasAPI } from '@/lib/api';
import type { AuthorizationSchedule, Person, Camera, RestrictedArea } from '@/types';
import { Clock, Plus, Trash2, RefreshCw, ToggleLeft, ToggleRight } from 'lucide-react';
import toast from 'react-hot-toast';

export default function SchedulesPage() {
  const [schedules, setSchedules] = useState<AuthorizationSchedule[]>([]);
  const [persons, setPersons] = useState<Person[]>([]);
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [areas, setAreas] = useState<RestrictedArea[]>([]);
  const [loading, setLoading] = useState(true);
  const [showAddModal, setShowAddModal] = useState(false);

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const [schedulesData, personsData, camerasData, areasData] = await Promise.all([
        scheduleAPI.getAll(),
        personsAPI.getAll(),
        camerasAPI.getAll(),
        areasAPI.getAll(),
      ]);
      setSchedules(Array.isArray(schedulesData) ? schedulesData : []);
      setPersons(Array.isArray(personsData) ? personsData : []);
      setCameras(Array.isArray(camerasData) ? camerasData : []);
      setAreas(Array.isArray(areasData) ? areasData : []);
    } catch (error) {
      toast.error('Failed to fetch data');
      console.error(error);
    } finally {
      setLoading(false);
    }
  };

  const handleToggleActive = async (schedule: AuthorizationSchedule) => {
    try {
      await scheduleAPI.update(schedule.id, { is_active: !schedule.is_active });
      toast.success(schedule.is_active ? 'Schedule disabled' : 'Schedule enabled');
      fetchData();
    } catch (error) {
      toast.error('Failed to update schedule');
    }
  };

  const handleDelete = async (id: number) => {
    if (!confirm('Are you sure you want to delete this schedule?')) return;
    try {
      await scheduleAPI.delete(id);
      toast.success('Schedule deleted');
      fetchData();
    } catch (error) {
      toast.error('Failed to delete schedule');
    }
  };

  const getCameraName = (cameraId: string | null | undefined) => {
    if (!cameraId) return 'All Cameras';
    const camera = cameras.find((c) => c.camera_id === cameraId);
    return camera ? camera.camera_name : cameraId;
  };

  const isWithinSchedule = (startTime: string, endTime: string): boolean => {
    const now = new Date();
    const nowMinutes = now.getHours() * 60 + now.getMinutes();
    const [sh, sm] = startTime.split(':').map(Number);
    const [eh, em] = endTime.split(':').map(Number);
    const start = sh * 60 + sm;
    const end = eh * 60 + em;
    if (start <= end) {
      return nowMinutes >= start && nowMinutes < end;
    }
    // Overnight
    return nowMinutes >= start || nowMinutes < end;
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">Time-Based Authorization Schedules</h2>
          <p className="mt-1 text-sm text-gray-600">
            Define daily time windows during which a person is authorized. Outside this window the
            person is treated as unauthorized.
          </p>
        </div>
        <div className="flex gap-3">
          <button
            onClick={fetchData}
            className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50"
          >
            <RefreshCw className="w-4 h-4 inline mr-2" />
            Refresh
          </button>
          <button
            onClick={() => setShowAddModal(true)}
            className="px-4 py-2 text-sm font-medium text-white bg-primary-600 rounded-lg hover:bg-primary-700"
          >
            <Plus className="w-4 h-4 inline mr-2" />
            Add Schedule
          </button>
        </div>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-white rounded-lg shadow p-4">
          <div className="text-sm text-gray-500">Total Schedules</div>
          <div className="mt-1 text-2xl font-semibold text-gray-900">{schedules.length}</div>
        </div>
        <div className="bg-white rounded-lg shadow p-4">
          <div className="text-sm text-gray-500">Active Now</div>
          <div className="mt-1 text-2xl font-semibold text-green-600">
            {schedules.filter((s) => s.is_active && isWithinSchedule(s.start_time, s.end_time)).length}
          </div>
        </div>
        <div className="bg-white rounded-lg shadow p-4">
          <div className="text-sm text-gray-500">Disabled</div>
          <div className="mt-1 text-2xl font-semibold text-gray-400">
            {schedules.filter((s) => !s.is_active).length}
          </div>
        </div>
      </div>

      {/* Content */}
      {loading ? (
        <div className="text-center py-12">
          <div className="animate-spin w-8 h-8 border-4 border-primary-600 border-t-transparent rounded-full mx-auto"></div>
        </div>
      ) : schedules.length === 0 ? (
        <div className="text-center py-12 bg-white rounded-lg shadow">
          <Clock className="w-12 h-12 mx-auto text-gray-400" />
          <h3 className="mt-4 text-lg font-medium text-gray-900">No schedules yet</h3>
          <p className="mt-2 text-sm text-gray-500">
            Add a schedule to control when a person is authorized on a camera or area.
            <br />
            Schedules repeat daily until manually changed or deleted.
          </p>
        </div>
      ) : (
        <div className="bg-white rounded-lg shadow overflow-hidden">
          <table className="min-w-full divide-y divide-gray-200">
            <thead className="bg-gray-50">
              <tr>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Person
                </th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Camera / Area
                </th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Time Window
                </th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Status
                </th>
                <th className="px-6 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody className="bg-white divide-y divide-gray-200">
              {schedules.map((s) => {
                const currentlyInWindow = s.is_active && isWithinSchedule(s.start_time, s.end_time);
                return (
                  <tr key={s.id} className="hover:bg-gray-50">
                    <td className="px-6 py-4 whitespace-nowrap">
                      <div className="text-sm font-medium text-gray-900">{s.person_name || `Person #${s.person_id}`}</div>
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap">
                      <div className="text-sm text-gray-900">{getCameraName(s.camera_id)}</div>
                      {s.area_name && (
                        <div className="text-xs text-gray-500">Area: {s.area_name}</div>
                      )}
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap">
                      <div className="text-sm font-mono text-gray-900">
                        {s.start_time} – {s.end_time}
                      </div>
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap">
                      {!s.is_active ? (
                        <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-gray-100 text-gray-600">
                          Disabled
                        </span>
                      ) : currentlyInWindow ? (
                        <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-green-100 text-green-800">
                          Authorized Now
                        </span>
                      ) : (
                        <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-red-100 text-red-800">
                          Unauthorized Now
                        </span>
                      )}
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap text-right text-sm font-medium space-x-2">
                      <button
                        onClick={() => handleToggleActive(s)}
                        className={`inline-flex items-center ${s.is_active ? 'text-green-600 hover:text-green-900' : 'text-gray-400 hover:text-gray-600'}`}
                        title={s.is_active ? 'Disable schedule' : 'Enable schedule'}
                      >
                        {s.is_active ? <ToggleRight className="w-5 h-5" /> : <ToggleLeft className="w-5 h-5" />}
                      </button>
                      <button
                        onClick={() => handleDelete(s.id)}
                        className="text-red-600 hover:text-red-900"
                        title="Delete"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* Add Modal */}
      {showAddModal && (
        <AddScheduleModal
          persons={persons}
          cameras={cameras}
          areas={areas}
          onClose={() => setShowAddModal(false)}
          onSuccess={() => {
            setShowAddModal(false);
            fetchData();
          }}
        />
      )}
    </div>
  );
}

function AddScheduleModal({
  persons,
  cameras,
  areas,
  onClose,
  onSuccess,
}: {
  persons: Person[];
  cameras: Camera[];
  areas: RestrictedArea[];
  onClose: () => void;
  onSuccess: () => void;
}) {
  const [personId, setPersonId] = useState<number>(0);
  const [cameraId, setCameraId] = useState<string>('');
  const [areaId, setAreaId] = useState<number>(0);
  const [startTime, setStartTime] = useState('09:00');
  const [endTime, setEndTime] = useState('17:00');
  const [saving, setSaving] = useState(false);

  // Filter areas by selected camera
  const filteredAreas = cameraId
    ? areas.filter((a) => a.camera_id === cameraId)
    : areas;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!personId) {
      toast.error('Please select a person');
      return;
    }
    if (!startTime || !endTime) {
      toast.error('Please set both start and end times');
      return;
    }

    try {
      setSaving(true);
      await scheduleAPI.create({
        person_id: personId,
        camera_id: cameraId || null,
        area_id: areaId || null,
        start_time: startTime,
        end_time: endTime,
      });
      toast.success('Schedule created');
      onSuccess();
    } catch (error: any) {
      toast.error(error.response?.data?.detail || 'Failed to create schedule');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black bg-opacity-50">
      <div className="bg-white rounded-lg shadow-xl w-full max-w-md">
        <div className="px-6 py-4 border-b border-gray-200">
          <h3 className="text-lg font-semibold text-gray-900">Add Authorization Schedule</h3>
          <p className="mt-1 text-sm text-gray-500">
            The person will be authorized only during the specified daily time window.
          </p>
        </div>
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          {/* Person */}
          <div>
            <label className="block text-sm font-medium text-gray-700">Person *</label>
            {persons.length === 0 ? (
              <p className="mt-1 text-sm text-red-600">No persons found. Add persons first.</p>
            ) : (
              <select
                required
                value={personId}
                onChange={(e) => setPersonId(parseInt(e.target.value) || 0)}
                className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-primary-500 focus:border-primary-500 text-gray-900"
              >
                <option value={0}>Select a person…</option>
                {persons.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} {p.employee_id ? `(${p.employee_id})` : ''}
                  </option>
                ))}
              </select>
            )}
          </div>

          {/* Camera (optional) */}
          <div>
            <label className="block text-sm font-medium text-gray-700">Camera (optional)</label>
            <select
              value={cameraId}
              onChange={(e) => {
                setCameraId(e.target.value);
                setAreaId(0); // reset area when camera changes
              }}
              className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-primary-500 focus:border-primary-500 text-gray-900"
            >
              <option value="">All cameras</option>
              {cameras.map((c) => (
                <option key={c.camera_id} value={c.camera_id}>
                  {c.camera_name} ({c.camera_id})
                </option>
              ))}
            </select>
            <p className="mt-1 text-xs text-gray-500">
              Leave blank to apply to all cameras.
            </p>
          </div>

          {/* Area (optional) */}
          <div>
            <label className="block text-sm font-medium text-gray-700">Area / Zone (optional)</label>
            <select
              value={areaId}
              onChange={(e) => setAreaId(parseInt(e.target.value) || 0)}
              className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-primary-500 focus:border-primary-500 text-gray-900"
            >
              <option value={0}>No specific area</option>
              {filteredAreas.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.area_name} ({a.camera_id})
                </option>
              ))}
            </select>
            <p className="mt-1 text-xs text-gray-500">
              Works even without areas — the schedule controls camera-level authorization.
            </p>
          </div>

          {/* Time Window */}
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-700">Start Time *</label>
              <input
                type="time"
                required
                value={startTime}
                onChange={(e) => setStartTime(e.target.value)}
                className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-primary-500 focus:border-primary-500 text-gray-900"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700">End Time *</label>
              <input
                type="time"
                required
                value={endTime}
                onChange={(e) => setEndTime(e.target.value)}
                className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-primary-500 focus:border-primary-500 text-gray-900"
              />
            </div>
          </div>
          <p className="text-xs text-gray-500">
            Person is <span className="text-green-600 font-medium">authorized</span> during this
            window and <span className="text-red-600 font-medium">unauthorized</span> outside it.
            Supports overnight ranges (e.g. 22:00 – 06:00). Repeats daily.
          </p>

          {/* Buttons */}
          <div className="flex gap-3 pt-4">
            <button
              type="button"
              onClick={onClose}
              className="flex-1 px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving || persons.length === 0}
              className="flex-1 px-4 py-2 text-sm font-medium text-white bg-primary-600 rounded-lg hover:bg-primary-700 disabled:opacity-50"
            >
              {saving ? 'Saving…' : 'Create Schedule'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
