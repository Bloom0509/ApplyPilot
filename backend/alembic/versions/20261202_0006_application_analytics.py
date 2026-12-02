"""Add interview dates for application analytics."""

from alembic import op
import sqlalchemy as sa

revision = "20261202_0006"
down_revision = "20261129_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("candidate_applications", sa.Column("interviewed_at", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("candidate_applications", "interviewed_at")
