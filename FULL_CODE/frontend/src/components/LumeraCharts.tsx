import React from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const TOOLTIP_STYLE: React.CSSProperties = {
  background: "#FFFFFF",
  border: "1px solid #DCE5E8",
  borderRadius: 10,
  padding: "8px 12px",
  boxShadow: "0 12px 28px -14px rgba(24, 50, 74, 0.22)",
  fontSize: 12,
  color: "#18324A",
};

const CustomChartTooltip: React.FC<{ active?: boolean; payload?: any[]; label?: string }> = ({
  active,
  payload,
  label,
}) => {
  if (!active || !payload || payload.length === 0) return null;
  return (
    <div style={TOOLTIP_STYLE}>
      {label != null && <div style={{ fontWeight: 600, marginBottom: 4 }}>{label}</div>}
      {payload.map((entry, idx) => (
        <div key={idx} style={{ display: "flex", justifyContent: "space-between", gap: 12, color: "#526575" }}>
          <span>{entry.name}:</span>
          <strong className="num" style={{ color: "#18324A" }}>
            {typeof entry.value === "number" ? entry.value.toLocaleString() : entry.value}
          </strong>
        </div>
      ))}
    </div>
  );
};

export const ChartCardHeader: React.FC<{ title: string; subtitle: string; right?: React.ReactNode }> = ({
  title,
  subtitle,
  right,
}) => (
  <div className="panel-header" style={{ marginBottom: 10 }}>
    <div>
      <h2 className="panel-title">{title}</h2>
      <div className="panel-sub">{subtitle}</div>
    </div>
    {right}
  </div>
);

/** Overview Chart 1: Weekly discharges bar chart highlighting the active week */
export const WeeklyVolumeBarChart: React.FC<{
  weeks: { week: string; n_unique_entities: number; mean_calibrated_risk: number }[];
  selectedWeek: string;
}> = ({ weeks, selectedWeek }) => {
  if (!weeks || weeks.length === 0) return null;
  const data = weeks.map((w) => ({
    weekLabel: w.week.slice(5),
    week: w.week,
    patients: w.n_unique_entities,
  }));

  return (
    <div style={{ width: "100%", height: 220 }}>
      <ResponsiveContainer width="100%" height={220}>
        <BarChart data={data} margin={{ top: 8, right: 12, left: -12, bottom: 16 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(24,50,74,0.08)" vertical={false} />
          <XAxis
            dataKey="weekLabel"
            tick={{ fontSize: 10.5, fill: "#526575" }}
            tickLine={false}
            axisLine={{ stroke: "#DCE5E8" }}
            interval={4}
            label={{ value: "Discharge Week (MM-DD)", position: "insideBottom", offset: -10, fontSize: 11, fill: "#526575" }}
          />
          <YAxis
            tick={{ fontSize: 11, fill: "#526575" }}
            tickLine={false}
            axisLine={false}
            label={{ value: "Patients", angle: -90, position: "insideLeft", offset: 18, fontSize: 11, fill: "#526575" }}
          />
          <Tooltip content={<CustomChartTooltip />} />
          <Bar dataKey="patients" name="Unique Patients" radius={[5, 5, 0, 0]} isAnimationActive={false}>
            {data.map((entry) => (
              <Cell key={entry.week} fill={entry.week === selectedWeek ? "#287C78" : "#B9D7E8"} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
};

/** Overview Chart 2: Care coordination needs horizontal sorted bar chart */
export const InterventionBarsChart: React.FC<{
  items: { category: string; cnt: number }[];
}> = ({ items }) => {
  if (!items || items.length === 0) return <div style={{ fontSize: 13, color: "#526575" }}>No recommendations recorded.</div>;
  const sorted = [...items]
    .sort((a, b) => b.cnt - a.cnt)
    .slice(0, 5)
    .map((x) => ({
      name: x.category.length > 26 ? `${x.category.slice(0, 24)}…` : x.category,
      fullCategory: x.category,
      stays: x.cnt,
    }));

  return (
    <div style={{ width: "100%", height: 220 }}>
      <ResponsiveContainer width="100%" height={220}>
        <BarChart data={sorted} layout="vertical" margin={{ top: 4, right: 20, left: 10, bottom: 16 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(24,50,74,0.08)" horizontal={false} />
          <XAxis
            type="number"
            tick={{ fontSize: 11, fill: "#526575" }}
            tickLine={false}
            axisLine={{ stroke: "#DCE5E8" }}
            label={{ value: "Recommended Stays", position: "insideBottom", offset: -10, fontSize: 11, fill: "#526575" }}
          />
          <YAxis type="category" dataKey="name" width={155} tick={{ fontSize: 11.5, fill: "#18324A" }} tickLine={false} axisLine={false} />
          <Tooltip content={<CustomChartTooltip />} />
          <Bar dataKey="stays" name="Discharges" fill="#287C78" radius={[0, 6, 6, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
};

/** Patient Detail Drawer: Diverging Horizontal Log-Odds TreeSHAP Chart */
export const DivergingShapChart: React.FC<{
  riskIncreasing: { feature: string; readable: string; shap_log_odds_raw_model: number }[];
  protective: { feature: string; readable: string; shap_log_odds_raw_model: number }[];
}> = ({ riskIncreasing, protective }) => {
  const cleanLabel = (raw: string) => {
    const rounded = raw.replace(/(\d+\.\d{2})\d+/g, "$1");
    return rounded.length > 32 ? `${rounded.slice(0, 30)}…` : rounded;
  };
  const rows = [
    ...riskIncreasing.slice(0, 4).map((c) => ({
      label: cleanLabel(c.readable),
      shap: Number(Number(c.shap_log_odds_raw_model).toFixed(3)),
    })),
    ...protective.slice(0, 4).map((c) => ({
      label: cleanLabel(c.readable),
      shap: Number(Number(c.shap_log_odds_raw_model).toFixed(3)),
    })),
  ].sort((a, b) => b.shap - a.shap);

  if (rows.length === 0) return null;

  return (
    <div style={{ width: "100%", height: 245 }}>
      <ResponsiveContainer width="100%" height={245}>
        <BarChart data={rows} layout="vertical" margin={{ top: 6, right: 20, left: 10, bottom: 18 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(24,50,74,0.08)" horizontal={false} />
          <XAxis
            type="number"
            tick={{ fontSize: 11, fill: "#526575" }}
            axisLine={{ stroke: "#DCE5E8" }}
            label={{ value: "TreeSHAP Log-Odds (Left = Protective, Right = Risk-Increasing)", position: "insideBottom", offset: -12, fontSize: 10.5, fill: "#526575" }}
          />
          <YAxis type="category" dataKey="label" width={175} tick={{ fontSize: 11, fill: "#18324A" }} tickLine={false} axisLine={false} />
          <ReferenceLine x={0} stroke="#18324A" strokeWidth={1.2} />
          <Tooltip content={<CustomChartTooltip />} />
          <Bar dataKey="shap" name="SHAP log-odds" radius={[4, 4, 4, 4]} isAnimationActive={false}>
            {rows.map((r, i) => (
              <Cell key={i} fill={r.shap >= 0 ? "#C96A52" : "#287C78"} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
};

/** Insights Analytics: Dual-axis ComposedChart for 26-week volume vs calibrated risk */
export const WeeklyTrendComposedChart: React.FC<{
  weeks: { week: string; n_unique_entities: number; mean_calibrated_risk: number }[];
}> = ({ weeks }) => {
  if (!weeks || weeks.length === 0) return null;
  const data = weeks.map((w) => ({
    weekLabel: w.week.slice(5),
    patients: w.n_unique_entities,
    meanRiskPct: Number((w.mean_calibrated_risk * 100).toFixed(2)),
  }));

  return (
    <div style={{ width: "100%", height: 240 }}>
      <ResponsiveContainer width="100%" height={240}>
        <ComposedChart data={data} margin={{ top: 10, right: 16, left: -8, bottom: 18 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(24,50,74,0.08)" vertical={false} />
          <XAxis
            dataKey="weekLabel"
            interval={4}
            tick={{ fontSize: 11, fill: "#526575" }}
            label={{ value: "Test Cohort Week", position: "insideBottom", offset: -12, fontSize: 11, fill: "#526575" }}
          />
          <YAxis
            yAxisId="left"
            tick={{ fontSize: 11, fill: "#526575" }}
            label={{ value: "Unique Patients", angle: -90, position: "insideLeft", offset: 18, fontSize: 11, fill: "#526575" }}
          />
          <YAxis
            yAxisId="right"
            orientation="right"
            tick={{ fontSize: 11, fill: "#C96A52" }}
            label={{ value: "Mean Risk (%)", angle: 90, position: "insideRight", offset: 8, fontSize: 11, fill: "#C96A52" }}
          />
          <Tooltip content={<CustomChartTooltip />} />
          <Legend verticalAlign="top" height={28} wrapperStyle={{ fontSize: 12 }} />
          <Bar yAxisId="left" dataKey="patients" name="Discharged Patients" fill="#B9D7E8" radius={[4, 4, 0, 0]} isAnimationActive={false} />
          <Line yAxisId="right" type="monotone" dataKey="meanRiskPct" name="Mean Calibrated Risk (%)" stroke="#C96A52" strokeWidth={2.2} dot={{ r: 2.5 }} isAnimationActive={false} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
};

/** Insights Analytics: Subgroup Observed vs Mean Predicted Risk + Cohort ReferenceLine */
export const SubgroupComparisonChart: React.FC<{
  subgroups: Record<string, { observed_rate: number; mean_predicted: number; recall_at_50_pooled?: number }>;
}> = ({ subgroups }) => {
  const rows = Object.entries(subgroups).map(([grp, v]) => ({
    group: grp,
    observedPct: Number((v.observed_rate * 100).toFixed(2)),
    predictedPct: Number((v.mean_predicted * 100).toFixed(2)),
    recallPct: Number(((v.recall_at_50_pooled ?? 0) * 100).toFixed(1)),
  }));
  if (rows.length === 0) return null;
  const meanObs = rows.reduce((a, r) => a + r.observedPct, 0) / rows.length;

  return (
    <div style={{ width: "100%", height: 240 }}>
      <ResponsiveContainer width="100%" height={240}>
        <BarChart data={rows} margin={{ top: 10, right: 16, left: -8, bottom: 18 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(24,50,74,0.08)" vertical={false} />
          <XAxis
            dataKey="group"
            tick={{ fontSize: 11, fill: "#18324A" }}
            label={{ value: "Subgroup", position: "insideBottom", offset: -12, fontSize: 11, fill: "#526575" }}
          />
          <YAxis
            tick={{ fontSize: 11, fill: "#526575" }}
            label={{ value: "Rate (%)", angle: -90, position: "insideLeft", offset: 18, fontSize: 11, fill: "#526575" }}
          />
          <ReferenceLine y={Number(meanObs.toFixed(2))} stroke="#526575" strokeDasharray="4 4" label={{ value: "Mean", fontSize: 10, fill: "#526575" }} />
          <Tooltip content={<CustomChartTooltip />} />
          <Legend verticalAlign="top" height={28} wrapperStyle={{ fontSize: 12 }} />
          <Bar dataKey="observedPct" name="Observed Unplanned (%)" fill="#18324A" radius={[4, 4, 0, 0]} isAnimationActive={false} />
          <Bar dataKey="predictedPct" name="Mean Calibrated Pred (%)" fill="#287C78" radius={[4, 4, 0, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
};

/** Model Intelligence: 7-Model Benchmark Composite Chart */
export const ModelBenchmarkChart: React.FC<{
  bench: { model_name: string; strict_dev_primary: number; strict_dev_recall50: number }[];
}> = ({ bench }) => {
  if (!bench || bench.length === 0) return null;
  const rows = [...bench]
    .sort((a, b) => (b.strict_dev_primary || 0) - (a.strict_dev_primary || 0))
    .map((b) => ({
      model: b.model_name.replace("official_baseline_", "base_"),
      primary: Number((b.strict_dev_primary || 0).toFixed(4)),
    }));

  return (
    <div style={{ width: "100%", height: 225 }}>
      <ResponsiveContainer width="100%" height={225}>
        <BarChart data={rows} layout="vertical" margin={{ top: 6, right: 20, left: 10, bottom: 18 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(24,50,74,0.08)" horizontal={false} />
          <XAxis
            type="number"
            domain={[0.25, 0.45]}
            tick={{ fontSize: 11, fill: "#526575" }}
            label={{ value: "Strict Dev Primary Score (Uncalibrated Comparison)", position: "insideBottom", offset: -12, fontSize: 11, fill: "#526575" }}
          />
          <YAxis type="category" dataKey="model" width={130} tick={{ fontSize: 11.5, fill: "#18324A" }} />
          <Tooltip content={<CustomChartTooltip />} />
          <Bar dataKey="primary" name="Strict Dev Primary" radius={[0, 5, 5, 0]} isAnimationActive={false}>
            {rows.map((r) => (
              <Cell key={r.model} fill={r.model === "catboost" ? "#287C78" : "#B9D7E8"} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
};
