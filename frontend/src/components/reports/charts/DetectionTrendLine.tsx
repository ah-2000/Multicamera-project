'use client';

import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
} from 'recharts';
import type { DailyRecord } from '@/types';

interface Props {
  dailyRecords: DailyRecord[];
}

const CustomTooltip = ({ active, payload, label }: any) => {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  return (
    <div className="bg-white border border-gray-200 rounded-lg shadow-lg p-3 text-sm">
      <p className="font-semibold text-gray-900">{d.date}</p>
      <p className="text-blue-700">Detections: {d.total_detections}</p>
      <p className="text-green-700">Authorized: {d.authorized_count}</p>
      <p className="text-red-700">Unauthorized: {d.unauthorized_count}</p>
    </div>
  );
};

export default function DetectionTrendLine({ dailyRecords }: Props) {
  if (!dailyRecords.length) {
    return <p className="text-center text-gray-400 py-4">No data</p>;
  }

  return (
    <ResponsiveContainer width="100%" height={200}>
      <LineChart data={dailyRecords} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
        <XAxis
          dataKey="date"
          stroke="#64748b"
          fontSize={11}
          tickFormatter={(v) => v.slice(5)}
        />
        <YAxis stroke="#64748b" fontSize={11} />
        <Tooltip content={<CustomTooltip />} />
        <Line
          type="monotone"
          dataKey="total_detections"
          stroke="#0284c7"
          strokeWidth={2}
          dot={{ r: 3, fill: '#0284c7' }}
          activeDot={{ r: 5 }}
        />
      </LineChart>
    </ResponsiveContainer>
  );
}
