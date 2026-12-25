import { useMemo, useState } from "react";
import { Area, AreaChart, ReferenceArea, ResponsiveContainer, Tooltip, XAxis } from "recharts";

import { CALIBRATION_HOW, CALIBRATION_MOVED, HISTOGRAM_HOW, MOOD_CHANGES_HOW, NO_HISTOGRAM } from "@/copy/research";
import type { components } from "@/lib/api-schema";
import { token } from "@/lib/cn";
import { useCalibration } from "@/lib/calibration";
import { Card, CardTitle } from "@/ui/Card";
import { useThemeVersion } from "@/lib/theme";
import { Explain } from "@/ui/Layers";
import { ProgressBar } from "@/ui/Progress";

import { formatCount } from "@/lib/format";

type Histogram = components["schemas"]["ShippedCalibrationOutput"];

/** The shipped spread counts songs in equal steps of the raw score from 0 to 1. */
function steps(item: Histogram) {
  const count = item.spread.length;
  return item.spread.map((songs, index) => ({ x: (index + 0.5) / count, count: songs }));
}

function HistogramCard({ item }: { item: Histogram }) {
  useThemeVersion(); // re-render on theme change so token() colours follow
  const data = useMemo(() => steps(item), [item]);
  const p5 = item.p5;
  const p95 = item.p95;
  const total = item.spread.reduce((sum, songs) => sum + songs, 0);
  return (
    <div className="rounded-lg bg-raised p-3">
      <div className="flex items-baseline justify-between gap-2">
        <span className="font-medium">{item.label}</span>
      </div>
      {total > 0 ? (
        <>
          <div className="h-24">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data} margin={{ top: 6, right: 0, bottom: 0, left: 0 }}>
                <XAxis dataKey="x" type="number" domain={[0, 1]} hide />
                <ReferenceArea x1={p5} x2={p95} fill={token("accent")} fillOpacity={0.12} />
                <Tooltip
                  formatter={(value) => [value, "songs"]}
                  labelFormatter={(x) => `raw ≈ ${Number(x).toFixed(2)}`}
                  contentStyle={{ background: "var(--surface)", border: "1px solid var(--line)" }}
                />
                <Area
                  dataKey="count"
                  type="step"
                  stroke={token("accent")}
                  fill={token("accent")}
                  fillOpacity={0.35}
                  isAnimationActive={false}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
          <p className="text-xs tabular-nums text-muted">
            p5 {p5.toFixed(3)} · p95 {p95.toFixed(3)}
          </p>
        </>
      ) : (
        <p className="mt-2 text-xs text-muted">{NO_HISTOGRAM}</p>
      )}
    </div>
  );
}

export function CalibrationTab() {
  const { shipped, apply } = useCalibration();
  const [head, setHead] = useState<string | null>(null);

  const byHead = useMemo(() => {
    const groups = new Map<string, Histogram[]>();
    for (const item of shipped.data?.outputs ?? []) groups.set(item.head, [...(groups.get(item.head) ?? []), item]);
    return [...groups.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [shipped.data]);
  const changes = useMemo(
    () =>
      (apply.data?.mood_changes ?? [])
        .filter((change) => change.before !== change.after)
        .sort(
          (a, b) =>
            Math.abs(b.after - b.before) - Math.abs(a.after - a.before) ||
            a.mood.localeCompare(b.mood) ||
            a.tier.localeCompare(b.tier),
        ),
    [apply.data],
  );

  return (
    <div className="flex flex-col gap-5">
      <Card>
        <CardTitle>Calibration</CardTitle>
        {shipped.data && (
          <p className="text-sm text-muted">
            Release {shipped.data.release}, measured on {formatCount(shipped.data.songs)} songs.
          </p>
        )}
        <Explain id="research.calibration" title="What calibration does">
          {CALIBRATION_HOW}
        </Explain>
        {apply.data?.is_running && (
          <div className="mt-3 text-sm">
            Updating moods ({apply.data.completed_files}/{apply.data.total_files})
            <ProgressBar done={apply.data.completed_files} total={apply.data.total_files} />
          </div>
        )}
        <p className="mt-3 text-sm text-muted">{CALIBRATION_MOVED}</p>
      </Card>

      <Card>
        <CardTitle>What the last mood update changed</CardTitle>
        {apply.data?.mood_changes?.length ? (
          changes.length ? (
            <>
              <p className="mb-2 text-xs text-muted">Largest change first.</p>
              <ul className="divide-y divide-line text-sm">
                {changes.map((change) => (
                  <li key={`${change.mood}-${change.tier}`} className="flex justify-between py-1.5">
                    <span>
                      {change.mood} <span className="text-muted">· {change.tier}</span>
                    </span>
                    <span className="tabular-nums">
                      {formatCount(change.before)} → {formatCount(change.after)}{" "}
                      <span className={change.after > change.before ? "text-calm" : "text-alert"}>
                        ({change.after > change.before ? "+" : ""}
                        {formatCount(change.after - change.before)})
                      </span>
                    </span>
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <p className="text-sm text-muted">The last update left every mood count where it was.</p>
          )
        ) : (
          <p className="text-sm text-muted">Nothing recorded yet — it appears after moods are next updated.</p>
        )}
        <Explain id="research.mood-changes" title="How to read this">
          {MOOD_CHANGES_HOW}
        </Explain>
      </Card>

      <Card>
        <CardTitle>Score spread per head</CardTitle>
        <Explain id="research.histograms" title="Reading the charts">
          {HISTOGRAM_HOW}
        </Explain>
        <div className="mt-3 flex flex-col divide-y divide-line">
          {byHead.map(([name, items]) => (
            <div key={name} className="py-2">
              <button
                type="button"
                className="w-full text-left font-medium hover:text-accent"
                onClick={() => setHead(head === name ? null : name)}
              >
                {name}{" "}
                <span className="text-sm font-normal text-muted">
                  · {items.length} {items.length === 1 ? "label" : "labels"}
                </span>
              </button>
              {head === name && (
                <div className="mt-3 grid gap-3 sm:grid-cols-2">
                  {items.map((item) => (
                    <HistogramCard key={`${item.head}-${item.label}`} item={item} />
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
