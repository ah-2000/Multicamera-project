'use client';

import { Users, Activity, ShieldCheck, Clock } from 'lucide-react';
import StatCard from './StatCard';
import ChartCard from './ChartCard';
import DailyActivityChart from './charts/DailyActivityChart';
import AuthorizationPieChart from './charts/AuthorizationPieChart';
import PersonTimeBarChart from './charts/PersonTimeBarChart';
import CameraBarChart from './charts/CameraBarChart';
import HourlyHeatmap from './charts/HourlyHeatmap';
import type { PersonPresenceReport, DailyActivity, CameraActivity, HourlyHeatmapCell } from '@/types';

interface Props {
  reportData: PersonPresenceReport | null;
  dailyActivity: DailyActivity[];
  cameraActivity: CameraActivity[];
  hourlyData: HourlyHeatmapCell[];
}

function formatDuration(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  if (h > 0) return `${h}h ${m}m`;
  return `${m}m`;
}

export default function OverviewDashboard({ reportData, dailyActivity, cameraActivity, hourlyData }: Props) {
  if (!reportData) return null;

  const { persons, summary } = reportData;

  // Compute totals
  const totalAuthorized = dailyActivity.reduce((s, d) => s + d.authorized_count, 0);
  const totalUnauthorized = dailyActivity.reduce((s, d) => s + d.unauthorized_count, 0);
  const totalDetections = totalAuthorized + totalUnauthorized;
  const authRate = totalDetections > 0 ? ((totalAuthorized / totalDetections) * 100).toFixed(1) : '0';

  // Average daily presence across all persons
  const totalSeconds = persons.reduce((s, p) => s + p.total_seconds_all_days, 0);
  const totalDays = persons.reduce((s, p) => s + p.total_days, 0);
  const avgDailySeconds = totalDays > 0 ? Math.round(totalSeconds / totalDays) : 0;

  return (
    <div className="space-y-6">
      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          icon={Users}
          label="Persons Tracked"
          value={summary.total_persons}
          iconColor="text-blue-600"
          iconBg="bg-blue-50"
        />
        <StatCard
          icon={Activity}
          label="Total Detections"
          value={summary.total_records.toLocaleString()}
          iconColor="text-green-600"
          iconBg="bg-green-50"
        />
        <StatCard
          icon={ShieldCheck}
          label="Authorization Rate"
          value={`${authRate}%`}
          iconColor="text-emerald-600"
          iconBg="bg-emerald-50"
        />
        <StatCard
          icon={Clock}
          label="Avg Daily Presence"
          value={formatDuration(avgDailySeconds)}
          iconColor="text-purple-600"
          iconBg="bg-purple-50"
        />
      </div>

      {/* Main Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <ChartCard
          title="Detection Activity Over Time"
          subtitle="Daily authorized and unauthorized detections"
          className="lg:col-span-2"
        >
          <DailyActivityChart data={dailyActivity} />
        </ChartCard>
        <ChartCard
          title="Authorization Breakdown"
          subtitle="Proportion of authorized vs unauthorized access"
        >
          <AuthorizationPieChart authorized={totalAuthorized} unauthorized={totalUnauthorized} />
        </ChartCard>
      </div>

      {/* Second Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ChartCard
          title="Top Persons by Presence Time"
          subtitle="Who spent the most time in monitored areas"
        >
          <PersonTimeBarChart persons={persons} />
        </ChartCard>
        <ChartCard
          title="Activity by Camera"
          subtitle="Detection counts per camera with authorization status"
        >
          <CameraBarChart data={cameraActivity} />
        </ChartCard>
      </div>

      {/* Heatmap */}
      <ChartCard
        title="Peak Activity Hours"
        subtitle="When are detections most frequent throughout the week"
      >
        <HourlyHeatmap data={hourlyData} />
      </ChartCard>
    </div>
  );
}
