"""several actions per message

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("actions", sa.Column("message_id", sa.Uuid(), nullable=True))
    op.add_column(
        "actions", sa.Column("position", sa.Integer(), server_default="0", nullable=False)
    )
    op.create_index(op.f("ix_actions_message_id"), "actions", ["message_id"], unique=False)
    op.create_foreign_key(
        op.f("fk_actions_message_id_messages"),
        "actions",
        "messages",
        ["message_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "messages",
        sa.Column(
            "steps", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False
        ),
    )
    op.execute(
        "UPDATE actions SET message_id = messages.id FROM messages "
        "WHERE messages.action_id = actions.id"
    )
    op.drop_constraint(op.f("fk_messages_action_id_actions"), "messages", type_="foreignkey")
    op.drop_column("messages", "action_id")


def downgrade() -> None:
    op.add_column("messages", sa.Column("action_id", sa.UUID(), autoincrement=False, nullable=True))
    op.create_foreign_key(
        op.f("fk_messages_action_id_actions"),
        "messages",
        "actions",
        ["action_id"],
        ["id"],
        ondelete="SET NULL",
    )
    # The old schema has room for one action per message, so keep the first.
    op.execute(
        "UPDATE messages SET action_id = actions.id FROM actions "
        "WHERE actions.message_id = messages.id AND actions.position = 0"
    )
    op.drop_column("messages", "steps")
    op.drop_constraint(op.f("fk_actions_message_id_messages"), "actions", type_="foreignkey")
    op.drop_index(op.f("ix_actions_message_id"), table_name="actions")
    op.drop_column("actions", "position")
    op.drop_column("actions", "message_id")
