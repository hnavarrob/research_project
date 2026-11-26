"""Persistencia SQLite para la telemetría cognitiva del diseño experimental A/B.

Tres tablas principales con migración automática (`ALTER TABLE` condicional):
  - sessions: una fila por sesión experimental (`session_id`, `participant_id`,
    `participant_profile`, `procurement_experience`, `condition`, `model_name`,
    `started_at`, `completed_at`, `completed`, `total_active_writing_time_s`, `total_user_tokens`).
  - events: una fila por evento medible (`draft_writing_time_s`, `dwell_time_s`,
    `total_active_writing_time_s`, `token_count`, `total_user_tokens`, `ttr`, `mtld`,
    `eval_fallback_used`).
  - nasa_tlx: respuestas del cuestionario NASA-TLX con corrección de polaridad
    en la subescala Performance según Hart & Staveland (1988):
    `performance_raw` (0 = Muy bajo/Pobre, 100 = Excelente),
    `performance_workload = 100 - performance_raw`, y promedio global
    `rtlx = (mental_demand + physical_demand + temporal_demand + performance_workload + effort + frustration) / 6`.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "telemetry.db"
MTLD_MIN_TOKENS = 50
_STORAGE_WORD_RE = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]+", re.UNICODE)


def _tokenize_for_mtld(texto: str) -> list[str]:
    if not texto or not texto.strip():
        return []
    tokens = [m.group(0).lower() for m in _STORAGE_WORD_RE.finditer(texto)]
    if not tokens:
        tokens = [w.lower() for w in texto.split() if w.strip()]
    return tokens


def _mtld_pass(tokens: list[str], threshold: float = 0.72) -> float:
    n = len(tokens)
    if n == 0:
        return 0.0
    factors = 0.0
    types: set[str] = set()
    count = 0
    for tok in tokens:
        count += 1
        types.add(tok)
        if (len(types) / count) <= threshold:
            factors += 1.0
            types = set()
            count = 0
    if count > 0:
        curr_ttr = len(types) / count
        if curr_ttr < 1.0:
            factors += (1.0 - curr_ttr) / (1.0 - threshold)
    if factors <= 1e-9:
        return float(n)
    return float(n) / factors


def compute_bidirectional_mtld_min50(
    texto: str,
    threshold: float = 0.72,
    min_tokens: int = MTLD_MIN_TOKENS,
) -> float | None:
    """Calcula MTLD bidireccional (0.72) solo si `len(tokens) >= min_tokens` (50); de lo contrario retorna `None`."""
    tokens = _tokenize_for_mtld(texto)
    if len(tokens) < min_tokens:
        return None
    fwd = _mtld_pass(tokens, threshold=threshold)
    bwd = _mtld_pass(list(reversed(tokens)), threshold=threshold)
    return round((fwd + bwd) / 2.0, 2)


class _ResilientConnection:
    """Envoltorio sobre `sqlite3.Connection` que detecta cambios de inodo y reconecta automáticamente
    si otro proceso archivó, movió o recreó `telemetry.db` (`SQLITE_READONLY_DBMOVED`).
    """

    def __init__(self, owner: "TelemetryDB"):
        self._owner = owner

    def execute(self, sql: str, parameters: tuple | list = ()):
        conn = self._owner._ensure_live_raw_conn()
        try:
            return conn.execute(sql, parameters)
        except sqlite3.OperationalError as e:
            msg = str(e).lower()
            if "readonly" in msg or "moved" in msg:
                logger.warning(
                    "SQLite detectó conexión obsoleta/readonly (%s); reconectando a '%s'.",
                    e,
                    self._owner.db_path,
                )
                conn = self._owner._reconnect()
                return conn.execute(sql, parameters)
            raise

    def executescript(self, sql_script: str):
        conn = self._owner._ensure_live_raw_conn()
        try:
            return conn.executescript(sql_script)
        except sqlite3.OperationalError as e:
            msg = str(e).lower()
            if "readonly" in msg or "moved" in msg:
                conn = self._owner._reconnect()
                return conn.executescript(sql_script)
            raise

    def cursor(self, *args, **kwargs):
        conn = self._owner._ensure_live_raw_conn()
        return conn.cursor(*args, **kwargs)

    def executemany(self, sql: str, seq_of_parameters):
        conn = self._owner._ensure_live_raw_conn()
        try:
            return conn.executemany(sql, seq_of_parameters)
        except sqlite3.OperationalError as e:
            msg = str(e).lower()
            if "readonly" in msg or "moved" in msg:
                conn = self._owner._reconnect()
                return conn.executemany(sql, seq_of_parameters)
            raise

    def commit(self) -> None:
        conn = self._owner._ensure_live_raw_conn()
        conn.commit()

    def rollback(self) -> None:
        conn = self._owner._ensure_live_raw_conn()
        conn.rollback()

    def backup(self, target: sqlite3.Connection) -> None:
        conn = self._owner._ensure_live_raw_conn()
        conn.backup(target)

    def close(self) -> None:
        self._owner.close()

    def __getattr__(self, name: str):
        conn = self._owner._ensure_live_raw_conn()
        return getattr(conn, name)


class TelemetryDB:
    """Conexión y operaciones sobre la base de datos de telemetría."""

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH):
        self.db_path = Path(db_path).resolve()
        self._conn: sqlite3.Connection | None = None
        self._conn_inode: int | None = None
        self._proxy = _ResilientConnection(self)
        self._in_schema_init = False
        self._ensure_tables()

    def _open_raw_conn(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        if self.db_path.exists() and not os.access(self.db_path, os.W_OK):
            try:
                os.chmod(self.db_path, 0o664)
            except OSError:
                pass
        conn = sqlite3.connect(str(self.db_path), timeout=10.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA busy_timeout = 5000")
            conn.execute("PRAGMA journal_mode = WAL")
        except sqlite3.OperationalError:
            pass
        self._conn = conn
        self._conn_inode = self.db_path.stat().st_ino if self.db_path.exists() else None
        return conn

    def _reconnect(self) -> sqlite3.Connection:
        self.close()
        conn = self._open_raw_conn()
        if not self._in_schema_init:
            self._ensure_tables()
        return self._conn or conn

    def _ensure_live_raw_conn(self) -> sqlite3.Connection:
        current_inode = self.db_path.stat().st_ino if self.db_path.exists() else None
        if self._conn is None:
            return self._reconnect()
        if not self._in_schema_init and (current_inode is None or self._conn_inode != current_inode):
            logger.info(
                "Cambio de archivo detectado en '%s' (inodo %s -> %s); reabriendo conexión SQLite.",
                self.db_path,
                self._conn_inode,
                current_inode,
            )
            return self._reconnect()
        return self._conn

    def _get_conn(self) -> _ResilientConnection:
        self._ensure_live_raw_conn()
        return self._proxy

    def _ensure_tables(self) -> None:
        """Crea las tablas si no existen y ejecuta migraciones seguras no destructivas."""
        self._in_schema_init = True
        try:
            conn = self._conn if self._conn is not None else self._open_raw_conn()
            self._init_schema_on_conn(conn)
            conn.commit()
            self._conn_inode = self.db_path.stat().st_ino if self.db_path.exists() else None
            logger.info("Telemetry DB inicializada en '%s'.", self.db_path)
        finally:
            self._in_schema_init = False

    def _init_schema_on_conn(self, conn: sqlite3.Connection) -> None:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id                          TEXT PRIMARY KEY,
                session_id                  TEXT,
                participant_id              TEXT,
                participant_profile         TEXT,
                procurement_experience      TEXT,
                condition                   TEXT,
                model_name                  TEXT,
                started_at                  TEXT,
                completed_at                TEXT,
                completed                   INTEGER DEFAULT 0,
                total_active_writing_time_s REAL DEFAULT 0.0,
                total_user_tokens           INTEGER DEFAULT 0,
                modalidad                   TEXT,
                objeto                      TEXT,
                presupuesto                 REAL,
                inicio                      TEXT NOT NULL,
                fin                         TEXT,
                completada                  INTEGER DEFAULT 0,
                secciones_completadas       INTEGER DEFAULT 0,
                total_secciones             INTEGER DEFAULT 4,
                tlx_completed               INTEGER DEFAULT 0,
                perfil_participante         TEXT,
                experiencia_anos            TEXT,
                consentimiento_informado    INTEGER DEFAULT 1,
                caso_piloto                 TEXT,
                modelo_llm                  TEXT
            );

            CREATE TABLE IF NOT EXISTS events (
                id                          INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id                  TEXT NOT NULL,
                seccion                     TEXT NOT NULL,
                fase                        TEXT NOT NULL,
                agente                      TEXT,
                tipo_evento                 TEXT NOT NULL,
                timestamp                   TEXT NOT NULL,
                valor_numerico              REAL,
                valor_texto                 TEXT,
                condition                   TEXT,
                draft_writing_time_s        REAL,
                dwell_time_s                REAL,
                total_active_writing_time_s REAL,
                token_count                 INTEGER,
                total_user_tokens           INTEGER,
                ttr                         REAL,
                mtld                        REAL,
                eval_fallback_used          INTEGER DEFAULT 0,
                FOREIGN KEY (session_id) REFERENCES sessions(id)
            );

            CREATE TABLE IF NOT EXISTS nasa_tlx (
                session_id           TEXT PRIMARY KEY,
                mental_demand        REAL,
                physical_demand      REAL,
                temporal_demand      REAL,
                performance_raw      REAL,
                performance_workload REAL,
                effort               REAL,
                frustration          REAL,
                rtlx                 REAL,
                mental               REAL,
                fisica               REAL,
                temporal             REAL,
                rendimiento          REAL,
                esfuerzo             REAL,
                frustracion          REAL,
                submitted_at         TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_events_session
                ON events(session_id);
            CREATE INDEX IF NOT EXISTS idx_events_tipo
                ON events(tipo_evento);
            """
        )

        # ------------------------------------------------------------------
        # Migraciones seguras (ALTER TABLE condicional) para `sessions`
        # ------------------------------------------------------------------
        session_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(sessions)").fetchall()
        }
        session_migrations = [
            ("session_id", "TEXT"),
            ("participant_id", "TEXT"),
            ("participant_profile", "TEXT"),
            ("procurement_experience", "TEXT"),
            ("condition", "TEXT"),
            ("model_name", "TEXT"),
            ("started_at", "TEXT"),
            ("completed_at", "TEXT"),
            ("completed", "INTEGER DEFAULT 0"),
            ("total_active_writing_time_s", "REAL DEFAULT 0.0"),
            ("total_user_tokens", "INTEGER DEFAULT 0"),
            ("tlx_completed", "INTEGER DEFAULT 0"),
            ("perfil_participante", "TEXT"),
            ("experiencia_anos", "TEXT"),
            ("consentimiento_informado", "INTEGER DEFAULT 1"),
            ("caso_piloto", "TEXT"),
            ("modelo_llm", "TEXT"),
        ]
        for col_name, col_def in session_migrations:
            if col_name not in session_cols:
                conn.execute(f"ALTER TABLE sessions ADD COLUMN {col_name} {col_def}")

        # Sincronizar columnas nuevas con valores legacy cuando estén vacías
        conn.execute("UPDATE sessions SET session_id = id WHERE session_id IS NULL")
        conn.execute("UPDATE sessions SET tlx_completed = 0 WHERE tlx_completed IS NULL")
        conn.execute(
            "UPDATE sessions SET participant_profile = perfil_participante "
            "WHERE participant_profile IS NULL AND perfil_participante IS NOT NULL"
        )
        conn.execute(
            "UPDATE sessions SET procurement_experience = experiencia_anos "
            "WHERE procurement_experience IS NULL AND experiencia_anos IS NOT NULL"
        )
        conn.execute(
            "UPDATE sessions SET model_name = COALESCE(modelo_llm, 'llama3.1:8b') "
            "WHERE model_name IS NULL"
        )
        conn.execute(
            "UPDATE sessions SET started_at = inicio "
            "WHERE started_at IS NULL AND inicio IS NOT NULL"
        )
        conn.execute(
            "UPDATE sessions SET completed_at = fin "
            "WHERE completed_at IS NULL AND fin IS NOT NULL"
        )
        conn.execute(
            "UPDATE sessions SET completed = COALESCE(completada, 0) "
            "WHERE completed IS NULL"
        )

        # ------------------------------------------------------------------
        # Migraciones seguras (ALTER TABLE condicional) para `events`
        # ------------------------------------------------------------------
        event_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(events)").fetchall()
        }
        event_migrations = [
            ("condition", "TEXT"),
            ("draft_writing_time_s", "REAL"),
            ("dwell_time_s", "REAL"),
            ("total_active_writing_time_s", "REAL"),
            ("token_count", "INTEGER"),
            ("total_user_tokens", "INTEGER"),
            ("ttr", "REAL"),
            ("mtld", "REAL"),
            ("eval_fallback_used", "INTEGER DEFAULT 0"),
        ]
        for col_name, col_def in event_migrations:
            if col_name not in event_cols:
                conn.execute(f"ALTER TABLE events ADD COLUMN {col_name} {col_def}")

        # ------------------------------------------------------------------
        # Migraciones seguras (ALTER TABLE condicional) para `nasa_tlx`
        # ------------------------------------------------------------------
        tlx_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(nasa_tlx)").fetchall()
        }
        tlx_migrations = [
            ("mental_demand", "REAL"),
            ("physical_demand", "REAL"),
            ("temporal_demand", "REAL"),
            ("performance_raw", "REAL"),
            ("performance_workload", "REAL"),
            ("effort", "REAL"),
            ("frustration", "REAL"),
            ("rtlx", "REAL"),
        ]
        for col_name, col_def in tlx_migrations:
            if col_name not in tlx_cols:
                conn.execute(f"ALTER TABLE nasa_tlx ADD COLUMN {col_name} {col_def}")

        # Rellenar columnas canónicas de NASA-TLX en registros históricos si existieran
        conn.execute(
            """
            UPDATE nasa_tlx
            SET mental_demand = COALESCE(mental_demand, mental),
                physical_demand = COALESCE(physical_demand, fisica),
                temporal_demand = COALESCE(temporal_demand, temporal),
                performance_raw = COALESCE(performance_raw, rendimiento),
                performance_workload = COALESCE(performance_workload, 100.0 - COALESCE(performance_raw, rendimiento, 0.0)),
                effort = COALESCE(effort, esfuerzo),
                frustration = COALESCE(frustration, frustracion),
                rtlx = COALESCE(
                    rtlx,
                    ROUND(
                        (
                            COALESCE(mental_demand, mental, 0.0)
                            + COALESCE(physical_demand, fisica, 0.0)
                            + COALESCE(temporal_demand, temporal, 0.0)
                            + (100.0 - COALESCE(performance_raw, rendimiento, 0.0))
                            + COALESCE(effort, esfuerzo, 0.0)
                            + COALESCE(frustration, frustracion, 0.0)
                        ) / 6.0,
                        2
                    )
                )
            WHERE mental_demand IS NULL OR rtlx IS NULL
            """
        )

    # ------------------------------------------------------------------
    # Inserción y actualización de Sesiones
    # ------------------------------------------------------------------
    def insert_session(
        self,
        session_id: str,
        modalidad: str,
        objeto: str,
        presupuesto: float,
        inicio: str,
        total_secciones: int = 4,
        condition: str | None = None,
        participant_id: str | None = None,
        participant_profile: str | None = None,
        procurement_experience: str | None = None,
        model_name: str | None = None,
        started_at: str | None = None,
        perfil_participante: str | None = None,
        experiencia_anos: str | None = None,
        consentimiento_informado: bool = True,
        caso_piloto: str | None = None,
        modelo_llm: str | None = None,
    ) -> None:
        conn = self._get_conn()
        eff_profile = participant_profile or perfil_participante or "Otro"
        eff_exp = procurement_experience or experiencia_anos or "1 a 3 años"
        eff_model = model_name or modelo_llm or "llama3.1:8b"
        eff_start = started_at or inicio
        eff_pid = (participant_id or "").strip() or f"P_{session_id[:4].upper()}"

        conn.execute(
            """INSERT OR IGNORE INTO sessions
               (id, session_id, participant_id, participant_profile, procurement_experience,
                condition, model_name, started_at, completed_at, completed,
                total_active_writing_time_s, total_user_tokens,
                modalidad, objeto, presupuesto, inicio, total_secciones,
                tlx_completed, perfil_participante, experiencia_anos,
                consentimiento_informado, caso_piloto, modelo_llm)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, 0, 0.0, 0, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)""",
            (
                session_id,
                session_id,
                eff_pid,
                eff_profile,
                eff_exp,
                condition,
                eff_model,
                eff_start,
                modalidad,
                objeto,
                presupuesto,
                eff_start,
                total_secciones,
                eff_profile,
                eff_exp,
                int(bool(consentimiento_informado)),
                caso_piloto,
                eff_model,
            ),
        )
        conn.commit()

    def update_session_end(
        self,
        session_id: str,
        fin: str,
        completada: bool,
        secciones_completadas: int,
    ) -> None:
        conn = self._get_conn()
        self.recompute_session_totals(session_id)
        conn.execute(
            """UPDATE sessions
               SET fin=?, completed_at=?, completada=?, completed=?, secciones_completadas=?
               WHERE id=? OR session_id=?""",
            (
                fin,
                fin,
                int(bool(completada)),
                int(bool(completada)),
                secciones_completadas,
                session_id,
                session_id,
            ),
        )
        conn.commit()

    # ------------------------------------------------------------------
    # Inserción de Eventos y Agregación por Sección / Sesión
    # ------------------------------------------------------------------
    def insert_event(
        self,
        session_id: str,
        seccion: str,
        fase: str,
        agente: str | None,
        tipo_evento: str,
        timestamp: str,
        valor_numerico: float | None = None,
        valor_texto: str | None = None,
        condition: str | None = None,
        draft_writing_time_s: float | None = None,
        dwell_time_s: float | None = None,
        total_active_writing_time_s: float | None = None,
        token_count: int | None = None,
        total_user_tokens: int | None = None,
        ttr: float | None = None,
        mtld: float | None = None,
        eval_fallback_used: int | bool | None = None,
    ) -> None:
        conn = self._get_conn()
        fb_int = int(bool(eval_fallback_used)) if eval_fallback_used is not None else 0
        # Regla metodológica MTLD: guardar NULL en SQLite cuando token_count < 50
        eff_mtld = (
            None
            if (token_count is not None and int(token_count) < MTLD_MIN_TOKENS)
            else mtld
        )
        eff_val_num = (
            None
            if (tipo_evento == "diversidad_mtld" and eff_mtld is None)
            else valor_numerico
        )
        conn.execute(
            """INSERT INTO events
               (session_id, seccion, fase, agente, tipo_evento, timestamp,
                valor_numerico, valor_texto, condition,
                draft_writing_time_s, dwell_time_s, total_active_writing_time_s,
                token_count, total_user_tokens, ttr, mtld, eval_fallback_used)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                session_id,
                seccion,
                fase,
                agente,
                tipo_evento,
                timestamp,
                eff_val_num,
                valor_texto,
                condition,
                draft_writing_time_s,
                dwell_time_s,
                total_active_writing_time_s,
                token_count,
                total_user_tokens,
                ttr,
                eff_mtld,
                fb_int,
            ),
        )
        conn.commit()

    def get_section_aggregates(self, session_id: str, seccion: str) -> dict[str, float | int]:
        """Calcula para `(session_id, seccion)`:
          - `draft_writing_time_s`: suma de tiempos de redacción inicial del borrador en la sección.
          - `dwell_time_sum_s`: suma de dwell times de defensas en la sección (0 en Condición A).
          - `total_active_writing_time_s`: `draft_writing_time_s + dwell_time_sum_s`.
          - `total_user_tokens`: suma de tokens escritos por el usuario (borrador + defensas) en la sección.
        """
        conn = self._get_conn()
        row_draft = conn.execute(
            """
            SELECT COALESCE(SUM(COALESCE(draft_writing_time_s, valor_numerico, 0.0)), 0.0) AS draft_s
            FROM events
            WHERE session_id = ? AND seccion = ? AND tipo_evento = 'draft_writing_time_s'
            """,
            (session_id, seccion),
        ).fetchone()
        draft_s = float(row_draft["draft_s"] or 0.0) if row_draft else 0.0

        row_dwell = conn.execute(
            """
            SELECT COALESCE(SUM(COALESCE(dwell_time_s, valor_numerico, 0.0)), 0.0) AS dwell_s
            FROM events
            WHERE session_id = ? AND seccion = ? AND tipo_evento = 'dwell_time_seconds'
            """,
            (session_id, seccion),
        ).fetchone()
        dwell_s = float(row_dwell["dwell_s"] or 0.0) if row_dwell else 0.0

        row_tokens = conn.execute(
            """
            SELECT COALESCE(SUM(COALESCE(token_count, CAST(valor_numerico AS INTEGER), 0)), 0) AS total_toks
            FROM events
            WHERE session_id = ? AND seccion = ?
              AND tipo_evento IN ('palabras_borrador', 'palabras_defensa', 'metricas_lexicas_borrador', 'metricas_lexicas_defensa')
              AND tipo_evento IN ('palabras_borrador', 'palabras_defensa')
            """,
            (session_id, seccion),
        ).fetchone()
        total_toks = int(row_tokens["total_toks"] or 0) if row_tokens else 0

        total_active_s = round(draft_s + dwell_s, 2)
        return {
            "draft_writing_time_s": round(draft_s, 2),
            "dwell_time_sum_s": round(dwell_s, 2),
            "total_active_writing_time_s": total_active_s,
            "total_user_tokens": total_toks,
        }

    def sync_section_and_session_aggregates(self, session_id: str, seccion: str) -> dict[str, float | int]:
        """Actualiza `total_active_writing_time_s` y `total_user_tokens` en los eventos de la sección
        y sincroniza los acumulados globales de la sesión en la tabla `sessions`.
        """
        conn = self._get_conn()
        agg = self.get_section_aggregates(session_id, seccion)
        conn.execute(
            """
            UPDATE events
            SET draft_writing_time_s = COALESCE(draft_writing_time_s, ?),
                total_active_writing_time_s = ?,
                total_user_tokens = ?
            WHERE session_id = ? AND seccion = ?
            """,
            (
                agg["draft_writing_time_s"],
                agg["total_active_writing_time_s"],
                agg["total_user_tokens"],
                session_id,
                seccion,
            ),
        )
        conn.commit()
        self.recompute_session_totals(session_id)
        return agg

    def recompute_session_totals(self, session_id: str) -> dict[str, float | int]:
        """Recalcula el tiempo activo total de escritura y el total de tokens del usuario en la sesión."""
        conn = self._get_conn()
        row_t = conn.execute(
            """
            SELECT COALESCE(SUM(COALESCE(valor_numerico, 0.0)), 0.0) AS total_time
            FROM events
            WHERE session_id = ? AND tipo_evento IN ('draft_writing_time_s', 'dwell_time_seconds')
            """,
            (session_id,),
        ).fetchone()
        total_time = round(float(row_t["total_time"] or 0.0), 2) if row_t else 0.0

        row_tok = conn.execute(
            """
            SELECT COALESCE(SUM(COALESCE(token_count, CAST(valor_numerico AS INTEGER), 0)), 0) AS total_toks
            FROM events
            WHERE session_id = ? AND tipo_evento IN ('palabras_borrador', 'palabras_defensa')
            """,
            (session_id,),
        ).fetchone()
        total_toks = int(row_tok["total_toks"] or 0) if row_tok else 0

        conn.execute(
            """
            UPDATE sessions
            SET total_active_writing_time_s = ?,
                total_user_tokens = ?
            WHERE id = ? OR session_id = ?
            """,
            (total_time, total_toks, session_id, session_id),
        )
        conn.commit()
        return {
            "total_active_writing_time_s": total_time,
            "total_user_tokens": total_toks,
        }

    # ------------------------------------------------------------------
    # NASA-TLX con corrección crítica de polaridad en Performance (Hart & Staveland, 1988)
    # ------------------------------------------------------------------
    def insert_nasa_tlx(
        self,
        session_id: str,
        mental: float,
        fisica: float,
        temporal: float,
        rendimiento: float,
        esfuerzo: float,
        frustracion: float,
        submitted_at: str,
    ) -> dict[str, float]:
        """Inserta o actualiza respuestas NASA-TLX aplicando la inversión de polaridad de Performance:

        Convención documentada (Hart & Staveland, 1988):
          - En la UI, el slider de Rendimiento (`performance_raw`) va de:
            `0 = Muy bajo / Pobre` a `100 = Excelente`.
          - En NASA-TLX, un desempeño excelente equivale a menor carga cognitiva (0) y un desempeño
            pobre equivale a mayor carga (100). Por tanto:
            `performance_workload = 100.0 - performance_raw`.
          - El índice global Raw TLX (`rtlx`) se calcula promediando las 6 subescalas de carga:
            `rtlx = (mental_demand + physical_demand + temporal_demand + performance_workload + effort + frustration) / 6.0`.
        """
        mental_d = float(mental)
        physical_d = float(fisica)
        temporal_d = float(temporal)
        perf_raw = float(rendimiento)
        perf_workload = round(100.0 - perf_raw, 2)
        effort_d = float(esfuerzo)
        frustration_d = float(frustracion)
        rtlx_val = round(
            (mental_d + physical_d + temporal_d + perf_workload + effort_d + frustration_d) / 6.0,
            2,
        )

        self.recompute_session_totals(session_id)
        conn = self._get_conn()
        conn.execute(
            """INSERT OR REPLACE INTO nasa_tlx
               (session_id,
                mental_demand, physical_demand, temporal_demand,
                performance_raw, performance_workload, effort, frustration, rtlx,
                mental, fisica, temporal, rendimiento, esfuerzo, frustracion,
                submitted_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                session_id,
                mental_d,
                physical_d,
                temporal_d,
                perf_raw,
                perf_workload,
                effort_d,
                frustration_d,
                rtlx_val,
                mental_d,
                physical_d,
                temporal_d,
                perf_raw,
                effort_d,
                frustration_d,
                submitted_at,
            ),
        )
        conn.execute(
            """UPDATE sessions
               SET tlx_completed = 1,
                   completed = 1,
                   completada = 1,
                   completed_at = COALESCE(completed_at, ?),
                   fin = COALESCE(fin, ?)
               WHERE id = ? OR session_id = ?""",
            (submitted_at, submitted_at, session_id, session_id),
        )
        conn.commit()
        return {
            "mental_demand": mental_d,
            "physical_demand": physical_d,
            "temporal_demand": temporal_d,
            "performance_raw": perf_raw,
            "performance_workload": perf_workload,
            "effort": effort_d,
            "frustration": frustration_d,
            "rtlx": rtlx_val,
        }

    # ------------------------------------------------------------------
    # Queries para el dashboard y exportación CSV
    # ------------------------------------------------------------------
    def get_all_sessions(self) -> list[dict]:
        conn = self._get_conn()
        rows = conn.execute(
            "SELECT * FROM sessions ORDER BY COALESCE(started_at, inicio) DESC"
        ).fetchall()
        return [dict(r) for r in rows]

    def get_events_for_session(self, session_id: str) -> list[dict]:
        conn = self._get_conn()
        rows = conn.execute(
            "SELECT * FROM events WHERE session_id=? ORDER BY timestamp, id",
            (session_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_dwell_times(self) -> list[dict]:
        """Retorna todos los eventos de tipo dwell_time_seconds."""
        conn = self._get_conn()
        rows = conn.execute(
            """SELECT e.*, s.modalidad, s.objeto, s.participant_id, s.participant_profile
               FROM events e JOIN sessions s ON e.session_id = s.id
               WHERE e.tipo_evento = 'dwell_time_seconds'
               ORDER BY e.timestamp""",
        ).fetchall()
        return [dict(r) for r in rows]

    def get_writing_time_comparison_by_condition(self) -> list[dict]:
        """Retorna promedios por condición experimental (A vs B) SIN sesgo de fan-out y con métricas léxicas
        metodológicamente desagregadas:
          - `avg_draft_ttr`: TTR promedio exclusivamente sobre `palabras_borrador`.
          - `avg_draft_mtld`: MTLD (0.72) promedio exclusivamente sobre borradores con `token_count >= 50`.
          - `avg_defense_ttr`: TTR promedio exclusivamente sobre `palabras_defensa` (`None` en Condición A).
          - `avg_session_consolidated_mtld`: MTLD (0.72) calculado por sesión sobre la concatenación cronológica
            de todos los borradores y defensas del participante (`N >= 50`) y promediado por condición.
        """
        conn = self._get_conn()
        rows = conn.execute(
            """
            WITH s_agg AS (
                SELECT
                    COALESCE(condition, 'Sin condición') AS condition,
                    COUNT(*) AS sesiones,
                    ROUND(AVG(COALESCE(total_active_writing_time_s, 0.0)), 2) AS avg_session_active_writing_time_s,
                    ROUND(AVG(COALESCE(total_user_tokens, 0)), 1) AS avg_session_user_tokens
                FROM sessions
                GROUP BY COALESCE(condition, 'Sin condición')
            ),
            e_agg AS (
                SELECT
                    COALESCE(s.condition, e.condition, 'Sin condición') AS condition,
                    ROUND(AVG(CASE WHEN e.tipo_evento = 'palabras_borrador' THEN e.ttr END), 4) AS avg_draft_ttr,
                    ROUND(
                        AVG(
                            CASE
                                WHEN e.tipo_evento = 'palabras_borrador'
                                 AND COALESCE(e.token_count, CAST(e.valor_numerico AS INTEGER), 0) >= 50
                                THEN e.mtld
                            END
                        ),
                        2
                    ) AS avg_draft_mtld,
                    ROUND(AVG(CASE WHEN e.tipo_evento = 'palabras_defensa' THEN e.ttr END), 4) AS avg_defense_ttr,
                    SUM(CASE WHEN e.tipo_evento = 'evaluacion_resultado' AND COALESCE(e.eval_fallback_used, 0) = 1 THEN 1 ELSE 0 END) AS total_eval_fallbacks,
                    SUM(CASE WHEN e.tipo_evento = 'tutor_activado' THEN 1 ELSE 0 END) AS total_tutor_activations
                FROM events e
                LEFT JOIN sessions s ON e.session_id = s.id
                GROUP BY COALESCE(s.condition, e.condition, 'Sin condición')
            )
            SELECT
                s_agg.condition,
                s_agg.sesiones,
                s_agg.avg_session_active_writing_time_s,
                s_agg.avg_session_user_tokens,
                e_agg.avg_draft_ttr,
                e_agg.avg_draft_mtld,
                e_agg.avg_defense_ttr,
                COALESCE(e_agg.total_eval_fallbacks, 0) AS total_eval_fallbacks,
                COALESCE(e_agg.total_tutor_activations, 0) AS total_tutor_activations
            FROM s_agg
            LEFT JOIN e_agg ON s_agg.condition = e_agg.condition
            ORDER BY s_agg.condition
            """
        ).fetchall()

        # Calcular `MTLD Consolidado Sesión (0.72)` concatenando en orden cronológico todo el texto del participante
        session_cond_rows = conn.execute(
            "SELECT id AS session_id, COALESCE(condition, 'Sin condición') AS condition FROM sessions"
        ).fetchall()
        sid_to_cond = {r["session_id"]: r["condition"] for r in session_cond_rows}

        text_rows = conn.execute(
            """
            SELECT session_id, valor_texto
            FROM events
            WHERE tipo_evento IN ('palabras_borrador', 'palabras_defensa')
              AND valor_texto IS NOT NULL
              AND TRIM(valor_texto) != ''
            ORDER BY timestamp ASC, id ASC
            """
        ).fetchall()
        texts_by_session: dict[str, list[str]] = {}
        for tr in text_rows:
            texts_by_session.setdefault(tr["session_id"], []).append(str(tr["valor_texto"]).strip())

        cond_consolidated_mtlds: dict[str, list[float]] = {}
        for sid, cond in sid_to_cond.items():
            joined_txt = " ".join(texts_by_session.get(sid, []))
            mtld_sess = compute_bidirectional_mtld_min50(joined_txt, threshold=0.72, min_tokens=MTLD_MIN_TOKENS)
            if mtld_sess is not None:
                cond_consolidated_mtlds.setdefault(cond, []).append(mtld_sess)

        result: list[dict] = []
        for r in rows:
            d = dict(r)
            cond = d["condition"]
            sess_mtlds = cond_consolidated_mtlds.get(cond, [])
            cons_mtld = round(sum(sess_mtlds) / len(sess_mtlds), 2) if sess_mtlds else None
            d["avg_session_consolidated_mtld"] = cons_mtld
            # Alias de compatibilidad limpia (sin mezclar tipos de texto)
            d["avg_ttr"] = d["avg_draft_ttr"]
            d["avg_mtld"] = cons_mtld if cons_mtld is not None else d["avg_draft_mtld"]
            result.append(d)
        return result

    def get_section_level_metrics(self) -> list[dict]:
        """Retorna métricas agregadas por sesión y sección desagregando borradores y defensas."""
        conn = self._get_conn()
        rows = conn.execute(
            """
            SELECT
                e.session_id,
                COALESCE(s.participant_id, '-') AS participant_id,
                COALESCE(s.participant_profile, s.perfil_participante, '-') AS participant_profile,
                COALESCE(e.condition, s.condition, '-') AS condition,
                e.seccion,
                ROUND(SUM(CASE WHEN e.tipo_evento = 'draft_writing_time_s' THEN COALESCE(e.draft_writing_time_s, e.valor_numerico, 0.0) ELSE 0.0 END), 2) AS draft_writing_time_s,
                ROUND(SUM(CASE WHEN e.tipo_evento = 'dwell_time_seconds' THEN COALESCE(e.dwell_time_s, e.valor_numerico, 0.0) ELSE 0.0 END), 2) AS dwell_time_s,
                ROUND(
                    SUM(CASE WHEN e.tipo_evento IN ('draft_writing_time_s', 'dwell_time_seconds') THEN COALESCE(e.valor_numerico, 0.0) ELSE 0.0 END),
                    2
                ) AS total_active_writing_time_s,
                SUM(CASE WHEN e.tipo_evento IN ('palabras_borrador', 'palabras_defensa') THEN COALESCE(e.token_count, CAST(e.valor_numerico AS INTEGER), 0) ELSE 0 END) AS total_user_tokens,
                ROUND(AVG(CASE WHEN e.tipo_evento = 'palabras_borrador' THEN e.ttr END), 4) AS draft_ttr,
                ROUND(AVG(CASE WHEN e.tipo_evento = 'palabras_borrador' AND COALESCE(e.token_count, 0) >= 50 THEN e.mtld END), 2) AS draft_mtld_min50,
                ROUND(AVG(CASE WHEN e.tipo_evento = 'palabras_defensa' THEN e.ttr END), 4) AS defense_ttr,
                SUM(CASE WHEN e.tipo_evento = 'evaluacion_resultado' AND COALESCE(e.eval_fallback_used, 0) = 1 THEN 1 ELSE 0 END) AS eval_fallback_used
            FROM events e
            LEFT JOIN sessions s ON e.session_id = s.id
            GROUP BY e.session_id, e.seccion
            ORDER BY e.session_id DESC, e.seccion
            """
        ).fetchall()
        return [dict(r) for r in rows]

    def get_word_counts(self) -> list[dict]:
        """Retorna eventos de conteo de palabras y diversidad léxica (TTR y MTLD)."""
        conn = self._get_conn()
        rows = conn.execute(
            """SELECT e.*, s.modalidad, s.participant_id, s.participant_profile
               FROM events e JOIN sessions s ON e.session_id = s.id
               WHERE e.tipo_evento IN ('palabras_borrador', 'palabras_defensa',
                                        'profundidad_lexica', 'diversidad_mtld')
               ORDER BY e.timestamp""",
        ).fetchall()
        return [dict(r) for r in rows]

    def get_agent_rejection_stats(self) -> list[dict]:
        """Estadísticas de rechazo, aprobación genuina y fallback exclusivamente para los 3 auditores del comité."""
        conn = self._get_conn()
        rows = conn.execute(
            """SELECT agente,
                      COUNT(*) as total_evaluaciones,
                      SUM(CASE WHEN valor_texto='rechazada' THEN 1 ELSE 0 END) as rechazos,
                      SUM(CASE WHEN valor_texto IN ('aprobada', 'aprobada_fallback') THEN 1 ELSE 0 END) as aprobaciones,
                      SUM(CASE WHEN COALESCE(eval_fallback_used, 0) = 1 THEN 1 ELSE 0 END) as fallbacks
               FROM events
               WHERE tipo_evento = 'evaluacion_resultado'
                 AND agente IN ('juridico', 'financiero', 'tecnico')
               GROUP BY agente""",
        ).fetchall()
        return [dict(r) for r in rows]

    def get_tutor_activation_stats(self) -> dict:
        """Retorna métricas de activación del Tutor Pedagógico (H4) por condición y por sección,
        incluyendo el desenlace de las defensas evaluadas tras la intervención del Tutor (`tutor_followup`).
        """
        conn = self._get_conn()
        totals_row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_activations,
                COUNT(DISTINCT session_id) AS sessions_with_tutor
            FROM events
            WHERE tipo_evento = 'tutor_activado'
            """
        ).fetchone()
        followup_row = conn.execute(
            """
            SELECT
                COUNT(*) AS followup_evaluations,
                SUM(CASE WHEN valor_texto IN ('aprobada', 'aprobada_fallback') THEN 1 ELSE 0 END) AS followup_approvals,
                SUM(CASE WHEN valor_texto = 'rechazada' THEN 1 ELSE 0 END) AS followup_rejections
            FROM events
            WHERE tipo_evento = 'evaluacion_resultado' AND agente = 'tutor_followup'
            """
        ).fetchone()
        by_section_rows = conn.execute(
            """
            SELECT
                COALESCE(e.condition, s.condition, 'B') AS condition,
                e.seccion,
                COUNT(*) AS activaciones,
                COUNT(DISTINCT e.session_id) AS sesiones_afectadas
            FROM events e
            LEFT JOIN sessions s ON e.session_id = s.id
            WHERE e.tipo_evento = 'tutor_activado'
            GROUP BY COALESCE(e.condition, s.condition, 'B'), e.seccion
            ORDER BY condition, e.seccion
            """
        ).fetchall()
        t_dict = dict(totals_row) if totals_row else {}
        f_dict = dict(followup_row) if followup_row else {}
        return {
            "total_activations": int(t_dict.get("total_activations") or 0),
            "sessions_with_tutor": int(t_dict.get("sessions_with_tutor") or 0),
            "followup_evaluations": int(f_dict.get("followup_evaluations") or 0),
            "followup_approvals": int(f_dict.get("followup_approvals") or 0),
            "followup_rejections": int(f_dict.get("followup_rejections") or 0),
            "by_section": [dict(r) for r in by_section_rows],
        }

    def archive_and_reset_db(self) -> Path:
        """Archiva una copia consistente de `telemetry.db` con estampa de tiempo usando SQLite `backup()`
        y limpia las tablas en sitio sin cambiar el inodo del archivo activo (evitando `attempt to write a
        readonly database` en procesos concurrentes como `app.py`).
        """
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        archive_path = self.db_path.with_name(f"telemetry_archive_{ts}.db")
        raw_conn = self._ensure_live_raw_conn()
        if self.db_path.exists():
            dst_conn = sqlite3.connect(str(archive_path))
            try:
                raw_conn.backup(dst_conn)
            finally:
                dst_conn.close()
        raw_conn.executescript(
            """
            DELETE FROM nasa_tlx;
            DELETE FROM events;
            DELETE FROM sessions;
            """
        )
        has_seq = raw_conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sqlite_sequence'"
        ).fetchone()
        if has_seq:
            raw_conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('events')")
        raw_conn.commit()
        logger.info("Telemetry DB archivada en '%s' y reiniciada limpia en sitio.", archive_path)
        return archive_path

    def get_abandonment_rate(self) -> dict:
        """Tasa de abandono: sesiones no completadas / total."""
        conn = self._get_conn()
        row = conn.execute(
            """SELECT COUNT(*) as total,
                      SUM(CASE WHEN COALESCE(completed, completada, 0)=1 THEN 1 ELSE 0 END) as completadas
               FROM sessions""",
        ).fetchone()
        d = dict(row)
        total = d["total"]
        completadas = d["completadas"] or 0
        return {
            "total": total,
            "completadas": completadas,
            "abandonadas": total - completadas,
            "tasa_abandono": f"{((total - completadas) / total * 100) if total > 0 else 0:.1f}%",
        }

    def get_nasa_tlx_stats(self) -> dict:
        """Retorna promedios globales de las 6 subescalas NASA-TLX, performance_workload y RTLX corregido."""
        conn = self._get_conn()
        global_row = conn.execute(
            """SELECT COUNT(*) as count,
                      AVG(COALESCE(mental_demand, mental)) as mental_demand,
                      AVG(COALESCE(physical_demand, fisica)) as physical_demand,
                      AVG(COALESCE(temporal_demand, temporal)) as temporal_demand,
                      AVG(COALESCE(performance_raw, rendimiento)) as performance_raw,
                      AVG(COALESCE(performance_workload, 100.0 - COALESCE(performance_raw, rendimiento, 0.0))) as performance_workload,
                      AVG(COALESCE(effort, esfuerzo)) as effort,
                      AVG(COALESCE(frustration, frustracion)) as frustration,
                      AVG(rtlx) as rtlx
               FROM nasa_tlx"""
        ).fetchone()
        by_cond_rows = conn.execute(
            """SELECT COALESCE(s.condition, 'Sin condición') as condition,
                      COUNT(*) as count,
                      AVG(COALESCE(n.mental_demand, n.mental)) as mental_demand,
                      AVG(COALESCE(n.physical_demand, n.fisica)) as physical_demand,
                      AVG(COALESCE(n.temporal_demand, n.temporal)) as temporal_demand,
                      AVG(COALESCE(n.performance_raw, n.rendimiento)) as performance_raw,
                      AVG(COALESCE(n.performance_workload, 100.0 - COALESCE(n.performance_raw, n.rendimiento, 0.0))) as performance_workload,
                      AVG(COALESCE(n.effort, n.esfuerzo)) as effort,
                      AVG(COALESCE(n.frustration, n.frustracion)) as frustration,
                      AVG(n.rtlx) as rtlx
               FROM nasa_tlx n
               LEFT JOIN sessions s ON n.session_id = s.id
               GROUP BY COALESCE(s.condition, 'Sin condición')
               ORDER BY condition"""
        ).fetchall()
        return {
            "global": dict(global_row) if global_row else {},
            "by_condition": [dict(r) for r in by_cond_rows],
        }

    def close(self) -> None:
        if self._conn:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None
            self._conn_inode = None
