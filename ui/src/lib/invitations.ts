import type { InvitationSummary } from "./api";

export function invitationStatus(invite: InvitationSummary, prefix = ""): string {
  if (invite.declined_at) return "Declined";
  const remaining = new Date(invite.expires_at).getTime() - Date.now();
  const status =
    remaining <= 0
      ? "expired"
      : `expires in ${Math.max(1, Math.ceil(remaining / 86_400_000))} ${
          Math.max(1, Math.ceil(remaining / 86_400_000)) === 1 ? "day" : "days"
        }`;
  if (!prefix) return status.charAt(0).toUpperCase() + status.slice(1);
  return `${prefix}${status}`;
}
