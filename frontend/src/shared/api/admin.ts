/**
 * Admin maintenance API functions.
 */

import { get, post } from "./client";

export interface CleanNomTagsPreview {
  assignments: number;
  songs: number;
}

export interface CleanNomTagsResult {
  assignments_removed: number;
  songs_affected: number;
  tags_removed: number;
}

/** Count the nom: tags a clean would remove (tags Nomarr did not generate). */
export function previewCleanNomTags(): Promise<CleanNomTagsPreview> {
  return get<CleanNomTagsPreview>("/api/web/admin/clean-nom-tags");
}

/** Remove nom: tags Nomarr did not generate and queue those files for a tag rewrite. */
export function cleanNomTags(): Promise<CleanNomTagsResult> {
  return post<CleanNomTagsResult>("/api/web/admin/clean-nom-tags");
}
