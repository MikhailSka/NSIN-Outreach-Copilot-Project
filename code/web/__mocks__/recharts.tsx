// Manual mock for Recharts used across analytics tests.
//
// Recharts relies on layout measurement (ResizeObserver / getBoundingClientRect)
// that jsdom does not implement, so its real charts render empty in tests. This
// mock swaps every chart/primitive for a plain <div> that echoes the data length
// and key props via data-* attributes, letting tests assert the WIRING (how many
// points/bars/slices were passed) without a real SVG renderer.
import type { ReactNode } from "react";

interface ChartProps {
  data?: unknown[];
  children?: ReactNode;
  [key: string]: unknown;
}

interface SeriesProps {
  dataKey?: string | number;
  name?: string;
  [key: string]: unknown;
}

function chart(testId: string) {
  return function Chart({ data = [], children }: ChartProps) {
    return (
      <div data-testid={testId} data-points={data.length}>
        {children}
      </div>
    );
  };
}

function series(testId: string) {
  return function Series({ dataKey, name }: SeriesProps) {
    return (
      <div
        data-testid={testId}
        data-key={dataKey === undefined ? undefined : String(dataKey)}
        data-name={name}
      />
    );
  };
}

function passthrough(testId: string) {
  return function Passthrough({ children }: { children?: ReactNode }) {
    return <div data-testid={testId}>{children}</div>;
  };
}

function noop(testId: string) {
  return function Noop() {
    return <div data-testid={testId} />;
  };
}

// Containers / charts
export const ResponsiveContainer = passthrough("recharts-responsive-container");
export const BarChart = chart("recharts-bar-chart");
export const LineChart = chart("recharts-line-chart");
export const AreaChart = chart("recharts-area-chart");
export const PieChart = passthrough("recharts-pie-chart");

// Series
export const Bar = series("recharts-bar");
export const Line = series("recharts-line");
export const Area = series("recharts-area");
export const Pie = chart("recharts-pie");
export const Cell = noop("recharts-cell");

// Axes / decorations
export const XAxis = noop("recharts-xaxis");
export const YAxis = noop("recharts-yaxis");
export const CartesianGrid = noop("recharts-grid");
export const Tooltip = noop("recharts-tooltip");
export const Legend = noop("recharts-legend");
export const LabelList = noop("recharts-labellist");
