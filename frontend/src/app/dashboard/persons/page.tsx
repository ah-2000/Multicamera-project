'use client';

import { useEffect, useState } from 'react';
import { personsAPI } from '@/lib/api';
import type { Person } from '@/types';
import { Plus, Edit, Trash2, Users as UsersIcon, Upload, Video, X } from 'lucide-react';
import toast from 'react-hot-toast';

export default function PersonsPage() {
  const [persons, setPersons] = useState<Person[]>([]);
  const [loading, setLoading] = useState(true);
  const [showAddModal, setShowAddModal] = useState(false);
  const [selectedPerson, setSelectedPerson] = useState<Person | null>(null);

  useEffect(() => {
    fetchPersons();
  }, []);

  const fetchPersons = async () => {
    try {
      setLoading(true);
      const data = await personsAPI.getAll();
      setPersons(Array.isArray(data) ? data : []);
    } catch (error) {
      toast.error('Failed to fetch persons');
      console.error(error);
      setPersons([]);
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (id: number) => {
    if (!confirm('Are you sure you want to delete this person?')) return;

    try {
      await personsAPI.delete(id);
      toast.success('Person deleted successfully');
      fetchPersons();
    } catch (error) {
      toast.error('Failed to delete person');
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">Persons Management</h2>
          <p className="mt-1 text-sm text-gray-600">
            Manage registered persons and their face data
          </p>
        </div>
        <button
          onClick={() => setShowAddModal(true)}
          className="px-4 py-2 text-sm font-medium text-white bg-primary-600 rounded-lg hover:bg-primary-700"
        >
          <Plus className="w-4 h-4 inline mr-2" />
          Add Person
        </button>
      </div>

      {/* Persons Table */}
      {loading ? (
        <div className="text-center py-12">
          <div className="animate-spin w-8 h-8 border-4 border-primary-600 border-t-transparent rounded-full mx-auto"></div>
        </div>
      ) : persons.length === 0 ? (
        <div className="text-center py-12 bg-white rounded-lg shadow">
          <UsersIcon className="w-12 h-12 mx-auto text-gray-400" />
          <h3 className="mt-4 text-lg font-medium text-gray-900">No persons registered</h3>
          <p className="mt-2 text-sm text-gray-500">Get started by adding your first person</p>
          <button
            onClick={() => setShowAddModal(true)}
            className="mt-4 px-4 py-2 text-sm font-medium text-white bg-primary-600 rounded-lg hover:bg-primary-700"
          >
            Add Person
          </button>
        </div>
      ) : (
        <div className="bg-white rounded-lg shadow overflow-hidden">
          <table className="min-w-full divide-y divide-gray-200">
            <thead className="bg-gray-50">
              <tr>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Name
                </th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Employee ID
                </th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Identifier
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
              {persons.map((person) => (
                <tr key={person.id} className="hover:bg-gray-50">
                  <td className="px-6 py-4 whitespace-nowrap">
                    <div className="flex items-center">
                      <div className="flex-shrink-0 h-10 w-10 bg-primary-100 rounded-full flex items-center justify-center">
                        <span className="text-primary-700 font-semibold">
                          {person.name.charAt(0).toUpperCase()}
                        </span>
                      </div>
                      <div className="ml-4">
                        <div className="text-sm font-medium text-gray-900">{person.name}</div>
                        <div className="text-xs text-gray-500">ID: {person.id}</div>
                      </div>
                    </div>
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap">
                    <div className="text-sm text-gray-900">{person.employee_id || '-'}</div>
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap">
                    <div className="text-sm text-gray-900">{person.person_identifier || '-'}</div>
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap">
                    <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-green-100 text-green-800">
                      Active
                    </span>
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">
                    {person.created_at ? new Date(person.created_at).toLocaleDateString() : '-'}
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap text-right text-sm font-medium">
                    <button
                      onClick={() => setSelectedPerson(person)}
                      className="text-primary-600 hover:text-primary-900 mr-3"
                      title="Edit"
                    >
                      <Edit className="w-4 h-4" />
                    </button>
                    <button
                      onClick={() => handleDelete(person.id)}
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
      )}

      {/* Add/Edit Modal */}
      {(showAddModal || selectedPerson) && (
        <PersonModal
          person={selectedPerson}
          onClose={() => {
            setShowAddModal(false);
            setSelectedPerson(null);
          }}
          onSuccess={() => {
            setShowAddModal(false);
            setSelectedPerson(null);
            fetchPersons();
          }}
        />
      )}
    </div>
  );
}

function PersonModal({
  person,
  onClose,
  onSuccess,
}: {
  person?: Person | null;
  onClose: () => void;
  onSuccess: () => void;
}) {
  const [formData, setFormData] = useState({
    name: person?.name || '',
    employee_id: person?.employee_id || '',
  });
  const [uploadMode, setUploadMode] = useState<'images' | 'video'>('images');
  const [imageFiles, setImageFiles] = useState<File[]>([]);
  const [imagePreviews, setImagePreviews] = useState<string[]>([]);
  const [videoFile, setVideoFile] = useState<File | null>(null);
  const [videoPreview, setVideoPreview] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const switchMode = (mode: 'images' | 'video') => {
    if (mode === uploadMode) return;
    // Clear the other mode's data
    if (mode === 'images') {
      if (videoPreview) URL.revokeObjectURL(videoPreview);
      setVideoFile(null);
      setVideoPreview(null);
    } else {
      setImageFiles([]);
      setImagePreviews([]);
    }
    setUploadMode(mode);
  };

  const handleImageChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    if (files.length > 0) {
      setImageFiles(files);

      const previews: string[] = [];
      files.forEach((file) => {
        const reader = new FileReader();
        reader.onloadend = () => {
          previews.push(reader.result as string);
          if (previews.length === files.length) {
            setImagePreviews(previews);
          }
        };
        reader.readAsDataURL(file);
      });
    }
  };

  const handleVideoChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      setVideoFile(file);
      setVideoPreview(URL.createObjectURL(file));
    }
  };

  const removeVideo = () => {
    if (videoPreview) URL.revokeObjectURL(videoPreview);
    setVideoFile(null);
    setVideoPreview(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    const hasFiles = imageFiles.length > 0 || videoFile !== null;

    if (!person && !hasFiles) {
      toast.error(uploadMode === 'images' ? 'Please select at least one image' : 'Please select a video');
      return;
    }

    try {
      setLoading(true);

      const filesToSend: File[] = uploadMode === 'images' ? imageFiles : videoFile ? [videoFile] : [];

      if (person) {
        await personsAPI.update(person.id, formData);
        if (filesToSend.length > 0) {
          await personsAPI.updateImage(person.id, filesToSend);
        }
        toast.success('Person updated successfully');
      } else {
        await personsAPI.create({
          ...formData,
          files: filesToSend,
        });
        toast.success('Person added successfully');
      }

      onSuccess();
    } catch (error: any) {
      toast.error(error.response?.data?.detail || 'Operation failed');
      console.error(error);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center p-4 z-50">
      <div className="bg-white rounded-lg max-w-2xl w-full max-h-[90vh] overflow-y-auto">
        <div className="p-6 border-b border-gray-200">
          <h2 className="text-xl font-semibold text-gray-900">
            {person ? 'Edit Person' : 'Add New Person'}
          </h2>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          <div>
            <label className="block text-sm font-medium text-gray-700">Name *</label>
            <input
              type="text"
              required
              value={formData.name}
              onChange={(e) => setFormData({ ...formData, name: e.target.value })}
              className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-primary-500 focus:border-primary-500 text-gray-900"
              placeholder="John Doe"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700">Employee ID *</label>
            <input
              type="text"
              required
              value={formData.employee_id}
              onChange={(e) => setFormData({ ...formData, employee_id: e.target.value })}
              className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-primary-500 focus:border-primary-500 text-gray-900"
              placeholder="EMP001"
            />
          </div>

          {/* Upload Mode Toggle */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              Face Data {!person && '*'}
            </label>
            <div className="flex rounded-lg border border-gray-300 overflow-hidden mb-3">
              <button
                type="button"
                onClick={() => switchMode('images')}
                className={`flex-1 flex items-center justify-center gap-2 px-4 py-2.5 text-sm font-medium transition-colors ${
                  uploadMode === 'images'
                    ? 'bg-primary-600 text-white'
                    : 'bg-white text-gray-600 hover:bg-gray-50'
                }`}
              >
                <Upload className="w-4 h-4" />
                Upload Photos
              </button>
              <button
                type="button"
                onClick={() => switchMode('video')}
                className={`flex-1 flex items-center justify-center gap-2 px-4 py-2.5 text-sm font-medium transition-colors ${
                  uploadMode === 'video'
                    ? 'bg-blue-600 text-white'
                    : 'bg-white text-gray-600 hover:bg-gray-50'
                }`}
              >
                <Video className="w-4 h-4" />
                Upload Video
              </button>
            </div>

            {/* Images Upload */}
            {uploadMode === 'images' && (
              <div className="space-y-3">
                {imagePreviews.length > 0 && (
                  <div className="grid grid-cols-3 gap-2">
                    {imagePreviews.map((preview, idx) => (
                      <img
                        key={idx}
                        src={preview}
                        alt={`Preview ${idx + 1}`}
                        className="w-full h-24 object-cover rounded-lg border border-gray-300"
                      />
                    ))}
                  </div>
                )}
                <label className="flex-1 cursor-pointer">
                  <div className="px-4 py-4 border-2 border-dashed border-gray-300 rounded-lg hover:border-primary-500 text-center">
                    <Upload className="w-6 h-6 mx-auto text-gray-400" />
                    <span className="mt-2 block text-sm text-gray-600">
                      {imageFiles.length > 0 ? `${imageFiles.length} image(s) selected` : 'Choose face images (multiple)'}
                    </span>
                    <span className="mt-1 block text-xs text-gray-400">JPG, PNG</span>
                  </div>
                  <input
                    type="file"
                    accept="image/*"
                    multiple
                    onChange={handleImageChange}
                    className="hidden"
                  />
                </label>
              </div>
            )}

            {/* Video Upload */}
            {uploadMode === 'video' && (
              <div className="space-y-3">
                <p className="text-xs text-gray-500">
                  Upload a short face video (4-5 sec) for better recognition accuracy. Multiple frames will be extracted automatically.
                </p>
                {videoPreview ? (
                  <div className="relative">
                    <video
                      src={videoPreview}
                      controls
                      className="w-full max-h-48 rounded-lg border border-gray-300 bg-black"
                    />
                    <button
                      type="button"
                      onClick={removeVideo}
                      className="absolute top-2 right-2 p-1 bg-red-500 text-white rounded-full hover:bg-red-600"
                    >
                      <X className="w-4 h-4" />
                    </button>
                  </div>
                ) : (
                  <label className="flex-1 cursor-pointer">
                    <div className="px-4 py-4 border-2 border-dashed border-blue-300 rounded-lg hover:border-blue-500 text-center bg-blue-50">
                      <Video className="w-6 h-6 mx-auto text-blue-400" />
                      <span className="mt-2 block text-sm text-blue-600">
                        Choose a face video
                      </span>
                      <span className="mt-1 block text-xs text-blue-400">MP4, WebM</span>
                    </div>
                    <input
                      type="file"
                      accept="video/mp4,video/webm,video/quicktime,video/x-msvideo"
                      onChange={handleVideoChange}
                      className="hidden"
                    />
                  </label>
                )}
              </div>
            )}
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
              disabled={loading}
              className="flex-1 px-4 py-2 text-sm font-medium text-white bg-primary-600 rounded-lg hover:bg-primary-700 disabled:opacity-50"
            >
              {loading ? 'Processing...' : person ? 'Update' : 'Add Person'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
