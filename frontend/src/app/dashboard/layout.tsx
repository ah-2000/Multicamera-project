'use client';

import { usePathname, useRouter } from 'next/navigation';
import Link from 'next/link';
import {
  Camera,
  Users,
  ShieldCheck,
  FileText,
  LayoutGrid,
  MonitorPlay,
  MapPin,
  ClipboardList,
  Clock,
  Sun,
  Moon,
  LogOut,
  UserCog,
} from 'lucide-react';
import { useTheme } from '@/lib/theme';
import { useAuth } from '@/lib/auth';
import { useEffect } from 'react';

const allNavigation = [
  { name: 'Dashboard', href: '/dashboard', icon: LayoutGrid, adminOnly: false },
  { name: 'Live Monitor', href: '/dashboard/live', icon: MonitorPlay, adminOnly: false },
  { name: 'Cameras', href: '/dashboard/cameras', icon: Camera, adminOnly: true },
  { name: 'Persons', href: '/dashboard/persons', icon: Users, adminOnly: true },
  { name: 'Camera Auth', href: '/dashboard/authorizations', icon: ShieldCheck, adminOnly: true },
  { name: 'Area Auth', href: '/dashboard/areas', icon: MapPin, adminOnly: true },
  { name: 'Time Schedules', href: '/dashboard/schedules', icon: Clock, adminOnly: true },
  { name: 'Detection Logs', href: '/dashboard/logs', icon: FileText, adminOnly: false },
  { name: 'Reports', href: '/dashboard/reports', icon: ClipboardList, adminOnly: false },
  { name: 'Users', href: '/dashboard/users', icon: UserCog, adminOnly: true },
];

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { isDark, toggleTheme } = useTheme();
  const { isAuthenticated, isAdmin, user, loading, logout } = useAuth();

  // Route guard
  useEffect(() => {
    if (!loading && !isAuthenticated) {
      router.replace('/login');
    }
  }, [loading, isAuthenticated, router]);

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary-600" />
      </div>
    );
  }

  if (!isAuthenticated) return null;

  const navigation = allNavigation.filter((item) => !item.adminOnly || isAdmin);

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Sidebar */}
      <aside className="fixed inset-y-0 left-0 w-64 bg-white border-r border-gray-200">
        <div className="flex flex-col h-full">
          {/* Logo */}
          <div className="flex items-center h-16 px-6 border-b border-gray-200">
            <Camera className="w-8 h-8 text-primary-600" />
            <span className="ml-2 text-lg font-semibold text-gray-900">
              MultiCam
            </span>
          </div>

          {/* Navigation */}
          <nav className="flex-1 px-4 py-6 space-y-1 overflow-y-auto">
            {navigation.map((item) => {
              const isActive = pathname === item.href;
              return (
                <Link
                  key={item.name}
                  href={item.href}
                  className={`flex items-center px-4 py-3 text-sm font-medium rounded-lg transition-colors ${
                    isActive
                      ? 'bg-primary-50 text-primary-700'
                      : 'text-gray-700 hover:bg-gray-100'
                  }`}
                >
                  <item.icon className={`w-5 h-5 mr-3 ${isActive ? 'text-primary-600' : 'text-gray-500'}`} />
                  {item.name}
                </Link>
              );
            })}
          </nav>

          {/* Footer – user info, theme toggle, logout */}
          <div className="px-6 py-4 border-t border-gray-200 space-y-3">
            {/* User badge */}
            <div className="flex items-center space-x-2">
              <div className="flex items-center justify-center w-8 h-8 rounded-full bg-primary-100 text-primary-700 text-xs font-bold uppercase">
                {user?.username?.charAt(0) || '?'}
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-gray-900 truncate">{user?.username}</p>
                <p className="text-xs text-gray-500 capitalize">{user?.role}</p>
              </div>
            </div>

            {/* Actions row */}
            <div className="flex items-center justify-between">
              <button
                onClick={toggleTheme}
                className="flex items-center gap-2 px-3 py-1.5 text-sm font-medium text-gray-600 bg-gray-100 hover:bg-gray-200 rounded-lg transition-colors"
                aria-label="Toggle dark mode"
              >
                {isDark ? <Sun className="w-4 h-4 text-yellow-500" /> : <Moon className="w-4 h-4 text-gray-600" />}
                {isDark ? 'Light' : 'Dark'}
              </button>
              <button
                onClick={logout}
                className="flex items-center px-3 py-1.5 text-sm text-red-600 hover:bg-red-50 rounded-lg transition-colors"
              >
                <LogOut className="w-4 h-4 mr-1.5" />
                Logout
              </button>
            </div>
          </div>
        </div>
      </aside>

      {/* Main content */}
      <div className="pl-64">
        {/* Top header */}
        <header className="sticky top-0 z-10 flex items-center h-16 px-8 bg-white border-b border-gray-200">
          <h1 className="text-xl font-semibold text-gray-900">
            Face Recognition & Authorization System
          </h1>
        </header>

        {/* Page content */}
        <main className="p-8">
          {children}
        </main>
      </div>
    </div>
  );
}
