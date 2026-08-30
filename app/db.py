from __future__ import annotations

import os
import json
from pathlib import Path
from uuid import uuid4
from contextlib import contextmanager
from typing import Iterator

import psycopg
from app.auth import DEMO_USERS, password_hash


def database_url() -> str:
    return os.getenv("DATABASE_URL", "postgresql://fireguard:change-me-for-local-demo@localhost:5432/fireguard")


@contextmanager
def connection() -> Iterator[psycopg.Connection]:
    with psycopg.connect(database_url()) as conn:
        yield conn


def initialize() -> None:
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("""CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY, username TEXT UNIQUE NOT NULL, display_name TEXT NOT NULL,
            role TEXT NOT NULL, password_hash TEXT NOT NULL
        )""")
        cursor.executemany(
            """INSERT INTO users (username, display_name, role, password_hash) VALUES (%s,%s,%s,%s)
               ON CONFLICT (username) DO UPDATE SET display_name=EXCLUDED.display_name, role=EXCLUDED.role""",
            [(username, name, role, password_hash("demo123")) for username, name, role in DEMO_USERS],
        )
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS work_orders (
                id SERIAL PRIMARY KEY,
                inspection_text TEXT NOT NULL,
                finding JSONB NOT NULL,
                recommendation JSONB NOT NULL,
                status TEXT NOT NULL DEFAULT 'draft',
                reviewer TEXT,
                review_note TEXT,
                rectifier TEXT,
                completion_note TEXT,
                completed_at TIMESTAMPTZ,
                inspector TEXT,
                reinspection_note TEXT,
                reinspected_at TIMESTAMPTZ,
                reporter_id INTEGER REFERENCES users(id),
                rectifier_id INTEGER REFERENCES users(id),
                inspector_id INTEGER REFERENCES users(id),
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """)
        # Keep existing local demo databases compatible with newer workflow fields.
        for column, definition in (
            ("rectifier", "TEXT"), ("completion_note", "TEXT"), ("completed_at", "TIMESTAMPTZ"),
            ("inspector", "TEXT"), ("reinspection_note", "TEXT"), ("reinspected_at", "TIMESTAMPTZ"),
            ("reporter_id", "INTEGER REFERENCES users(id)"), ("rectifier_id", "INTEGER REFERENCES users(id)"),
            ("inspector_id", "INTEGER REFERENCES users(id)"),
        ):
            cursor.execute(f"ALTER TABLE work_orders ADD COLUMN IF NOT EXISTS {column} {definition}")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS audit_logs (
                id SERIAL PRIMARY KEY,
                work_order_id INTEGER REFERENCES work_orders(id),
                action TEXT NOT NULL,
                actor TEXT NOT NULL,
                detail JSONB NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """)
        cursor.execute("""CREATE TABLE IF NOT EXISTS task_attachments (
            id SERIAL PRIMARY KEY, work_order_id INTEGER NOT NULL REFERENCES work_orders(id),
            original_name TEXT NOT NULL, stored_name TEXT NOT NULL, media_type TEXT NOT NULL,
            uploaded_by INTEGER NOT NULL REFERENCES users(id), created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")
        cursor.execute("""CREATE TABLE IF NOT EXISTS knowledge_gaps (
            id SERIAL PRIMARY KEY, question TEXT NOT NULL, reporter_id INTEGER NOT NULL REFERENCES users(id),
            status TEXT NOT NULL DEFAULT 'open', resolved_by INTEGER REFERENCES users(id),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(), resolved_at TIMESTAMPTZ
        )""")
        cursor.execute("""CREATE TABLE IF NOT EXISTS ai_knowledge_drafts (
            id SERIAL PRIMARY KEY, question TEXT NOT NULL, draft JSONB NOT NULL,
            requester_id INTEGER NOT NULL REFERENCES users(id), status TEXT NOT NULL DEFAULT 'pending',
            reviewer_id INTEGER REFERENCES users(id), review_note TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(), reviewed_at TIMESTAMPTZ
        )""")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_documents (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                source_type TEXT NOT NULL,
                source_url TEXT,
                section TEXT NOT NULL,
                excerpt TEXT NOT NULL,
                keywords JSONB NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """)
        cursor.execute("ALTER TABLE knowledge_documents ADD COLUMN IF NOT EXISTS source_url TEXT")
        knowledge_path = Path(__file__).resolve().parents[1] / "data" / "knowledge" / "demo_knowledge.json"
        documents = json.loads(knowledge_path.read_text(encoding="utf-8"))
        cursor.executemany(
            """INSERT INTO knowledge_documents (id, title, source_type, source_url, section, excerpt, keywords)
               VALUES (%(id)s, %(title)s, %(source_type)s, %(source_url)s, %(section)s, %(excerpt)s, %(keywords)s::jsonb)
               ON CONFLICT (id) DO UPDATE SET title=EXCLUDED.title, source_type=EXCLUDED.source_type,
               source_url=EXCLUDED.source_url, section=EXCLUDED.section, excerpt=EXCLUDED.excerpt, keywords=EXCLUDED.keywords""",
            [{**document, "source_url": document.get("source_url"), "keywords": json.dumps(document["keywords"], ensure_ascii=False)} for document in documents],
        )
        conn.commit()


def list_knowledge_documents() -> list[dict]:
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT id, title, source_type, source_url, section, excerpt, keywords FROM knowledge_documents ORDER BY created_at ASC")
        rows = cursor.fetchall()
    return [
        {"id": row[0], "title": row[1], "source_type": row[2], "source_url": row[3], "section": row[4], "excerpt": row[5], "keywords": row[6]}
        for row in rows
    ]


def get_user_by_id(user_id: int) -> dict | None:
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT id, username, display_name, role, password_hash FROM users WHERE id=%s", (user_id,))
        row = cursor.fetchone()
    return {"id": row[0], "username": row[1], "display_name": row[2], "role": row[3], "password_hash": row[4]} if row else None


def get_user_by_username(username: str) -> dict | None:
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT id, username, display_name, role, password_hash FROM users WHERE username=%s", (username,))
        row = cursor.fetchone()
    return {"id": row[0], "username": row[1], "display_name": row[2], "role": row[3], "password_hash": row[4]} if row else None


def list_users(role: str | None = None) -> list[dict]:
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT id, username, display_name, role FROM users" + (" WHERE role=%s" if role else "") + " ORDER BY id", (role,) if role else ())
        rows = cursor.fetchall()
    return [{"id": row[0], "username": row[1], "display_name": row[2], "role": row[3]} for row in rows]


def add_knowledge_document(title: str, section: str, content: str, keywords: list[str]) -> dict:
    document = {
        "id": f"custom-{uuid4().hex[:12]}", "title": title, "source_type": "user-entered-demo",
        "section": section, "excerpt": content, "keywords": keywords, "source_url": None,
    }
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute(
            """INSERT INTO knowledge_documents (id, title, source_type, source_url, section, excerpt, keywords)
               VALUES (%(id)s, %(title)s, %(source_type)s, %(source_url)s, %(section)s, %(excerpt)s, %(keywords)s::jsonb)""",
            {**document, "keywords": json.dumps(keywords, ensure_ascii=False)},
        )
        conn.commit()
    return document
