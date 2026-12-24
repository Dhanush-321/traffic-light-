from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.clustering.rules import (
    choose_escalated_hazard,
    choose_escalated_priority,
)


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
    is_duplicate: bool = False
    report_count: int = 1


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
    latest_image_path: str | None = None
    latest_description: str | None = None
    latest_ai_result: dict[str, Any] | None = None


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
        ai_result: dict[str, Any] | None = None,
        duplicate_radius_meters: float = 50.0,
        duplicate_window_hours: int = 24,
    ) -> CreatedReportRecord: ...

    def list_tickets(
        self,
        *,
        status: str | None = None,
        priority: str | None = None,
        limit: int = 100,
    ) -> list[TicketRecord]: ...

    def update_ticket(
        self,
        *,
        ticket_id: UUID,
        update_status: bool,
        status: str | None,
        update_priority: bool,
        priority: str | None,
    ) -> TicketRecord | None: ...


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
        ai_result: dict[str, Any] | None = None,
        duplicate_radius_meters: float = 50.0,
        duplicate_window_hours: int = 24,
    ) -> CreatedReportRecord:
        try:
            with self._connect() as conn:
                with conn.transaction():
                    existing_row = conn.execute(
                        """
                        SELECT id, hazard_type, priority, status
                        FROM public.tickets
                        WHERE status NOT IN ('restored', 'rejected')
                          AND created_at >= now() - make_interval(hours => %s)
                          AND ST_DWithin(
                                location,
                                ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                                %s
                              )
                        ORDER BY
                          ST_Distance(
                            location,
                            ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography
                          ) ASC,
                          created_at DESC
                        LIMIT 1
                        FOR UPDATE
                        """,
                        (
                            duplicate_window_hours,
                            longitude,
                            latitude,
                            duplicate_radius_meters,
                            longitude,
                            latitude,
                        ),
                    ).fetchone()

                    if existing_row is not None:
                        merged_priority = choose_escalated_priority(
                            existing_row["priority"],
                            priority,
                        )
                        merged_hazard = choose_escalated_hazard(
                            existing_priority=existing_row["priority"],
                            existing_hazard=existing_row["hazard_type"],
                            incoming_priority=priority,
                            incoming_hazard=hazard_type,
                        )
                        ticket_row = conn.execute(
                            """
                            UPDATE public.tickets
                            SET
                                priority = %s::text,
                                hazard_type = %s,
                                updated_at = now()
                            WHERE id = %s
                            RETURNING id, hazard_type, priority, status
                            """,
                            (merged_priority, merged_hazard, existing_row["id"]),
                        ).fetchone()
                        if ticket_row is None:
                            raise DatabaseError("Duplicate ticket update returned no row.")
                        is_duplicate = True
                    else:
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
                        is_duplicate = False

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
                            %s,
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
                            Jsonb(ai_result) if ai_result is not None else None,
                            source,
                        ),
                    ).fetchone()
                    if report_row is None:
                        raise DatabaseError("Report insert returned no row.")

                    if is_duplicate:
                        count_row = conn.execute(
                            """
                            SELECT COUNT(*)::int AS report_count
                            FROM public.reports
                            WHERE ticket_id = %s
                            """,
                            (ticket_row["id"],),
                        ).fetchone()
                        report_count = int(count_row["report_count"]) if count_row else 1
                    else:
                        report_count = 1

            return CreatedReportRecord(
                report_id=report_row["id"],
                ticket_id=ticket_row["id"],
                status=ticket_row["status"],
                hazard_type=ticket_row["hazard_type"],
                priority=ticket_row["priority"],
                image_url=report_row["image_url"],
                is_duplicate=is_duplicate,
                report_count=report_count,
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
                        COUNT(r.id)::int AS report_count,
                        latest.image_url AS latest_image_path,
                        latest.description AS latest_description,
                        latest.ai_result AS latest_ai_result
                    FROM public.tickets t
                    LEFT JOIN public.reports r ON r.ticket_id = t.id
                    LEFT JOIN LATERAL (
                        SELECT r_latest.image_url, r_latest.description, r_latest.ai_result
                        FROM public.reports r_latest
                        WHERE r_latest.ticket_id = t.id
                        ORDER BY r_latest.created_at DESC
                        LIMIT 1
                    ) latest ON true
                    WHERE (%s::text IS NULL OR t.status = %s::text)
                      AND (%s::text IS NULL OR t.priority = %s::text)
                    GROUP BY t.id, latest.image_url, latest.description, latest.ai_result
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
                latest_image_path=row["latest_image_path"],
                latest_description=row["latest_description"],
                latest_ai_result=row["latest_ai_result"],
            )
            for row in rows
        ]

    def update_ticket(
        self,
        *,
        ticket_id: UUID,
        update_status: bool,
        status: str | None,
        update_priority: bool,
        priority: str | None,
    ) -> TicketRecord | None:
        try:
            with self._connect() as conn:
                row = conn.execute(
                    """
                    WITH updated AS (
                        UPDATE public.tickets
                        SET
                            status = CASE WHEN %s THEN %s::text ELSE status END,
                            priority = CASE WHEN %s THEN %s::text ELSE priority END
                        WHERE id = %s
                        RETURNING
                            id,
                            feeder_id,
                            hazard_type,
                            priority,
                            status,
                            location,
                            created_at,
                            updated_at
                    )
                    SELECT
                        u.id,
                        u.feeder_id,
                        u.hazard_type,
                        u.priority,
                        u.status,
                        ST_Y(u.location::geometry) AS latitude,
                        ST_X(u.location::geometry) AS longitude,
                        u.created_at,
                        u.updated_at,
                        COUNT(r.id)::int AS report_count,
                        latest.image_url AS latest_image_path,
                        latest.description AS latest_description,
                        latest.ai_result AS latest_ai_result
                    FROM updated u
                    LEFT JOIN public.reports r ON r.ticket_id = u.id
                    LEFT JOIN LATERAL (
                        SELECT r_latest.image_url, r_latest.description, r_latest.ai_result
                        FROM public.reports r_latest
                        WHERE r_latest.ticket_id = u.id
                        ORDER BY r_latest.created_at DESC
                        LIMIT 1
                    ) latest ON true
                    GROUP BY
                        u.id,
                        u.feeder_id,
                        u.hazard_type,
                        u.priority,
                        u.status,
                        u.location,
                        u.created_at,
                        u.updated_at,
                        latest.image_url,
                        latest.description,
                        latest.ai_result
                    """,
                    (update_status, status, update_priority, priority, ticket_id),
                ).fetchone()
        except DatabaseError:
            raise
        except psycopg.Error as exc:
            raise DatabaseError("Failed to update ticket.") from exc

        if row is None:
            return None

        return TicketRecord(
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
            latest_image_path=row["latest_image_path"],
            latest_description=row["latest_description"],
            latest_ai_result=row["latest_ai_result"],
        )
