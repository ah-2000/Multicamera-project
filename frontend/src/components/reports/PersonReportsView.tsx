'use client';

import { useState } from 'react';
import { User, Clock, ChevronDown, ChevronUp, ShieldCheck, ShieldX } from 'lucide-react';
import ChartCard from './ChartCard';
import PresenceTimeline from './charts/PresenceTimeline';
import DetectionTrendLine from './charts/DetectionTrendLine';
import AuthorizationPieChart from './charts/AuthorizationPieChart';
import type { PersonPresenceReport, PersonReport } from '@/types';

interface Props {
  reportData: PersonPresenceReport | null;
}

function PersonCard({ person }: { person: PersonReport }) {
  const [expanded, setExpanded] = useState(false);

  const totalAuthorized = person.daily_records.reduce((s, d) => s + d.authorized_count, 0);
  const totalUnauthorized = person.daily_records.reduce((s, d) => s + d.unauthorized_count, 0);

  return (
    <div className="bg-white rounded-lg shadow overflow-hidden">
      {/* Header */}
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center justify-between px-6 py-4 hover:bg-gray-50 transition-colors"
      >
        <div className="flex items-center gap-4">
          <div className="w-10 h-10 bg-blue-100 rounded-full flex items-center justify-center">
            <User className="w-5 h-5 text-blue-600" />
          </div>
          <div className="text-left">
            <h3 className="text-lg font-semibold text-gray-900">{person.person_name}</h3>
            <p className="text-sm text-gray-500">
              {person.total_days} day{person.total_days !== 1 ? 's' : ''} present
            </p>
          </div>
        </div>
        <div className="flex items-center gap-6">
          <div className="hidden sm:flex items-center gap-4">
            <div className="flex items-center gap-1 text-sm">
              <ShieldCheck className="w-4 h-4 text-green-600" />
              <span className="text-green-700 font-medium">{totalAuthorized}</span>
            </div>
            <div className="flex items-center gap-1 text-sm">
              <ShieldX className="w-4 h-4 text-red-600" />
              <span className="text-red-700 font-medium">{totalUnauthorized}</span>
            </div>
          </div>
          <div className="text-right">
            <div className="text-xs text-gray-500">Total Time</div>
            <div className="text-sm font-semibold text-blue-600 flex items-center gap-1">
              <Clock className="w-3.5 h-3.5" />
              {person.total_time_all_days}
            </div>
          </div>
          {expanded ? (
            <ChevronUp className="w-5 h-5 text-gray-400" />
          ) : (
            <ChevronDown className="w-5 h-5 text-gray-400" />
          )}
        </div>
      </button>

      {/* Expanded Content */}
      {expanded && (
        <div className="border-t border-gray-200">
          {/* Charts Section */}
          <div className="p-6 space-y-6">
            {/* Timeline + Trend Row */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <div className="lg:col-span-2">
                <ChartCard
                  title="Daily Presence Timeline"
                  subtitle="When this person was first and last seen each day"
                >
                  <PresenceTimeline dailyRecords={person.daily_records} />
                </ChartCard>
              </div>
              <div>
                <ChartCard
                  title="Authorization Status"
                  subtitle="Overall authorized vs unauthorized"
                >
                  <AuthorizationPieChart authorized={totalAuthorized} unauthorized={totalUnauthorized} />
                </ChartCard>
              </div>
            </div>

            {/* Detection Trend */}
            <ChartCard
              title="Detection Trend"
              subtitle="How detection frequency changed over time"
            >
              <DetectionTrendLine dailyRecords={person.daily_records} />
            </ChartCard>
          </div>

          {/* Daily Records Table */}
          <div className="border-t border-gray-200 overflow-x-auto">
            <table className="min-w-full divide-y divide-gray-200">
              <thead className="bg-gray-50">
                <tr>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Date</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">First Seen</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Last Seen</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Duration</th>
                  <th className="px-4 py-3 text-center text-xs font-medium text-gray-500 uppercase tracking-wider">Detections</th>
                  <th className="px-4 py-3 text-center text-xs font-medium text-gray-500 uppercase tracking-wider">Authorized</th>
                  <th className="px-4 py-3 text-center text-xs font-medium text-gray-500 uppercase tracking-wider">Unauthorized</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Cameras</th>
                </tr>
              </thead>
              <tbody className="bg-white divide-y divide-gray-200">
                {person.daily_records.map((day, idx) => (
                  <tr key={day.date} className={idx % 2 === 0 ? 'bg-white' : 'bg-gray-50'}>
                    <td className="px-4 py-3 text-sm font-medium text-gray-900">{day.date}</td>
                    <td className="px-4 py-3 text-sm text-gray-700 font-mono">{day.first_seen}</td>
                    <td className="px-4 py-3 text-sm text-gray-700 font-mono">{day.last_seen}</td>
                    <td className="px-4 py-3 text-sm font-semibold text-blue-700">{day.total_time}</td>
                    <td className="px-4 py-3 text-sm text-gray-900 text-center">{day.total_detections}</td>
                    <td className="px-4 py-3 text-center">
                      <span className="inline-flex px-2 py-0.5 text-xs font-semibold rounded-full bg-green-100 text-green-800">
                        {day.authorized_count}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-center">
                      <span className="inline-flex px-2 py-0.5 text-xs font-semibold rounded-full bg-red-100 text-red-800">
                        {day.unauthorized_count}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-sm text-gray-600">{day.cameras.join(', ')}</td>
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

export default function PersonReportsView({ reportData }: Props) {
  if (!reportData || !reportData.persons.length) {
    return (
      <div className="text-center py-12 bg-white rounded-lg shadow">
        <User className="w-12 h-12 mx-auto text-gray-400" />
        <h3 className="mt-4 text-lg font-medium text-gray-900">No Person Data</h3>
        <p className="mt-2 text-sm text-gray-500">Generate a report to see per-person details</p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Summary bar */}
      <div className="bg-white rounded-lg shadow px-6 py-3 flex items-center justify-between">
        <p className="text-sm text-gray-600">
          Showing <span className="font-semibold text-gray-900">{reportData.persons.length}</span> person{reportData.persons.length !== 1 ? 's' : ''}
          {reportData.summary.date_range && (
            <span> from <span className="font-medium">{reportData.summary.date_range.from}</span> to <span className="font-medium">{reportData.summary.date_range.to}</span></span>
          )}
        </p>
        <p className="text-sm text-gray-500">Click a person to expand their detailed report</p>
      </div>

      {/* Person Cards */}
      {reportData.persons.map((person) => (
        <PersonCard key={person.person_name} person={person} />
      ))}
    </div>
  );
}
