import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";

import { MOOD_PAIRS_HOW, RELATIONS_HOW } from "@/copy/explore";
import { api, unwrap } from "@/lib/api";
import { Card, CardTitle } from "@/ui/Card";
import { Label, Select } from "@/ui/Field";
import { Explain } from "@/ui/Layers";
import { Status } from "@/ui/Status";

const TIERS = ["strict", "regular", "loose"] as const;
const COLUMNS = ["genre", "artist", "album", "year"];

function Heat({ value, max, label }: { value: number; max: number; label: string }) {
  const strength = max > 0 ? value / max : 0;
  return (
    <td
      title={label}
      className="h-9 min-w-10 border border-bg text-center text-xs tabular-nums"
      style={{
        background: `color-mix(in oklab, var(--accent) ${Math.round(strength * 70)}%, var(--raised))`,
        color: strength > 0.55 ? "var(--accent-ink)" : "var(--muted)",
      }}
    >
      {value ? label.split(" ")[0] : ""}
    </td>
  );
}

function MoodsByTag() {
  const [tier, setTier] = useState<(typeof TIERS)[number]>("regular");
  const [column, setColumn] = useState("genre");
  const moods = useQuery({
    queryKey: ["explore", "moods", tier],
    queryFn: async () =>
      unwrap(
        await api.GET("/api/web/library/file/tag/mood-values", {
          // Every mood value: the matrix axis holds the whole mood vocabulary (TAG_MATRIX_MAX_AXIS_SPECS).
          params: { query: { mood_tier: `mood-${tier}` } },
        }),
      ).tag_keys,
  });
  const values = useQuery({
    queryKey: ["explore", "top-values", column],
    // The server lists values most used first.
    queryFn: async () =>
      unwrap(await api.GET("/api/web/tag-curation/value", { params: { query: { name: column, limit: 10 } } })).tags.map(
        (tag) => tag.value,
      ),
  });
  const matrix = useQuery({
    queryKey: ["explore", "co", tier, column, moods.data, values.data],
    enabled: !!moods.data?.length && !!values.data?.length,
    queryFn: async () =>
      unwrap(
        await api.POST("/api/web/analytics/tag-co-occurrences", {
          body: {
            x: (values.data ?? []).map((value) => ({ key: column, value })),
            y: (moods.data ?? []).map((value) => ({ key: `nom:mood-${tier}`, value })),
          },
        }),
      ),
  });
  const max = Math.max(0, ...(matrix.data?.matrix ?? []).flat());
  const waiting = moods.isLoading || values.isLoading || matrix.isLoading;
  const failure = moods.error ?? values.error ?? matrix.error;

  return (
    <Card>
      <CardTitle>Moods by tag</CardTitle>
      <div className="flex flex-wrap gap-3">
        <Label text="Mood tier">
          <Select value={tier} onChange={(event) => setTier(event.target.value as (typeof TIERS)[number])}>
            {TIERS.map((value) => (
              <option key={value}>{value}</option>
            ))}
          </Select>
        </Label>
        <Label text="Against">
          <Select value={column} onChange={(event) => setColumn(event.target.value)}>
            {COLUMNS.map((value) => (
              <option key={value}>{value}</option>
            ))}
          </Select>
        </Label>
      </div>
      <Explain id="explore.relations" title="Reading the grid">
        {RELATIONS_HOW}
      </Explain>
      {waiting && (
        <Status kind="loading" className="mt-4">
          Counting songs for each pair. This can take up to 15 seconds on a large library.
        </Status>
      )}
      {failure && (
        <Status kind="error" className="mt-4">
          Couldn't count the moods by tag: {failure.message}
        </Status>
      )}
      {matrix.data && (
        <div className="mt-4 overflow-x-auto">
          <table className="border-collapse text-sm">
            <thead>
              <tr>
                <th />
                {matrix.data.x.map((cell) => (
                  <th key={cell.value} className="h-28 align-bottom text-xs font-normal text-muted">
                    <div className="w-9 origin-bottom-left translate-x-4 -rotate-45 whitespace-nowrap">
                      {cell.value}
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {matrix.data.y.map((row, rowIndex) => (
                <tr key={row.value}>
                  <th className="pr-3 text-right text-xs font-normal whitespace-nowrap">{row.value}</th>
                  {matrix.data.x.map((cell, cellIndex) => {
                    const value = matrix.data.matrix[rowIndex]?.[cellIndex] ?? 0;
                    return (
                      <Heat
                        key={cell.value}
                        value={value}
                        max={max}
                        label={`${value} songs: ${row.value} + ${cell.value}`}
                      />
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {moods.isSuccess && moods.data.length === 0 && (
        <p className="mt-3 text-sm text-muted">No songs have {tier} moods yet.</p>
      )}
    </Card>
  );
}

function MoodPairs() {
  const correlations = useQuery({
    queryKey: ["explore", "mood-pairs"],
    queryFn: async () =>
      unwrap(await api.GET("/api/web/analytics/tag-correlations")).mood_correlations as Record<
        string,
        Record<string, number>
      >,
  });
  const moods = useMemo(() => Object.keys(correlations.data ?? {}).sort(), [correlations.data]);
  if (!moods.length && !correlations.isLoading && !correlations.error) return null;
  return (
    <Card>
      <CardTitle>Moods that travel together</CardTitle>
      <Explain id="explore.mood-pairs" title="Reading the grid">
        {MOOD_PAIRS_HOW}
      </Explain>
      {correlations.isLoading && (
        <Status kind="loading" className="mt-4">
          Comparing moods. This can take a while on a large library.
        </Status>
      )}
      {correlations.error && (
        <Status kind="error" className="mt-4">
          Couldn't compare moods: {correlations.error.message}
        </Status>
      )}
      <div className="mt-4 overflow-x-auto">
        <table className="border-collapse text-sm">
          <thead>
            <tr>
              <th />
              {moods.map((mood) => (
                <th key={mood} className="h-28 align-bottom text-xs font-normal text-muted">
                  <div className="w-9 origin-bottom-left translate-x-4 -rotate-45 whitespace-nowrap">{mood}</div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {moods.map((row) => (
              <tr key={row}>
                <th className="pr-3 text-right text-xs font-normal whitespace-nowrap">{row}</th>
                {moods.map((column) => {
                  const share = correlations.data?.[row]?.[column] ?? 0;
                  return (
                    <Heat
                      key={column}
                      value={share}
                      max={1}
                      label={`${Math.round(share * 100)}% of ${row} songs are also ${column}`}
                    />
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

/** The two grids of Explore's Charts: moods against a tag, and moods against each other. */
export function Relations() {
  return (
    <>
      <MoodsByTag />
      <MoodPairs />
    </>
  );
}
