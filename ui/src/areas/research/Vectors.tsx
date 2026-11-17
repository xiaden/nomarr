import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { VECTORS_HOW } from "@/copy/research";
import { api, unwrap } from "@/lib/api";
import { Card, CardTitle } from "@/ui/Card";
import { ConfirmButton } from "@/ui/Confirm";
import { Advanced, Explain } from "@/ui/Layers";

import { SectionThresholds } from "./SectionThresholds";

export function VectorsTab() {
  const queryClient = useQueryClient();
  const stats = useQuery({
    queryKey: ["research", "vectors"],
    queryFn: async () => unwrap(await api.GET("/api/web/vector/stats")).stats,
  });
  const done = () =>
    void queryClient.invalidateQueries({ queryKey: ["research", "vectors"] });
  const promote = useMutation({
    mutationFn: async (backbone_id: string) =>
      unwrap(
        await api.POST("/api/web/vector/promote", { body: { backbone_id } }),
      ),
    onSuccess: done,
  });
  const rebuild = useMutation({
    mutationFn: async (backbone_id: string) =>
      unwrap(
        await api.POST("/api/web/vector/rebuild-index", {
          body: { backbone_id },
        }),
      ),
    onSuccess: done,
  });
  const result = promote.data ?? rebuild.data;
  const error = promote.error ?? rebuild.error;

  return (
    <>
      <Card>
        <CardTitle>Embeddings</CardTitle>
        <Explain id="research.vectors" title="Hot, cold and the index">
          {VECTORS_HOW}
        </Explain>
        <table className="mt-3 w-full text-sm">
          <thead className="text-left text-xs uppercase tracking-wide text-faint">
            <tr>
              <th className="py-2 font-medium">Backbone</th>
              <th className="font-medium">Hot</th>
              <th className="font-medium">Cold</th>
              <th className="font-medium">Index</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {stats.data?.map((row) => (
              <tr key={row.backbone_id}>
                <td className="py-2 font-medium">{row.backbone_id}</td>
                <td className="tabular-nums">{row.hot_count}</td>
                <td className="tabular-nums">{row.cold_count}</td>
                <td className={row.index_exists ? "text-calm" : "text-accent"}>
                  {row.index_exists ? "ready" : "missing"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {stats.data?.length === 0 && (
          <p className="mt-2 text-sm text-muted">
            No embeddings yet — they appear as songs are analysed.
          </p>
        )}
        <Advanced id="research.vectors.tools" title="Maintenance">
          <div className="flex flex-col gap-3">
            {stats.data?.map((row) => (
              <div
                key={row.backbone_id}
                className="flex flex-wrap items-center gap-2 text-sm"
              >
                <span className="w-24 font-medium">{row.backbone_id}</span>
                <ConfirmButton
                  tone="quiet"
                  title={`Promote ${row.backbone_id} embeddings?`}
                  body="Moves every hot embedding into the cold store and its index. Similar-track search keeps working throughout."
                  confirmLabel="Promote"
                  disabled={promote.isPending || (row.hot_count ?? 0) === 0}
                  onConfirm={() => promote.mutate(row.backbone_id)}
                >
                  Promote {row.hot_count ?? 0}
                </ConfirmButton>
                <ConfirmButton
                  tone="quiet"
                  title={`Rebuild the ${row.backbone_id} index?`}
                  body="Drops and recreates the search index. On a large library this takes a while, and similar-track search is slower until it finishes."
                  confirmLabel="Rebuild"
                  disabled={rebuild.isPending}
                  onConfirm={() => rebuild.mutate(row.backbone_id)}
                >
                  Rebuild index
                </ConfirmButton>
              </div>
            ))}
            {result && <p className="text-sm text-muted">{result.message}</p>}
            {error && <p className="text-sm text-alert">{error.message}</p>}
          </div>
        </Advanced>
      </Card>
      <Card>
        <CardTitle>Sections</CardTitle>
        <SectionThresholds />
      </Card>
    </>
  );
}
