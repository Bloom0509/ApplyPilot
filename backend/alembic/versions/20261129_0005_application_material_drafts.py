"""Add editable application material drafts."""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0005"
down_revision = "20261128_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("candidate_applications", sa.Column("job_description", sa.Text(), nullable=True))
    op.create_table(
        "application_material_drafts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=True),
        sa.Column("material_type", sa.String(length=24), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("company", sa.String(length=200), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["candidate_users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["application_id"], ["candidate_applications.id"], ondelete="SET NULL"),
        sa.CheckConstraint("material_type IN ('resume', 'cover_letter')", name="ck_material_drafts_type"),
    )
    op.create_index("ix_application_material_drafts_user_id", "application_material_drafts", ["user_id"])
    op.create_index("ix_application_material_drafts_application_id", "application_material_drafts", ["application_id"])


def downgrade() -> None:
    op.drop_index("ix_application_material_drafts_application_id", table_name="application_material_drafts")
    op.drop_index("ix_application_material_drafts_user_id", table_name="application_material_drafts")
    op.drop_table("application_material_drafts")
    op.drop_column("candidate_applications", "job_description")
