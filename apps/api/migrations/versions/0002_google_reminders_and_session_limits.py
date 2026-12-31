"""google calendar reminders and session limits

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "session_starts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ip_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_session_starts")),
    )
    op.create_index(
        "ix_session_starts_ip_hash_created_at",
        "session_starts",
        ["ip_hash", "created_at"],
        unique=False,
    )
    op.create_table(
        "google_accounts",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("refresh_token_encrypted", sa.Text(), nullable=False),
        sa.Column("connected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("needs_reconnect", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_google_accounts_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_google_accounts")),
    )
    op.create_table(
        "google_sign_ins",
        sa.Column("state_hash", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("code_verifier", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_google_sign_ins_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("state_hash", name=op.f("pk_google_sign_ins")),
    )
    op.create_table(
        "push_subscriptions",
        sa.Column("endpoint", sa.Text(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("p256dh", sa.String(length=200), nullable=False),
        sa.Column("auth", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_push_subscriptions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("endpoint", name=op.f("pk_push_subscriptions")),
    )
    op.create_index(
        op.f("ix_push_subscriptions_user_id"), "push_subscriptions", ["user_id"], unique=False
    )
    op.add_column(
        "calendar_events",
        sa.Column("is_sample", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column(
        "calendar_events", sa.Column("google_event_id", sa.String(length=1024), nullable=True)
    )
    op.add_column("calendar_events", sa.Column("google_etag", sa.String(length=200), nullable=True))
    op.add_column(
        "calendar_events",
        sa.Column("sync_state", sa.String(length=16), server_default="local", nullable=False),
    )
    op.add_column(
        "calendar_events", sa.Column("revision", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column(
        "calendar_events", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_index(
        "ix_calendar_events_pending",
        "calendar_events",
        ["user_id"],
        unique=False,
        postgresql_where="sync_state = 'pending'",
    )
    op.create_unique_constraint(
        op.f("uq_calendar_events_user_id_google_event_id"),
        "calendar_events",
        ["user_id", "google_event_id"],
    )
    op.add_column("reminders", sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("reminders", sa.Column("done_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(
        "ix_reminders_due",
        "reminders",
        ["remind_at"],
        unique=False,
        postgresql_where="notified_at IS NULL",
    )
    op.create_check_constraint(
        op.f("ck_calendar_events_known_sync_state"),
        "calendar_events",
        "sync_state IN ('local','pending','synced','failed')",
    )
    op.create_check_constraint(
        op.f("ck_calendar_events_google_events_are_synced"),
        "calendar_events",
        "(google_event_id IS NULL) = (sync_state = 'local')",
    )


def downgrade() -> None:
    op.drop_index(
        "ix_reminders_due", table_name="reminders", postgresql_where="notified_at IS NULL"
    )
    op.drop_column("reminders", "done_at")
    op.drop_column("reminders", "notified_at")
    op.drop_constraint(
        op.f("uq_calendar_events_user_id_google_event_id"), "calendar_events", type_="unique"
    )
    op.drop_index(
        "ix_calendar_events_pending",
        table_name="calendar_events",
        postgresql_where="sync_state = 'pending'",
    )
    op.drop_column("calendar_events", "deleted_at")
    op.drop_column("calendar_events", "revision")
    op.drop_column("calendar_events", "sync_state")
    op.drop_column("calendar_events", "google_etag")
    op.drop_column("calendar_events", "google_event_id")
    op.drop_column("calendar_events", "is_sample")
    op.drop_index(op.f("ix_push_subscriptions_user_id"), table_name="push_subscriptions")
    op.drop_table("push_subscriptions")
    op.drop_table("google_sign_ins")
    op.drop_table("google_accounts")
    op.drop_index("ix_session_starts_ip_hash_created_at", table_name="session_starts")
    op.drop_table("session_starts")
