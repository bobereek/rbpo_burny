from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
)

metadata = MetaData()

departments = Table(
    "departments",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String, unique=True, nullable=False),
)

users = Table(
    "users",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("username", String, unique=True, nullable=False),
    Column("display_name", String, nullable=False),
    Column("password_hash", String, nullable=False),
    Column("role", String, nullable=False),
    Column("department_id", ForeignKey("departments.id"), nullable=False),
    CheckConstraint("role IN ('employee', 'manager', 'buyer')"),
)

requests = Table(
    "requests",
    metadata,
    Column("id", String, primary_key=True),
    Column("title", String, nullable=False),
    Column("description", String, nullable=False),
    Column("quantity", BigInteger, nullable=False),
    Column("amount_kopecks", BigInteger, nullable=False),
    Column("justification", String, nullable=False),
    Column("author_id", ForeignKey("users.id"), nullable=False),
    Column("department_id", ForeignKey("departments.id"), nullable=False),
    Column("status", String, nullable=False),
    Column("order_number", String),
    Column("version", Integer, nullable=False, default=1),
    Column("created_at", String, nullable=False),
    CheckConstraint(
        "quantity BETWEEN 1 AND 9007199254740991 "
        "AND amount_kopecks BETWEEN 1 AND 9007199254740991 AND version > 0"
    ),
    CheckConstraint("status IN ('SUBMITTED','APPROVED','REJECTED','ORDERED','COMPLETED')"),
    CheckConstraint("(status IN ('ORDERED','COMPLETED')) = (order_number IS NOT NULL)"),
    Index("ix_requests_author", "author_id", "created_at"),
    Index("ix_requests_department", "department_id", "created_at"),
    Index("ix_requests_status", "status", "created_at"),
)

history = Table(
    "history",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("request_id", ForeignKey("requests.id"), nullable=False),
    Column("actor_id", ForeignKey("users.id"), nullable=False),
    Column("action", String, nullable=False),
    Column("from_status", String),
    Column("to_status", String, nullable=False),
    Column("occurred_at", String, nullable=False),
    Column("reason", String),
    Column("order_number", String),
    Index("ix_history_request", "request_id", "id"),
)
