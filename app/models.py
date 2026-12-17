from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.mysql import (
    BIGINT,
    CHAR,
    DATETIME,
    ENUM,
    JSON,
    SMALLINT,
    TIMESTAMP,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class User(Base):
    """Registered student or admin account."""

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
        {"mysql_engine": "InnoDB"},
    )

    id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(
        ENUM("student", "admin"),
        nullable=False,
        default="student",
        server_default=text("'student'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    resources: Mapped[list["Resource"]] = relationship(back_populates="creator")
    held_slots: Mapped[list["Slot"]] = relationship(
        back_populates="held_by_user",
        foreign_keys="Slot.held_by",
    )
    booked_slots: Mapped[list["Slot"]] = relationship(
        back_populates="booked_by_user",
        foreign_keys="Slot.booked_by",
    )
    bookings: Mapped[list["Booking"]] = relationship(back_populates="user")
    idempotency_keys: Mapped[list["IdempotencyKey"]] = relationship(
        back_populates="user"
    )


class Resource(Base):
    """Bookable resource created by an admin user."""

    __tablename__ = "resources"
    __table_args__ = ({"mysql_engine": "InnoDB"},)

    id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by: Mapped[int] = mapped_column(
        BIGINT(unsigned=True),
        ForeignKey("users.id", name="fk_resources_user"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    creator: Mapped["User"] = relationship(back_populates="resources")
    slots: Mapped[list["Slot"]] = relationship(back_populates="resource")


class Slot(Base):
    """Single bookable time slot (source of truth for current hold/booking state)."""

    __tablename__ = "slots"
    __table_args__ = (
        UniqueConstraint("resource_id", "starts_at", name="uq_slot_time"),
        Index("idx_slot_expiry", "status", "hold_expires_at"),
        CheckConstraint("ends_at > starts_at", name="chk_slot_time"),
        {"mysql_engine": "InnoDB"},
    )

    id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    resource_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True),
        ForeignKey("resources.id", name="fk_slots_resource"),
        nullable=False,
    )
    starts_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    status: Mapped[str] = mapped_column(
        ENUM("free", "held", "booked"),
        nullable=False,
        default="free",
        server_default=text("'free'"),
    )
    held_by: Mapped[int | None] = mapped_column(
        BIGINT(unsigned=True),
        ForeignKey("users.id", name="fk_slots_held_by"),
        nullable=True,
    )
    hold_expires_at: Mapped[datetime | None] = mapped_column(
        DATETIME,
        nullable=True,
    )
    booked_by: Mapped[int | None] = mapped_column(
        BIGINT(unsigned=True),
        ForeignKey("users.id", name="fk_slots_booked_by"),
        nullable=True,
    )

    resource: Mapped["Resource"] = relationship(back_populates="slots")
    held_by_user: Mapped["User | None"] = relationship(
        back_populates="held_slots",
        foreign_keys=[held_by],
    )
    booked_by_user: Mapped["User | None"] = relationship(
        back_populates="booked_slots",
        foreign_keys=[booked_by],
    )
    bookings: Mapped[list["Booking"]] = relationship(back_populates="slot")


class Booking(Base):
    """Historical record of confirmed or cancelled bookings."""

    __tablename__ = "bookings"
    __table_args__ = (
        Index("idx_bookings_user", "user_id"),
        {"mysql_engine": "InnoDB"},
    )

    id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )
    slot_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True),
        ForeignKey("slots.id", name="fk_bookings_slot"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True),
        ForeignKey("users.id", name="fk_bookings_user"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        ENUM("confirmed", "cancelled"),
        nullable=False,
        default="confirmed",
        server_default=text("'confirmed'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    slot: Mapped["Slot"] = relationship(back_populates="bookings")
    user: Mapped["User"] = relationship(back_populates="bookings")


class IdempotencyKey(Base):
    """Stored response keyed by (user_id, idem_key) for safe request retries."""

    __tablename__ = "idempotency_keys"
    __table_args__ = ({"mysql_engine": "InnoDB"},)

    user_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True),
        ForeignKey("users.id", name="fk_idem_user"),
        primary_key=True,
        nullable=False,
    )
    idem_key: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        nullable=False,
    )
    request_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    response_code: Mapped[int | None] = mapped_column(SMALLINT, nullable=True)
    response_body: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(
        JSON,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    user: Mapped["User"] = relationship(back_populates="idempotency_keys")
