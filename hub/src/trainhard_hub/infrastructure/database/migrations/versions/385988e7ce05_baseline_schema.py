"""Baseline schema.

Revision ID: 385988e7ce05
Revises:
Create Date: 2026-08-28
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "385988e7ce05"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "auth_oauth_states",
        sa.Column("state", sa.String(length=128), nullable=False),
        sa.Column("success_uri", sa.Text(), nullable=True),
        sa.Column("invitation_token_hash", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("state"),
    )
    op.create_index(
        op.f("ix_auth_oauth_states_expires_at"), "auth_oauth_states", ["expires_at"], unique=False
    )
    op.create_table(
        "users",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("is_coach", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("is_athlete", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("disabled", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tp_cookie_encrypted", sa.Text(), nullable=True),
        sa.Column("tp_cookie_set_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tp_cookie_last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tp_user_id", sa.BigInteger(), nullable=True),
        sa.Column("tp_user_email", sa.String(length=255), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)
    op.create_table(
        "workout_session_templates",
        sa.Column("id", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("group", sa.String(length=32), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "environment", sa.String(length=16), server_default="unspecified", nullable=False
        ),
        sa.Column("default_duration_s", sa.Integer(), nullable=True),
        sa.Column("default_distance_m", sa.Float(), nullable=True),
        sa.Column("block_layout", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "environment IN ('indoor', 'outdoor', 'unspecified')",
            name="workout_session_template_environment",
        ),
        sa.CheckConstraint(
            "\"group\" IN ('endurance', 'sprint', 'power_interval', 'cadence_force')",
            name="workout_session_template_group",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_workout_session_templates_group"),
        "workout_session_templates",
        ["group"],
        unique=False,
    )
    op.create_table(
        "athletes",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tp_athlete_id", sa.BigInteger(), nullable=True),
        sa.Column("owner_user_id", sa.UUID(), nullable=True),
        sa.Column("person_id", sa.BigInteger(), nullable=True),
        sa.Column("first_name", sa.String(length=120), nullable=True),
        sa.Column("last_name", sa.String(length=120), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("coached_by", sa.BigInteger(), nullable=True),
        sa.Column(
            "synced_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("settings", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("settings_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ftp_watts", sa.Float(), nullable=True),
        sa.Column("map_watts", sa.Float(), nullable=True),
        sa.Column("ftp_source", sa.String(length=32), nullable=True),
        sa.Column("map_source", sa.String(length=32), nullable=True),
        sa.Column("hr_max_bpm", sa.Float(), nullable=True),
        sa.Column("hr_source", sa.String(length=32), nullable=True),
        sa.Column("thresholds_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_athletes_owner_user_id"), "athletes", ["owner_user_id"], unique=True)
    op.create_index(op.f("ix_athletes_tp_athlete_id"), "athletes", ["tp_athlete_id"], unique=True)
    op.create_table(
        "user_api_keys",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=True),
        sa.Column("key_hash", sa.String(length=255), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_user_api_keys_user_id"), "user_api_keys", ["user_id"], unique=False)
    op.create_table(
        "athlete_threshold_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("athlete_id", sa.UUID(), nullable=False),
        sa.Column("metric", sa.String(length=16), nullable=False),
        sa.Column("value", sa.Float(), nullable=True),
        sa.Column("source", sa.String(length=32), nullable=True),
        sa.Column("effective_on", sa.Date(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("metric IN ('ftp', 'map', 'hr_max')", name="threshold_event_metric"),
        sa.ForeignKeyConstraint(["athlete_id"], ["athletes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "athlete_id", "metric", "effective_on", name="uq_athlete_threshold_event_date"
        ),
    )
    op.create_index(
        "ix_athlete_threshold_events_lookup",
        "athlete_threshold_events",
        ["athlete_id", "metric", "effective_on"],
        unique=False,
    )
    op.create_table(
        "coach_athletes",
        sa.Column("coach_user_id", sa.UUID(), nullable=False),
        sa.Column("athlete_id", sa.UUID(), nullable=False),
        sa.Column(
            "accepted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["athlete_id"], ["athletes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["coach_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("coach_user_id", "athlete_id"),
    )
    op.create_table(
        "invitations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("inviter_user_id", sa.UUID(), nullable=False),
        sa.Column("athlete_id", sa.UUID(), nullable=False),
        sa.Column("invitee_email", sa.String(length=255), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_by_user_id", sa.UUID(), nullable=True),
        sa.ForeignKeyConstraint(["accepted_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["athlete_id"], ["athletes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["inviter_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_invitations_athlete_id"), "invitations", ["athlete_id"], unique=False)
    op.create_index(
        op.f("ix_invitations_inviter_user_id"), "invitations", ["inviter_user_id"], unique=False
    )
    op.create_index(op.f("ix_invitations_token_hash"), "invitations", ["token_hash"], unique=True)
    op.create_table(
        "session_types",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("athlete_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("source_template_id", sa.String(length=80), nullable=True),
        sa.Column("estimated_duration_h", sa.Float(), nullable=False),
        sa.Column("estimated_distance_m", sa.Float(), nullable=True),
        sa.Column("estimated_tss", sa.Float(), nullable=False),
        sa.Column("estimated_if", sa.Float(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["athlete_id"], ["athletes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_session_types_athlete_id"), "session_types", ["athlete_id"], unique=False
    )
    op.create_table(
        "workouts",
        sa.Column("workout_id", sa.BigInteger(), nullable=False),
        sa.Column("athlete_id", sa.UUID(), nullable=False),
        sa.Column("workout_day", sa.Date(), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("template_id", sa.String(length=80), nullable=True),
        sa.Column("sport", sa.String(length=40), nullable=True),
        sa.Column("workout_type_family_id", sa.Integer(), nullable=True),
        sa.Column("workout_type_value_id", sa.Integer(), nullable=True),
        sa.Column("completed", sa.Boolean(), nullable=True),
        sa.Column("total_time_planned_h", sa.Float(), nullable=True),
        sa.Column("distance_planned_m", sa.Float(), nullable=True),
        sa.Column("tss_planned", sa.Float(), nullable=True),
        sa.Column("if_planned", sa.Float(), nullable=True),
        sa.Column("total_time_actual_h", sa.Float(), nullable=True),
        sa.Column("distance_actual_m", sa.Float(), nullable=True),
        sa.Column("tss_actual", sa.Float(), nullable=True),
        sa.Column("if_actual", sa.Float(), nullable=True),
        sa.Column("energy_kj", sa.Float(), nullable=True),
        sa.Column("elevation_gain_m", sa.Float(), nullable=True),
        sa.Column("avg_hr", sa.Float(), nullable=True),
        sa.Column("max_hr", sa.Float(), nullable=True),
        sa.Column("avg_power", sa.Float(), nullable=True),
        sa.Column("max_power", sa.Float(), nullable=True),
        sa.Column("normalized_power", sa.Float(), nullable=True),
        sa.Column("avg_cadence", sa.Float(), nullable=True),
        sa.Column("avg_speed_mps", sa.Float(), nullable=True),
        sa.Column("coach_comments", sa.Text(), nullable=True),
        sa.Column("athlete_comments", sa.Text(), nullable=True),
        sa.Column("raw", sa.JSON(), nullable=True),
        sa.Column(
            "synced_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(["athlete_id"], ["athletes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("workout_id"),
    )
    op.create_index(op.f("ix_workouts_athlete_id"), "workouts", ["athlete_id"], unique=False)
    op.create_index(op.f("ix_workouts_sport"), "workouts", ["sport"], unique=False)
    op.create_index(op.f("ix_workouts_workout_day"), "workouts", ["workout_day"], unique=False)
    op.create_table(
        "planned_workouts",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("athlete_id", sa.UUID(), nullable=False),
        sa.Column("planned_day", sa.Date(), nullable=False),
        sa.Column("template_id", sa.String(length=80), nullable=True),
        sa.Column("session_type_id", sa.BigInteger(), nullable=True),
        sa.Column("completed_workout_id", sa.BigInteger(), nullable=True),
        sa.Column("params", sa.JSON(), nullable=True),
        sa.Column("estimated_tss", sa.Float(), nullable=False),
        sa.Column("estimated_duration_h", sa.Float(), nullable=False),
        sa.Column("estimated_distance_m", sa.Float(), nullable=True),
        sa.Column("estimated_if", sa.Float(), nullable=False),
        sa.Column("ftp_used", sa.Float(), nullable=True),
        sa.Column("map_used", sa.Float(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["athlete_id"], ["athletes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["completed_workout_id"], ["workouts.workout_id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["session_type_id"], ["session_types.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("completed_workout_id"),
    )
    op.create_index(
        op.f("ix_planned_workouts_athlete_id"), "planned_workouts", ["athlete_id"], unique=False
    )
    op.create_index(
        op.f("ix_planned_workouts_planned_day"), "planned_workouts", ["planned_day"], unique=False
    )
    op.create_index(
        op.f("ix_planned_workouts_session_type_id"),
        "planned_workouts",
        ["session_type_id"],
        unique=False,
    )
    op.create_table(
        "workout_files",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("workout_id", sa.BigInteger(), nullable=False),
        sa.Column("file_id", sa.String(length=80), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=True),
        sa.Column("file_path", sa.Text(), nullable=True),
        sa.Column("content", sa.LargeBinary(), nullable=True),
        sa.Column("storage_backend", sa.String(length=16), server_default="db", nullable=False),
        sa.Column("content_type", sa.String(length=120), nullable=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=True),
        sa.Column(
            "downloaded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["workout_id"], ["workouts.workout_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workout_id", "file_id"),
    )
    op.create_index(
        op.f("ix_workout_files_workout_id"), "workout_files", ["workout_id"], unique=False
    )
    op.create_table(
        "rides",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("workout_id", sa.BigInteger(), nullable=False),
        sa.Column("workout_file_id", sa.BigInteger(), nullable=True),
        sa.Column("sport", sa.String(length=40), nullable=True),
        sa.Column("sub_sport", sa.String(length=40), nullable=True),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("total_elapsed_time_s", sa.Float(), nullable=True),
        sa.Column("total_timer_time_s", sa.Float(), nullable=True),
        sa.Column("total_distance_m", sa.Float(), nullable=True),
        sa.Column("avg_speed_mps", sa.Float(), nullable=True),
        sa.Column("max_speed_mps", sa.Float(), nullable=True),
        sa.Column("avg_heart_rate", sa.Float(), nullable=True),
        sa.Column("max_heart_rate", sa.Float(), nullable=True),
        sa.Column("avg_power", sa.Float(), nullable=True),
        sa.Column("max_power", sa.Float(), nullable=True),
        sa.Column("normalized_power", sa.Float(), nullable=True),
        sa.Column("avg_cadence", sa.Float(), nullable=True),
        sa.Column("max_cadence", sa.Float(), nullable=True),
        sa.Column("total_ascent_m", sa.Float(), nullable=True),
        sa.Column("total_descent_m", sa.Float(), nullable=True),
        sa.Column("total_calories_kcal", sa.Float(), nullable=True),
        sa.Column("training_stress_score", sa.Float(), nullable=True),
        sa.Column("intensity_factor", sa.Float(), nullable=True),
        sa.Column("raw_session", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["workout_file_id"], ["workout_files.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["workout_id"], ["workouts.workout_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_rides_workout_id"), "rides", ["workout_id"], unique=False)
    op.create_table(
        "ride_hr_curve",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("ride_id", sa.BigInteger(), nullable=False),
        sa.Column("workout_id", sa.BigInteger(), nullable=False),
        sa.Column("duration_s", sa.Integer(), nullable=False),
        sa.Column("max_hr", sa.Float(), nullable=False),
        sa.Column("samples_count", sa.Integer(), nullable=False),
        sa.Column("histogram", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["ride_id"], ["rides.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workout_id"], ["workouts.workout_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ride_id", "duration_s"),
    )
    op.create_index(
        op.f("ix_ride_hr_curve_duration_s"), "ride_hr_curve", ["duration_s"], unique=False
    )
    op.create_index(op.f("ix_ride_hr_curve_ride_id"), "ride_hr_curve", ["ride_id"], unique=False)
    op.create_index(
        op.f("ix_ride_hr_curve_workout_id"), "ride_hr_curve", ["workout_id"], unique=False
    )
    op.create_table(
        "ride_laps",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("ride_id", sa.BigInteger(), nullable=False),
        sa.Column("lap_index", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("total_elapsed_time_s", sa.Float(), nullable=True),
        sa.Column("total_timer_time_s", sa.Float(), nullable=True),
        sa.Column("total_distance_m", sa.Float(), nullable=True),
        sa.Column("avg_speed_mps", sa.Float(), nullable=True),
        sa.Column("max_speed_mps", sa.Float(), nullable=True),
        sa.Column("avg_heart_rate", sa.Float(), nullable=True),
        sa.Column("max_heart_rate", sa.Float(), nullable=True),
        sa.Column("avg_power", sa.Float(), nullable=True),
        sa.Column("max_power", sa.Float(), nullable=True),
        sa.Column("normalized_power", sa.Float(), nullable=True),
        sa.Column("avg_cadence", sa.Float(), nullable=True),
        sa.Column("total_ascent_m", sa.Float(), nullable=True),
        sa.Column("total_descent_m", sa.Float(), nullable=True),
        sa.Column("total_calories_kcal", sa.Float(), nullable=True),
        sa.Column("raw_lap", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["ride_id"], ["rides.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ride_laps_ride_id"), "ride_laps", ["ride_id"], unique=False)
    op.create_table(
        "ride_power_curve",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("ride_id", sa.BigInteger(), nullable=False),
        sa.Column("workout_id", sa.BigInteger(), nullable=False),
        sa.Column("duration_s", sa.Integer(), nullable=False),
        sa.Column("max_power", sa.Float(), nullable=False),
        sa.Column("samples_count", sa.Integer(), nullable=False),
        sa.Column("histogram", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["ride_id"], ["rides.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workout_id"], ["workouts.workout_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ride_id", "duration_s"),
    )
    op.create_index(
        op.f("ix_ride_power_curve_duration_s"), "ride_power_curve", ["duration_s"], unique=False
    )
    op.create_index(
        op.f("ix_ride_power_curve_ride_id"), "ride_power_curve", ["ride_id"], unique=False
    )
    op.create_index(
        op.f("ix_ride_power_curve_workout_id"), "ride_power_curve", ["workout_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_ride_power_curve_workout_id"), table_name="ride_power_curve")
    op.drop_index(op.f("ix_ride_power_curve_ride_id"), table_name="ride_power_curve")
    op.drop_index(op.f("ix_ride_power_curve_duration_s"), table_name="ride_power_curve")
    op.drop_table("ride_power_curve")
    op.drop_index(op.f("ix_ride_laps_ride_id"), table_name="ride_laps")
    op.drop_table("ride_laps")
    op.drop_index(op.f("ix_ride_hr_curve_workout_id"), table_name="ride_hr_curve")
    op.drop_index(op.f("ix_ride_hr_curve_ride_id"), table_name="ride_hr_curve")
    op.drop_index(op.f("ix_ride_hr_curve_duration_s"), table_name="ride_hr_curve")
    op.drop_table("ride_hr_curve")
    op.drop_index(op.f("ix_rides_workout_id"), table_name="rides")
    op.drop_table("rides")
    op.drop_index(op.f("ix_workout_files_workout_id"), table_name="workout_files")
    op.drop_table("workout_files")
    op.drop_index(op.f("ix_planned_workouts_session_type_id"), table_name="planned_workouts")
    op.drop_index(op.f("ix_planned_workouts_planned_day"), table_name="planned_workouts")
    op.drop_index(op.f("ix_planned_workouts_athlete_id"), table_name="planned_workouts")
    op.drop_table("planned_workouts")
    op.drop_index(op.f("ix_workouts_workout_day"), table_name="workouts")
    op.drop_index(op.f("ix_workouts_sport"), table_name="workouts")
    op.drop_index(op.f("ix_workouts_athlete_id"), table_name="workouts")
    op.drop_table("workouts")
    op.drop_index(op.f("ix_session_types_athlete_id"), table_name="session_types")
    op.drop_table("session_types")
    op.drop_index(op.f("ix_invitations_token_hash"), table_name="invitations")
    op.drop_index(op.f("ix_invitations_inviter_user_id"), table_name="invitations")
    op.drop_index(op.f("ix_invitations_athlete_id"), table_name="invitations")
    op.drop_table("invitations")
    op.drop_table("coach_athletes")
    op.drop_index("ix_athlete_threshold_events_lookup", table_name="athlete_threshold_events")
    op.drop_table("athlete_threshold_events")
    op.drop_index(op.f("ix_user_api_keys_user_id"), table_name="user_api_keys")
    op.drop_table("user_api_keys")
    op.drop_index(op.f("ix_athletes_tp_athlete_id"), table_name="athletes")
    op.drop_index(op.f("ix_athletes_owner_user_id"), table_name="athletes")
    op.drop_table("athletes")
    op.drop_index(
        op.f("ix_workout_session_templates_group"), table_name="workout_session_templates"
    )
    op.drop_table("workout_session_templates")
    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_table("users")
    op.drop_index(op.f("ix_auth_oauth_states_expires_at"), table_name="auth_oauth_states")
    op.drop_table("auth_oauth_states")
