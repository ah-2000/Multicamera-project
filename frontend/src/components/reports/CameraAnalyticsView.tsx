'use client';

import { Camera, ShieldCheck, ShieldX, Users, Activity } from 'lucide-react';
import ChartCard from './ChartCard';
import CameraBarChart from './charts/CameraBarChart';
import type { CameraActivity, DailyActivity } from '@/types';

interface Props {
  cameraActivity: CameraActivity[];
  dailyActivity: DailyActivity[];
}

export default function CameraAnalyticsView({ cameraActivity, dailyActivity }: Props) {
  if (!cameraActivity.length) {
    return (
      <div className="text-center py-12 bg-white rounded-lg shadow">
        <Camera className="w-12 h-12 mx-auto text-gray-400" />
        <h3 className="mt-4 text-lg font-medium text-gray-900">No Camera Data</h3>
        <p className="mt-2 text-sm text-gray-500">Generate a report to see camera analytics</p>
      </div>
    );
  }

  // Sort by total detections for the ranking
  const sorted = [...cameraActivity].sort((a, b) => b.total_detections - a.total_detections);

  return (
    <div className="space-y-6">
      {/* Camera Comparison Chart */}
      <ChartCard
        title="Camera Activity Comparison"
        subtitle="Authorized vs unauthorized detections per camera"
      >
        <CameraBarChart data={sorted} />
      </ChartCard>

      {/* Camera Detail Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {sorted.map((cam) => {
          const total = cam.authorized_count + cam.unauthorized_count;
          const authPct = total > 0 ? ((cam.authorized_count / total) * 100).toFixed(1) : '0';

          return (
            <div key={cam.camera_id} className="bg-white rounded-lg shadow p-5">
              <div className="flex items-center gap-3 mb-4">
                <div className="w-10 h-10 bg-indigo-50 rounded-lg flex items-center justify-center">
                  <Camera className="w-5 h-5 text-indigo-600" />
                </div>
                <div>
                  <h4 className="font-semibold text-gray-900">{cam.camera_name}</h4>
                  <p className="text-xs text-gray-500">{cam.camera_id}</p>
                </div>
              </div>

              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-1.5 text-sm text-gray-600">
                    <Activity className="w-4 h-4" />
                    Total Detections
                  </div>
                  <span className="text-sm font-semibold text-gray-900">{cam.total_detections.toLocaleString()}</span>
                </div>

                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-1.5 text-sm text-gray-600">
                    <ShieldCheck className="w-4 h-4 text-green-600" />
                    Authorized
                  </div>
                  <span className="text-sm font-semibold text-green-700">{cam.authorized_count.toLocaleString()}</span>
                </div>

                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-1.5 text-sm text-gray-600">
                    <ShieldX className="w-4 h-4 text-red-600" />
                    Unauthorized
                  </div>
                  <span className="text-sm font-semibold text-red-700">{cam.unauthorized_count.toLocaleString()}</span>
                </div>

                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-1.5 text-sm text-gray-600">
                    <Users className="w-4 h-4" />
                    Unique Persons
                  </div>
                  <span className="text-sm font-semibold text-gray-900">{cam.unique_persons}</span>
                </div>

                {/* Auth rate bar */}
                <div>
                  <div className="flex justify-between text-xs text-gray-500 mb-1">
                    <span>Authorization Rate</span>
                    <span className="font-medium text-gray-700">{authPct}%</span>
                  </div>
                  <div className="w-full bg-gray-200 rounded-full h-2">
                    <div
                      className="bg-green-500 h-2 rounded-full transition-all"
                      style={{ width: `${authPct}%` }}
                    />
                  </div>
                </div>

                {cam.avg_confidence > 0 && (
                  <div className="text-xs text-gray-500 pt-1">
                    Avg confidence: <span className="font-medium text-gray-700">{(cam.avg_confidence * 100).toFixed(0)}%</span>
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
