import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, GitCompare, Trash2 } from "lucide-react";
import { useState } from "react";

import { DUPLICATES_HOW, DUPLICATES_INTRO, DUPLICATES_REMOVE_WARNING } from "@/copy/curate";
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { formatCount } from "@/lib/format";
import { useLastPageIfPast } from "@/lib/paging";
import { songLabel, toPlayable } from "@/lib/songs";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { ConfirmButton } from "@/ui/Confirm";
import { Advanced, Explain } from "@/ui/Layers";
import { PlayButton } from "@/ui/PlayButton";
import { Segmented } from "@/ui/Segmented";
import { Status } from "@/ui/Status";

import { useUndo } from "./undo";

type Group = components["schemas"]["DuplicateGroupResponse"];
type Member = components["schemas"]["DuplicateMemberResponse"];
type Strength = Group["strength"];

const PAGE = 25;
const FILTERS = ["all", "recording", "fingerprint", "sound"] as const;
const FILTER_LABELS = {
  all: "All",
  recording: "Same recording",
  fingerprint: "Identical fingerprint",
  sound: "Sounds the same",
} as const;
const EVIDENCE_LABELS: Record<Strength, string> = {
  recording: "Same MusicBrainz recording",
  fingerprint: "Identical fingerprint",
  sound: "Sounds the same",
};

function bytes(count: number): string {
  const units = ["B", "KB", "MB", "GB"];
  let value = count;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(unit >= 2 ? 1 : 0)} ${units[unit]}`;
}

function format(member: Member): string {
  const dot = member.path.lastIndexOf(".");
  return dot < 0 ? "?" : member.path.slice(dot + 1).toUpperCase();
}

function kbps(member: Member): string {
  if (!member.duration_seconds) return "";
  return `${Math.round((member.file_size * 8) / member.duration_seconds / 1000)} kbps`;
}

function length(seconds: number | null | undefined): string {
  if (seconds == null) return "";
  return `${Math.floor(seconds / 60)}:${String(Math.round(seconds % 60)).padStart(2, "0")}`;
}

function GroupCard({ group }: { group: Group }) {
  const suggested = group.members.find((m) => m.suggested_keeper) ?? group.members[0];
  const [keep, setKeep] = useState(suggested?.file_id ?? "");
  const queryClient = useQueryClient();
  const undo = useUndo();
  const key = `duplicates:${group.members.map((m) => m.file_id).join(",")}`;
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["curate", "duplicates"] });
  const keepBoth = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST("/api/web/duplicates/keep-both", { body: { song_ids: group.members.map((m) => m.file_id) } }),
      ),
    onSuccess: () => void refresh(),
  });
  const remove = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST("/api/web/duplicates/remove", {
          body: {
            keep_song_id: keep,
            remove_song_ids: group.members.filter((m) => m.file_id !== keep).map((m) => m.file_id),
          },
        }),
      ),
    onSuccess: () => void refresh(),
  });
  if (undo.isGone(key)) return null;
  const others = group.members.length - 1;
  return (
    <Card className="p-0">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-3">
        <CardTitle aside={<span className="text-sm text-muted">{formatCount(group.members.length)} files</span>}>
          {EVIDENCE_LABELS[group.strength]}
        </CardTitle>
        <div className="flex flex-wrap gap-1">
          {group.evidence.map((kind) => (
            <span key={kind} className="rounded-full bg-raised px-2.5 py-0.5 text-xs text-muted">
              {EVIDENCE_LABELS[kind]}
            </span>
          ))}
        </div>
      </div>
      <ul className="divide-y divide-line">
        {group.members.map((member) => (
          <li key={member.file_id} className="flex items-start gap-2 px-4 py-2">
            <input
              type="radio"
              className="mt-2 accent-accent"
              name={key}
              aria-label={`Keep ${songLabel(member)} (${format(member)})`}
              checked={keep === member.file_id}
              onChange={() => setKeep(member.file_id)}
            />
            <PlayButton song={toPlayable(member)} />
            <div className="min-w-0 flex-1">
              <p className="truncate">
                {songLabel(member)} <span className="text-muted">· {member.artist}</span>
                {member.suggested_keeper && (
                  <span className="ml-2 rounded-full bg-accent/10 px-2 py-0.5 text-xs text-accent">Suggested</span>
                )}
              </p>
              <p className="truncate text-xs text-muted" title={member.path}>
                {[member.album, format(member), kbps(member), bytes(member.file_size), length(member.duration_seconds)]
                  .filter(Boolean)
                  .join(" · ")}
                {member.duration_diff_s != null && member.duration_diff_s >= 0.5 && (
                  <> · {member.duration_diff_s.toFixed(1)} s different in length</>
                )}
              </p>
              {member.sound_doubt && (
                <p className="text-xs text-alert">
                  Sounds different from the suggested copy
                  {member.sound_similarity != null && ` (${member.sound_similarity.toFixed(2)})`}: it may not be the
                  same recording.
                </p>
              )}
              <Advanced id="curate.duplicates.where" title="Where it is">
                <p className="break-all text-xs text-muted">{member.path}</p>
                {member.recording_id && <p className="break-all font-mono text-xs text-muted">{member.recording_id}</p>}
              </Advanced>
            </div>
          </li>
        ))}
      </ul>
      {group.truncated > 0 && (
        <p className="border-t border-line px-4 py-2 text-xs text-muted">
          {formatCount(group.truncated)} more files tie to this group and are not listed: a group this large usually
          means a bad match.
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2 border-t border-line px-4 py-3">
        <Button
          size="sm"
          tone="ghost"
          disabled={keepBoth.isPending}
          onClick={() =>
            undo.schedule(key, `Kept all ${formatCount(group.members.length)} copies`, () => keepBoth.mutateAsync())
          }
        >
          Keep both
        </Button>
        <ConfirmButton
          tone="quiet"
          title={`Delete ${others} file${others === 1 ? "" : "s"}?`}
          body={DUPLICATES_REMOVE_WARNING}
          confirmLabel={`Delete ${others} file${others === 1 ? "" : "s"}`}
          disabled={remove.isPending || !keep}
          onConfirm={() => remove.mutate()}
        >
          <Trash2 className="size-4" /> Remove the {others === 1 ? "other" : `other ${others}`}
        </ConfirmButton>
        {remove.isError && (
          <Status kind="error" className="w-full">
            {remove.error.message}
          </Status>
        )}
        {remove.isSuccess && remove.data.failed.length > 0 && (
          <Status
            kind="error"
            className="w-full"
            next="Scan the library or check the file's permissions, then try again."
          >
            Could not delete {remove.data.failed.map((f) => `${f.path} (${f.reason})`).join("; ")}
          </Status>
        )}
      </div>
    </Card>
  );
}

/** Songs that are the same recording held more than once, with the evidence and the choice. */
export function Duplicates() {
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>("all");
  const [page, setPage] = useState(0);
  const list = useQuery({
    queryKey: ["curate", "duplicates", filter, page],
    queryFn: async () =>
      unwrap(
        await api.GET("/api/web/duplicates", {
          params: { query: { offset: page * PAGE, limit: PAGE, strength: filter === "all" ? undefined : filter } },
        }),
      ),
  });
  const data = list.data;
  const pages = data ? Math.max(1, Math.ceil(data.total_groups / PAGE)) : 1;
  useLastPageIfPast(page, setPage, data?.total_groups, PAGE);
  return (
    <>
      <Explain id="curate.duplicates" title="What counts as a duplicate?">
        <p className="mb-2">{DUPLICATES_INTRO}</p>
        {DUPLICATES_HOW}
      </Explain>
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Segmented
            label="Evidence"
            value={filter}
            options={FILTERS}
            labels={FILTER_LABELS}
            onChange={(next) => {
              setFilter(next);
              setPage(0);
            }}
            className="flex-wrap"
          />
          {data && (
            <span className="text-sm text-muted">
              <Copy className="mr-1 inline size-4" />
              {formatCount(data.total_groups)} group{data.total_groups === 1 ? "" : "s"},{" "}
              {formatCount(data.total_extra_copies)} extra file{data.total_extra_copies === 1 ? "" : "s"}
              {data.reviewed_groups > 0 && ` · ${formatCount(data.reviewed_groups)} kept both`}
            </span>
          )}
        </div>
        {data && !data.sound_index_ready && (
          <p className="mt-3 text-sm text-muted">
            <GitCompare className="mr-1 inline size-4" />
            The sound index is still being built, so copies in different formats are not found yet. Groups from tags and
            fingerprints are listed.
          </p>
        )}
      </Card>
      {list.isPending && (
        <Card>
          <Status kind="loading">Looking for duplicates…</Status>
        </Card>
      )}
      {list.isError && (
        <Card>
          <Status kind="error">{list.error.message}</Status>
        </Card>
      )}
      {data && data.groups.length === 0 && !(page > 0 && data.total_groups > 0) && (
        <Card>
          <Status kind="empty">No duplicates found.</Status>
        </Card>
      )}
      {data?.groups.map((group) => (
        <GroupCard key={group.members.map((m) => m.file_id).join(",")} group={group} />
      ))}
      {data && pages > 1 && (
        <div className="flex items-center justify-center gap-3 text-sm text-muted">
          <Button size="sm" tone="ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>
            Previous
          </Button>
          Page {page + 1} of {pages}
          <Button size="sm" tone="ghost" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>
            Next
          </Button>
        </div>
      )}
    </>
  );
}
