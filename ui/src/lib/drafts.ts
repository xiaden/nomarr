/**
 * The draft after `value` was saved for `key`. Only that exact edit is dropped: what was typed
 * while the save ran is not saved yet, so it stays.
 */
export function withoutSaved(draft: Record<string, string>, key: string, value: string): Record<string, string> {
  if (draft[key] !== value) return draft;
  return Object.fromEntries(Object.entries(draft).filter(([other]) => other !== key));
}
