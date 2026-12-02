"""Tracker de telemetría cognitiva para el sistema dialéctico (Diseño Experimental A/B).

Captura eventos de interacción del usuario y los persiste en SQLite
para análisis estadístico riguroso en el dashboard de investigación.

Métricas capturadas:
  - Tiempo activo de redacción inicial (`draft_writing_time_s`) en AMBAS condiciones (A y B).
  - Dwell Time (`dwell_time_s`): tiempo de reflexión ante cada pregunta del comité en Condición B.
  - Tiempo activo total de escritura por sección (`total_active_writing_time_s`):
      * En Condición A = `draft_writing_time_s`
      * En Condición B = `draft_writing_time_s` + suma de `dwell_time_s` de las defensas de la sección.
  - Volumen Léxico (`token_count` por texto y `total_user_tokens` acumulado por sección).
  - Diversidad Léxica: `ttr` (Type-Token Ratio) y `mtld` (Measure of Textual Lexical Diversity,
    umbral TTR = 0.72, promedio bidireccional adelante y atrás según McCarthy & Jarvis, 2010).
  - Resultado de evaluación por agente con trazabilidad de `eval_fallback_used` (0 o 1).
  - Carga Cognitiva NASA-TLX con inversión de polaridad de Performance (Hart & Staveland, 1988):
    `performance_workload = 100 - performance_raw` y promedio `rtlx`.
"""

from __future__ import annotations

import logging
import re
import uuid
from datetime import datetime, timezone

from telemetry.storage import TelemetryDB

logger = logging.getLogger(__name__)

_WORD_TOKEN_RE = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]+", re.UNICODE)


def tokenize_words(texto: str) -> list[str]:
    """Extrae tokens léxicos en minúsculas (alfanuméricos con soporte de tildes/ñ)."""
    if not texto or not texto.strip():
        return []
    tokens = [m.group(0).lower() for m in _WORD_TOKEN_RE.finditer(texto)]
    if not tokens:
        tokens = [w.lower() for w in texto.split() if w.strip()]
    return tokens


def _mtld_unidirectional(tokens: list[str], threshold: float = 0.72) -> float:
    """Calcula un pase unidireccional de MTLD (McCarthy & Jarvis, 2010) con manejo seguro
    de textos cortos que no completan un factor, evitando cualquier división por cero.
    """
    n = len(tokens)
    if n == 0:
        return 0.0
    if threshold <= 0.0 or threshold >= 1.0:
        threshold = 0.72

    factors = 0.0
    current_types: set[str] = set()
    current_tokens = 0

    for tok in tokens:
        current_tokens += 1
        current_types.add(tok)
        current_ttr = len(current_types) / current_tokens
        if current_ttr <= threshold:
            factors += 1.0
            current_types = set()
            current_tokens = 0

    # Factor parcial (remainder) al finalizar la secuencia
    if current_tokens > 0:
        current_ttr = len(current_types) / current_tokens
        if current_ttr < 1.0:
            factors += (1.0 - current_ttr) / (1.0 - threshold)

    # Caso de borde: texto muy corto donde todos los tokens son únicos (factors == 0.0)
    if factors <= 1e-9:
        return float(n)

    return float(n) / factors


def compute_mtld(text_or_tokens: str | list[str], threshold: float = 0.72) -> float:
    """Calcula MTLD (Measure of Textual Lexical Diversity) bidireccional (promedio del pase
    hacia adelante y hacia atrás con umbral TTR = 0.72, según McCarthy & Jarvis, 2010).
    """
    tokens = (
        tokenize_words(text_or_tokens)
        if isinstance(text_or_tokens, str)
        else [str(t).lower() for t in text_or_tokens if str(t).strip()]
    )
    if not tokens:
        return 0.0
    forward_mtld = _mtld_unidirectional(tokens, threshold=threshold)
    backward_mtld = _mtld_unidirectional(list(reversed(tokens)), threshold=threshold)
    return round((forward_mtld + backward_mtld) / 2.0, 2)


def compute_lexical_metrics(
    texto: str,
    threshold: float = 0.72,
    min_mtld_tokens: int = 50,
) -> dict[str, int | float | None]:
    """Calcula `token_count`, `ttr` y `mtld` (`None` si `token_count < 50`, ya que MTLD no es estable < 50 tokens)."""
    tokens = tokenize_words(texto)
    token_count = len(tokens)
    unique_tokens = len(set(tokens))
    ttr = round(unique_tokens / token_count, 4) if token_count > 0 else 0.0
    mtld: float | None = compute_mtld(tokens, threshold=threshold) if token_count >= min_mtld_tokens else None
    return {
        "token_count": token_count,
        "ttr": ttr,
        "mtld": mtld,
        "total_palabras": token_count,
        "palabras_unicas": unique_tokens,
        "profundidad_lexica": ttr,
    }


def compute_nasa_tlx_rtlx(
    mental_demand: float,
    physical_demand: float,
    temporal_demand: float,
    performance_raw: float,
    effort: float,
    frustration: float,
) -> dict[str, float]:
    """Calcula `performance_workload` y `rtlx` corrigiendo la polaridad de Performance (Hart & Staveland, 1988).

    Convención en la UI:
      - `performance_raw`: `0 = Muy bajo / Pobre` a `100 = Excelente`.
      - `performance_workload = 100.0 - performance_raw` (a mejor desempeño, menor carga cognitiva).
      - `rtlx = (mental_demand + physical_demand + temporal_demand + performance_workload + effort + frustration) / 6.0`.
    """
    m = float(mental_demand)
    ph = float(physical_demand)
    t = float(temporal_demand)
    p_raw = float(performance_raw)
    p_work = round(100.0 - p_raw, 2)
    ef = float(effort)
    fr = float(frustration)
    rtlx = round((m + ph + t + p_work + ef + fr) / 6.0, 2)
    return {
        "mental_demand": m,
        "physical_demand": ph,
        "temporal_demand": t,
        "performance_raw": p_raw,
        "performance_workload": p_work,
        "effort": ef,
        "frustration": fr,
        "rtlx": rtlx,
    }


class TelemetryTracker:
    """Captura y persiste eventos de telemetría cognitiva en Condición A y Condición B."""

    def __init__(self, db: TelemetryDB | None = None):
        self._db = db or TelemetryDB()
        self._session_id: str | None = None
        self._condition: str | None = None
        self._draft_start: datetime | None = None
        self._friction_start: datetime | None = None

    @property
    def session_id(self) -> str | None:
        return self._session_id

    @property
    def condition(self) -> str | None:
        return self._condition

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    # ------------------------------------------------------------------
    # Sesión
    # ------------------------------------------------------------------
    def start_session(
        self,
        modalidad: str,
        objeto: str,
        presupuesto: float,
        total_secciones: int = 4,
        condition: str | None = None,
        participant_id: str | None = None,
        participant_profile: str | None = None,
        procurement_experience: str | None = None,
        model_name: str | None = None,
        perfil_participante: str | None = None,
        experiencia_anos: str | None = None,
        consentimiento_informado: bool = True,
        caso_piloto: str | None = None,
        modelo_llm: str | None = None,
    ) -> str:
        """Inicia una sesión experimental de estructuración y activa el cronómetro del primer borrador."""
        self._session_id = str(uuid.uuid4())[:8]
        self._condition = condition
        now_iso = self._now()

        eff_profile = participant_profile or perfil_participante or "Otro"
        eff_exp = procurement_experience or experiencia_anos or "1 a 3 años"
        eff_model = model_name or modelo_llm or "llama3.1:8b"
        eff_pid = (participant_id or "").strip() or f"P_{self._session_id[:4].upper()}"

        self._db.insert_session(
            session_id=self._session_id,
            modalidad=modalidad,
            objeto=objeto,
            presupuesto=presupuesto,
            inicio=now_iso,
            total_secciones=total_secciones,
            condition=condition,
            participant_id=eff_pid,
            participant_profile=eff_profile,
            procurement_experience=eff_exp,
            model_name=eff_model,
            started_at=now_iso,
            perfil_participante=eff_profile,
            experiencia_anos=eff_exp,
            consentimiento_informado=consentimiento_informado,
            caso_piloto=caso_piloto,
            modelo_llm=eff_model,
        )
        self.start_draft_timer()
        logger.info(
            "Telemetry: sesión %s iniciada (participant_id=%s, condition=%s, model=%s).",
            self._session_id,
            eff_pid,
            condition,
            eff_model,
        )
        return self._session_id

    def end_session(
        self,
        completada: bool,
        secciones_completadas: int,
        session_id: str | None = None,
    ) -> None:
        """Finaliza la sesión y actualiza los totales acumulados."""
        sid = session_id or self._session_id
        if sid:
            self._db.update_session_end(
                session_id=sid,
                fin=self._now(),
                completada=completada,
                secciones_completadas=secciones_completadas,
            )
            logger.info(
                "Telemetry: sesión %s finalizada (completada=%s).",
                sid,
                completada,
            )

    # ------------------------------------------------------------------
    # Tiempos activos de escritura (Condición A y Condición B)
    # ------------------------------------------------------------------
    def start_draft_timer(self) -> None:
        """Marca el inicio de la redacción del borrador inicial de la sección actual (Condiciones A y B)."""
        self._draft_start = datetime.now(timezone.utc)

    def record_draft_writing_time(
        self,
        seccion: str,
        elapsed_override_s: float | None = None,
        session_id: str | None = None,
        condition: str | None = None,
    ) -> float | None:
        """Registra `draft_writing_time_s` (tiempo activo de redacción inicial de la sección)
        tanto en Condición A como en Condición B, y actualiza `total_active_writing_time_s`.
        """
        sid = session_id or self._session_id
        cond = condition or self._condition
        if not sid:
            return None

        if elapsed_override_s is not None:
            draft_seconds = max(0.0, float(elapsed_override_s))
        elif self._draft_start is not None:
            draft_seconds = max(0.0, (datetime.now(timezone.utc) - self._draft_start).total_seconds())
        else:
            draft_seconds = 0.0

        draft_seconds = round(draft_seconds, 2)
        self._db.insert_event(
            session_id=sid,
            seccion=seccion,
            fase="borrador",
            agente=None,
            tipo_evento="draft_writing_time_s",
            timestamp=self._now(),
            valor_numerico=draft_seconds,
            condition=cond,
            draft_writing_time_s=draft_seconds,
        )
        self._draft_start = None
        agg = self._db.sync_section_and_session_aggregates(sid, seccion)
        logger.info(
            "Telemetry: draft_writing_time_s=%.2fs (sección=%s, total_active=%.2fs)",
            draft_seconds,
            seccion,
            agg["total_active_writing_time_s"],
        )
        return draft_seconds

    def start_friction_timer(self) -> None:
        """Marca el inicio del período de reflexión en Condición B (cuando aparece la observación del auditor)."""
        self._friction_start = datetime.now(timezone.utc)

    def record_dwell_time(
        self,
        seccion: str,
        agente: str,
        elapsed_override_s: float | None = None,
        session_id: str | None = None,
        condition: str | None = None,
        pregunta_auditor: str | None = None,
    ) -> float | None:
        """Registra el dwell time (tiempo de reflexión/escritura de defensa en Condición B),
        persiste en `valor_texto` la observación/pregunta formulada por el auditor y actualiza
        `total_active_writing_time_s` de la sección.
        """
        sid = session_id or self._session_id
        cond = condition or self._condition
        if not sid:
            return None

        if elapsed_override_s is not None:
            dwell_seconds = max(0.0, float(elapsed_override_s))
        elif self._friction_start is not None:
            dwell_seconds = max(0.0, (datetime.now(timezone.utc) - self._friction_start).total_seconds())
        else:
            return None

        dwell_seconds = round(dwell_seconds, 2)
        obs_clean = (pregunta_auditor or "").strip() or None
        self._db.insert_event(
            session_id=sid,
            seccion=seccion,
            fase="friccion",
            agente=agente,
            tipo_evento="dwell_time_seconds",
            timestamp=self._now(),
            valor_numerico=dwell_seconds,
            valor_texto=obs_clean,
            condition=cond,
            dwell_time_s=dwell_seconds,
        )
        self._friction_start = None
        agg = self._db.sync_section_and_session_aggregates(sid, seccion)
        logger.info(
            "Telemetry: dwell_time=%.2fs (sección=%s, agente=%s, total_active=%.2fs)",
            dwell_seconds,
            seccion,
            agente,
            agg["total_active_writing_time_s"],
        )
        return dwell_seconds

    def get_section_active_summary(
        self,
        seccion: str,
        session_id: str | None = None,
    ) -> dict[str, float | int]:
        """Retorna `draft_writing_time_s`, `dwell_time_sum_s`, `total_active_writing_time_s` y `total_user_tokens`
        para la sección indicada de la sesión actual.
        """
        sid = session_id or self._session_id
        if not sid:
            return {
                "draft_writing_time_s": 0.0,
                "dwell_time_sum_s": 0.0,
                "total_active_writing_time_s": 0.0,
                "total_user_tokens": 0,
            }
        return self._db.get_section_aggregates(sid, seccion)

    # ------------------------------------------------------------------
    # Métricas léxicas (token_count, TTR y MTLD bidireccional)
    # ------------------------------------------------------------------
    def record_text_metrics(
        self,
        seccion: str,
        fase: str,
        texto: str,
        agente: str | None = None,
        session_id: str | None = None,
        condition: str | None = None,
    ) -> dict[str, int | float]:
        """Registra `token_count`, `ttr` y `mtld` de un texto (borrador o defensa) en `events`,
        y recalcula `total_user_tokens` y `total_active_writing_time_s` de la sección.
        """
        sid = session_id or self._session_id
        cond = condition or self._condition
        if not sid:
            return {}

        metrics = compute_lexical_metrics(texto)
        token_count = int(metrics["token_count"] or 0)
        ttr = float(metrics["ttr"] or 0.0)
        mtld_raw = metrics["mtld"]
        mtld: float | None = float(mtld_raw) if mtld_raw is not None else None
        now_iso = self._now()

        tipo_palabras = f"palabras_{fase}"
        self._db.insert_event(
            session_id=sid,
            seccion=seccion,
            fase=fase,
            agente=agente,
            tipo_evento=tipo_palabras,
            timestamp=now_iso,
            valor_numerico=float(token_count),
            valor_texto=texto,
            condition=cond,
            token_count=token_count,
            ttr=ttr,
            mtld=mtld,
        )
        self._db.insert_event(
            session_id=sid,
            seccion=seccion,
            fase=fase,
            agente=agente,
            tipo_evento="profundidad_lexica",
            timestamp=now_iso,
            valor_numerico=ttr,
            condition=cond,
            token_count=token_count,
            ttr=ttr,
            mtld=mtld,
        )
        self._db.insert_event(
            session_id=sid,
            seccion=seccion,
            fase=fase,
            agente=agente,
            tipo_evento="diversidad_mtld",
            timestamp=now_iso,
            valor_numerico=mtld,
            condition=cond,
            token_count=token_count,
            ttr=ttr,
            mtld=mtld,
        )

        agg = self._db.sync_section_and_session_aggregates(sid, seccion)
        metrics["total_user_tokens"] = int(agg["total_user_tokens"])
        metrics["total_active_writing_time_s"] = float(agg["total_active_writing_time_s"])
        return metrics

    # ------------------------------------------------------------------
    # Resultado de evaluación (con `eval_fallback_used` 0 o 1)
    # ------------------------------------------------------------------
    def record_evaluation(
        self,
        seccion: str,
        agente: str,
        aprobada: bool,
        eval_fallback_used: bool = False,
        session_id: str | None = None,
        condition: str | None = None,
        motivo: str | None = None,
        criterio: str | None = None,
    ) -> None:
        """Registra el resultado de `EvaluateNode` preservando intacto `evaluacion_resultado`
        (`aprobada` / `rechazada` / `aprobada_fallback`) y guardando además `evaluacion_detalle`
        con el criterio y motivo breve cuando estén disponibles.
        """
        sid = session_id or self._session_id
        cond = condition or self._condition
        if not sid:
            return

        fb_int = 1 if eval_fallback_used else 0
        now_iso = self._now()
        agg = self._db.get_section_aggregates(sid, seccion)
        veredicto_txt = (
            "aprobada_fallback"
            if (aprobada and eval_fallback_used)
            else ("aprobada" if aprobada else "rechazada")
        )
        self._db.insert_event(
            session_id=sid,
            seccion=seccion,
            fase="evaluacion",
            agente=agente,
            tipo_evento="evaluacion_resultado",
            timestamp=now_iso,
            valor_numerico=float(fb_int),
            valor_texto=veredicto_txt,
            condition=cond,
            draft_writing_time_s=float(agg["draft_writing_time_s"]),
            total_active_writing_time_s=float(agg["total_active_writing_time_s"]),
            total_user_tokens=int(agg["total_user_tokens"]),
            eval_fallback_used=fb_int,
        )
        motivo_clean = (motivo or "").strip()
        criterio_clean = (criterio or "").strip()
        if motivo_clean or (criterio_clean and criterio_clean != "ninguno"):
            detalle_txt = f"[{veredicto_txt.upper()} | {criterio_clean or 'ninguno'}] {motivo_clean}".strip()
            self._db.insert_event(
                session_id=sid,
                seccion=seccion,
                fase="evaluacion",
                agente=agente,
                tipo_evento="evaluacion_detalle",
                timestamp=now_iso,
                valor_numerico=1.0 if aprobada else 0.0,
                valor_texto=detalle_txt[:600],
                condition=cond,
                eval_fallback_used=fb_int,
            )

    record_evaluation_result = record_evaluation

    def record_section_complete(
        self,
        seccion: str,
        session_id: str | None = None,
        condition: str | None = None,
        texto_final: str | None = None,
    ) -> dict[str, float | int]:
        """Marca una sección como completada consolidando `total_active_writing_time_s`, `total_user_tokens`
        y respaldando en `valor_texto` el texto formal sintetizado de la sección.
        """
        sid = session_id or self._session_id
        cond = condition or self._condition
        if not sid:
            return {}

        agg = self._db.sync_section_and_session_aggregates(sid, seccion)
        txt_clean = (texto_final or "").strip() or None
        self._db.insert_event(
            session_id=sid,
            seccion=seccion,
            fase="sintesis",
            agente=None,
            tipo_evento="seccion_completada",
            timestamp=self._now(),
            valor_numerico=float(agg["total_active_writing_time_s"]),
            valor_texto=txt_clean,
            condition=cond,
            draft_writing_time_s=float(agg["draft_writing_time_s"]),
            dwell_time_s=float(agg["dwell_time_sum_s"]),
            total_active_writing_time_s=float(agg["total_active_writing_time_s"]),
            total_user_tokens=int(agg["total_user_tokens"]),
        )
        return agg

    def record_tutor_activated(
        self,
        seccion: str,
        session_id: str | None = None,
        condition: str | None = None,
        pista_tutor: str | None = None,
    ) -> None:
        """Registra que se activó el tutor (tras 2 rechazos) guardando la pista entregada en `valor_texto`."""
        sid = session_id or self._session_id
        cond = condition or self._condition
        if not sid:
            return

        pista_clean = (pista_tutor or "").strip() or None
        self._db.insert_event(
            session_id=sid,
            seccion=seccion,
            fase="friccion",
            agente="tutor",
            tipo_evento="tutor_activado",
            timestamp=self._now(),
            valor_texto=pista_clean,
            condition=cond,
        )

    def record_nasa_tlx(
        self,
        mental: float,
        fisica: float,
        temporal: float,
        rendimiento: float,
        esfuerzo: float,
        frustracion: float,
        session_id: str | None = None,
    ) -> bool:
        """Registra respuestas del cuestionario NASA-TLX con inversión de polaridad de Performance
        (`performance_workload = 100 - performance_raw`) y promedio `rtlx`.
        """
        sid = session_id or self._session_id
        if not sid:
            return False

        tlx_res = self._db.insert_nasa_tlx(
            session_id=sid,
            mental=mental,
            fisica=fisica,
            temporal=temporal,
            rendimiento=rendimiento,
            esfuerzo=esfuerzo,
            frustracion=frustracion,
            submitted_at=self._now(),
        )
        logger.info(
            "Telemetry: NASA-TLX registrado para sesión %s (performance_raw=%.1f -> workload=%.1f, rtlx=%.2f).",
            sid,
            tlx_res["performance_raw"],
            tlx_res["performance_workload"],
            tlx_res["rtlx"],
        )
        return True
