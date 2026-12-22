import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Area, AreaChart, ReferenceArea, ResponsiveContainer, Tooltip, XAxis } from "recharts";

import { CALIBRATION_HOW, HISTOGRAM_HOW, MOOD_CHANGES_HOW, NO_HISTOGRAM } from "@/copy/research";
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { token } from "@/lib/cn";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { useThemeVersion } from "@/lib/theme";
import { Advanced, Explain } from "@/ui/Layers";
import { ProgressBar } from "@/ui/Progress";

import { HeadThresholds } from "./Thresholds";
import { Status } from "@/ui/Status";
import { formatCount } from "@/lib/format";

type Histogram = components["schemas"]["CalibrationHistogramItem"];
const BUCKETS = 50;

/** Re-bucket the stored fine histogram (up to 10 000 bins) into BUCKETS for display. */
function coarse(item: Histogram) {
  const counts = new Array<number>(BUCKETS).fill(0);
  for (const bin of item.histogram_bins as { val: number; count: number }[]) {
    counts[Math.min(BUCKETS - 1, Math.floor(bin.val * BUCKETS))] += bin.count;
  }
  return counts.map((count, index) => ({ x: (index + 0.5) / BUCKETS, count }));
}

function HistogramCard({ item }: { item: Histogram }) {
  useThemeVersion(); // re-render on theme change so token() colours follow
  const data = useMemo(() => coarse(item), [item]);
  const p5 = item.p5 ?? 0;
  const p95 = item.p95 ?? 1;
  return (
    <div className="rounded-lg bg-raised p-3">
      <div className="flex items-baseline justify-between gap-2">
        <span className="font-medium">{item.label}</span>
        <span className="text-xs tabular-nums text-muted">n = {formatCount(item.n)}</span>
      </div>
      {item.n > 0 ? (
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
  const queryClient = useQueryClient();
  const histograms = useQuery({
    queryKey: ["research", "histograms"],
    queryFn: async () => unwrap(await api.GET("/api/web/calibration/histogram")).calibrations,
  });
  const status = useQuery({
    queryKey: ["research", "calibration-status"],
    queryFn: async () => unwrap(await api.GET("/api/web/calibration/status")),
  });
  const generation = useQuery({
    queryKey: ["research", "generation"],
    queryFn: async () => unwrap(await api.GET("/api/web/calibration/histogram/status")),
    refetchInterval: (query) => (query.state.data?.is_running ? 1500 : false),
  });
  const apply = useQuery({
    queryKey: ["research", "apply"],
    queryFn: async () => unwrap(await api.GET("/api/web/calibration/apply/status")),
    refetchInterval: (query) => (query.state.data?.is_running ? 1500 : false),
  });
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["research"] });
  const generate = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/calibration/histogram/start")),
    onSuccess: refresh,
  });
  const applyNow = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/calibration/apply/start")),
    onSuccess: refresh,
  });
  const [head, setHead] = useState<string | null>(null);

  const byHead = useMemo(() => {
    const groups = new Map<string, Histogram[]>();
    for (const item of histograms.data ?? []) groups.set(item.head_name, [...(groups.get(item.head_name) ?? []), item]);
    return [...groups.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [histograms.data]);
  const empty = (histograms.data ?? []).filter((item) => item.n === 0).length;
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
        <p className="text-sm text-muted">
          {status.data?.last_run
            ? `Last generated ${new Date(status.data.last_run).toLocaleString()}.`
            : "Calibration hasn't been generated yet."}{" "}
          {status.data?.libraries?.map((library) => (
            <span key={library.library_id}>
              {library.library_name}: {formatCount(library.current_count)} of {formatCount(library.total_files)} songs
              use the current calibration.{" "}
            </span>
          ))}
        </p>
        {histograms.data && empty > 0 && (
          <p className="mt-2 text-sm text-accent">
            {empty === histograms.data.length
              ? "No label"
              : `${formatCount(empty)} of ${formatCount(histograms.data.length)} labels`}{" "}
            had any song scores to measure, so{" "}
            {empty === histograms.data.length
              ? "calibration currently changes nothing"
              : "those labels are left unscaled"}
            .
          </p>
        )}
        <Explain id="research.calibration" title="What calibration does">
          {CALIBRATION_HOW}
        </Explain>
        {generation.data?.is_running && (
          <div className="mt-3 text-sm">
            Measuring {generation.data.current_head ?? "…"} ({generation.data.completed_heads}/
            {generation.data.total_heads})
            <ProgressBar done={generation.data.completed_heads} total={generation.data.total_heads} />
          </div>
        )}
        {apply.data?.is_running && (
          <div className="mt-3 text-sm">
            Re-deciding moods ({apply.data.completed_files}/{apply.data.total_files})
            <ProgressBar done={apply.data.completed_files} total={apply.data.total_files} />
          </div>
        )}
        <Advanced id="research.calibration.run" title="Run by hand">
          <p className="text-sm text-muted">
            Nomarr regenerates and applies calibration on its own once a library finishes analysis. Run it by hand after
            changing models or to see the effect straight away.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Button
              size="sm"
              disabled={generation.data?.is_running || generate.isPending}
              onClick={() => generate.mutate()}
            >
              Measure again
            </Button>
            <Button size="sm" disabled={apply.data?.is_running || applyNow.isPending} onClick={() => applyNow.mutate()}>
              Apply to songs
            </Button>
          </div>
          {(generate.error ?? applyNow.error) && (
            <Status kind="error" className="mt-2">
              {(generate.error ?? applyNow.error)?.message}
            </Status>
          )}
        </Advanced>
      </Card>

      <Advanced id="research.thresholds.edit" title="Tier thresholds per head">
        <HeadThresholds />
      </Advanced>

      <Card>
        <CardTitle>What calibration changed</CardTitle>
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
            <p className="text-sm text-muted">The last apply left every mood count where it was.</p>
          )
        ) : (
          <p className="text-sm text-muted">Nothing recorded yet — it appears after calibration is next applied.</p>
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
                    <HistogramCard key={`${item.model_key}-${item.label}`} item={item} />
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
