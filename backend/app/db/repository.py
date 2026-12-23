from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

import psycopg
from psycopg.rows import dict_row


class DatabaseError(Exception):
    """Raised when a database operation fails."""


@dataclass(frozen=True)
class CreatedReportRecord:
    report_id: UUID
    ticket_id: UUID
    status: str
    hazard_type: str
    priority: str | None
    image_url: str


@dataclass(frozen=True)
class TicketRecord:
    id: UUID
    feeder_id: str | None
    hazard_type: str
    priority: str | None
    status: str
    latitude: float
    longitude: float
    created_at: datetime
    updated_at: datetime
    report_count: int


class DatabaseRepository(Protocol):
    def check_health(self) -> None: ...

    def create_ticket_and_report(
        self,
        *,
        image_path: str,
        latitude: float,
        longitude: float,
        description: str | None,
        hazard_type: str,
        status: str,
        priority: str | None,
        source: str,
    ) -> CreatedReportRecord: ...

    def list_tickets(
        self,
        *,
        status: str | None = None,
        priority: str | None = None,
        limit: int = 100,
    ) -> list[TicketRecord]: ...


class PostgresRepository:
    """Plain SQL repository for Supabase PostgreSQL + PostGIS."""

    def __init__(self, database_url: str, connect_timeout: int = 10) -> None:
        self._database_url = database_url
        self._connect_timeout = connect_timeout

    def _connect(self) -> psycopg.Connection[dict]:
        if not self._database_url:
            raise DatabaseError("DATABASE_URL is not configured.")
        try:
            conn = psycopg.connect(
                self._database_url,
                connect_timeout=self._connect_timeout,
                row_factory=dict_row,
                prepare_threshold=None,
            )
            conn.execute("SET search_path TO public, extensions")
            return conn
        except psycopg.Error as exc:
            raise DatabaseError("Database connection failed.") from exc

    def check_health(self) -> None:
        try:
            with self._connect() as conn:
                conn.execute("SELECT 1").fetchone()
                conn.execute("SELECT PostGIS_Version()").fetchone()
        except DatabaseError:
            raise
        except psycopg.Error as exc:
            raise DatabaseError("Database health check failed.") from exc

    def create_ticket_and_report(
        self,
        *,
        image_path: str,
        latitude: float,
        longitude: float,
        description: str | None,
        hazard_type: str,
        status: str,
        priority: str | None,
        source: str,
    ) -> CreatedReportRecord:
        try:
            with self._connect() as conn:
                with conn.transaction():
                    ticket_row = conn.execute(
                        """
                        INSERT INTO public.tickets (
                            feeder_id,
                            hazard_type,
                            priority,
                            status,
                            location
                        )
                        VALUES (
                            NULL,
                            %s,
                            %s,
                            %s,
                            ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography
                        )
                        RETURNING id, hazard_type, priority, status
                        """,
                        (hazard_type, priority, status, longitude, latitude),
                    ).fetchone()
                    if ticket_row is None:
                        raise DatabaseError("Ticket insert returned no row.")

                    report_row = conn.execute(
                        """
                        INSERT INTO public.reports (
                            ticket_id,
                            image_url,
                            description,
                            location,
                            ai_result,
                            source
                        )
                        VALUES (
                            %s,
                            %s,
                            %s,
                            ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                            NULL,
                            %s
                        )
                        RETURNING id, image_url
                        """,
                        (
                            ticket_row["id"],
                            image_path,
                            description,
                            longitude,
                            latitude,
                            source,
                        ),
                    ).fetchone()
                    if report_row is None:
                        raise DatabaseError("Report insert returned no row.")

            return CreatedReportRecord(
                report_id=report_row["id"],
                ticket_id=ticket_row["id"],
                status=ticket_row["status"],
                hazard_type=ticket_row["hazard_type"],
                priority=ticket_row["priority"],
                image_url=report_row["image_url"],
            )
        except DatabaseError:
            raise
        except psycopg.Error as exc:
            raise DatabaseError("Failed to insert ticket and report.") from exc

    def list_tickets(
        self,
        *,
        status: str | None = None,
        priority: str | None = None,
        limit: int = 100,
    ) -> list[TicketRecord]:
        try:
            with self._connect() as conn:
                rows = conn.execute(
                    """
                    SELECT
                        t.id,
                        t.feeder_id,
                        t.hazard_type,
                        t.priority,
                        t.status,
                        ST_Y(t.location::geometry) AS latitude,
                        ST_X(t.location::geometry) AS longitude,
                        t.created_at,
                        t.updated_at,
                        COUNT(r.id)::int AS report_count
                    FROM public.tickets t
                    LEFT JOIN public.reports r ON r.ticket_id = t.id
                    WHERE (%s::text IS NULL OR t.status = %s::text)
                      AND (%s::text IS NULL OR t.priority = %s::text)
                    GROUP BY t.id
                    ORDER BY t.created_at DESC
                    LIMIT %s
                    """,
                    (status, status, priority, priority, limit),
                ).fetchall()
        except DatabaseError:
            raise
        except psycopg.Error as exc:
            raise DatabaseError("Failed to query tickets.") from exc

        return [
            TicketRecord(
                id=row["id"],
                feeder_id=row["feeder_id"],
                hazard_type=row["hazard_type"],
                priority=row["priority"],
                status=row["status"],
                latitude=float(row["latitude"]),
                longitude=float(row["longitude"]),
                created_at=row["created_at"],
                updated_at=row["updated_at"],
                report_count=int(row["report_count"]),
            )
            for row in rows
        ]
