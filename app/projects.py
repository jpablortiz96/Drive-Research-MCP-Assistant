import re
import sqlite3
from datetime import datetime

from app import db
from app.models import Project
from app.schemas import ProjectCreate


def _project_from_row(row: sqlite3.Row) -> Project:
    return Project(
        id=row["id"],
        name=row["name"],
        slug=row["slug"],
        drive_folder_id=row["drive_folder_id"],
        description=row["description"],
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


def create_project(connection: sqlite3.Connection, project: ProjectCreate) -> Project:
    now = db.utc_now()
    slug = project.slug or _slugify(project.name)
    cursor = connection.execute(
        """
        INSERT INTO projects (name, slug, drive_folder_id, description, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (project.name, slug, project.drive_folder_id, project.description, now, now),
    )
    row = connection.execute("SELECT * FROM projects WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return _project_from_row(row)


def upsert_project(connection: sqlite3.Connection, project: ProjectCreate) -> Project:
    slug = project.slug or _slugify(project.name)
    existing = get_project_by_slug(connection, slug)
    if existing is None:
        return create_project(connection, project)

    now = db.utc_now()
    connection.execute(
        """
        UPDATE projects
        SET name = ?, drive_folder_id = ?, description = ?, updated_at = ?
        WHERE slug = ?
        """,
        (project.name, project.drive_folder_id, project.description, now, slug),
    )
    updated = get_project_by_slug(connection, slug)
    if updated is None:
        raise RuntimeError("Project disappeared during upsert")
    return updated


def list_projects(connection: sqlite3.Connection) -> list[Project]:
    rows = connection.execute("SELECT * FROM projects ORDER BY created_at ASC").fetchall()
    return [_project_from_row(row) for row in rows]


def get_project_by_slug(connection: sqlite3.Connection, slug: str) -> Project | None:
    row = connection.execute("SELECT * FROM projects WHERE slug = ?", (slug,)).fetchone()
    return _project_from_row(row) if row else None


def get_project_by_id(connection: sqlite3.Connection, project_id: int) -> Project | None:
    row = connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    return _project_from_row(row) if row else None


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "project"
