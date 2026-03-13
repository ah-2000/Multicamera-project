'use client';

import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend,
} from 'recharts';
import type { CameraActivity } from '@/types';

interface Props {
  data: CameraActivity[];
}

const CustomTooltip = ({ active, payload }: any) => {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  return (
    <div className="bg-white border border-gray-200 rounded-lg shadow-lg p-3 text-sm">
      <p className="font-semibold text-gray-900 mb-1">{d.camera_name}</p>
      <p className="text-green-700">Authorized: {d.authorized_count}</p>
      <p className="text-red-700">Unauthorized: {d.unauthorized_count}</p>
      <p className="text-gray-600">Persons seen: {d.unique_persons}</p>
      <p className="text-gray-600">Avg confidence: {(d.avg_confidence * 100).toFixed(0)}%</p>
    </div>
  );
};

export default function CameraBarChart({ data }: Props) {
  if (!data.length) {
    return <p className="text-center text-gray-400 py-8">No camera data available</p>;
  }

  return (
    <ResponsiveContainer width="100%" height={Math.max(250, data.length * 55)}>
      <BarChart layout="vertical" data={data} margin={{ top: 5, right: 30, left: 0, bottom: 5 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
        <XAxis type="number" stroke="#64748b" fontSize={12} />
        <YAxis
          type="category"
          dataKey="camera_name"
          width={130}
          stroke="#64748b"
          fontSize={12}
          tick={{ fill: '#374151' }}
        />
        <Tooltip content={<CustomTooltip />} />
        <Legend
          formatter={(value: string) =>
            value === 'authorized_count' ? 'Authorized' : 'Unauthorized'
          }
        />
        <Bar dataKey="authorized_count" name="authorized_count" stackId="a" fill="#059669" radius={[0, 0, 0, 0]} barSize={24} />
        <Bar dataKey="unauthorized_count" name="unauthorized_count" stackId="a" fill="#dc2626" radius={[0, 6, 6, 0]} barSize={24} />
      </BarChart>
    </ResponsiveContainer>
  );
}
