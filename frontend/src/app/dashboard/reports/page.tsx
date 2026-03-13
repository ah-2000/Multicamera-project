'use client';

import { useState } from 'react';
import { reportsAPI } from '@/lib/api';
import { BarChart3, Users, Camera as CameraIcon, LayoutDashboard } from 'lucide-react';
import toast from 'react-hot-toast';
import DateRangeFilter from '@/components/reports/DateRangeFilter';
import OverviewDashboard from '@/components/reports/OverviewDashboard';
import PersonReportsView from '@/components/reports/PersonReportsView';
import CameraAnalyticsView from '@/components/reports/CameraAnalyticsView';
import type { PersonPresenceReport, DailyActivity, CameraActivity, HourlyHeatmapCell } from '@/types';

type TabKey = 'overview' | 'persons' | 'cameras';

const TABS: { key: TabKey; label: string; icon: React.ElementType }[] = [
  { key: 'overview', label: 'Overview', icon: LayoutDashboard },
  { key: 'persons', label: 'Person Reports', icon: Users },
  { key: 'cameras', label: 'Camera Analytics', icon: CameraIcon },
];

export default function ReportsPage() {
  const [activeTab, setActiveTab] = useState<TabKey>('overview');
  const [loading, setLoading] = useState(false);
  const [filters, setFilters] = useState({ person_name: '', start_date: '', end_date: '' });

  // Data states
  const [reportData, setReportData] = useState<PersonPresenceReport | null>(null);
  const [dailyActivity, setDailyActivity] = useState<DailyActivity[]>([]);
  const [cameraActivity, setCameraActivity] = useState<CameraActivity[]>([]);
  const [hourlyData, setHourlyData] = useState<HourlyHeatmapCell[]>([]);

  const hasData = reportData !== null && reportData.persons.length > 0;

  const fetchReport = async () => {
    try {
      setLoading(true);
      const params: any = {};
      if (filters.person_name) params.person_name = filters.person_name;
      if (filters.start_date) params.start_date = filters.start_date;
      if (filters.end_date) params.end_date = filters.end_date;

      // Fetch all data in parallel
      const [presenceRes, dailyRes, cameraRes, heatmapRes] = await Promise.all([
        reportsAPI.getPersonPresence(params),
        reportsAPI.getDailyActivity(params),
        reportsAPI.getCameraActivity(params),
        reportsAPI.getHourlyHeatmap(params),
      ]);

      setReportData(presenceRes);
      setDailyActivity(dailyRes.daily_activity || []);
      setCameraActivity(cameraRes.camera_activity || []);
      setHourlyData(heatmapRes.hourly_data || []);

      if (presenceRes.persons?.length === 0) {
        toast('No data found for the selected filters', { icon: 'ℹ️' });
      }
    } catch (error) {
      toast.error('Failed to fetch report data');
      console.error(error);
    } finally {
      setLoading(false);
    }
  };

  const handleExportPDF = async () => {
    try {
      toast.loading('Generating PDF report...', { id: 'pdf-report' });
      const params: any = {};
      if (filters.person_name) params.person_name = filters.person_name;
      if (filters.start_date) params.start_date = filters.start_date;
      if (filters.end_date) params.end_date = filters.end_date;

      const blob = await reportsAPI.exportPersonPresencePDF(params);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `person-presence-report-${new Date().toISOString().split('T')[0]}.pdf`;
      a.click();
      window.URL.revokeObjectURL(url);
      toast.success('Report exported to PDF successfully', { id: 'pdf-report' });
    } catch (error) {
      toast.error('Failed to export PDF report', { id: 'pdf-report' });
      console.error(error);
    }
  };

  const handleClear = () => {
    setFilters({ person_name: '', start_date: '', end_date: '' });
    setReportData(null);
    setDailyActivity([]);
    setCameraActivity([]);
    setHourlyData([]);
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h2 className="text-2xl font-bold text-gray-900">Reports & Analytics</h2>
        <p className="mt-1 text-sm text-gray-600">
          Visual reports for person presence, authorization status, and camera activity
        </p>
      </div>

      {/* Filters */}
      <DateRangeFilter
        filters={filters}
        onFiltersChange={setFilters}
        onGenerate={fetchReport}
        onClear={handleClear}
        onExportPDF={handleExportPDF}
        loading={loading}
        hasData={hasData}
      />

      {/* Loading */}
      {loading && (
        <div className="text-center py-12">
          <div className="animate-spin w-8 h-8 border-4 border-primary-600 border-t-transparent rounded-full mx-auto" />
          <p className="mt-3 text-sm text-gray-500">Generating report...</p>
        </div>
      )}

      {/* Report Content */}
      {!loading && hasData && (
        <>
          {/* Tab Navigation */}
          <div className="border-b border-gray-200">
            <nav className="-mb-px flex gap-6">
              {TABS.map(({ key, label, icon: Icon }) => (
                <button
                  key={key}
                  onClick={() => setActiveTab(key)}
                  className={`flex items-center gap-2 py-3 px-1 border-b-2 text-sm font-medium transition-colors ${
                    activeTab === key
                      ? 'border-primary-600 text-primary-600'
                      : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  {label}
                </button>
              ))}
            </nav>
          </div>

          {/* Tab Content */}
          {activeTab === 'overview' && (
            <OverviewDashboard
              reportData={reportData}
              dailyActivity={dailyActivity}
              cameraActivity={cameraActivity}
              hourlyData={hourlyData}
            />
          )}
          {activeTab === 'persons' && (
            <PersonReportsView reportData={reportData} />
          )}
          {activeTab === 'cameras' && (
            <CameraAnalyticsView
              cameraActivity={cameraActivity}
              dailyActivity={dailyActivity}
            />
          )}
        </>
      )}

      {/* Initial State */}
      {!loading && !reportData && (
        <div className="text-center py-16 bg-white rounded-lg shadow">
          <BarChart3 className="w-16 h-16 mx-auto text-gray-300" />
          <h3 className="mt-4 text-lg font-medium text-gray-900">Generate a Report</h3>
          <p className="mt-2 text-sm text-gray-500 max-w-md mx-auto">
            Set your filters and click &quot;Generate Report&quot; to view detailed analytics
            with charts, graphs, and person-level breakdowns
          </p>
        </div>
      )}

      {/* No data state */}
      {!loading && reportData && !hasData && (
        <div className="text-center py-12 bg-white rounded-lg shadow">
          <BarChart3 className="w-12 h-12 mx-auto text-gray-400" />
          <h3 className="mt-4 text-lg font-medium text-gray-900">No Data Found</h3>
          <p className="mt-2 text-sm text-gray-500">
            No person detection records match your filter criteria. Try different filters.
          </p>
        </div>
      )}
    </div>
  );
}
