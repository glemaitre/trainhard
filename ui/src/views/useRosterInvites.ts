import { ref } from "vue";
import { api, type CoachTpAthlete, type InvitationCreated } from "../lib/api";

export function useRosterInvites(reloadInvites: () => Promise<void>) {
  const rosterInvitingTpId = ref<number | null>(null);
  const rosterInviteError = ref<string | null>(null);
  const rosterLinks = ref<Array<InvitationCreated & { recipient?: string | null }>>([]);
  const invitedTpIds = ref<number[]>([]);
  const formResult = ref<InvitationCreated | null>(null);
  const formRecipient = ref("");
  const formSubmitting = ref(false);
  const formError = ref<string | null>(null);

  async function inviteRosterEntry(entry: CoachTpAthlete) {
    if (rosterInvitingTpId.value !== null) return;
    rosterInviteError.value = null;
    rosterInvitingTpId.value = entry.tp_athlete_id;
    try {
      const body = entry.email
        ? { kind: "coach_invites_athlete" as const, invitee_email: entry.email }
        : { kind: "coach_invites_athlete" as const };
      const created = await api.createInvitation(body);
      rosterLinks.value = [...rosterLinks.value, { ...created, recipient: entry.email ?? null }];
      if (entry.email) await reloadInvites();
      else invitedTpIds.value = [...invitedTpIds.value, entry.tp_athlete_id];
    } catch (e) {
      rosterInviteError.value = (e as Error).message;
    } finally {
      rosterInvitingTpId.value = null;
    }
  }

  async function submitInvitation(payload: { email: string }) {
    formSubmitting.value = true;
    formError.value = null;
    formResult.value = null;
    try {
      formRecipient.value = payload.email;
      formResult.value = await api.createInvitation({
        kind: "coach_invites_athlete",
        invitee_email: payload.email,
      });
      await reloadInvites();
    } catch (e) {
      formError.value = (e as Error).message;
    } finally {
      formSubmitting.value = false;
    }
  }

  function clearFormResult() {
    formResult.value = null;
    formRecipient.value = "";
  }

  function reset() {
    rosterLinks.value = [];
    invitedTpIds.value = [];
    rosterInviteError.value = null;
    formError.value = null;
    clearFormResult();
  }

  function doneRosterInvite() {
    rosterLinks.value = [];
    formResult.value = null;
    void reloadInvites();
  }

  return {
    rosterInvitingTpId,
    rosterInviteError,
    rosterLinks,
    invitedTpIds,
    formResult,
    formRecipient,
    formSubmitting,
    formError,
    inviteRosterEntry,
    submitInvitation,
    clearFormResult,
    reset,
    doneRosterInvite,
  };
}
