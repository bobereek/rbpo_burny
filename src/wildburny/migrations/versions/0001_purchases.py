import sqlalchemy as sa
from alembic import op

revision = "0001_purchases"
down_revision = None


def upgrade() -> None:
    op.create_table(
        "departments",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String, unique=True, nullable=False),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("username", sa.String, unique=True, nullable=False),
        sa.Column("display_name", sa.String, nullable=False),
        sa.Column("password_hash", sa.String, nullable=False),
        sa.Column("role", sa.String, nullable=False),
        sa.Column("department_id", sa.Integer, sa.ForeignKey("departments.id"), nullable=False),
        sa.CheckConstraint("role IN ('employee', 'manager', 'buyer')"),
    )
    op.create_table(
        "requests",
        sa.Column("id", sa.String, primary_key=True),
        sa.Column("title", sa.String, nullable=False),
        sa.Column("description", sa.String, nullable=False),
        sa.Column("quantity", sa.BigInteger, nullable=False),
        sa.Column("amount_kopecks", sa.BigInteger, nullable=False),
        sa.Column("justification", sa.String, nullable=False),
        sa.Column("author_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("department_id", sa.Integer, sa.ForeignKey("departments.id"), nullable=False),
        sa.Column("status", sa.String, nullable=False),
        sa.Column("order_number", sa.String),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("created_at", sa.String, nullable=False),
        sa.CheckConstraint(
            "quantity BETWEEN 1 AND 9007199254740991 "
            "AND amount_kopecks BETWEEN 1 AND 9007199254740991 AND version > 0"
        ),
        sa.CheckConstraint("status IN ('SUBMITTED','APPROVED','REJECTED','ORDERED','COMPLETED')"),
        sa.CheckConstraint("(status IN ('ORDERED','COMPLETED')) = (order_number IS NOT NULL)"),
    )
    op.create_index("ix_requests_author", "requests", ["author_id", "created_at"])
    op.create_index("ix_requests_department", "requests", ["department_id", "created_at"])
    op.create_index("ix_requests_status", "requests", ["status", "created_at"])
    op.create_table(
        "history",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("request_id", sa.String, sa.ForeignKey("requests.id"), nullable=False),
        sa.Column("actor_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("action", sa.String, nullable=False),
        sa.Column("from_status", sa.String),
        sa.Column("to_status", sa.String, nullable=False),
        sa.Column("occurred_at", sa.String, nullable=False),
        sa.Column("reason", sa.String),
        sa.Column("order_number", sa.String),
    )
    op.create_index("ix_history_request", "history", ["request_id", "id"])


def downgrade() -> None:
    op.drop_table("history")
    op.drop_table("requests")
    op.drop_table("users")
    op.drop_table("departments")
