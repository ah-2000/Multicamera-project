'use client';

import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell,
} from 'recharts';
import type { PersonReport } from '@/types';

interface Props {
  persons: PersonReport[];
}

const COLORS = ['#0284c7', '#0369a1', '#0c4a6e', '#075985', '#0ea5e9', '#38bdf8', '#7dd3fc', '#bae6fd', '#0284c7', '#0369a1'];

const CustomTooltip = ({ active, payload }: any) => {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  return (
    <div className="bg-white border border-gray-200 rounded-lg shadow-lg p-3 text-sm">
      <p className="font-semibold text-gray-900">{d.person_name}</p>
      <p className="text-gray-600">Total time: <span className="font-medium text-blue-700">{d.total_time_all_days}</span></p>
      <p className="text-gray-600">Days present: <span className="font-medium">{d.total_days}</span></p>
    </div>
  );
};

export default function PersonTimeBarChart({ persons }: Props) {
  if (!persons.length) {
    return <p className="text-center text-gray-400 py-8">No person data available</p>;
  }

  const sorted = [...persons]
    .sort((a, b) => b.total_seconds_all_days - a.total_seconds_all_days)
    .slice(0, 10)
    .map((p) => ({
      ...p,
      hours: Math.round((p.total_seconds_all_days / 3600) * 10) / 10,
    }));

  return (
    <ResponsiveContainer width="100%" height={Math.max(250, sorted.length * 45)}>
      <BarChart layout="vertical" data={sorted} margin={{ top: 5, right: 30, left: 0, bottom: 5 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
        <XAxis
          type="number"
          stroke="#64748b"
          fontSize={12}
          tickFormatter={(v) => `${v}h`}
        />
        <YAxis
          type="category"
          dataKey="person_name"
          width={110}
          stroke="#64748b"
          fontSize={12}
          tick={{ fill: '#374151' }}
        />
        <Tooltip content={<CustomTooltip />} />
        <Bar dataKey="hours" radius={[0, 6, 6, 0]} barSize={28}>
          {sorted.map((_, index) => (
            <Cell key={index} fill={COLORS[index % COLORS.length]} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
