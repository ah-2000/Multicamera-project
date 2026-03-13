'use client';

import { useEffect, useState } from 'react';
import { cameraAuthAPI, personsAPI, camerasAPI } from '@/lib/api';
import type { CameraAuthorization, Person, Camera } from '@/types';
import { ShieldCheck, Plus, Trash2, Check, X, RefreshCw } from 'lucide-react';
import toast from 'react-hot-toast';

export default function AuthorizationsPage() {
  const [cameraAuths, setCameraAuths] = useState<CameraAuthorization[]>([]);
  const [persons, setPersons] = useState<Person[]>([]);
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [loading, setLoading] = useState(true);
  const [showAddModal, setShowAddModal] = useState(false);

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const [cameraAuthsData, personsData, camerasData] = await Promise.all([
        cameraAuthAPI.getAll(),
        personsAPI.getAll(),
        camerasAPI.getAll(),
      ]);
      setCameraAuths(Array.isArray(cameraAuthsData) ? cameraAuthsData : []);
      setPersons(Array.isArray(personsData) ? personsData : []);
      setCameras(Array.isArray(camerasData) ? camerasData : []);
    } catch (error) {
      toast.error('Failed to fetch data');
      console.error(error);
      setCameraAuths([]);
      setPersons([]);
      setCameras([]);
    } finally {
      setLoading(false);
    }
  };

  const handleToggleCameraAuth = async (id: number, currentStatus: boolean) => {
    try {
      await cameraAuthAPI.update(id, !currentStatus);
      toast.success('Authorization updated');
      fetchData();
    } catch (error) {
      toast.error('Failed to update authorization');
    }
  };

  const handleDeleteCameraAuth = async (id: number) => {
    if (!confirm('Are you sure you want to delete this authorization?')) return;

    try {
      await cameraAuthAPI.delete(id);
      toast.success('Authorization deleted');
      fetchData();
    } catch (error) {
      toast.error('Failed to delete authorization');
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">Camera Authorization Management</h2>
          <p className="mt-1 text-sm text-gray-600">
            Manage which persons are authorized to access specific cameras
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
            Add Authorization
          </button>
        </div>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-white rounded-lg shadow p-4">
          <div className="text-sm text-gray-500">Total Authorizations</div>
          <div className="mt-1 text-2xl font-semibold text-gray-900">{cameraAuths.length}</div>
        </div>
        <div className="bg-white rounded-lg shadow p-4">
          <div className="text-sm text-gray-500">Authorized</div>
          <div className="mt-1 text-2xl font-semibold text-green-600">
            {cameraAuths.filter(a => a.authorized).length}
          </div>
        </div>
        <div className="bg-white rounded-lg shadow p-4">
          <div className="text-sm text-gray-500">Denied</div>
          <div className="mt-1 text-2xl font-semibold text-red-600">
            {cameraAuths.filter(a => !a.authorized).length}
          </div>
        </div>
      </div>

      {/* Content */}
      {loading ? (
        <div className="text-center py-12">
          <div className="animate-spin w-8 h-8 border-4 border-primary-600 border-t-transparent rounded-full mx-auto"></div>
        </div>
      ) : (
        <CameraAuthorizationsList
          authorizations={cameraAuths}
          onToggle={handleToggleCameraAuth}
          onDelete={handleDeleteCameraAuth}
        />
      )}

      {/* Add Modal */}
      {showAddModal && (
        <AddAuthorizationModal
          persons={persons}
          cameras={cameras}
          existingAuths={cameraAuths}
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

function CameraAuthorizationsList({
  authorizations,
  onToggle,
  onDelete,
}: {
  authorizations: CameraAuthorization[];
  onToggle: (id: number, current: boolean) => void;
  onDelete: (id: number) => void;
}) {
  if (authorizations.length === 0) {
    return (
      <div className="text-center py-12 bg-white rounded-lg shadow">
        <ShieldCheck className="w-12 h-12 mx-auto text-gray-400" />
        <h3 className="mt-4 text-lg font-medium text-gray-900">No camera authorizations</h3>
        <p className="mt-2 text-sm text-gray-500">
          Add authorization rules to control which persons can access specific cameras.
          <br />
          Persons without authorization will be marked as &quot;Unauthorized&quot; when detected.
        </p>
      </div>
    );
  }

  return (
    <div className="bg-white rounded-lg shadow overflow-hidden">
      <table className="min-w-full divide-y divide-gray-200">
        <thead className="bg-gray-50">
          <tr>
            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
              Person
            </th>
            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
              Camera
            </th>
            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
              Status
            </th>
            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
              Created
            </th>
            <th className="px-6 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">
              Actions
            </th>
          </tr>
        </thead>
        <tbody className="bg-white divide-y divide-gray-200">
          {authorizations.map((auth) => (
            <tr key={auth.id} className="hover:bg-gray-50">
              <td className="px-6 py-4 whitespace-nowrap">
                <div className="text-sm font-medium text-gray-900">{auth.person_name}</div>
                <div className="text-xs text-gray-500">ID: {auth.person_id}</div>
              </td>
              <td className="px-6 py-4 whitespace-nowrap">
                <div className="text-sm text-gray-900">{auth.camera_name || auth.camera_id}</div>
                <div className="text-xs text-gray-500">{auth.camera_id}</div>
              </td>
              <td className="px-6 py-4 whitespace-nowrap">
                <button
                  onClick={() => onToggle(auth.id, auth.authorized)}
                  className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${
                    auth.authorized
                      ? 'bg-green-100 text-green-800 hover:bg-green-200'
                      : 'bg-red-100 text-red-800 hover:bg-red-200'
                  }`}
                >
                  {auth.authorized ? (
                    <>
                      <Check className="w-3 h-3 mr-1" /> Authorized
                    </>
                  ) : (
                    <>
                      <X className="w-3 h-3 mr-1" /> Denied
                    </>
                  )}
                </button>
              </td>
              <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">
                {auth.created_at ? new Date(auth.created_at).toLocaleDateString() : '-'}
              </td>
              <td className="px-6 py-4 whitespace-nowrap text-right text-sm font-medium">
                <button
                  onClick={() => onDelete(auth.id)}
                  className="text-red-600 hover:text-red-900"
                  title="Delete"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function AddAuthorizationModal({
  persons,
  cameras,
  existingAuths,
  onClose,
  onSuccess,
}: {
  persons: Person[];
  cameras: Camera[];
  existingAuths: CameraAuthorization[];
  onClose: () => void;
  onSuccess: () => void;
}) {
  const [personId, setPersonId] = useState<number>(persons[0]?.id || 0);
  const [cameraId, setCameraId] = useState<string>(cameras[0]?.camera_id || '');
  const [authorizedStatus, setAuthorizedStatus] = useState<string>('true');
  const [loading, setLoading] = useState(false);

  // Check if this person-camera combination already exists
  const existingAuth = existingAuths.find(
    auth => auth.person_id === personId && auth.camera_id === cameraId
  );

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (!personId) {
      toast.error('Please select a person');
      return;
    }

    if (!cameraId) {
      toast.error('Please select a camera');
      return;
    }

    try {
      setLoading(true);

      await cameraAuthAPI.create({
        person_id: personId,
        camera_id: cameraId,
        authorized: authorizedStatus === 'true',
      });

      toast.success(existingAuth ? 'Authorization updated successfully' : 'Authorization created successfully');
      onSuccess();
    } catch (error: any) {
      toast.error(error.response?.data?.detail || 'Failed to create authorization');
      console.error(error);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black bg-opacity-50">
      <div className="bg-white rounded-lg shadow-xl w-full max-w-md">
        <div className="px-6 py-4 border-b border-gray-200">
          <h3 className="text-lg font-semibold text-gray-900">
            Add Camera Authorization
          </h3>
          <p className="mt-1 text-sm text-gray-500">
            Grant or deny camera access for a person
          </p>
        </div>
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          <div>
            <label className="block text-sm font-medium text-gray-700">Person *</label>
            {persons.length === 0 ? (
              <p className="mt-1 text-sm text-red-600">
                No persons found. Please add persons first in the Persons section.
              </p>
            ) : (
              <select
                required
                value={personId}
                onChange={(e) => setPersonId(parseInt(e.target.value) || 0)}
                className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-primary-500 focus:border-primary-500 text-gray-900"
              >
                <option value="">Select a person...</option>
                {persons.map((person) => (
                  <option key={person.id} value={person.id}>
                    {person.name} {person.employee_id ? `(ID: ${person.employee_id})` : ''}
                  </option>
                ))}
              </select>
            )}
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700">Camera *</label>
            {cameras.length === 0 ? (
              <p className="mt-1 text-sm text-red-600">
                No cameras found. Please add cameras first in the Cameras section.
              </p>
            ) : (
              <select
                required
                value={cameraId}
                onChange={(e) => setCameraId(e.target.value)}
                className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-primary-500 focus:border-primary-500 text-gray-900"
              >
                <option value="">Select a camera...</option>
                {cameras.map((camera) => (
                  <option key={camera.camera_id} value={camera.camera_id}>
                    {camera.camera_name} ({camera.camera_id})
                  </option>
                ))}
              </select>
            )}
          </div>

          {existingAuth && (
            <div className="p-3 bg-yellow-50 border border-yellow-200 rounded-lg">
              <p className="text-sm text-yellow-800">
                This person-camera combination already exists. Submitting will update the existing authorization.
              </p>
            </div>
          )}

          <div>
            <label className="block text-sm font-medium text-gray-700">Authorization Status *</label>
            <select
              value={authorizedStatus}
              onChange={(e) => setAuthorizedStatus(e.target.value)}
              className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-primary-500 focus:border-primary-500 text-gray-900"
            >
              <option value="true">Authorized (Green box when detected)</option>
              <option value="false">Denied (Red box when detected)</option>
            </select>
            <p className="mt-1 text-xs text-gray-500">
              Authorized persons will show a green bounding box. Denied persons will show red.
            </p>
          </div>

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
              disabled={loading || persons.length === 0 || cameras.length === 0}
              className="flex-1 px-4 py-2 text-sm font-medium text-white bg-primary-600 rounded-lg hover:bg-primary-700 disabled:opacity-50"
            >
              {loading ? 'Saving...' : existingAuth ? 'Update Authorization' : 'Create Authorization'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
