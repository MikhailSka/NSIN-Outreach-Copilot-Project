import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { VolumeChartProps } from "./VolumeChart.types";

/** FR-13 volume over time: new conversations per day as a filled area. */
export function VolumeChart({ volumeOverTime }: VolumeChartProps) {
  return (
    <section
      data-testid="analytics-volume"
      className="glass overflow-hidden rounded-[18px] p-[22px]"
    >
      <h2 className="mb-4 text-base font-bold tracking-[-0.2px] text-fg">Conversation volume</h2>
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={volumeOverTime} margin={{ left: 8, right: 16 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(171,159,242,0.12)" />
            <XAxis dataKey="date" tickLine={false} tick={{ fill: "#a39fc9", fontSize: 12 }} />
            <YAxis
              allowDecimals={false}
              width={32}
              tickLine={false}
              axisLine={false}
              tick={{ fill: "#807ca8", fontSize: 12 }}
            />
            <Tooltip
              contentStyle={{
                borderRadius: 8,
                border: "1px solid rgba(171,159,242,0.24)",
                background: "#1a1726",
                color: "#ece9fb",
                fontSize: 12,
              }}
            />
            <Area
              type="monotone"
              dataKey="count"
              name="Conversations"
              stroke="#ab9ff2"
              fill="rgba(171,159,242,0.22)"
              strokeWidth={2}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}
