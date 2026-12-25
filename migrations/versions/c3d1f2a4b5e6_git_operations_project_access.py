"""v0.26 C3/D1: git operation records + project access ACL

Revision ID: c3d1f2a4b5e6
Revises: 44fe673a7e18
Create Date: 2026-12-23

"""
from alembic import op
import sqlalchemy as sa


revision = "c3d1f2a4b5e6"
down_revision = "44fe673a7e18"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "gitoperation",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("actor_account_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("branch", sa.String(), nullable=False, server_default="main"),
        sa.Column("remote_url", sa.String(), nullable=True),
        sa.Column("result_status", sa.String(), nullable=False, server_default="failed"),
        sa.Column("head_sha", sa.String(), nullable=True),
        sa.Column("output_summary", sa.String(), nullable=False, server_default=""),
        sa.Column("error_class", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_gitoperation_project_id", "gitoperation", ["project_id"], unique=False)
    op.create_index("ix_gitoperation_actor_account_id", "gitoperation", ["actor_account_id"], unique=False)

    op.create_table(
        "projectaccess",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("agent_profile_code", sa.String(), nullable=False),
        sa.Column("write_scope", sa.String(), nullable=False, server_default="project"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_projectaccess_project_id", "projectaccess", ["project_id"], unique=False)
    op.create_index("ix_projectaccess_agent_profile_code", "projectaccess", ["agent_profile_code"], unique=False)

    with op.batch_alter_table("kanbantasklink", schema=None) as batch_op:
        batch_op.add_column(sa.Column("assignee_profile", sa.String(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("kanbantasklink", schema=None) as batch_op:
        batch_op.drop_column("assignee_profile")

    op.drop_index("ix_projectaccess_agent_profile_code", table_name="projectaccess")
    op.drop_index("ix_projectaccess_project_id", table_name="projectaccess")
    op.drop_table("projectaccess")

    op.drop_index("ix_gitoperation_actor_account_id", table_name="gitoperation")
    op.drop_index("ix_gitoperation_project_id", table_name="gitoperation")
    op.drop_table("gitoperation")
