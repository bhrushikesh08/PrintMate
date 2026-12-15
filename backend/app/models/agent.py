import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import ActorType, AgentStatus, PrinterConnectionStatus
from app.models.user import utcnow


class DesktopAgent(Base):
    __tablename__ = "desktop_agents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    device_identifier: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    hostname: Mapped[str] = mapped_column(String(255), nullable=False, default="unknown")
    os_version: Mapped[str] = mapped_column(String(120), nullable=False, default="Windows")
    agent_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    api_key_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    refresh_token_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    enrollment_code_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    enrollment_code_expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[AgentStatus] = mapped_column(
        SAEnum(AgentStatus, name="agent_status_enum"), nullable=False, default=AgentStatus.OFFLINE
    )
    last_heartbeat_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    printers: Mapped[list["Printer"]] = relationship(
        "Printer", back_populates="agent", cascade="all, delete-orphan"
    )
    print_jobs = relationship("PrintJob", back_populates="agent")


class Printer(Base):
    __tablename__ = "printers"
    __table_args__ = (
        Index("ix_printers_agent_selected", "agent_id", "is_selected"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("desktop_agents.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    driver_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    port_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_selected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[PrinterConnectionStatus] = mapped_column(
        SAEnum(PrinterConnectionStatus, name="printer_connection_status_enum"),
        nullable=False,
        default=PrinterConnectionStatus.OFFLINE,
    )
    status_detail: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    supports_color: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    supports_duplex: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    supported_paper_sizes: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=lambda: ["A4"])
    capabilities_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    agent: Mapped["DesktopAgent"] = relationship("DesktopAgent", back_populates="printers")
    print_jobs = relationship("PrintJob", back_populates="printer")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_created", "created_at"),
        Index("ix_audit_logs_resource", "resource_type", "resource_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    actor_type: Mapped[ActorType] = mapped_column(
        SAEnum(ActorType, name="actor_type_enum"), nullable=False, default=ActorType.SYSTEM
    )
    actor_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    action: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    details_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
