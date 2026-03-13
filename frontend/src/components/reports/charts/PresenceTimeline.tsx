'use client';

import type { DailyRecord } from '@/types';

interface Props {
  dailyRecords: DailyRecord[];
}

function timeToMinutes(timeStr: string): number {
  // Parse "HH:MM:SS AM/PM" format
  const match = timeStr.match(/(\d+):(\d+):(\d+)\s*(AM|PM)/i);
  if (!match) return 0;
  let hours = parseInt(match[1]);
  const minutes = parseInt(match[2]);
  const ampm = match[4].toUpperCase();
  if (ampm === 'PM' && hours !== 12) hours += 12;
  if (ampm === 'AM' && hours === 12) hours = 0;
  return hours * 60 + minutes;
}

export default function PresenceTimeline({ dailyRecords }: Props) {
  if (!dailyRecords.length) {
    return <p className="text-center text-gray-400 py-4">No daily records</p>;
  }

  const totalMinutes = 24 * 60; // full day

  return (
    <div className="space-y-2">
      {/* Time axis header */}
      <div className="flex items-center">
        <div className="w-24 shrink-0" />
        <div className="flex-1 flex justify-between text-[10px] text-gray-400">
          <span>12 AM</span>
          <span>6 AM</span>
          <span>12 PM</span>
          <span>6 PM</span>
          <span>12 AM</span>
        </div>
      </div>

      {dailyRecords.map((day) => {
        const startMin = timeToMinutes(day.first_seen);
        const endMin = timeToMinutes(day.last_seen);
        const leftPct = (startMin / totalMinutes) * 100;
        const widthPct = Math.max(((endMin - startMin) / totalMinutes) * 100, 0.5);
        const hasUnauthorized = day.unauthorized_count > 0;

        return (
          <div key={day.date} className="flex items-center group">
            <div className="w-24 shrink-0 text-xs text-gray-600 font-medium text-right pr-3">
              {day.date.slice(5)} {/* Show MM-DD */}
            </div>
            <div className="flex-1 relative h-6 bg-gray-100 rounded overflow-hidden">
              <div
                className={`absolute top-0.5 bottom-0.5 rounded ${hasUnauthorized ? 'bg-gradient-to-r from-blue-500 to-red-400' : 'bg-blue-500'}`}
                style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                title={`${day.date}: ${day.first_seen} → ${day.last_seen} (${day.total_time})`}
              />
            </div>
            <div className="w-20 shrink-0 text-xs text-gray-500 text-right pl-2">
              {day.total_time}
            </div>
          </div>
        );
      })}

      {/* Legend */}
      <div className="flex items-center gap-4 mt-2 text-xs text-gray-500 pl-24">
        <div className="flex items-center gap-1">
          <div className="w-3 h-3 rounded bg-blue-500" />
          <span>Authorized only</span>
        </div>
        <div className="flex items-center gap-1">
          <div className="w-3 h-3 rounded bg-gradient-to-r from-blue-500 to-red-400" />
          <span>Has unauthorized access</span>
        </div>
      </div>
    </div>
  );
}
