"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-12-09

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSONType = JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"
    uuid_default = (
        {"server_default": sa.text("gen_random_uuid()")}
        if is_postgres
        else {}
    )
    now_default = (
        sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP")
    )

    op.create_table(
        "users",
        sa.Column(
            "id", sa.Uuid(as_uuid=True), nullable=False, **uuid_default
        ),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=now_default,
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "policies",
        sa.Column(
            "id", sa.Uuid(as_uuid=True), nullable=False, **uuid_default
        ),
        sa.Column("policy_number", sa.String(length=100), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("policy_type", sa.String(length=100), nullable=False),
        sa.Column("coverage_details", JSONType, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=now_default,
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("policy_number"),
    )
    op.create_index(
        "ix_policies_policy_number",
        "policies",
        ["policy_number"],
        unique=True,
    )
    op.create_index("ix_policies_user_id", "policies", ["user_id"])

    op.create_table(
        "claims",
        sa.Column(
            "id", sa.Uuid(as_uuid=True), nullable=False, **uuid_default
        ),
        sa.Column("claim_id", sa.String(length=50), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("claim_type", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="processing",
            nullable=False,
        ),
        sa.Column(
            "progress", sa.Integer(), server_default="0", nullable=False
        ),
        sa.Column("current_step", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=now_default,
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=now_default,
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["policy_id"], ["policies.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("claim_id"),
    )
    op.create_index("ix_claims_claim_id", "claims", ["claim_id"], unique=True)
    op.create_index("ix_claims_user_id", "claims", ["user_id"])
    op.create_index("ix_claims_status", "claims", ["status"])

    op.create_table(
        "documents",
        sa.Column(
            "id", sa.Uuid(as_uuid=True), nullable=False, **uuid_default
        ),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "original_filename", sa.String(length=255), nullable=False
        ),
        sa.Column("stored_filename", sa.String(length=255), nullable=False),
        sa.Column("file_path", sa.String(length=1024), nullable=False),
        sa.Column("file_type", sa.String(length=100), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column(
            "uploaded_at",
            sa.DateTime(timezone=True),
            server_default=now_default,
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["claim_id"], ["claims.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("stored_filename"),
    )
    op.create_index("ix_documents_claim_id", "documents", ["claim_id"])

    op.create_table(
        "analysis_results",
        sa.Column(
            "id", sa.Uuid(as_uuid=True), nullable=False, **uuid_default
        ),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("module_name", sa.String(length=100), nullable=False),
        sa.Column("extracted_data", JSONType, nullable=True),
        sa.Column("result", JSONType, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=now_default,
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["claim_id"], ["claims.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_analysis_results_claim_id", "analysis_results", ["claim_id"]
    )

    op.create_table(
        "decision_history",
        sa.Column(
            "id", sa.Uuid(as_uuid=True), nullable=False, **uuid_default
        ),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("decision", sa.String(length=50), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=now_default,
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["claim_id"], ["claims.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_decision_history_claim_id", "decision_history", ["claim_id"]
    )


def downgrade() -> None:
    op.drop_index(
        "ix_decision_history_claim_id", table_name="decision_history"
    )
    op.drop_table("decision_history")
    op.drop_index(
        "ix_analysis_results_claim_id", table_name="analysis_results"
    )
    op.drop_table("analysis_results")
    op.drop_index("ix_documents_claim_id", table_name="documents")
    op.drop_table("documents")
    op.drop_index("ix_claims_status", table_name="claims")
    op.drop_index("ix_claims_user_id", table_name="claims")
    op.drop_index("ix_claims_claim_id", table_name="claims")
    op.drop_table("claims")
    op.drop_index("ix_policies_user_id", table_name="policies")
    op.drop_index("ix_policies_policy_number", table_name="policies")
    op.drop_table("policies")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
