'use client';

import { PieChart, Pie, Cell, Tooltip, ResponsiveContainer, Legend } from 'recharts';

interface Props {
  authorized: number;
  unauthorized: number;
}

const COLORS = ['#059669', '#dc2626'];

const CustomTooltip = ({ active, payload }: any) => {
  if (!active || !payload?.length) return null;
  const item = payload[0];
  return (
    <div className="bg-white border border-gray-200 rounded-lg shadow-lg p-3 text-sm">
      <p style={{ color: item.payload.fill }} className="font-medium">
        {item.name}: {item.value} ({((item.value / (item.payload.total)) * 100).toFixed(1)}%)
      </p>
    </div>
  );
};

const renderCustomLabel = ({ cx, cy, authorized, unauthorized }: any) => {
  const total = authorized + unauthorized;
  return (
    <text x={cx} y={cy} textAnchor="middle" dominantBaseline="central">
      <tspan x={cx} dy="-8" fontSize="24" fontWeight="bold" fill="#111827">
        {total}
      </tspan>
      <tspan x={cx} dy="22" fontSize="12" fill="#6b7280">
        Total
      </tspan>
    </text>
  );
};

export default function AuthorizationPieChart({ authorized, unauthorized }: Props) {
  const total = authorized + unauthorized;
  if (total === 0) {
    return <p className="text-center text-gray-400 py-8">No data available</p>;
  }

  const data = [
    { name: 'Authorized', value: authorized, fill: COLORS[0], total },
    { name: 'Unauthorized', value: unauthorized, fill: COLORS[1], total },
  ];

  return (
    <ResponsiveContainer width="100%" height={280}>
      <PieChart>
        <Pie
          data={data}
          cx="50%"
          cy="50%"
          innerRadius={65}
          outerRadius={100}
          paddingAngle={3}
          dataKey="value"
        >
          {data.map((entry, index) => (
            <Cell key={index} fill={COLORS[index]} />
          ))}
        </Pie>
        <Tooltip content={<CustomTooltip />} />
        <Legend
          verticalAlign="bottom"
          iconType="circle"
          formatter={(value: string) => <span className="text-sm text-gray-700">{value}</span>}
        />
        {/* Center label */}
        <text x="50%" y="45%" textAnchor="middle" dominantBaseline="central" fontSize="24" fontWeight="bold" fill="#111827">
          {total}
        </text>
        <text x="50%" y="55%" textAnchor="middle" dominantBaseline="central" fontSize="12" fill="#6b7280">
          Total
        </text>
      </PieChart>
    </ResponsiveContainer>
  );
}
