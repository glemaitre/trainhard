import { computed, ref, type Ref } from "vue";
import {
  api,
  type CoachLink,
  type InvitationCreated,
  type InvitationSummary,
  type ReceivedInvitation,
} from "../lib/api";
import { currentUser } from "../lib/auth";

export type InviteSurface = "home" | "card";

export async function withBusyAction(
  busy: Ref<string | null>,
  id: string,
  setError: (message: string | null) => void,
  action: () => Promise<void>
) {
  if (busy.value === id) return;
  busy.value = id;
  setError(null);
  try {
    await action();
  } catch (e) {
    setError((e as Error).message);
  } finally {
    if (busy.value === id) busy.value = null;
  }
}

export function useCoaching(athleteId: () => string) {
  const invites = ref<InvitationSummary[]>([]);
  const invitesLoading = ref(false);
  const invitesError = ref<string | null>(null);
  const coaches = ref<CoachLink[]>([]);
  const coachesLoading = ref(false);
  const coachesError = ref<string | null>(null);
  const receivedInvitations = ref<ReceivedInvitation[]>([]);
  const coachCardError = ref<string | null>(null);
  const homeRequestError = ref<string | null>(null);
  const coachingActionBusyId = ref<string | null>(null);
  const replacedLinks = ref<Record<string, string>>({});
  const homeInviteResult = ref<InvitationCreated | null>(null);
  const homeInviteError = ref<string | null>(null);
  const cardInviteResult = ref<InvitationCreated | null>(null);
  const cardInviteError = ref<string | null>(null);

  const homeInviteSubmitting = computed(() => coachingActionBusyId.value === "home-invite");
  const cardInviteSubmitting = computed(() => coachingActionBusyId.value === "card-invite");
  const coachingRequests = computed(() =>
    receivedInvitations.value.filter(
      (invite) => invite.kind === "coach_invites_athlete" && !invite.is_claim
    )
  );
  const permissionRequests = computed(() =>
    coaches.value.filter((coach) => coach.integrations_requested_at != null)
  );
  const sentCoachInvites = computed(() =>
    invites.value.filter((invite) => invite.kind === "athlete_invites_coach")
  );

  async function withBusy(key: string, error: Ref<string | null>, action: () => Promise<void>) {
    await withBusyAction(
      coachingActionBusyId,
      key,
      (message) => {
        error.value = message;
      },
      action
    );
  }

  async function loadInvites() {
    invitesLoading.value = true;
    invitesError.value = null;
    try {
      invites.value = await api.listInvitations();
    } catch (e) {
      invitesError.value = (e as Error).message;
    } finally {
      invitesLoading.value = false;
    }
  }

  async function loadCoaches() {
    coachesLoading.value = true;
    coachesError.value = null;
    try {
      coaches.value = await api.listCoaches(athleteId());
    } catch (e) {
      coaches.value = [];
      coachesError.value = (e as Error).message;
    } finally {
      coachesLoading.value = false;
    }
  }

  async function loadReceivedInvitations() {
    try {
      receivedInvitations.value = await api.listReceivedInvitations();
    } catch {
      receivedInvitations.value = [];
    }
  }

  async function loadCoaching() {
    await Promise.all([loadInvites(), loadCoaches(), loadReceivedInvitations()]);
  }

  async function submitCoachInvitation(
    payload: { email: string; canManageIntegrations: boolean },
    surface: InviteSurface = "home"
  ) {
    const key = surface === "home" ? "home-invite" : "card-invite";
    const error = surface === "home" ? homeInviteError : cardInviteError;
    const result = surface === "home" ? homeInviteResult : cardInviteResult;
    await withBusy(key, error, async () => {
      result.value = await api.createInvitation({
        kind: "athlete_invites_coach",
        invitee_email: payload.email,
        can_manage_integrations: payload.canManageIntegrations,
      });
      await loadInvites();
    });
  }

  async function setCoachPermission(
    coachUserId: string,
    allowed: boolean,
    surface: "card" | "home" = "home"
  ) {
    const error = surface === "card" ? coachCardError : homeRequestError;
    await withBusy(coachUserId, error, async () => {
      const updated = await api.setCoachIntegrationPermission(athleteId(), coachUserId, allowed);
      coaches.value = coaches.value.map((coach) =>
        coach.coach_user_id === coachUserId ? updated : coach
      );
    });
  }

  async function removeCoach(coachUserId: string) {
    await withBusy(coachUserId, coachCardError, async () => {
      await api.removeCoach(athleteId(), coachUserId);
      coaches.value = coaches.value.filter((coach) => coach.coach_user_id !== coachUserId);
    });
  }

  async function replaceCoachInviteLink(invitationId: string) {
    await withBusy(invitationId, coachCardError, async () => {
      const created = await api.replaceInvitationLink(invitationId);
      replacedLinks.value = { ...replacedLinks.value, [invitationId]: created.accept_url };
      invites.value = invites.value.map((invite) =>
        invite.id === invitationId ? { ...invite, expires_at: created.expires_at } : invite
      );
    });
  }

  async function deleteCoachInvitation(invitationId: string) {
    await withBusy(invitationId, coachCardError, async () => {
      await api.deleteInvitation(invitationId);
      invites.value = invites.value.filter((invite) => invite.id !== invitationId);
    });
  }

  async function acceptCoachingRequest(payload: { id: string; canManageIntegrations: boolean }) {
    await withBusy(payload.id, homeRequestError, async () => {
      const resp = await api.acceptInvitationById(payload.id, payload.canManageIntegrations);
      currentUser.value = resp.user;
      receivedInvitations.value = receivedInvitations.value.filter(
        (invite) => invite.id !== payload.id
      );
      await loadCoaches();
    });
  }

  async function declineCoachingRequest(invitationId: string) {
    await withBusy(invitationId, homeRequestError, async () => {
      await api.declineInvitationById(invitationId);
      receivedInvitations.value = receivedInvitations.value.filter(
        (invite) => invite.id !== invitationId
      );
      await loadCoaches();
    });
  }

  async function dismissIntegrationRequest(coachUserId: string) {
    await withBusy(coachUserId, homeRequestError, async () => {
      await api.clearIntegrationRequest(athleteId(), coachUserId);
      coaches.value = coaches.value.map((coach) =>
        coach.coach_user_id === coachUserId ? { ...coach, integrations_requested_at: null } : coach
      );
    });
  }

  return {
    invitesLoading,
    invitesError,
    coaches,
    coachesLoading,
    coachesError,
    coachingRequests,
    permissionRequests,
    sentCoachInvites,
    coachCardError,
    homeRequestError,
    coachingActionBusyId,
    replacedLinks,
    homeInviteResult,
    homeInviteError,
    homeInviteSubmitting,
    cardInviteResult,
    cardInviteError,
    cardInviteSubmitting,
    loadCoaching,
    submitCoachInvitation,
    setCoachPermission,
    removeCoach,
    replaceCoachInviteLink,
    deleteCoachInvitation,
    acceptCoachingRequest,
    declineCoachingRequest,
    dismissIntegrationRequest,
  };
}
