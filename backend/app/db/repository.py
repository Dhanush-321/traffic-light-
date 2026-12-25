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
    choose_merged_status,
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
    feeder_id: str | None = None
    is_duplicate: bool = False
    report_count: int = 1


@dataclass(frozen=True)
class ClusterCoordinateRecord:
    ticket_id: UUID
    latitude: float
    longitude: float


@dataclass(frozen=True)
class OutageClusterRecord:
    cluster_id: UUID | None
    feeder_id: str
    feeder_name: str
    section: str
    priority: str
    ticket_count: int
    window_start: datetime
    window_end: datetime
    center_latitude: float
    center_longitude: float
    ticket_ids: list[UUID]
    coordinates: list[ClusterCoordinateRecord]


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
    latest_source: str = "citizen"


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
        feeder_match_radius_meters: float = 50.0,
        cluster_min_lamps: int = 3,
        cluster_window_minutes: int = 30,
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
        cluster_min_lamps: int = 3,
        cluster_window_minutes: int = 30,
    ) -> TicketRecord | None: ...

    def list_active_clusters(
        self,
        *,
        min_lamps: int = 3,
        window_minutes: int = 30,
    ) -> list[OutageClusterRecord]: ...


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
        feeder_match_radius_meters: float = 50.0,
        cluster_min_lamps: int = 3,
        cluster_window_minutes: int = 30,
    ) -> CreatedReportRecord:
        try:
            with self._connect() as conn:
                with conn.transaction():
                    existing_row = conn.execute(
                        """
                        SELECT id, feeder_id, hazard_type, priority, status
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
                        merged_status = choose_merged_status(
                            existing_status=existing_row["status"],
                            incoming_status=status,
                            existing_priority=existing_row["priority"],
                            incoming_priority=priority,
                        )
                        ticket_row = conn.execute(
                            """
                            UPDATE public.tickets
                            SET
                                status = %s,
                                priority = %s::text,
                                hazard_type = %s,
                                updated_at = now()
                            WHERE id = %s
                            RETURNING id, feeder_id, hazard_type, priority, status
                            """,
                            (
                                merged_status,
                                merged_priority,
                                merged_hazard,
                                existing_row["id"],
                            ),
                        ).fetchone()
                        if ticket_row is None:
                            raise DatabaseError("Duplicate ticket update returned no row.")
                        is_duplicate = True
                    else:
                        pole_row = conn.execute(
                            """
                            SELECT feeder_id
                            FROM public.poles
                            WHERE ST_DWithin(
                                location,
                                ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                                %s
                            )
                            ORDER BY ST_Distance(
                                location,
                                ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography
                            ) ASC
                            LIMIT 1
                            """,
                            (
                                longitude,
                                latitude,
                                feeder_match_radius_meters,
                                longitude,
                                latitude,
                            ),
                        ).fetchone()
                        assigned_feeder_id = pole_row["feeder_id"] if pole_row else None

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
                                %s,
                                %s,
                                %s,
                                %s,
                                ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography
                            )
                            RETURNING id, feeder_id, hazard_type, priority, status
                            """,
                            (
                                assigned_feeder_id,
                                hazard_type,
                                priority,
                                status,
                                longitude,
                                latitude,
                            ),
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

                    if ticket_row["feeder_id"] is not None:
                        self._sync_feeder_cluster(
                            conn,
                            feeder_id=ticket_row["feeder_id"],
                            min_lamps=cluster_min_lamps,
                            window_minutes=cluster_window_minutes,
                        )

            return CreatedReportRecord(
                report_id=report_row["id"],
                ticket_id=ticket_row["id"],
                status=ticket_row["status"],
                hazard_type=ticket_row["hazard_type"],
                priority=ticket_row["priority"],
                image_url=report_row["image_url"],
                feeder_id=ticket_row["feeder_id"],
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
                        latest.ai_result AS latest_ai_result,
                        latest.source AS latest_source
                    FROM public.tickets t
                    LEFT JOIN public.reports r ON r.ticket_id = t.id
                    LEFT JOIN LATERAL (
                        SELECT r_latest.image_url, r_latest.description, r_latest.ai_result, r_latest.source
                        FROM public.reports r_latest
                        WHERE r_latest.ticket_id = t.id
                        ORDER BY r_latest.created_at DESC
                        LIMIT 1
                    ) latest ON true
                    WHERE (%s::text IS NULL OR t.status = %s::text)
                      AND (%s::text IS NULL OR t.priority = %s::text)
                    GROUP BY t.id, latest.image_url, latest.description, latest.ai_result, latest.source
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
                latest_source=row["latest_source"] or "citizen",
            )
            for row in rows
        ]

    def _sync_feeder_cluster(
        self,
        conn: psycopg.Connection[dict],
        *,
        feeder_id: str,
        min_lamps: int,
        window_minutes: int,
    ) -> None:
        lamp_rows = conn.execute(
            """
            SELECT id
            FROM public.tickets
            WHERE feeder_id = %s
              AND hazard_type = 'lamp_out'
              AND status NOT IN ('restored', 'rejected')
              AND created_at >= now() - make_interval(mins => %s)
            ORDER BY created_at ASC
            """,
            (feeder_id, window_minutes),
        ).fetchall()

        if len(lamp_rows) >= min_lamps:
            cluster_row = conn.execute(
                """
                SELECT id
                FROM public.clusters
                WHERE feeder_id = %s AND active = true
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (feeder_id,),
            ).fetchone()
            if cluster_row is None:
                cluster_row = conn.execute(
                    """
                    INSERT INTO public.clusters (feeder_id, active)
                    VALUES (%s, true)
                    RETURNING id
                    """,
                    (feeder_id,),
                ).fetchone()
            if cluster_row is not None:
                for lamp_row in lamp_rows:
                    conn.execute(
                        """
                        INSERT INTO public.cluster_tickets (cluster_id, ticket_id)
                        VALUES (%s, %s)
                        ON CONFLICT DO NOTHING
                        """,
                        (cluster_row["id"], lamp_row["id"]),
                    )
        else:
            conn.execute(
                """
                UPDATE public.clusters
                SET active = false
                WHERE feeder_id = %s AND active = true
                """,
                (feeder_id,),
            )

    def update_ticket(
        self,
        *,
        ticket_id: UUID,
        update_status: bool,
        status: str | None,
        update_priority: bool,
        priority: str | None,
        cluster_min_lamps: int = 3,
        cluster_window_minutes: int = 30,
    ) -> TicketRecord | None:
        try:
            with self._connect() as conn:
                with conn.transaction():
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
                            latest.ai_result AS latest_ai_result,
                            latest.source AS latest_source
                        FROM updated u
                        LEFT JOIN public.reports r ON r.ticket_id = u.id
                        LEFT JOIN LATERAL (
                            SELECT r_latest.image_url, r_latest.description, r_latest.ai_result, r_latest.source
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
                            latest.ai_result,
                            latest.source
                        """,
                        (update_status, status, update_priority, priority, ticket_id),
                    ).fetchone()

                    if row is not None and row["feeder_id"] is not None:
                        self._sync_feeder_cluster(
                            conn,
                            feeder_id=row["feeder_id"],
                            min_lamps=cluster_min_lamps,
                            window_minutes=cluster_window_minutes,
                        )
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
            latest_source=row["latest_source"] or "citizen",
        )

    def list_active_clusters(
        self,
        *,
        min_lamps: int = 3,
        window_minutes: int = 30,
    ) -> list[OutageClusterRecord]:
        try:
            with self._connect() as conn:
                rows = conn.execute(
                    """
                    SELECT
                        t.id AS ticket_id,
                        t.feeder_id,
                        f.name AS feeder_name,
                        f.section AS section,
                        ST_Y(t.location::geometry) AS latitude,
                        ST_X(t.location::geometry) AS longitude,
                        t.created_at,
                        active_cluster.id AS cluster_id
                    FROM public.tickets t
                    INNER JOIN public.feeders f ON f.id = t.feeder_id
                    LEFT JOIN LATERAL (
                        SELECT c.id
                        FROM public.clusters c
                        WHERE c.feeder_id = t.feeder_id AND c.active = true
                        ORDER BY c.created_at DESC
                        LIMIT 1
                    ) active_cluster ON true
                    WHERE t.feeder_id IS NOT NULL
                      AND t.hazard_type = 'lamp_out'
                      AND t.status NOT IN ('restored', 'rejected')
                      AND t.created_at >= now() - make_interval(mins => %s)
                    ORDER BY t.feeder_id ASC, t.created_at ASC
                    """,
                    (window_minutes,),
                ).fetchall()
        except DatabaseError:
            raise
        except psycopg.Error as exc:
            raise DatabaseError("Failed to query outage clusters.") from exc

        grouped: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            grouped.setdefault(row["feeder_id"], []).append(row)

        clusters: list[OutageClusterRecord] = []
        for feeder_id, group_rows in grouped.items():
            if len(group_rows) < min_lamps:
                continue
            latitudes = [float(r["latitude"]) for r in group_rows]
            longitudes = [float(r["longitude"]) for r in group_rows]
            timestamps = [r["created_at"] for r in group_rows]
            clusters.append(
                OutageClusterRecord(
                    cluster_id=group_rows[0]["cluster_id"],
                    feeder_id=feeder_id,
                    feeder_name=group_rows[0]["feeder_name"],
                    section=group_rows[0]["section"],
                    priority="P2",
                    ticket_count=len(group_rows),
                    window_start=min(timestamps),
                    window_end=max(timestamps),
                    center_latitude=sum(latitudes) / len(latitudes),
                    center_longitude=sum(longitudes) / len(longitudes),
                    ticket_ids=[r["ticket_id"] for r in group_rows],
                    coordinates=[
                        ClusterCoordinateRecord(
                            ticket_id=r["ticket_id"],
                            latitude=float(r["latitude"]),
                            longitude=float(r["longitude"]),
                        )
                        for r in group_rows
                    ],
                )
            )
        clusters.sort(key=lambda c: c.window_end, reverse=True)
        return clusters
