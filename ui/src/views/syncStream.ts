export const LOST_SYNC_PROGRESS_MESSAGE = "Lost the sync progress; reload to see its status.";

export function syncStreamFailure(sawDone: boolean, sawError: boolean): string | null {
  if (sawDone || sawError) return null;
  return LOST_SYNC_PROGRESS_MESSAGE;
}
