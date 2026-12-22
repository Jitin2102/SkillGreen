"""harden fks indexes and confidence float

Revision ID: d74030d29ebe
Revises: 00cae33aa292
Create Date: 2026-12-22 22:30:53.826788

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd74030d29ebe'
down_revision: Union[str, Sequence[str], None] = '8df764234a69'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "assessments",
        "confidence",
        existing_type=sa.VARCHAR(),
        type_=sa.Float(),
        existing_nullable=True,
        postgresql_using="NULLIF(confidence, '')::double precision",
    )
    op.create_index("ix_assessments_user_id", "assessments", ["user_id"], unique=False)
    op.create_index("ix_resumes_user_id", "resumes", ["user_id"], unique=False)

    for table in ("profiles", "assessments", "resumes"):
        op.drop_constraint(f"{table}_user_id_fkey", table, type_="foreignkey")
        op.create_foreign_key(
            f"{table}_user_id_fkey",
            table,
            "users",
            ["user_id"],
            ["id"],
            ondelete="CASCADE",
        )


def downgrade() -> None:
    for table in ("profiles", "assessments", "resumes"):
        op.drop_constraint(f"{table}_user_id_fkey", table, type_="foreignkey")
        op.create_foreign_key(
            f"{table}_user_id_fkey",
            table,
            "users",
            ["user_id"],
            ["id"],
        )

    op.drop_index("ix_resumes_user_id", table_name="resumes")
    op.drop_index("ix_assessments_user_id", table_name="assessments")
    op.alter_column(
        "assessments",
        "confidence",
        existing_type=sa.Float(),
        type_=sa.VARCHAR(),
        existing_nullable=True,
        postgresql_using="confidence::text",
    )
