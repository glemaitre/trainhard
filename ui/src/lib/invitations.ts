import type { InvitationSummary } from "./api";

export function invitationStatus(invite: InvitationSummary, prefix = ""): string {
  if (invite.declined_at) return "Declined";
  const remaining = new Date(invite.expires_at).getTime() - Date.now();
  if (remaining <= 0) return prefix ? `${prefix}expired` : "Expired";
  const days = Math.max(1, Math.ceil(remaining / 86_400_000));
  const status = `expires in ${days} ${days === 1 ? "day" : "days"}`;
  return prefix ? `${prefix}${status}` : `Expires in ${days} ${days === 1 ? "day" : "days"}`;
}
