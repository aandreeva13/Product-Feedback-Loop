"""add jira+notification sim result tables

Revision ID: 568e1e9e5b6a
Revises:
Create Date: 2026-02-03 09:21:53.203497

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = "568e1e9e5b6a"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "jira_sim_results",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=False), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=True),
        sa.Column("theme", sa.String(length=128), nullable=False),
        sa.Column("issue_key", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("issue_key"),
    )
    op.create_index("ix_jira_sim_results_run_id", "jira_sim_results", ["run_id"], unique=False)
    op.create_index("ix_jira_sim_results_theme", "jira_sim_results", ["theme"], unique=False)

    op.create_table(
        "notification_sim_results",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=False), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="simulated"),
        sa.Column("critical_alert_preview", sa.Text(), nullable=True),
        sa.Column("run_summary_preview", sa.Text(), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_notification_sim_results_run_id",
        "notification_sim_results",
        ["run_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_notification_sim_results_run_id", table_name="notification_sim_results")
    op.drop_table("notification_sim_results")

    op.drop_index("ix_jira_sim_results_theme", table_name="jira_sim_results")
    op.drop_index("ix_jira_sim_results_run_id", table_name="jira_sim_results")
    op.drop_table("jira_sim_results")
