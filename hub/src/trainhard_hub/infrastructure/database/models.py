"""SQLAlchemy models for the local TrainingPeaks mirror."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSONB}


class Backfill(Base):
    __tablename__ = "backfills"

    name: Mapped[str] = mapped_column(String(80), primary_key=True)
    completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    first_name: Mapped[str | None] = mapped_column(String(255))
    last_name: Mapped[str | None] = mapped_column(String(255))
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_coach: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_athlete: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    disabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    tp_cookie_encrypted: Mapped[str | None] = mapped_column(Text)
    tp_cookie_set_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tp_cookie_last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tp_cookie_rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tp_user_id: Mapped[int | None] = mapped_column(BigInteger)
    tp_user_email: Mapped[str | None] = mapped_column(String(255))

    owned_athlete: Mapped[Athlete | None] = relationship(
        back_populates="owner",
        foreign_keys="Athlete.owner_user_id",
        uselist=False,
    )
    coach_links: Mapped[list[CoachAthlete]] = relationship(
        back_populates="coach",
        foreign_keys="CoachAthlete.coach_user_id",
    )
    sent_invitations: Mapped[list[Invitation]] = relationship(
        back_populates="inviter",
        foreign_keys="Invitation.inviter_user_id",
    )
    api_keys: Mapped[list[UserApiKey]] = relationship(back_populates="user")


class UserApiKey(Base):
    __tablename__ = "user_api_keys"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str | None] = mapped_column(String(120))
    key_hash: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="api_keys")


class AuthOauthState(Base):
    __tablename__ = "auth_oauth_states"

    state: Mapped[str] = mapped_column(String(128), primary_key=True)
    code_verifier: Mapped[str | None] = mapped_column(String(128))
    success_uri: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Athlete(Base):
    """A trainhard workspace — may or may not be linked to TrainingPeaks."""

    __tablename__ = "athletes"
    __table_args__ = (
        CheckConstraint(
            "power_zone_reference IN ('coggan', 'esie', 'lactate', 'ventilatory')",
            name="athlete_power_zone_reference",
        ),
        CheckConstraint(
            "hr_zone_reference IN ('esie', 'coggan', 'lactate', 'ventilatory')",
            name="athlete_hr_zone_reference",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tp_athlete_id: Mapped[int | None] = mapped_column(BigInteger, unique=True, index=True)
    polar_user_id: Mapped[int | None] = mapped_column(BigInteger, unique=True, index=True)
    polar_access_token_encrypted: Mapped[str | None] = mapped_column(Text)
    polar_token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    polar_connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    polar_last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        unique=True,
        index=True,
    )
    tp_connected_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
    )
    person_id: Mapped[int | None] = mapped_column(BigInteger)
    first_name: Mapped[str | None] = mapped_column(String(120))
    last_name: Mapped[str | None] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(255))
    coached_by: Mapped[int | None] = mapped_column(BigInteger)
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    power_zone_reference: Mapped[str] = mapped_column(
        String(16), default="esie", server_default="esie"
    )
    hr_zone_reference: Mapped[str] = mapped_column(
        String(16), default="esie", server_default="esie"
    )

    # Local athlete settings (FTP, zones, demographics). TrainingPeaks
    # ride sync does not overwrite this blob.
    settings: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    settings_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # User-confirmed thresholds used by Profile cards and planned-workout TSS.
    ftp_watts: Mapped[float | None] = mapped_column(Float)
    map_watts: Mapped[float | None] = mapped_column(Float)
    ftp_source: Mapped[str | None] = mapped_column(String(32))
    map_source: Mapped[str | None] = mapped_column(String(32))
    hr_max_bpm: Mapped[float | None] = mapped_column(Float)
    hr_source: Mapped[str | None] = mapped_column(String(32))
    weight_kg: Mapped[float | None] = mapped_column(Float)
    weight_source: Mapped[str | None] = mapped_column(String(32))
    lthr_bpm: Mapped[float | None] = mapped_column(Float)
    lthr_source: Mapped[str | None] = mapped_column(String(32))
    lt1_watts: Mapped[float | None] = mapped_column(Float)
    lt1_watts_source: Mapped[str | None] = mapped_column(String(32))
    lt1_hr_bpm: Mapped[float | None] = mapped_column(Float)
    lt1_hr_source: Mapped[str | None] = mapped_column(String(32))
    lt2_watts: Mapped[float | None] = mapped_column(Float)
    lt2_watts_source: Mapped[str | None] = mapped_column(String(32))
    lt2_hr_bpm: Mapped[float | None] = mapped_column(Float)
    lt2_hr_source: Mapped[str | None] = mapped_column(String(32))
    vt1_watts: Mapped[float | None] = mapped_column(Float)
    vt1_watts_source: Mapped[str | None] = mapped_column(String(32))
    vt1_hr_bpm: Mapped[float | None] = mapped_column(Float)
    vt1_hr_source: Mapped[str | None] = mapped_column(String(32))
    vt2_watts: Mapped[float | None] = mapped_column(Float)
    vt2_watts_source: Mapped[str | None] = mapped_column(String(32))
    vt2_hr_bpm: Mapped[float | None] = mapped_column(Float)
    vt2_hr_source: Mapped[str | None] = mapped_column(String(32))
    thresholds_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    owner: Mapped[User | None] = relationship(
        back_populates="owned_athlete",
        foreign_keys=[owner_user_id],
    )
    workouts: Mapped[list[Workout]] = relationship(back_populates="athlete")
    planned_workouts: Mapped[list[PlannedWorkout]] = relationship(back_populates="athlete")
    saved_routes: Mapped[list[SavedRoute]] = relationship(back_populates="athlete")
    coach_links: Mapped[list[CoachAthlete]] = relationship(
        back_populates="athlete",
    )
    threshold_events: Mapped[list[AthleteThresholdEvent]] = relationship(
        back_populates="athlete",
        cascade="all, delete-orphan",
    )
    recovery_days: Mapped[list[AthleteRecoveryDay]] = relationship(
        back_populates="athlete",
        cascade="all, delete-orphan",
    )
    lab_tests: Mapped[list[AthleteLabTest]] = relationship(
        back_populates="athlete",
        cascade="all, delete-orphan",
    )


class Sync(Base):
    __tablename__ = "syncs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('running', 'done', 'error', 'interrupted')",
            name="sync_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    athlete_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("athletes.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(16), index=True)
    message: Mapped[str] = mapped_column(Text)
    current: Mapped[int | None] = mapped_column(Integer)
    total: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PolarOauthState(Base):
    __tablename__ = "polar_oauth_states"

    state: Mapped[str] = mapped_column(String(128), primary_key=True)
    athlete_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("athletes.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class AthleteRecoveryDay(Base):
    __tablename__ = "athlete_recovery_days"
    __table_args__ = (
        UniqueConstraint("athlete_id", "date", name="uq_athlete_recovery_days_athlete_date"),
        Index("ix_athlete_recovery_days_lookup", "athlete_id", "date"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    athlete_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("athletes.id", ondelete="CASCADE"), index=True
    )
    date: Mapped[date] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(32), server_default="polar")
    sleep_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sleep_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sleep_duration_s: Mapped[int | None] = mapped_column(Integer)
    sleep_score: Mapped[float | None] = mapped_column(Float)
    light_sleep_s: Mapped[int | None] = mapped_column(Integer)
    deep_sleep_s: Mapped[int | None] = mapped_column(Integer)
    rem_sleep_s: Mapped[int | None] = mapped_column(Integer)
    hypnogram: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    nightly_recharge_status: Mapped[int | None] = mapped_column(Integer)
    ans_charge: Mapped[float | None] = mapped_column(Float)
    hrv_avg: Mapped[float | None] = mapped_column(Float)
    beat_to_beat_avg: Mapped[float | None] = mapped_column(Float)
    overnight_hr_avg: Mapped[float | None] = mapped_column(Float)
    breathing_rate_avg: Mapped[float | None] = mapped_column(Float)
    steps: Mapped[int | None] = mapped_column(Integer)
    calories: Mapped[int | None] = mapped_column(Integer)
    active_duration_s: Mapped[int | None] = mapped_column(Integer)
    daily_activity_score: Mapped[float | None] = mapped_column(Float)
    raw: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    athlete: Mapped[Athlete] = relationship(back_populates="recovery_days")


class AthleteThresholdEvent(Base):
    __tablename__ = "athlete_threshold_events"
    __table_args__ = (
        CheckConstraint(
            "metric IN ('ftp', 'map', 'hr_max', 'weight_kg', 'lthr', 'lt1_watts', "
            "'lt1_hr', 'lt2_watts', 'lt2_hr', 'vt1_watts', 'vt1_hr', 'vt2_watts', 'vt2_hr')",
            name="threshold_event_metric",
        ),
        UniqueConstraint(
            "athlete_id",
            "metric",
            "effective_on",
            name="uq_athlete_threshold_event_date",
        ),
        Index(
            "ix_athlete_threshold_events_lookup",
            "athlete_id",
            "metric",
            "effective_on",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    athlete_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("athletes.id", ondelete="CASCADE"),
    )
    metric: Mapped[str] = mapped_column(String(16))
    value: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str | None] = mapped_column(String(32))
    effective_on: Mapped[date] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    athlete: Mapped[Athlete] = relationship(back_populates="threshold_events")


class AthleteLabTest(Base):
    __tablename__ = "athlete_lab_tests"
    __table_args__ = (
        CheckConstraint(
            "test_type IN ('lactate_step', 'cpet')",
            name="athlete_lab_test_type",
        ),
        Index("ix_athlete_lab_tests_lookup", "athlete_id", "test_type", "tested_on"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    athlete_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("athletes.id", ondelete="CASCADE"), index=True
    )
    tested_on: Mapped[date] = mapped_column(Date)
    test_type: Mapped[str] = mapped_column(String(24))
    protocol: Mapped[str | None] = mapped_column(String(64))
    stages: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    sprint_power_watts: Mapped[float | None] = mapped_column(Float)
    sprint_duration_s: Mapped[float | None] = mapped_column(Float)
    sprint_delta_lactate_mmol_l: Mapped[float | None] = mapped_column(Float)
    vo2_max_ml_min: Mapped[float | None] = mapped_column(Float)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    athlete: Mapped[Athlete] = relationship(back_populates="lab_tests")


class CoachAthlete(Base):
    __tablename__ = "coach_athletes"

    coach_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    athlete_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("athletes.id", ondelete="CASCADE"),
        primary_key=True,
    )
    accepted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    can_manage_integrations: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    integrations_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    coach: Mapped[User] = relationship(
        back_populates="coach_links",
        foreign_keys=[coach_user_id],
    )
    athlete: Mapped[Athlete] = relationship(
        back_populates="coach_links",
        foreign_keys=[athlete_id],
    )


class CoachTeam(Base):
    __tablename__ = "coach_teams"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    coach_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(80))
    color: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index(
            "uq_coach_teams_coach_name",
            coach_user_id,
            func.lower(name),
            unique=True,
        ),
    )


class CoachTeamMember(Base):
    __tablename__ = "coach_team_members"

    coach_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    athlete_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("athletes.id", ondelete="CASCADE"),
        primary_key=True,
    )
    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("coach_teams.id", ondelete="CASCADE"), index=True
    )


class Invitation(Base):
    __tablename__ = "invitations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(40))
    inviter_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    athlete_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("athletes.id", ondelete="CASCADE"), index=True
    )
    invitee_email: Mapped[str | None] = mapped_column(String(255))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    declined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    can_manage_integrations: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )

    inviter: Mapped[User] = relationship(
        back_populates="sent_invitations",
        foreign_keys=[inviter_user_id],
    )
    athlete: Mapped[Athlete] = relationship(foreign_keys=[athlete_id])


class Workout(Base):
    __tablename__ = "workouts"

    workout_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    athlete_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("athletes.id", ondelete="CASCADE"), index=True
    )

    workout_day: Mapped[date | None] = mapped_column(index=True)
    plan_match_pending: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    title: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    template_id: Mapped[str | None] = mapped_column(String(80))
    # Per-ride override of the prescribed layout; wins over the plan snapshot
    # and the catalog template when aligning the recorded activity.
    block_layout: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    sport: Mapped[str | None] = mapped_column(String(40), index=True)
    workout_type_family_id: Mapped[int | None] = mapped_column(Integer)
    workout_type_value_id: Mapped[int | None] = mapped_column(Integer)
    completed: Mapped[bool | None]

    # planned
    total_time_planned_h: Mapped[float | None] = mapped_column(Float)
    distance_planned_m: Mapped[float | None] = mapped_column(Float)
    tss_planned: Mapped[float | None] = mapped_column(Float)
    if_planned: Mapped[float | None] = mapped_column(Float)

    # actual
    total_time_actual_h: Mapped[float | None] = mapped_column(Float)
    distance_actual_m: Mapped[float | None] = mapped_column(Float)
    tss_actual: Mapped[float | None] = mapped_column(Float)
    if_actual: Mapped[float | None] = mapped_column(Float)
    energy_kj: Mapped[float | None] = mapped_column(Float)
    elevation_gain_m: Mapped[float | None] = mapped_column(Float)
    avg_hr: Mapped[float | None] = mapped_column(Float)
    max_hr: Mapped[float | None] = mapped_column(Float)
    avg_power: Mapped[float | None] = mapped_column(Float)
    max_power: Mapped[float | None] = mapped_column(Float)
    normalized_power: Mapped[float | None] = mapped_column(Float)
    avg_cadence: Mapped[float | None] = mapped_column(Float)
    avg_speed_mps: Mapped[float | None] = mapped_column(Float)

    coach_comments: Mapped[str | None] = mapped_column(Text)
    athlete_comments: Mapped[str | None] = mapped_column(Text)

    raw: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    athlete: Mapped[Athlete] = relationship(back_populates="workouts")
    files: Mapped[list[WorkoutFile]] = relationship(
        back_populates="workout", cascade="all, delete-orphan"
    )
    rides: Mapped[list[Ride]] = relationship(back_populates="workout", cascade="all, delete-orphan")
    fulfilling_plan: Mapped[PlannedWorkout | None] = relationship(
        back_populates="completed_workout",
        uselist=False,
    )


class WorkoutFile(Base):
    __tablename__ = "workout_files"
    __table_args__ = (UniqueConstraint("workout_id", "file_id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    workout_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("workouts.workout_id", ondelete="CASCADE"), index=True
    )
    file_id: Mapped[str] = mapped_column(String(80))
    file_name: Mapped[str | None] = mapped_column(String(255))
    file_path: Mapped[str | None] = mapped_column(Text)
    storage_key: Mapped[str | None] = mapped_column(Text)
    content: Mapped[bytes | None] = mapped_column(LargeBinary)
    storage_backend: Mapped[str] = mapped_column(String(16), default="db", server_default="db")
    content_type: Mapped[str | None] = mapped_column(String(120))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    downloaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    workout: Mapped[Workout] = relationship(back_populates="files")


class Ride(Base):
    """One row per parsed FIT `session` message."""

    __tablename__ = "rides"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    workout_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("workouts.workout_id", ondelete="CASCADE"), index=True
    )
    workout_file_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("workout_files.id", ondelete="SET NULL")
    )

    sport: Mapped[str | None] = mapped_column(String(40))
    sub_sport: Mapped[str | None] = mapped_column(String(40))
    start_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    total_elapsed_time_s: Mapped[float | None] = mapped_column(Float)
    total_timer_time_s: Mapped[float | None] = mapped_column(Float)
    total_distance_m: Mapped[float | None] = mapped_column(Float)

    avg_speed_mps: Mapped[float | None] = mapped_column(Float)
    max_speed_mps: Mapped[float | None] = mapped_column(Float)
    avg_heart_rate: Mapped[float | None] = mapped_column(Float)
    max_heart_rate: Mapped[float | None] = mapped_column(Float)
    avg_power: Mapped[float | None] = mapped_column(Float)
    max_power: Mapped[float | None] = mapped_column(Float)
    normalized_power: Mapped[float | None] = mapped_column(Float)
    avg_cadence: Mapped[float | None] = mapped_column(Float)
    max_cadence: Mapped[float | None] = mapped_column(Float)
    total_ascent_m: Mapped[float | None] = mapped_column(Float)
    total_descent_m: Mapped[float | None] = mapped_column(Float)
    total_calories_kcal: Mapped[float | None] = mapped_column(Float)
    training_stress_score: Mapped[float | None] = mapped_column(Float)
    intensity_factor: Mapped[float | None] = mapped_column(Float)

    raw_session: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    # Rebuildable chart cache; the workout file remains the source of truth.
    track: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True), deferred=True)

    layout_offset_s: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    layout_match_score: Mapped[float | None] = mapped_column(Float)
    layout_matched: Mapped[bool | None] = mapped_column(Boolean)
    layout_default_power_watts: Mapped[float | None] = mapped_column(Float)
    layout_fingerprint: Mapped[str | None] = mapped_column(String(64))

    workout: Mapped[Workout] = relationship(back_populates="rides")
    laps: Mapped[list[RideLap]] = relationship(back_populates="ride", cascade="all, delete-orphan")
    detected_laps: Mapped[list[RideDetectedLap]] = relationship(
        back_populates="ride",
        cascade="all, delete-orphan",
        order_by="RideDetectedLap.lap_index",
    )
    power_curve: Mapped[list[RidePowerCurve]] = relationship(
        back_populates="ride", cascade="all, delete-orphan"
    )
    hr_curve: Mapped[list[RideHrCurve]] = relationship(
        back_populates="ride", cascade="all, delete-orphan"
    )
    power_curve_after_work: Mapped[list[RidePowerCurveAfterWork]] = relationship(
        back_populates="ride", cascade="all, delete-orphan"
    )


class RidePowerCurve(Base):
    """One row per (ride, duration) holding max + binned-histogram of rolling
    mean power. Bin edges/durations are global constants in
    :mod:`trainhard.analytics` so cross-ride histograms aggregate by bin sum.
    """

    __tablename__ = "ride_power_curve"
    __table_args__ = (UniqueConstraint("ride_id", "duration_s"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ride_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("rides.id", ondelete="CASCADE"), index=True
    )
    # Denormalised so the date-range API can filter via workouts.workout_day
    # without an extra join through rides.
    workout_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("workouts.workout_id", ondelete="CASCADE"), index=True
    )
    duration_s: Mapped[int] = mapped_column(Integer, index=True)
    max_power: Mapped[float] = mapped_column(Float)
    samples_count: Mapped[int] = mapped_column(Integer)
    histogram: Mapped[list[int]] = mapped_column(JSON)

    ride: Mapped[Ride] = relationship(back_populates="power_curve")


class RidePowerCurveAfterWork(Base):
    """One row per (ride, duration) holding max power after each work step."""

    __tablename__ = "ride_power_curve_after_work"
    __table_args__ = (UniqueConstraint("ride_id", "duration_s"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ride_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("rides.id", ondelete="CASCADE"), index=True
    )
    workout_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("workouts.workout_id", ondelete="CASCADE"), index=True
    )
    duration_s: Mapped[int] = mapped_column(Integer, index=True)
    max_power_by_step: Mapped[list[float]] = mapped_column(JSON)

    ride: Mapped[Ride] = relationship(back_populates="power_curve_after_work")


class RideHrCurve(Base):
    """One row per (ride, duration) holding max + histogram of rolling-mean HR."""

    __tablename__ = "ride_hr_curve"
    __table_args__ = (UniqueConstraint("ride_id", "duration_s"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ride_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("rides.id", ondelete="CASCADE"), index=True
    )
    workout_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("workouts.workout_id", ondelete="CASCADE"), index=True
    )
    duration_s: Mapped[int] = mapped_column(Integer, index=True)
    max_hr: Mapped[float] = mapped_column(Float)
    samples_count: Mapped[int] = mapped_column(Integer)
    histogram: Mapped[list[int]] = mapped_column(JSON)

    ride: Mapped[Ride] = relationship(back_populates="hr_curve")


class RideLap(Base):
    """One row per FIT `lap` message."""

    __tablename__ = "ride_laps"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ride_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("rides.id", ondelete="CASCADE"), index=True
    )
    lap_index: Mapped[int] = mapped_column(Integer)

    start_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    total_elapsed_time_s: Mapped[float | None] = mapped_column(Float)
    total_timer_time_s: Mapped[float | None] = mapped_column(Float)
    total_distance_m: Mapped[float | None] = mapped_column(Float)
    avg_speed_mps: Mapped[float | None] = mapped_column(Float)
    max_speed_mps: Mapped[float | None] = mapped_column(Float)
    avg_heart_rate: Mapped[float | None] = mapped_column(Float)
    max_heart_rate: Mapped[float | None] = mapped_column(Float)
    avg_power: Mapped[float | None] = mapped_column(Float)
    max_power: Mapped[float | None] = mapped_column(Float)
    normalized_power: Mapped[float | None] = mapped_column(Float)
    avg_cadence: Mapped[float | None] = mapped_column(Float)
    total_ascent_m: Mapped[float | None] = mapped_column(Float)
    total_descent_m: Mapped[float | None] = mapped_column(Float)
    total_calories_kcal: Mapped[float | None] = mapped_column(Float)

    raw_lap: Mapped[dict[str, Any] | None] = mapped_column(JSON)

    ride: Mapped[Ride] = relationship(back_populates="laps")


class RideDetectedLap(Base):
    """One row per aligned prescribed-step window (not a FIT lap message)."""

    __tablename__ = "ride_detected_laps"
    __table_args__ = (UniqueConstraint("ride_id", "lap_index"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ride_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("rides.id", ondelete="CASCADE"), index=True
    )
    lap_index: Mapped[int] = mapped_column(Integer)
    start_t: Mapped[float | None] = mapped_column(Float)
    end_t: Mapped[float | None] = mapped_column(Float)
    step_group: Mapped[int | None] = mapped_column(Integer)
    total_elapsed_time_s: Mapped[float | None] = mapped_column(Float)
    total_distance_m: Mapped[float | None] = mapped_column(Float)
    avg_heart_rate: Mapped[float | None] = mapped_column(Float)
    max_heart_rate: Mapped[float | None] = mapped_column(Float)
    avg_power: Mapped[float | None] = mapped_column(Float)
    max_power: Mapped[float | None] = mapped_column(Float)
    normalized_power: Mapped[float | None] = mapped_column(Float)
    avg_cadence: Mapped[float | None] = mapped_column(Float)
    avg_speed_mps: Mapped[float | None] = mapped_column(Float)
    total_ascent_m: Mapped[float | None] = mapped_column(Float)

    ride: Mapped[Ride] = relationship(back_populates="detected_laps")


class WorkoutSessionTemplate(Base):
    """Global workout block layout catalog shared by all athletes."""

    __tablename__ = "workout_session_templates"
    __table_args__ = (
        CheckConstraint(
            "\"group\" IN ('endurance', 'sprint', 'power_interval', 'cadence_force')",
            name="workout_session_template_group",
        ),
        CheckConstraint(
            "environment IN ('indoor', 'outdoor', 'unspecified')",
            name="workout_session_template_environment",
        ),
    )

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    group: Mapped[str] = mapped_column(String(32), index=True)
    description: Mapped[str] = mapped_column(Text)
    environment: Mapped[str] = mapped_column(
        String(16), default="unspecified", server_default="unspecified"
    )
    default_duration_s: Mapped[int | None] = mapped_column(Integer)
    default_distance_m: Mapped[float | None] = mapped_column(Float)
    block_layout: Mapped[dict[str, Any]] = mapped_column(JSONB)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


class PlannedWorkout(Base):
    """A workout scheduled on a future (or past) day from a coach-defined
    template. TSS / IF / duration are pre-computed at insert time using the
    athlete's FTP-zone threshold from `Athlete.settings`."""

    __tablename__ = "planned_workouts"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    athlete_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("athletes.id", ondelete="CASCADE"),
        index=True,
    )
    planned_day: Mapped[date] = mapped_column(index=True)
    # Slug from trainhard_hub.domain.workouts.templates (e.g. 'coggan-ss-3x12'). Plain
    # string rather than a FK so renaming/removing a template doesn't orphan
    # rows; resolution happens at read time.
    template_id: Mapped[str | None] = mapped_column(String(80))
    completed_workout_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("workouts.workout_id", ondelete="SET NULL"),
        unique=True,
    )
    # Frozen prescription for this calendar day (name, source/expanded
    # block_layout, metadata). Catalog edits do not rewrite existing rows.
    params: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    planned_route: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    estimated_tss: Mapped[float] = mapped_column(Float)
    estimated_duration_h: Mapped[float] = mapped_column(Float)
    estimated_distance_m: Mapped[float | None] = mapped_column(Float)
    estimated_if: Mapped[float] = mapped_column(Float)
    # The FTP used to compute the estimates above. Recorded so the planned
    # TSS doesn't silently drift if the athlete's FTP changes later.
    ftp_used: Mapped[float | None] = mapped_column(Float)
    map_used: Mapped[float | None] = mapped_column(Float)

    notes: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    athlete: Mapped[Athlete] = relationship(back_populates="planned_workouts")
    completed_workout: Mapped[Workout | None] = relationship(back_populates="fulfilling_plan")


class SavedRoute(Base):
    """Reusable planned-route geometry owned by an athlete."""

    __tablename__ = "saved_routes"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    athlete_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("athletes.id", ondelete="CASCADE"),
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120))
    geometry: Mapped[dict[str, Any]] = mapped_column(JSONB)
    geometry_hash: Mapped[str] = mapped_column(String(64))
    distance_m: Mapped[float] = mapped_column(Float)
    ascent_m: Mapped[float] = mapped_column(Float)
    descent_m: Mapped[float] = mapped_column(Float)
    south: Mapped[float] = mapped_column(Float)
    west: Mapped[float] = mapped_column(Float)
    north: Mapped[float] = mapped_column(Float)
    east: Mapped[float] = mapped_column(Float)
    centroid_lat: Mapped[float] = mapped_column(Float)
    centroid_lng: Mapped[float] = mapped_column(Float)
    preview_points: Mapped[list[Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    athlete: Mapped[Athlete] = relationship(back_populates="saved_routes")
