import type { InvitationSummary } from "./api";

export function invitationStatus(invite: InvitationSummary, prefix = ""): string {
  if (invite.declined_at) return "Declined";
  const remaining = new Date(invite.expires_at).getTime() - Date.now();
  let status = "expired";
  if (remaining > 0) {
    const days = Math.max(1, Math.ceil(remaining / 86_400_000));
    status = `expires in ${days} ${days === 1 ? "day" : "days"}`;
  }
  if (!prefix) return status.charAt(0).toUpperCase() + status.slice(1);
  return `${prefix}${status}`;
}
