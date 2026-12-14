from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.agent import DesktopAgent, Printer
from app.models.enums import AgentStatus, PrinterConnectionStatus
from app.schemas.order import AdminPrinterIndicator, PublicPrinterCapabilitiesOut


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_active_agent_and_printer(
    db: Session,
) -> Tuple[Optional[DesktopAgent], Optional[Printer], bool]:
    """
    Returns (agent, selected_printer, is_agent_online).
    Never assumes unsupported printer features.
    """
    settings = get_settings()
    agents = (
        db.execute(
            select(DesktopAgent)
            .where(DesktopAgent.is_active.is_(True))
            .order_by(DesktopAgent.last_heartbeat_at.desc())
        )
        .scalars()
        .all()
    )
    if not agents:
        return None, None, False

    agent = agents[0]
    now = datetime.now(timezone.utc)
    last_hb = _as_utc(agent.last_heartbeat_at)
    is_online = (
        last_hb is not None
        and agent.status == AgentStatus.ONLINE
        and (now - last_hb) <= timedelta(seconds=settings.AGENT_OFFLINE_THRESHOLD_SECONDS)
    )

    printers = (
        db.execute(
            select(Printer)
            .where(Printer.agent_id == agent.id)
            .order_by(Printer.is_selected.desc(), Printer.is_default.desc(), Printer.updated_at.desc())
        )
        .scalars()
        .all()
    )
    printer = printers[0] if printers else None
    return agent, printer, is_online


def get_public_printer_capabilities(db: Session) -> PublicPrinterCapabilitiesOut:
    settings = get_settings()
    agent, printer, is_online = get_active_agent_and_printer(db)

    if not agent or not is_online:
        return PublicPrinterCapabilitiesOut(
            agent_online=False,
            printer_connected=False,
            printer_status="AGENT_DISCONNECTED",
            printer_name=printer.name if printer else None,
            supports_color=printer.supports_color if printer else False,
            supports_duplex=printer.supports_duplex if printer else False,
            supported_paper_sizes=printer.supported_paper_sizes if printer else ["A4"],
            max_copies=settings.MAX_COPIES,
            max_upload_size_mb=settings.MAX_UPLOAD_SIZE_MB,
            status_message="Shop printer agent is currently offline. You can still submit your order for review.",
        )

    if not printer:
        return PublicPrinterCapabilitiesOut(
            agent_online=True,
            printer_connected=False,
            printer_status="PRINTER_OFFLINE",
            printer_name=None,
            supports_color=False,
            supports_duplex=False,
            supported_paper_sizes=["A4"],
            max_copies=settings.MAX_COPIES,
            max_upload_size_mb=settings.MAX_UPLOAD_SIZE_MB,
            status_message="No printer is currently selected on the shop computer.",
        )

    connected = printer.status == PrinterConnectionStatus.CONNECTED
    status_label = {
        PrinterConnectionStatus.CONNECTED: "PRINTER_CONNECTED",
        PrinterConnectionStatus.OFFLINE: "PRINTER_OFFLINE",
        PrinterConnectionStatus.ERROR: "PRINTER_ERROR",
    }[printer.status]

    msg = (
        f"Ready to print on {printer.name}."
        if connected
        else f"Printer '{printer.name}' is currently {printer.status.value.lower()}. Orders will wait for approval."
    )

    return PublicPrinterCapabilitiesOut(
        agent_online=True,
        printer_connected=connected,
        printer_status=status_label,
        printer_name=printer.name,
        supports_color=printer.supports_color,
        supports_duplex=printer.supports_duplex,
        supported_paper_sizes=printer.supported_paper_sizes or ["A4"],
        max_copies=settings.MAX_COPIES,
        max_upload_size_mb=settings.MAX_UPLOAD_SIZE_MB,
        status_message=msg,
    )


def get_admin_printer_indicator(db: Session) -> AdminPrinterIndicator:
    agent, printer, is_online = get_active_agent_and_printer(db)
    if not agent or not is_online:
        return AdminPrinterIndicator(
            indicator="AGENT_DISCONNECTED",
            label="Agent Disconnected",
            printer_name=printer.name if printer else None,
            driver_name=printer.driver_name if printer else None,
            supports_color=printer.supports_color if printer else False,
            supports_duplex=printer.supports_duplex if printer else False,
            supported_paper_sizes=printer.supported_paper_sizes if printer else ["A4"],
            last_heartbeat_at=agent.last_heartbeat_at if agent else None,
            detail="The PrintMate Desktop App on the shop PC is not running or lost internet connection.",
        )

    if not printer or printer.status == PrinterConnectionStatus.OFFLINE:
        return AdminPrinterIndicator(
            indicator="PRINTER_OFFLINE",
            label="Printer Offline",
            printer_name=printer.name if printer else None,
            driver_name=printer.driver_name if printer else None,
            supports_color=printer.supports_color if printer else False,
            supports_duplex=printer.supports_duplex if printer else False,
            supported_paper_sizes=printer.supported_paper_sizes if printer else ["A4"],
            last_heartbeat_at=agent.last_heartbeat_at,
            detail=(printer.status_detail if printer else None)
            or "Please check that the Epson printer is turned on and USB cable is plugged in.",
        )

    if printer.status == PrinterConnectionStatus.ERROR:
        return AdminPrinterIndicator(
            indicator="PRINTER_ERROR",
            label="Printer Error",
            printer_name=printer.name,
            driver_name=printer.driver_name,
            supports_color=printer.supports_color,
            supports_duplex=printer.supports_duplex,
            supported_paper_sizes=printer.supported_paper_sizes or ["A4"],
            last_heartbeat_at=agent.last_heartbeat_at,
            detail=printer.status_detail or "Printer reported an error (check paper or ink).",
        )

    return AdminPrinterIndicator(
        indicator="PRINTER_CONNECTED",
        label="Printer Connected",
        printer_name=printer.name,
        driver_name=printer.driver_name,
        supports_color=printer.supports_color,
        supports_duplex=printer.supports_duplex,
        supported_paper_sizes=printer.supported_paper_sizes or ["A4"],
        last_heartbeat_at=agent.last_heartbeat_at,
        detail=printer.status_detail or "Ready for printing",
    )
