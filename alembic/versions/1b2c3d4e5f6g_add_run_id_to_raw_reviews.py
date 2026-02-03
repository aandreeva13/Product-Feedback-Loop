"""add run_id to raw_reviews

Revision ID: 1b2c3d4e5f6g
Revises: 5e477a9b81f7
Create Date: 2026-02-03

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = "1b2c3d4e5f6g"
down_revision: Union[str, Sequence[str], None] = "5e477a9b81f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1) add nullable column first (allows upgrade on existing DBs)
    op.add_column("raw_reviews", sa.Column("run_id", sa.Integer(), nullable=True))

    # 2) backfill deterministically for existing rows (single bucket)
    # NOTE: historical runs are not reconstructable without prior linkage.
    # We assign all existing raw_reviews to run_id=1 if a run exists.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM runs WHERE id = 1) THEN
                UPDATE raw_reviews SET run_id = 1 WHERE run_id IS NULL;
            END IF;
        END $$;
        """
    )

    # 3) make non-null + index
    op.alter_column("raw_reviews", "run_id", existing_type=sa.Integer(), nullable=False)
    op.create_index(op.f("ix_raw_reviews_run_id"), "raw_reviews", ["run_id"], unique=False)

    # 4) adjust uniqueness to include run_id
    op.drop_constraint("uq_raw_reviews_source_ref", "raw_reviews", type_="unique")
    op.create_unique_constraint("uq_raw_reviews_run_source_ref", "raw_reviews", ["run_id", "source", "source_ref"])


def downgrade() -> None:
    op.drop_constraint("uq_raw_reviews_run_source_ref", "raw_reviews", type_="unique")
    op.create_unique_constraint("uq_raw_reviews_source_ref", "raw_reviews", ["source", "source_ref"])

    op.drop_index(op.f("ix_raw_reviews_run_id"), table_name="raw_reviews")
    op.drop_column("raw_reviews", "run_id")
