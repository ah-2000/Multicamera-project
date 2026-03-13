'use client';

import { useEffect, useState } from 'react';
import { logsAPI } from '@/lib/api';
import type { DetectionLog } from '@/types';
import { FileText, Download, Filter, Search, RefreshCw, Trash2, CalendarX2, FileDown, UserX } from 'lucide-react';
import toast from 'react-hot-toast';

// Format timestamp to local time (browser's timezone)
const formatToLocalTime = (timestamp: string): string => {
  try {
    const date = new Date(timestamp);
    
    // Check if date is valid
    if (isNaN(date.getTime())) {
      return timestamp;
    }

    // Use browser's locale for automatic local timezone formatting
    return date.toLocaleString('en-US', {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: true
    });
  } catch {
    return timestamp;
  }
};

export default function LogsPage() {
  const [logs, setLogs] = useState<DetectionLog[]>([]);
  const [loading, setLoading] = useState(true);
  const [filters, setFilters] = useState({
    camera_id: '',
    person_name: '',
    start_date: '',
    end_date: '',
    authorization_status: '',
  });
  const [showFilters, setShowFilters] = useState(false);
  const [deleteRange, setDeleteRange] = useState({ start_date: '', end_date: '' });
  const [showDeleteByDate, setShowDeleteByDate] = useState(false);
  const [deletePersonName, setDeletePersonName] = useState('');
  const [showDeleteByPerson, setShowDeleteByPerson] = useState(false);

  useEffect(() => {
    fetchLogs();
  }, []);

  const fetchLogs = async () => {
    try {
      setLoading(true);
      const params: any = { limit: 500 };

      if (filters.camera_id) params.camera_id = filters.camera_id;
      if (filters.person_name) params.person_name = filters.person_name;
      if (filters.start_date) params.start_date = filters.start_date;
      if (filters.end_date) params.end_date = filters.end_date;
      if (filters.authorization_status) params.authorization_status = filters.authorization_status;

      const data = await logsAPI.getDetectionLogs(params);
      setLogs(data);
    } catch (error) {
      toast.error('Failed to fetch logs');
      console.error(error);
    } finally {
      setLoading(false);
    }
  };

  const handleApplyFilters = () => {
    fetchLogs();
  };

  const handleClearFilters = () => {
    setFilters({
      camera_id: '',
      person_name: '',
      start_date: '',
      end_date: '',
      authorization_status: '',
    });
    setTimeout(() => fetchLogs(), 100);
  };

  const handleExport = () => {
    const csvContent = [
      ['TIMESTAMP', 'PERSON', 'CAMERA', 'STATUS'].join(','),
      ...logs.map(log => [
        formatToLocalTime(log.timestamp),
        log.person_name || 'Unknown',
        log.camera_id,
        log.authorized !== undefined ? (log.authorized ? 'Authorized' : 'Unauthorized') : 'Unknown',
      ].join(','))
    ].join('\n');

    const blob = new Blob([csvContent], { type: 'text/csv' });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `detection-logs-${new Date().toISOString()}.csv`;
    a.click();
    window.URL.revokeObjectURL(url);
    toast.success('Logs exported to CSV successfully');
  };

  const handleExportPDF = async () => {
    try {
      toast.loading('Generating PDF...', { id: 'pdf-export' });
      
      const params: any = {};
      if (filters.camera_id) params.camera_id = filters.camera_id;
      if (filters.person_name) params.person_name = filters.person_name;
      if (filters.start_date) params.start_date = filters.start_date;
      if (filters.end_date) params.end_date = filters.end_date;
      if (filters.authorization_status) params.authorization_status = filters.authorization_status;

      const blob = await logsAPI.exportToPDF(params);
      
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `detection-logs-${new Date().toISOString()}.pdf`;
      a.click();
      window.URL.revokeObjectURL(url);
      
      toast.success('Logs exported to PDF successfully', { id: 'pdf-export' });
    } catch (error) {
      toast.error('Failed to export logs to PDF', { id: 'pdf-export' });
      console.error(error);
    }
  };

  const handleDeleteAll = async () => {
    if (!confirm('Are you sure you want to delete ALL logs? This action cannot be undone.')) {
      return;
    }

    try {
      await logsAPI.deleteAll();
      toast.success('All logs deleted successfully');
      setLogs([]);
    } catch (error) {
      toast.error('Failed to delete logs');
      console.error(error);
    }
  };

  const handleDeleteByDateRange = async () => {
    if (!deleteRange.start_date || !deleteRange.end_date) {
      toast.error('Please select both start and end dates');
      return;
    }
    if (deleteRange.start_date > deleteRange.end_date) {
      toast.error('Start date must be before end date');
      return;
    }
    if (!confirm(`Are you sure you want to delete all logs from ${deleteRange.start_date} to ${deleteRange.end_date}? This cannot be undone.`)) {
      return;
    }
    try {
      const result = await logsAPI.deleteByDateRange(deleteRange.start_date, deleteRange.end_date);
      toast.success(result.message);
      setDeleteRange({ start_date: '', end_date: '' });
      setShowDeleteByDate(false);
      fetchLogs();
    } catch (error) {
      toast.error('Failed to delete logs by date range');
      console.error(error);
    }
  };

  const handleDeleteByPerson = async () => {
    if (!deletePersonName.trim()) {
      toast.error('Please enter a person name');
      return;
    }
    if (!confirm(`Are you sure you want to delete all logs for "${deletePersonName}"? This cannot be undone.`)) {
      return;
    }
    try {
      const result = await logsAPI.deleteByPerson(deletePersonName);
      toast.success(result.message);
      setDeletePersonName('');
      setShowDeleteByPerson(false);
      fetchLogs();
    } catch (error: any) {
      if (error.response?.status === 404) {
        toast.error(`No logs found for person: ${deletePersonName}`);
      } else {
        toast.error('Failed to delete logs by person');
      }
      console.error(error);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">Detection Logs</h2>
          <p className="mt-1 text-sm text-gray-600">
            View and analyze all face detection events
          </p>
        </div>
        <div className="flex gap-3">
          <button
            onClick={() => setShowFilters(!showFilters)}
            className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50"
          >
            <Filter className="w-4 h-4 inline mr-2" />
            {showFilters ? 'Hide Filters' : 'Show Filters'}
          </button>
          <button
            onClick={handleExport}
            disabled={logs.length === 0}
            className="px-4 py-2 text-sm font-medium text-white bg-primary-600 rounded-lg hover:bg-primary-700 disabled:opacity-50"
          >
            <Download className="w-4 h-4 inline mr-2" />
            Export CSV
          </button>
          <button
            onClick={handleExportPDF}
            disabled={logs.length === 0}
            className="px-4 py-2 text-sm font-medium text-white bg-purple-600 rounded-lg hover:bg-purple-700 disabled:opacity-50"
          >
            <FileDown className="w-4 h-4 inline mr-2" />
            Export PDF
          </button>
          <button
            onClick={() => setShowDeleteByDate(!showDeleteByDate)}
            className="px-4 py-2 text-sm font-medium text-white bg-orange-600 rounded-lg hover:bg-orange-700"
          >
            <CalendarX2 className="w-4 h-4 inline mr-2" />
            Date Delete
          </button>
          <button
            onClick={() => setShowDeleteByPerson(!showDeleteByPerson)}
            className="px-4 py-2 text-sm font-medium text-white bg-pink-600 rounded-lg hover:bg-pink-700"
          >
            <UserX className="w-4 h-4 inline mr-2" />
            Person Delete
          </button>
          <button
            onClick={handleDeleteAll}
            disabled={logs.length === 0}
            className="px-4 py-2 text-sm font-medium text-white bg-red-600 rounded-lg hover:bg-red-700 disabled:opacity-50"
          >
            <Trash2 className="w-4 h-4 inline mr-2" />
            Delete All
          </button>
        </div>
      </div>

      {/* Filters */}
      {showFilters && (
        <div className="bg-white rounded-lg shadow p-6">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-700">Camera ID</label>
              <input
                type="text"
                value={filters.camera_id}
                onChange={(e) => setFilters({ ...filters, camera_id: e.target.value })}
                className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-primary-500 focus:border-primary-500 text-black"
                placeholder="cam_001"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700">Person Name</label>
              <input
                type="text"
                value={filters.person_name}
                onChange={(e) => setFilters({ ...filters, person_name: e.target.value })}
                className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-primary-500 focus:border-primary-500 text-black"
                placeholder="John Doe"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700">Start Date</label>
              <input
                type="date"
                value={filters.start_date}
                onChange={(e) => setFilters({ ...filters, start_date: e.target.value })}
                className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-primary-500 focus:border-primary-500 text-black"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700">End Date</label>
              <input
                type="date"
                value={filters.end_date}
                onChange={(e) => setFilters({ ...filters, end_date: e.target.value })}
                className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-primary-500 focus:border-primary-500 text-black"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700">Authorization Status</label>
              <select
                value={filters.authorization_status}
                onChange={(e) => setFilters({ ...filters, authorization_status: e.target.value })}
                className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-primary-500 focus:border-primary-500 text-black"
              >
                <option value="">All</option>
                <option value="authorized">Authorized</option>
                <option value="unauthorized">Unauthorized</option>
              </select>
            </div>
          </div>
          <div className="mt-4 flex gap-3">
            <button
              onClick={handleApplyFilters}
              className="px-4 py-2 text-sm font-medium text-white bg-primary-600 rounded-lg hover:bg-primary-700"
            >
              <Search className="w-4 h-4 inline mr-2" />
              Apply Filters
            </button>
            <button
              onClick={handleClearFilters}
              className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50"
            >
              Clear Filters
            </button>
          </div>
        </div>
      )}

      {/* Delete by Date Range */}
      {showDeleteByDate && (
        <div className="bg-red-50 border border-red-200 rounded-lg shadow p-6">
          <h3 className="text-sm font-semibold text-red-800 mb-4">Delete Logs by Date Range</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-red-700">From Date</label>
              <input
                type="date"
                value={deleteRange.start_date}
                onChange={(e) => setDeleteRange({ ...deleteRange, start_date: e.target.value })}
                className="mt-1 block w-full px-3 py-2 border border-red-300 rounded-lg focus:ring-red-500 focus:border-red-500 text-black"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-red-700">To Date</label>
              <input
                type="date"
                value={deleteRange.end_date}
                onChange={(e) => setDeleteRange({ ...deleteRange, end_date: e.target.value })}
                className="mt-1 block w-full px-3 py-2 border border-red-300 rounded-lg focus:ring-red-500 focus:border-red-500 text-black"
              />
            </div>
          </div>
          <div className="mt-4 flex gap-3">
            <button
              onClick={handleDeleteByDateRange}
              disabled={!deleteRange.start_date || !deleteRange.end_date}
              className="px-4 py-2 text-sm font-medium text-white bg-red-600 rounded-lg hover:bg-red-700 disabled:opacity-50"
            >
              <Trash2 className="w-4 h-4 inline mr-2" />
              Delete Logs in Range
            </button>
            <button
              onClick={() => { setShowDeleteByDate(false); setDeleteRange({ start_date: '', end_date: '' }); }}
              className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {/* Delete by Person */}
      {showDeleteByPerson && (
        <div className="bg-pink-50 border border-pink-200 rounded-lg shadow p-6">
          <h3 className="text-sm font-semibold text-pink-800 mb-4">Delete Logs by Person</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-pink-700">Person Name</label>
              <input
                type="text"
                value={deletePersonName}
                onChange={(e) => setDeletePersonName(e.target.value)}
                className="mt-1 block w-full px-3 py-2 border border-pink-300 rounded-lg focus:ring-pink-500 focus:border-pink-500 text-black"
                placeholder="Enter person name"
              />
            </div>
          </div>
          <div className="mt-4 flex gap-3">
            <button
              onClick={handleDeleteByPerson}
              disabled={!deletePersonName.trim()}
              className="px-4 py-2 text-sm font-medium text-white bg-pink-600 rounded-lg hover:bg-pink-700 disabled:opacity-50"
            >
              <Trash2 className="w-4 h-4 inline mr-2" />
              Delete Logs for Person
            </button>
            <button
              onClick={() => { setShowDeleteByPerson(false); setDeletePersonName(''); }}
              className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {/* Stats */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-white rounded-lg shadow p-4">
          <div className="text-sm text-gray-500">Total Detections</div>
          <div className="mt-1 text-2xl font-semibold text-gray-900">{logs.length}</div>
        </div>
        <div className="bg-white rounded-lg shadow p-4">
          <div className="text-sm text-gray-500">Authorized</div>
          <div className="mt-1 text-2xl font-semibold text-green-600">
            {logs.filter(l => l.authorized === true).length}
          </div>
        </div>
        <div className="bg-white rounded-lg shadow p-4">
          <div className="text-sm text-gray-500">Unauthorized</div>
          <div className="mt-1 text-2xl font-semibold text-red-600">
            {logs.filter(l => l.authorized === false).length}
          </div>
        </div>
      </div>

      {/* Logs Table */}
      {loading ? (
        <div className="text-center py-12">
          <div className="animate-spin w-8 h-8 border-4 border-primary-600 border-t-transparent rounded-full mx-auto"></div>
        </div>
      ) : logs.length === 0 ? (
        <div className="text-center py-12 bg-white rounded-lg shadow">
          <FileText className="w-12 h-12 mx-auto text-gray-400" />
          <h3 className="mt-4 text-lg font-medium text-gray-900">No detection logs</h3>
          <p className="mt-2 text-sm text-gray-500">
            {Object.values(filters).some(v => v) ? 'Try adjusting your filters' : 'Logs will appear here when detections occur'}
          </p>
        </div>
      ) : (
        <div className="bg-white rounded-lg shadow overflow-hidden">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-gray-200">
              <thead className="bg-gray-50">
                <tr>
                  <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                    Timestamp
                  </th>
                  <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                    Person
                  </th>
                  <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                    Camera
                  </th>
                  <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                    Status
                  </th>
                </tr>
              </thead>
              <tbody className="bg-white divide-y divide-gray-200">
                {logs.map((log) => (
                  <tr key={log.id} className="hover:bg-gray-50">
                    <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900 font-mono">
                      {formatToLocalTime(log.timestamp)}
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap">
                      <div className="text-sm font-medium text-gray-900">
                        {log.person_name || 'Unknown'}
                      </div>
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                      {log.camera_id}
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap">
                      <span className={`inline-flex px-2.5 py-1 text-xs font-semibold rounded-full ${
                        log.authorized ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'
                      }`}>
                        {log.authorized ? 'Authorized' : 'Unauthorized'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
