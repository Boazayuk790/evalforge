from sqlalchemy.orm import Session

from app.models import AuditLog


def record(db: Session, org_id: int, user_id: int | None, action: str, entity: str, entity_id: int | None):
    db.add(AuditLog(org_id=org_id, user_id=user_id, action=action, entity=entity, entity_id=entity_id))
