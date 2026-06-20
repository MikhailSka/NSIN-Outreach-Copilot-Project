import { Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";

import { channelColors, channelLabels } from "../../../lib/labels";

import type { ChannelMixChartProps } from "./ChannelMixChart.types";

/** FR-13 channel mix: the share of conversations by their origin channel. */
export function ChannelMixChart({ channelMix }: ChannelMixChartProps) {
  const data = channelMix.map((slice) => ({
    name: channelLabels[slice.channel],
    value: slice.count,
    color: channelColors[slice.channel],
  }));

  return (
    <section
      data-testid="analytics-channel-mix"
      className="glass overflow-hidden rounded-[18px] p-[22px]"
    >
      <h2 className="mb-4 text-base font-bold tracking-[-0.2px] text-fg">Channel mix</h2>
      <div className="h-72">
        <ResponsiveContainer width="100%" height="100%">
          {/* No outside pie labels (they clip long names like "LinkedIn" → "nkedIn").
              The channel name lives in the legend; counts surface via the tooltip. */}
          <PieChart margin={{ top: 8, right: 8, bottom: 8, left: 8 }}>
            <Pie data={data} dataKey="value" nameKey="name" cx="50%" cy="45%" outerRadius={80}>
              {data.map((slice) => (
                <Cell key={slice.name} fill={slice.color} />
              ))}
            </Pie>
            <Tooltip
              contentStyle={{
                borderRadius: 8,
                border: "1px solid rgba(171,159,242,0.24)",
                background: "#1a1726",
                color: "#ece9fb",
                fontSize: 12,
              }}
            />
            <Legend
              verticalAlign="bottom"
              height={32}
              wrapperStyle={{ color: "#a39fc9", fontSize: 12 }}
            />
          </PieChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}
