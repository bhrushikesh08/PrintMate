from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from app.models.agent import AuditLog
from app.models.enums import ActorType


def log_audit_event(
    db: Session,
    *,
    actor_type: ActorType,
    actor_id: Optional[str],
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> AuditLog:
    entry = AuditLog(
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=ip_address,
        details_json=details or {},
    )
    db.add(entry)
    return entry
