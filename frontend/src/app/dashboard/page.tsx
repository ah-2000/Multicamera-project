'use client';

import { useEffect, useState } from 'react';
import { camerasAPI, personsAPI, logsAPI } from '@/lib/api';
import { Camera, Users, Activity, Shield } from 'lucide-react';
import Link from 'next/link';

interface Stats {
  totalCameras: number;
  activeCameras: number;
  totalPersons: number;
  todayDetections: number;
}

export default function DashboardPage() {
  const [stats, setStats] = useState<Stats>({
    totalCameras: 0,
    activeCameras: 0,
    totalPersons: 0,
    todayDetections: 0,
  });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchStats();
  }, []);

  const fetchStats = async () => {
    try {
      setLoading(true);
      
      // Fetch cameras
      const cameras = await camerasAPI.getAll();
      const cameraStatus = await camerasAPI.getStatus();
      
      // Fetch persons
      const persons = await personsAPI.getAll();
      
      // Fetch today's logs
      const today = new Date().toISOString().split('T')[0];
      const logs = await logsAPI.getDetectionLogs({
        start_date: today,
        limit: 1000,
      });

      setStats({
        totalCameras: cameras.length,
        activeCameras: cameraStatus.filter(c => c.is_running).length,
        totalPersons: persons.length,
        todayDetections: logs.length,
      });
    } catch (error) {
      console.error('Failed to fetch stats:', error);
    } finally {
      setLoading(false);
    }
  };

  const statCards = [
    {
      name: 'Total Cameras',
      value: stats.totalCameras,
      active: stats.activeCameras,
      icon: Camera,
      color: 'bg-blue-500',
      href: '/dashboard/cameras',
    },
    {
      name: 'Registered Persons',
      value: stats.totalPersons,
      icon: Users,
      color: 'bg-green-500',
      href: '/dashboard/persons',
    },
    {
      name: 'Today\'s Detections',
      value: stats.todayDetections,
      icon: Activity,
      color: 'bg-purple-500',
      href: '/dashboard/logs',
    },
    {
      name: 'Active Monitoring',
      value: stats.activeCameras > 0 ? 'Online' : 'Offline',
      icon: Shield,
      color: stats.activeCameras > 0 ? 'bg-emerald-500' : 'bg-gray-400',
      href: '/dashboard/live',
    },
  ];

  return (
    <div className="space-y-8">
      {/* Header */}
      <div>
        <h2 className="text-2xl font-bold text-gray-900">Dashboard Overview</h2>
        <p className="mt-1 text-sm text-gray-600">
          Monitor your multi-camera face recognition system
        </p>
      </div>

      {/* Stats Grid */}
      <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-4">
        {statCards.map((stat) => (
          <Link
            key={stat.name}
            href={stat.href}
            className="relative overflow-hidden bg-white rounded-lg shadow hover:shadow-md transition-shadow"
          >
            <div className="p-6">
              <div className="flex items-center">
                <div className={`flex-shrink-0 p-3 rounded-lg ${stat.color}`}>
                  <stat.icon className="w-6 h-6 text-white" />
                </div>
                <div className="ml-5 w-0 flex-1">
                  <dl>
                    <dt className="text-sm font-medium text-gray-500 truncate">
                      {stat.name}
                    </dt>
                    <dd className="flex items-baseline">
                      <div className="text-2xl font-semibold text-gray-900">
                        {loading ? '...' : stat.value}
                      </div>
                      {stat.active !== undefined && !loading && (
                        <div className="ml-2 text-sm text-gray-600">
                          ({stat.active} active)
                        </div>
                      )}
                    </dd>
                  </dl>
                </div>
              </div>
            </div>
          </Link>
        ))}
      </div>

      {/* Quick Actions */}
      <div className="bg-white rounded-lg shadow">
        <div className="px-6 py-4 border-b border-gray-200">
          <h3 className="text-lg font-semibold text-gray-900">Quick Actions</h3>
        </div>
        <div className="p-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <Link
              href="/dashboard/live"
              className="flex items-center p-4 border border-gray-200 rounded-lg hover:border-primary-500 hover:bg-primary-50 transition-all"
            >
              <Camera className="w-8 h-8 text-primary-600" />
              <div className="ml-4">
                <p className="text-sm font-medium text-gray-900">Live Monitor</p>
                <p className="text-xs text-gray-500">View camera feeds</p>
              </div>
            </Link>
            <Link
              href="/dashboard/persons"
              className="flex items-center p-4 border border-gray-200 rounded-lg hover:border-primary-500 hover:bg-primary-50 transition-all"
            >
              <Users className="w-8 h-8 text-primary-600" />
              <div className="ml-4">
                <p className="text-sm font-medium text-gray-900">Add Person</p>
                <p className="text-xs text-gray-500">Register new person</p>
              </div>
            </Link>
            <Link
              href="/dashboard/areas"
              className="flex items-center p-4 border border-gray-200 rounded-lg hover:border-primary-500 hover:bg-primary-50 transition-all"
            >
              <Shield className="w-8 h-8 text-primary-600" />
              <div className="ml-4">
                <p className="text-sm font-medium text-gray-900">Manage Areas</p>
                <p className="text-xs text-gray-500">Configure restrictions</p>
              </div>
            </Link>
          </div>
        </div>
      </div>

      {/* System Status */}
      <div className="bg-white rounded-lg shadow">
        <div className="px-6 py-4 border-b border-gray-200">
          <h3 className="text-lg font-semibold text-gray-900">System Status</h3>
        </div>
        <div className="p-6">
          <div className="flex items-center justify-between">
            <div className="flex items-center">
              <div className={`w-3 h-3 rounded-full ${stats.activeCameras > 0 ? 'bg-green-500' : 'bg-gray-400'} animate-pulse`}></div>
              <span className="ml-3 text-sm text-gray-700">
                {stats.activeCameras > 0 ? 'System Active' : 'System Idle'}
              </span>
            </div>
            <Link
              href="/dashboard/cameras"
              className="px-4 py-2 text-sm font-medium text-primary-700 bg-primary-50 rounded-lg hover:bg-primary-100 transition-colors"
            >
              Manage Cameras
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
