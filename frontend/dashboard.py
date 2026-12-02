"""Dashboard de Telemetría Cognitiva — Panel de Investigación (Diseño Experimental A/B).

Ejecutar:
    streamlit run frontend/dashboard.py --server.port 8502

Muestra métricas de investigación:
  - Comparación Condición A vs. Condición B SIN sesgo de fan-out (`total_active_writing_time_s`,
    `total_user_tokens`, `ttr`, `mtld`, `eval_fallback_used`, `tutor_activado`).
  - Rendimiento exclusivo de los 3 Auditores del Comité (`juridico`, `financiero`, `tecnico`).
  - Métrica separada de Activaciones del Tutor Pedagógico (H4) y seguimiento posterior (`tutor_followup`).
  - Cuestionario NASA-TLX con corrección de polaridad en Performance (Hart & Staveland, 1988):
    `performance_workload = 100 - performance_raw` y `rtlx`.
  - Control seguro en barra lateral para archivar `telemetry.db` con fecha y reiniciar una base limpia.
  - Exportación CSV limpia (`sessions.csv`, `events.csv`, `nasa_tlx.csv`).
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
import telemetry.storage as _tstorage_mod  # noqa: E402

importlib.reload(_tstorage_mod)
from telemetry.storage import TelemetryDB  # noqa: E402

# ---------------------------------------------------------------------------
# Configuración
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Dashboard de Telemetría Cognitiva (A/B)",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("📊 Dashboard de Telemetría Cognitiva — Experimento A/B")
st.markdown(
    "*Panel del Investigador — Fricción Epistémica, Tiempo Activo sin Fan-Out, "
    "Diversidad Léxica (MTLD/TTR), Tutor (H4) y NASA-TLX (RTLX Corregido)*"
)
st.markdown("---")


@st.cache_resource
def get_db():
    return TelemetryDB()


db = get_db()
if (
    db.__class__ is not TelemetryDB
    or not hasattr(db, "get_writing_time_comparison_by_condition")
    or not hasattr(db, "get_tutor_activation_stats")
    or not hasattr(db, "archive_and_reset_db")
    or not hasattr(db, "_reconnect")
    or not hasattr(db._get_conn(), "cursor")
):
    get_db.clear()
    db = get_db()

# ---------------------------------------------------------------------------
# Sidebar — Control y Archivado Seguro antes del Piloto Real
# ---------------------------------------------------------------------------
st.sidebar.header("Control del Investigador")
if st.sidebar.button("🔄 Refrescar datos", use_container_width=True):
    st.cache_resource.clear()
    st.rerun()

st.sidebar.markdown("---")
st.sidebar.subheader("🗄️ Preparación del Piloto Real")
st.sidebar.caption(
    "Archiva la `telemetry.db` actual como `telemetry_archive_YYYYMMDD_HHMMSS.db` "
    "e inicializa una base limpia antes de registrar participantes reales."
)
confirm_archive = st.sidebar.checkbox(
    "Confirmo archivar la base actual y crear una base limpia",
    value=False,
    key="chk_confirm_archive_db",
)
if st.sidebar.button(
    "📦 Archivar DB actual y Reiniciar Limpia",
    disabled=not confirm_archive,
    use_container_width=True,
):
    archive_file = db.archive_and_reset_db()
    st.cache_resource.clear()
    st.sidebar.success(f"✅ Base archivada en `{archive_file.name}` y reiniciada limpia.")
    st.rerun()

# ---------------------------------------------------------------------------
# KPIs principales
# ---------------------------------------------------------------------------
abandonment = db.get_abandonment_rate()

col1, col2, col3, col4 = st.columns(4)
col1.metric("Total Sesiones", abandonment["total"])
col2.metric("Completadas", abandonment["completadas"])
col3.metric("Abandonadas", abandonment["abandonadas"])
col4.metric("Tasa de Abandono", abandonment["tasa_abandono"])

st.markdown("---")

# ---------------------------------------------------------------------------
# Comparación A vs B: Tiempo Activo de Escritura, Tokens, MTLD, TTR y Fallbacks
# ---------------------------------------------------------------------------
st.subheader("🔬 Comparación Experimental Condición A vs. Condición B (Sin Sesgo de Fan-Out)")

ab_comp = db.get_writing_time_comparison_by_condition()
if ab_comp:
    df_ab = pd.DataFrame(
        [
            {
                "Condición": r["condition"],
                "N Sesiones": r["sesiones"],
                "Tiempo Activo Total Promedio (s)": r["avg_session_active_writing_time_s"] or 0.0,
                "Total Tokens Usuario Promedio": r["avg_session_user_tokens"] or 0.0,
                "TTR Borradores Promedio": (
                    r["avg_draft_ttr"] if r.get("avg_draft_ttr") is not None else "N/A"
                ),
                "MTLD Borradores Promedio (N>=50)": (
                    r["avg_draft_mtld"] if r.get("avg_draft_mtld") is not None else "N/A"
                ),
                "TTR Defensas Promedio": (
                    r["avg_defense_ttr"] if r.get("avg_defense_ttr") is not None else "N/A"
                ),
                "MTLD Consolidado Sesión (0.72)": (
                    r["avg_session_consolidated_mtld"]
                    if r.get("avg_session_consolidated_mtld") is not None
                    else "N/A"
                ),
                "Activaciones Tutor (H4)": r.get("total_tutor_activations") or 0,
                "Fallbacks Evaluador (eval_fallback_used)": r["total_eval_fallbacks"] or 0,
            }
            for r in ab_comp
        ]
    )
    st.dataframe(df_ab, use_container_width=True, hide_index=True)
    st.download_button(
        label="📥 Descargar comparacion.csv (Métricas Desagregadas A vs. B)",
        data=df_ab.to_csv(index=False).encode("utf-8"),
        file_name="comparacion.csv",
        mime="text/csv",
        key="dl_comparacion_ab",
    )
else:
    st.info("Sin sesiones registradas para comparar Condición A vs. Condición B.")

sec_metrics = db.get_section_level_metrics()
if sec_metrics:
    with st.expander(
        "📐 Ver desglose por Sesión y Sección (`draft_writing_time_s`, `total_active_writing_time_s`, `total_user_tokens`, `mtld`)",
        expanded=False,
    ):
        st.dataframe(pd.DataFrame(sec_metrics), use_container_width=True, hide_index=True)

st.markdown("---")

# ---------------------------------------------------------------------------
# Rendimiento por Agente del Comité (SOLO juridico, financiero, tecnico) + Tutor (H4) separado
# ---------------------------------------------------------------------------
st.subheader("⚖️ Rendimiento por Agente del Comité (`juridico`, `financiero`, `tecnico`)")

agent_stats = [
    s for s in db.get_agent_rejection_stats()
    if s.get("agente") in ("juridico", "financiero", "tecnico")
]
if agent_stats:
    agent_names = {
        "juridico": "⚖️ Jurídico",
        "financiero": "💰 Financiero",
        "tecnico": "🔧 Técnico",
    }

    cols = st.columns(len(agent_stats))
    for i, stat in enumerate(agent_stats):
        agente = stat["agente"]
        total = stat["total_evaluaciones"]
        rechazos = stat["rechazos"]
        aprobaciones = stat["aprobaciones"]
        fallbacks = stat.get("fallbacks") or 0
        tasa = rechazos / total * 100 if total > 0 else 0

        with cols[i]:
            name = agent_names.get(agente, agente)
            st.metric(name, f"{total} evaluaciones")
            st.caption(f"✅ {aprobaciones} aprobadas ({fallbacks} fallback) | ❌ {rechazos} rechazadas")
            st.progress(tasa / 100, text=f"Tasa rechazo: {tasa:.0f}%")
else:
    st.info("Sin evaluaciones del Comité registradas aún en Condición B.")

st.markdown("#### 📚 Activaciones del Tutor Pedagógico — Andamiaje (H4)")
tutor_stats = db.get_tutor_activation_stats()
t_col1, t_col2, t_col3, t_col4 = st.columns(4)
t_col1.metric("Activaciones del Tutor", tutor_stats["total_activations"])
t_col2.metric("Sesiones con Tutor", tutor_stats["sessions_with_tutor"])
t_col3.metric("Defensas Post-Tutor Evaluadas", tutor_stats["followup_evaluations"])
t_col4.metric("Aprobadas Post-Tutor", tutor_stats["followup_approvals"])

if tutor_stats["by_section"]:
    st.dataframe(pd.DataFrame(tutor_stats["by_section"]), use_container_width=True, hide_index=True)

st.markdown("---")

# ---------------------------------------------------------------------------
# Dwell Time (tiempo de reflexión en Condición B)
# ---------------------------------------------------------------------------
st.subheader("⏱️ Dwell Time — Tiempo de Reflexión del Usuario ante el Comité (Condición B)")

dwell_data = db.get_dwell_times()
if dwell_data:
    secciones_dwell: dict[str, list[float]] = {}
    for row in dwell_data:
        sec = row["seccion"]
        if sec not in secciones_dwell:
            secciones_dwell[sec] = []
        secciones_dwell[sec].append(float(row["dwell_time_s"] or row["valor_numerico"] or 0.0))

    for sec, times in secciones_dwell.items():
        avg_time = sum(times) / len(times)
        max_time = max(times)
        min_time = min(times)

        with st.expander(f"📌 {sec} ({len(times)} mediciones)"):
            c1, c2, c3 = st.columns(3)
            c1.metric("Promedio", f"{avg_time:.1f}s")
            c2.metric("Máximo", f"{max_time:.1f}s")
            c3.metric("Mínimo", f"{min_time:.1f}s")

            st.markdown("**Evolución por iteración:**")
            chart_data = {"Iteración": list(range(1, len(times) + 1)), "Segundos": times}
            st.line_chart(chart_data, x="Iteración", y="Segundos")
else:
    st.info("Sin datos de dwell time aún.")

st.markdown("---")

# ---------------------------------------------------------------------------
# Métricas léxicas (Token Count, TTR y MTLD)
# ---------------------------------------------------------------------------
st.subheader("📝 Volumen y Diversidad Léxica (`token_count`, `TTR` y `MTLD`)")

word_data = db.get_word_counts()
if word_data:
    borradores = [r for r in word_data if r["tipo_evento"] == "palabras_borrador"]
    defensas = [r for r in word_data if r["tipo_evento"] == "palabras_defensa"]
    profundidades = [r for r in word_data if r["tipo_evento"] == "profundidad_lexica"]

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.markdown("**Tokens en borradores:**")
        if borradores:
            vals = [float(r["token_count"] or r["valor_numerico"] or 0) for r in borradores]
            st.metric("Promedio", f"{sum(vals)/len(vals):.0f} tokens")
        else:
            st.caption("Sin datos")

    with col2:
        st.markdown("**Tokens en defensas:**")
        if defensas:
            vals = [float(r["token_count"] or r["valor_numerico"] or 0) for r in defensas]
            st.metric("Promedio", f"{sum(vals)/len(vals):.0f} tokens")
        else:
            st.caption("Sin datos")

    with col3:
        st.markdown("**TTR (Type-Token Ratio):**")
        if profundidades:
            vals = [float(r["ttr"] or r["valor_numerico"] or 0.0) for r in profundidades]
            st.metric("Promedio TTR", f"{sum(vals)/len(vals):.2%}")
        else:
            st.caption("Sin datos")

    with col4:
        st.markdown("**MTLD Bidireccional (0.72):**")
        mtld_vals = [
            float(r["mtld"] if r.get("mtld") is not None else r["valor_numerico"])
            for r in word_data
            if r["tipo_evento"] in ("palabras_borrador", "palabras_defensa") and r.get("mtld") is not None
        ]
        if mtld_vals:
            st.metric("Promedio MTLD", f"{sum(mtld_vals)/len(mtld_vals):.2f}")
        else:
            st.caption("Sin datos")
else:
    st.info("Sin datos léxicos aún.")

st.markdown("---")

# ---------------------------------------------------------------------------
# Cuestionario NASA-TLX (6 subescalas + performance_workload + RTLX corregido)
# ---------------------------------------------------------------------------
st.subheader("🧠 Carga Cognitiva Autopercibida (NASA-TLX — Polaridad Corregida Hart & Staveland, 1988)")
st.caption(
    "Convención: `performance_raw` se captura en la escala `0 = Muy bajo/Pobre` a `100 = Excelente`. "
    "Antes de calcular `rtlx`, se invierte a carga cognitiva mediante `performance_workload = 100 - performance_raw`."
)

tlx_stats = db.get_nasa_tlx_stats()
tlx_global = tlx_stats.get("global", {})
tlx_count = tlx_global.get("count") or 0

if tlx_count > 0:
    st.caption(f"Respuestas registradas: {tlx_count}")
    subscales = [
        ("mental_demand", "Mental Demand"),
        ("physical_demand", "Physical Demand"),
        ("temporal_demand", "Temporal Demand"),
        ("performance_raw", "Performance (Raw)"),
        ("performance_workload", "Performance (Workload)"),
        ("effort", "Effort"),
        ("frustration", "Frustration"),
        ("rtlx", "RTLX Global Corregido"),
    ]
    t_cols = st.columns(len(subscales))
    for idx, (key, label) in enumerate(subscales):
        val = tlx_global.get(key)
        t_cols[idx].metric(label, f"{val:.1f}" if val is not None else "0.0")

    by_cond = tlx_stats.get("by_condition", [])
    if by_cond:
        st.markdown("**Cruce por condición experimental (A vs B):**")
        cond_table = []
        for row in by_cond:
            cond_table.append({
                "Condición": row["condition"],
                "N": row["count"],
                "mental_demand": round(row["mental_demand"] or 0.0, 2),
                "physical_demand": round(row["physical_demand"] or 0.0, 2),
                "temporal_demand": round(row["temporal_demand"] or 0.0, 2),
                "performance_raw": round(row["performance_raw"] or 0.0, 2),
                "performance_workload": round(row["performance_workload"] or 0.0, 2),
                "effort": round(row["effort"] or 0.0, 2),
                "frustration": round(row["frustration"] or 0.0, 2),
                "rtlx": round(row["rtlx"] or 0.0, 2),
            })
        st.dataframe(cond_table, use_container_width=True, hide_index=True)
else:
    st.info("Sin respuestas del cuestionario NASA-TLX aún.")

st.markdown("---")

# ---------------------------------------------------------------------------
# Historial de sesiones
# ---------------------------------------------------------------------------
st.subheader("📋 Historial de Sesiones")

sessions = db.get_all_sessions()
if sessions:
    for session in sessions:
        is_comp = bool(session.get("completed") or session.get("completada"))
        status = "✅" if is_comp else "❌"
        cond_label = session.get("condition") or "-"
        pid_label = session.get("participant_id") or "-"
        prof_label = session.get("participant_profile") or session.get("perfil_participante") or "-"
        exp_label = session.get("procurement_experience") or session.get("experiencia_anos") or "-"
        model_label = session.get("model_name") or session.get("modelo_llm") or "llama3.1:8b"
        active_time_s = float(session.get("total_active_writing_time_s") or 0.0)
        total_toks = int(session.get("total_user_tokens") or 0)

        with st.expander(
            f"{status} Sesión {session['session_id'] or session['id']} | Participante: {pid_label} ({prof_label}) | "
            f"Condición: {cond_label} — Tiempo Activo: {active_time_s:.1f}s | Tokens: {total_toks}"
        ):
            st.markdown(f"**Objeto:** {session['objeto']}")
            st.markdown(f"**Presupuesto / CDP:** COP {session['presupuesto']:,.0f}")
            st.markdown(
                f"**Participante ID:** `{pid_label}` | **Perfil:** {prof_label} | "
                f"**Experiencia:** {exp_label} | **Condición:** `{cond_label}` | **Modelo:** `{model_label}`"
            )
            st.markdown(
                f"**Tiempo Activo Total (`total_active_writing_time_s`):** `{active_time_s:.2f}s` | "
                f"**Total Tokens Usuario (`total_user_tokens`):** `{total_toks}` | "
                f"**NASA-TLX completado:** {'Sí' if session.get('tlx_completed') else 'No'}"
            )
            st.markdown(f"**Started at:** {session.get('started_at') or session.get('inicio')}")
            st.markdown(f"**Completed at:** {session.get('completed_at') or session.get('fin') or 'En curso / Abandonada'}")

            events = db.get_events_for_session(session["id"])
            if events:
                st.markdown(f"**{len(events)} eventos registrados:**")
                for ev in events:
                    icon = "⏱️" if "time" in ev["tipo_evento"] or "dwell" in ev["tipo_evento"] else "📝" if "palabras" in ev["tipo_evento"] or "mtld" in ev["tipo_evento"] else "🔍"
                    valor = ev["valor_numerico"] if ev["valor_numerico"] is not None else (ev["valor_texto"] or "")
                    extra = ""
                    if ev.get("mtld") is not None:
                        extra += f" | tokens={ev.get('token_count')}, TTR={ev.get('ttr')}, MTLD={ev.get('mtld')}"
                    if ev["tipo_evento"] == "evaluacion_resultado":
                        extra += f" | eval_fallback_used={ev.get('eval_fallback_used', 0)}"
                    st.caption(
                        f"{icon} [{ev['seccion']}] {ev['tipo_evento']}: {valor}{extra} "
                        f"(agente: {ev['agente'] or '-'})"
                    )
else:
    st.info("No hay sesiones registradas aún. Use la aplicación principal primero.")

st.markdown("---")

# ---------------------------------------------------------------------------
# Exportación CSV (`sessions.csv`, `events.csv`, `nasa_tlx.csv`)
# ---------------------------------------------------------------------------
st.subheader("📥 Exportar Datos a CSV (`sessions.csv`, `events.csv`, `nasa_tlx.csv`)")

conn = db._get_conn()
export_cols = st.columns(3)

_csv_queries = [
    (
        "sessions",
        """
        SELECT
            COALESCE(session_id, id) AS session_id,
            participant_id,
            COALESCE(participant_profile, perfil_participante) AS participant_profile,
            COALESCE(procurement_experience, experiencia_anos) AS procurement_experience,
            condition,
            COALESCE(model_name, modelo_llm, 'llama3.1:8b') AS model_name,
            COALESCE(started_at, inicio) AS started_at,
            COALESCE(completed_at, fin) AS completed_at,
            COALESCE(completed, completada, 0) AS completed,
            COALESCE(total_active_writing_time_s, 0.0) AS total_active_writing_time_s,
            COALESCE(total_user_tokens, 0) AS total_user_tokens,
            secciones_completadas,
            total_secciones,
            tlx_completed,
            modalidad,
            objeto,
            presupuesto
        FROM sessions
        ORDER BY COALESCE(started_at, inicio) DESC
        """,
        "Descargar sessions.csv",
        "sessions.csv",
    ),
    (
        "events",
        """
        SELECT
            id,
            session_id,
            condition,
            seccion,
            fase,
            agente,
            tipo_evento,
            timestamp,
            draft_writing_time_s,
            dwell_time_s,
            total_active_writing_time_s,
            token_count,
            total_user_tokens,
            ttr,
            mtld,
            COALESCE(eval_fallback_used, 0) AS eval_fallback_used,
            valor_numerico,
            valor_texto
        FROM events
        ORDER BY id ASC
        """,
        "Descargar events.csv",
        "events.csv",
    ),
    (
        "nasa_tlx",
        """
        SELECT
            session_id,
            COALESCE(mental_demand, mental) AS mental_demand,
            COALESCE(physical_demand, fisica) AS physical_demand,
            COALESCE(temporal_demand, temporal) AS temporal_demand,
            COALESCE(performance_raw, rendimiento) AS performance_raw,
            COALESCE(performance_workload, 100.0 - COALESCE(performance_raw, rendimiento, 0.0)) AS performance_workload,
            COALESCE(effort, esfuerzo) AS effort,
            COALESCE(frustration, frustracion) AS frustration,
            rtlx,
            submitted_at
        FROM nasa_tlx
        ORDER BY submitted_at DESC
        """,
        "Descargar nasa_tlx.csv",
        "nasa_tlx.csv",
    ),
]

raw_sqlite_conn = db._ensure_live_raw_conn()
for col, (table_name, sql_query, btn_label, filename) in zip(export_cols, _csv_queries):
    with col:
        df_table = pd.read_sql(sql_query, raw_sqlite_conn)
        if df_table.empty:
            st.warning(f"La tabla `{table_name}` está vacía.")
        else:
            csv_bytes = df_table.to_csv(index=False, sep=",", header=True).encode("utf-8")
            st.download_button(
                label=btn_label,
                data=csv_bytes,
                file_name=filename,
                mime="text/csv",
                key=f"dl_{table_name}",
            )

# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------
st.markdown("---")
st.caption(
    "Dashboard de investigación para el proyecto de Fricción Epistémica en GovTech. "
    "Los datos se almacenan en `telemetry.db` (SQLite)."
)
