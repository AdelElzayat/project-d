from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.line import Line


def get_line(db: Session, line_id: str) -> Line | None:
    return db.get(Line, line_id)


def list_lines(
    db: Session, skip: int = 0, limit: int = 100, camera_id: str | None = None
) -> list[Line]:
    query = select(Line)
    if camera_id:
        query = query.where(Line.camera_id == camera_id)
    return db.scalars(query.offset(skip).limit(limit)).all()


def create_line(db: Session, line_data: dict[str, Any]) -> Line:
    line = Line(**line_data)
    db.add(line)
    db.commit()
    db.refresh(line)
    return line


def update_line(
    db: Session, line_id: str, line_data: dict[str, Any]
) -> Line | None:
    line = db.get(Line, line_id)
    if line is None:
        return None
    for key, value in line_data.items():
        setattr(line, key, value)
    db.commit()
    db.refresh(line)
    return line


def delete_line(db: Session, line_id: str) -> bool:
    line = db.get(Line, line_id)
    if line is None:
        return False
    db.delete(line)
    db.commit()
    return True