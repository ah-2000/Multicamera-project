'use client';

import type { HourlyHeatmapCell } from '@/types';

interface Props {
  data: HourlyHeatmapCell[];
}

const DAY_LABELS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

function getHeatColor(count: number, max: number): string {
  if (max === 0 || count === 0) return '#f1f5f9';
  const intensity = count / max;
  // Interpolate from light blue (#e0f2fe) to primary-600 (#0284c7)
  if (intensity < 0.25) return '#e0f2fe';
  if (intensity < 0.5) return '#7dd3fc';
  if (intensity < 0.75) return '#38bdf8';
  return '#0284c7';
}

export default function HourlyHeatmap({ data }: Props) {
  if (!data.length) {
    return <p className="text-center text-gray-400 py-8">No heatmap data available</p>;
  }

  // Build a lookup map: (day, hour) -> count
  const lookup: Record<string, number> = {};
  let maxCount = 0;
  for (const cell of data) {
    const key = `${cell.day_of_week}-${cell.hour}`;
    lookup[key] = cell.detection_count;
    if (cell.detection_count > maxCount) maxCount = cell.detection_count;
  }

  const hours = Array.from({ length: 24 }, (_, i) => i);

  return (
    <div className="overflow-x-auto">
      {/* Hour labels */}
      <div className="flex">
        <div className="w-10 shrink-0" />
        {hours.map((h) => (
          <div key={h} className="flex-1 min-w-[28px] text-center text-[10px] text-gray-500 pb-1">
            {h === 0 ? '12a' : h < 12 ? `${h}a` : h === 12 ? '12p' : `${h - 12}p`}
          </div>
        ))}
      </div>

      {/* Grid rows */}
      {DAY_LABELS.map((dayLabel, dayIdx) => (
        <div key={dayIdx} className="flex items-center gap-0">
          <div className="w-10 shrink-0 text-xs text-gray-600 font-medium text-right pr-2">
            {dayLabel}
          </div>
          {hours.map((hour) => {
            const count = lookup[`${dayIdx}-${hour}`] || 0;
            return (
              <div
                key={hour}
                className="flex-1 min-w-[28px] aspect-square m-[1px] rounded-sm cursor-default transition-transform hover:scale-110"
                style={{ backgroundColor: getHeatColor(count, maxCount) }}
                title={`${DAY_LABELS[dayIdx]} ${hour}:00 — ${count} detection${count !== 1 ? 's' : ''}`}
              />
            );
          })}
        </div>
      ))}

      {/* Legend */}
      <div className="flex items-center justify-end gap-1 mt-3 text-[10px] text-gray-500">
        <span>Less</span>
        {['#f1f5f9', '#e0f2fe', '#7dd3fc', '#38bdf8', '#0284c7'].map((color, i) => (
          <div key={i} className="w-4 h-4 rounded-sm" style={{ backgroundColor: color }} />
        ))}
        <span>More</span>
      </div>
    </div>
  );
}
