"""Plataforma de Estructuración Contractual — Flujo Piloto Estandarizado (Fase 3).

Interfaz minimalista y libre de fricción extrínseca para el experimento controlado A/B:
  1. Pantalla inicial en un solo paso:
     - ID de Participante (ej. P01)
     - Perfil profesional (Abogado/a, Ingeniero/a / Técnico TI, Financiero/a / Económico, Otro)
     - Experiencia en contratación pública (Menos de 1 año, 1 a 3 años, 3 a 5 años, Más de 5 años)
     - Condición experimental asignada (Condición A: Redacción Directa vs. Condición B: Comité Evaluador)
     - Modelo local fijo: `llama3.1:8b` (con embeddings `nomic-embed-text`)
     - Nota discreta: "Sesión anónima con fines académicos — procesamiento 100% local"
  2. Panel persistente de Insumos del Caso Maestro Único (Solo lectura):
     - Desplegable superior `st.expander("📋 Ver Insumos del Caso: Anexo Técnico y Estudio de Mercado (3 Cotizaciones)", expanded=False)`
     - Barra lateral compacta sin métricas internas que sesguen al participante
  3. Cajas de redacción justas para comparar Condición A vs. Condición B:
     - Umbral mínimo de 10 palabras en ambas condiciones
     - Cronómetro `draft_writing_time_s` activado exactamente al renderizar cada sección por primera vez
  4. Cierre con NASA-TLX (etiquetas de extremos explícitas, polaridad corregida) y descarga de
     "Borrador del Núcleo Argumentativo — Estudio Previo de Mínima Cuantía (Secciones 1 a 4)" (.md).
"""

from __future__ import annotations

import html
import importlib
import io
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
from langchain_chroma import Chroma  # noqa: E402
from langchain_ollama import OllamaEmbeddings, OllamaLLM  # noqa: E402

import config.pilot_case as _pilot_case_mod  # noqa: E402
import config.prompts as _prompts_mod  # noqa: E402
import config.sections as _sections_mod  # noqa: E402
import agents.nodes as _nodes_mod  # noqa: E402
import telemetry.storage as _tstorage_mod  # noqa: E402
import telemetry.tracker as _ttracker_mod  # noqa: E402

importlib.reload(_pilot_case_mod)
importlib.reload(_prompts_mod)
importlib.reload(_sections_mod)
importlib.reload(_nodes_mod)
importlib.reload(_tstorage_mod)
importlib.reload(_ttracker_mod)

from agents.dialectic import _route_by_condition  # noqa: E402
from agents.mental_state import EstadoMental  # noqa: E402
from agents.nodes import (  # noqa: E402
    FALLBACK_COMMITTEE_OBSERVATIONS,
    committee_node,
    evaluate_node,
    init_dependencies,
    retrieval_node,
    synthesis_node,
    tutor_node,
)
from config.pilot_case import (  # noqa: E402
    CASO_MAESTRO_TI,
    DEFAULT_LLM_MODEL,
    EMBEDDING_MODEL,
)
from config.sections import get_secciones_con_friccion  # noqa: E402
from telemetry.storage import TelemetryDB  # noqa: E402
from telemetry.tracker import TelemetryTracker, tokenize_words  # noqa: E402

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# -- Iconos y nombres de agentes --
AGENT_ICONS = {
    "juridico": "⚖️",
    "financiero": "💰",
    "tecnico": "🔧",
    "tutor": "📚",
}
AGENT_NAMES = {
    "juridico": "Auditor Jurídico",
    "financiero": "Auditor Financiero",
    "tecnico": "Auditor Técnico",
    "tutor": "Tutor Normativo (Andamiaje Pedagógico)",
}

PERFILES_LIST = [
    "Abogado/a",
    "Ingeniero/a / Técnico TI",
    "Financiero/a / Económico",
    "Otro",
]

EXPERIENCIA_LIST = [
    "Menos de 1 año",
    "1 a 3 años",
    "3 a 5 años",
    "Más de 5 años",
]

MIN_DRAFT_WORDS = 10
MIN_DEFENSE_WORDS = 12

# ---------------------------------------------------------------------------
# Configuración de página
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Estudio Previo Mínima Cuantía TI — Piloto Experimental",
    page_icon="🏛️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
<style>
    #MainMenu {visibility: hidden;}
    header {visibility: hidden;}
    .block-container {
        max-width: 1180px;
        padding-top: 1.3rem;
        padding-bottom: 2.5rem;
        padding-left: 2.2rem;
        padding-right: 2.2rem;
    }
    .top-banner {
        background: linear-gradient(135deg, #1e3a8a 0%, #1d4ed8 100%);
        color: #ffffff;
        padding: 1.15rem 1.6rem;
        border-radius: 12px;
        margin-bottom: 1.1rem;
        box-shadow: 0 4px 12px rgba(29, 78, 216, 0.12);
    }
    .top-banner h1 {
        color: #ffffff !important;
        font-size: 1.45rem !important;
        font-weight: 700 !important;
        margin: 0 0 0.25rem 0 !important;
        padding: 0 !important;
    }
    .top-banner p {
        color: #e0e7ff !important;
        font-size: 0.9rem !important;
        margin: 0 !important;
    }
    .card-box {
        background-color: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 12px;
        padding: 1.15rem 1.4rem;
        margin-bottom: 0.9rem;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    }
    .card-title {
        font-size: 1.05rem;
        font-weight: 700;
        color: #0f172a;
        margin-bottom: 0.2rem;
    }
    .card-subtitle {
        font-size: 0.88rem;
        color: #475569;
    }
    .stepper-row {
        display: flex;
        gap: 0.6rem;
        margin-bottom: 1.1rem;
        flex-wrap: wrap;
    }
    .step-pill {
        flex: 1;
        min-width: 180px;
        padding: 0.6rem 0.85rem;
        border-radius: 10px;
        font-size: 0.84rem;
        font-weight: 600;
        border: 1px solid #cbd5e1;
        background-color: #ffffff;
        color: #475569;
    }
    .step-pill.active {
        background-color: #eff6ff;
        border: 2px solid #1d4ed8;
        color: #1e3a8a;
    }
    .step-pill.done {
        background-color: #f0fdf4;
        border: 1px solid #16a34a;
        color: #15803d;
    }
    .agent-badge {
        display: inline-block;
        padding: 0.35rem 0.9rem;
        border-radius: 20px;
        font-size: 0.88rem;
        font-weight: 700;
        margin-bottom: 0.5rem;
    }
    .agent-juridico {
        background-color: #eff6ff;
        color: #1e40af;
        border: 1px solid #93c5fd;
    }
    .agent-financiero {
        background-color: #fefce8;
        color: #854d0e;
        border: 1px solid #fde047;
    }
    .agent-tecnico {
        background-color: #f0fdf4;
        color: #166534;
        border: 1px solid #86efac;
    }
    .agent-tutor {
        background-color: #faf5ff;
        color: #6b21a8;
        border: 1px solid #d8b4fe;
    }
    .success-box {
        padding: 1.35rem 1.5rem;
        border-radius: 10px;
        background-color: #ffffff;
        border: 1px solid #cbd5e1;
        border-left: 5px solid #16a34a;
        color: #0f172a;
        line-height: 1.65;
        font-size: 0.95rem;
        margin-top: 0.75rem;
        margin-bottom: 1rem;
        white-space: pre-wrap;
        box-shadow: 0 2px 6px rgba(15, 23, 42, 0.05);
    }
    .anonymous-note {
        font-size: 0.82rem;
        color: #64748b;
        text-align: center;
        margin-top: 0.65rem;
    }
    .stButton>button {
        border-radius: 8px;
        font-weight: 600;
    }
</style>
""",
    unsafe_allow_html=True,
)


def _fmt_cop(val: float) -> str:
    """Formatea un valor en pesos colombianos con puntos de mil (ej: COP 28.000.000)."""
    return f"COP {val:,.0f}".replace(",", ".")


def _escape_dollar_for_markdown(texto: str) -> str:
    """Escapa el signo `$` como `\\$` para evitar que `st.markdown()` renderice fragmentos como ecuaciones LaTeX."""
    if not texto:
        return ""
    return texto.replace("\\$", "$").replace("$", "\\$")


# ---------------------------------------------------------------------------
# Inicialización del motor local (fijo en llama3.1:8b + nomic-embed-text)
# ---------------------------------------------------------------------------
CHROMA_PATH = PROJECT_ROOT / "chroma_db"


@st.cache_resource
def load_vector_db():
    try:
        embeddings = OllamaEmbeddings(model=EMBEDDING_MODEL)
        db = Chroma(persist_directory=str(CHROMA_PATH), embedding_function=embeddings)
        retriever = db.as_retriever(search_kwargs={"k": 5})
        return retriever, db
    except Exception as e:
        st.error(f"❌ Error al conectar con ChromaDB / Ollama Embeddings ({EMBEDDING_MODEL}): {e}")
        st.stop()


@st.cache_resource
def load_llm(model_name: str = DEFAULT_LLM_MODEL):
    try:
        return OllamaLLM(model=model_name, temperature=0.15, num_predict=650, timeout=120)
    except Exception as e:
        st.error(f"❌ Error al conectar con el modelo Ollama '{model_name}': {e}")
        st.stop()


@st.cache_resource
def load_system_for_model(model_name: str = DEFAULT_LLM_MODEL):
    try:
        retriever, db = load_vector_db()
        llm = load_llm(model_name)
        init_dependencies(llm, retriever, db=db)
        return llm, retriever, db
    except Exception as e:
        st.error(f"❌ Error al inicializar sistema con '{model_name}': {e}")
        st.stop()


@st.cache_resource
def get_telemetry():
    telemetry_db = TelemetryDB()
    return TelemetryTracker(db=telemetry_db)


llm, retriever, db = load_system_for_model(DEFAULT_LLM_MODEL)
if getattr(llm, "num_predict", None) != 650:
    load_llm.clear()
    load_system_for_model.clear()
    llm, retriever, db = load_system_for_model(DEFAULT_LLM_MODEL)
init_dependencies(llm, retriever, db=db)
tracker = get_telemetry()
if (
    tracker.__class__ is not TelemetryTracker
    or tracker._db.__class__ is not TelemetryDB
    or not hasattr(tracker, "record_evaluation_result")
    or not hasattr(tracker, "record_draft_writing_time")
    or not hasattr(tracker._db, "get_writing_time_comparison_by_condition")
    or not hasattr(tracker._db, "get_tutor_activation_stats")
    or not hasattr(tracker._db, "archive_and_reset_db")
    or not hasattr(tracker._db, "_reconnect")
):
    get_telemetry.clear()
    tracker = get_telemetry()

# ---------------------------------------------------------------------------
# Inicialización garantizada de todas las variables de st.session_state
# ---------------------------------------------------------------------------
SECCIONES_FRICCION = get_secciones_con_friccion()


def _init_session() -> None:
    defaults = {
        "condition": "B",
        "step": "setup",
        "seccion_index": 0,
        "llm_model": DEFAULT_LLM_MODEL,
        "entidad": CASO_MAESTRO_TI["entidad"],
        "modalidad": CASO_MAESTRO_TI["modalidad"],
        "objeto": CASO_MAESTRO_TI["objeto"],
        "presupuesto": float(CASO_MAESTRO_TI["cdp_maximo"]),
        "codigos_unspsc": list(CASO_MAESTRO_TI["codigos_unspsc"]),
        "referencias_seleccionadas": [],
        "caso_piloto_id": CASO_MAESTRO_TI["id"],
        "anexo_tecnico_insumo": CASO_MAESTRO_TI["resumen_anexo_tecnico"],
        "cascada_estudio_mercado": CASO_MAESTRO_TI["cascada_estudio_mercado"],
        "participant_id": "P01",
        "perfil_participante": PERFILES_LIST[0],
        "experiencia_anos": EXPERIENCIA_LIST[1],
        "consentimiento_informado": True,
        "borrador_usuario": "",
        "observacion_actual": "",
        "pregunta_adversario": "",
        "texto_final": "",
        "defensas": [],
        "observaciones": [],
        "contexto_normativo": "",
        "fuentes": [],
        "max_iteraciones": 3,
        "auditor_idx": 0,
        "auditor_actual": SECCIONES_FRICCION[0].agentes_friccion[0] if SECCIONES_FRICCION else "juridico",
        "agente_actual": SECCIONES_FRICCION[0].agentes_friccion[0] if SECCIONES_FRICCION else "juridico",
        "last_committee_agent": SECCIONES_FRICCION[0].agentes_friccion[0] if SECCIONES_FRICCION else "juridico",
        "ultimo_motivo_rechazo": "",
        "tutor_hint": "",
        "tutor_activado": False,
        "eval_fallback_used": False,
        "estado_mental": EstadoMental(),
        "secciones_completadas": {},
        "telemetry_session_id": None,
        "draft_timer_started_for_section": None,
        "draft_start_ts": None,
        "friction_start_ts": None,
        "question_shown_at": None,
        "is_evaluating_defense": False,
        "pending_defense_submission": None,
        "defense_warning_msg": "",
        "tlx_submitted": False,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


_init_session()


def _get_current_section():
    idx = st.session_state.seccion_index
    if 0 <= idx < len(SECCIONES_FRICCION):
        return SECCIONES_FRICCION[idx]
    return None


def _reset_section_state() -> None:
    """Resetea el estado al pasar a una nueva sección y limpia motivos y pistas de rondas previas."""
    st.session_state.borrador_usuario = ""
    st.session_state.observacion_actual = ""
    st.session_state.pregunta_adversario = ""
    st.session_state.texto_final = ""
    st.session_state.defensas = []
    st.session_state.observaciones = []
    st.session_state.contexto_normativo = ""
    st.session_state.fuentes = []
    st.session_state.auditor_idx = 0
    st.session_state.ultimo_motivo_rechazo = ""
    st.session_state.tutor_hint = ""
    st.session_state.tutor_activado = False
    st.session_state.eval_fallback_used = False
    st.session_state.draft_timer_started_for_section = None
    st.session_state.draft_start_ts = None
    st.session_state.friction_start_ts = None
    st.session_state.question_shown_at = None
    st.session_state.is_evaluating_defense = False
    st.session_state.pending_defense_submission = None
    st.session_state.defense_warning_msg = ""
    st.session_state.step = "ideacion"


def _build_graph_state() -> dict:
    seccion = _get_current_section()
    defensas_sec = list(st.session_state.get("defensas", []))
    auditor_act = st.session_state.get("auditor_actual") or st.session_state.get("agente_actual") or "juridico"
    return {
        "config": {
            "entidad": st.session_state.get("entidad", CASO_MAESTRO_TI["entidad"]),
            "modalidad": st.session_state.get("modalidad", CASO_MAESTRO_TI["modalidad"]),
            "objeto": st.session_state.get("objeto", CASO_MAESTRO_TI["objeto"]),
            "presupuesto": float(st.session_state.get("presupuesto", CASO_MAESTRO_TI["cdp_maximo"])),
            "codigos_unspsc": list(st.session_state.get("codigos_unspsc", CASO_MAESTRO_TI["codigos_unspsc"])),
            "referencias_seleccionadas": st.session_state.get("referencias_seleccionadas", []),
            "anexo_tecnico_insumo": st.session_state.get("anexo_tecnico_insumo", CASO_MAESTRO_TI["resumen_anexo_tecnico"]),
            "cascada_estudio_mercado": st.session_state.get("cascada_estudio_mercado", CASO_MAESTRO_TI["cascada_estudio_mercado"]),
        },
        "condition": st.session_state.get("condition") or "B",
        "seccion_actual": seccion.id if seccion else "",
        "seccion_nombre": seccion.nombre if seccion else "",
        "borrador_usuario": st.session_state.borrador_usuario,
        "contexto_normativo": st.session_state.contexto_normativo,
        "fuentes": st.session_state.fuentes,
        "agente_actual": auditor_act,
        "observaciones_auditor": list(st.session_state.observaciones),
        "defensas_usuario": defensas_sec,
        "iteracion_actual": len(defensas_sec),
        "max_iteraciones": 3,
        "tutor_activado": st.session_state.tutor_activado,
        "motivo_evaluacion": st.session_state.get("ultimo_motivo_rechazo", ""),
        "secciones_completadas": dict(st.session_state.get("secciones_completadas", {})),
    }


def _render_case_inputs_expander(expanded: bool = False) -> None:
    """Renderiza el panel persistente de solo lectura con los Insumos del Caso Maestro Único."""
    with st.expander(
        "📋 Ver Insumos del Caso: Anexo Técnico y Estudio de Mercado (3 Cotizaciones)",
        expanded=expanded,
    ):
        st.markdown(
            f"**Entidad:** {CASO_MAESTRO_TI['entidad']}  \n"
            f"**Modalidad:** {CASO_MAESTRO_TI['modalidad']}  \n"
            f"**Objeto Base:** {CASO_MAESTRO_TI['objeto']}  \n"
            f"**Códigos UNSPSC:** `81112300` (Mantenimiento de hardware informático), "
            f"`43211600` (Accesorios de equipo informático)  \n"
            f"**CDP Máximo Disponible:** **{_fmt_cop(CASO_MAESTRO_TI['cdp_maximo'])}** (IVA incluido)"
        )

        st.markdown("#### 🔧 Insumo 1 — Anexo Técnico (4 Ítems Cumple / No cumple)")
        df_anexo = pd.DataFrame(
            [
                {
                    "Ítem": f"Ítem {it['item']}",
                    "Componente Técnico": it["nombre"],
                    "Verificación": it["requisito"],
                    "Especificación y Condición Obligatoria": it["descripcion"],
                }
                for it in CASO_MAESTRO_TI["insumo_1_anexo_tecnico_items"]
            ]
        )
        st.dataframe(df_anexo, use_container_width=True, hide_index=True)

        st.markdown("#### 💰 Insumo 2 — Extracto de Análisis del Sector y Estudio de Mercado")
        st.markdown(f"- **Verificación TVEC:** {CASO_MAESTRO_TI['verificacion_tvec']}")
        st.markdown(f"- **Referencia histórica SECOP II:** {CASO_MAESTRO_TI['referencia_historica_secop']}")

        df_cot = pd.DataFrame(
            [
                {
                    "Proveedor": c["proveedor"],
                    "Mant. Preventivo": _fmt_cop(c["mantenimiento_preventivo"]),
                    "Mant. Correctivo": _fmt_cop(c["mantenimiento_correctivo"]),
                    "Repuestos (Monto Agotable)": _fmt_cop(c["bolsa_repuestos"]),
                    "Gestión RAEE": _fmt_cop(c["gestion_raee"]),
                    "Total (IVA Incluido)": _fmt_cop(c["total_iva_incluido"]),
                    "Observación Técnica / Comercial": c["observacion"],
                }
                for c in CASO_MAESTRO_TI["cotizaciones_mercado"]
            ]
        )
        st.dataframe(df_cot, use_container_width=True, hide_index=True)


def _render_participant_sidebar() -> None:
    """Muestra en la barra lateral izquierda un resumen compacto del caso sin métricas internas que sesguen al participante."""
    total_secs = len(SECCIONES_FRICCION)
    if st.session_state.step == "resumen_final":
        progreso_lbl = f"Completado ({total_secs} de {total_secs})"
        progreso_pct = 1.0
    else:
        curr_num = min(st.session_state.seccion_index + 1, total_secs)
        progreso_lbl = f"Sección {curr_num} de {total_secs}"
        progreso_pct = len(st.session_state.secciones_completadas) / total_secs if total_secs > 0 else 0.0

    with st.sidebar:
        st.markdown("### 🏛️ Ficha del Caso Piloto")
        st.progress(progreso_pct, text=f"Progreso: {progreso_lbl}")
        st.markdown(
            f"**Modalidad:** Mínima Cuantía  \n"
            f"**Presupuesto CDP:** {_fmt_cop(CASO_MAESTRO_TI['cdp_maximo'])} (IVA incl.)  \n"
            f"**Códigos UNSPSC:**  \n"
            f"- `81112300` (Mantenimiento hardware)  \n"
            f"- `43211600` (Accesorios informáticos)"
        )
        st.markdown("---")
        st.markdown("**Secciones del Estudio Previo:**")
        for idx, sec in enumerate(SECCIONES_FRICCION, 1):
            if sec.id in st.session_state.secciones_completadas:
                st.markdown(f"✅ **{idx}.** {sec.nombre}")
            elif st.session_state.step != "resumen_final" and (idx - 1) == st.session_state.seccion_index:
                st.markdown(f"🔵 **{idx}. {sec.nombre}**")
            else:
                st.markdown(f"⚪ {idx}. {sec.nombre}")
        st.markdown("---")
        st.caption("Sesión anónima con fines académicos — procesamiento 100% local.")


def _build_markdown_export(
    secciones_map: dict[str, str] | None = None,
    participant_id: str | None = None,
) -> str:
    """Construye el archivo Markdown 'Borrador del Núcleo Argumentativo — Estudio Previo de Mínima Cuantía (Secciones 1 a 4)'."""
    fecha_hoy = datetime.now().strftime("%Y-%m-%d")
    sec_data = secciones_map if secciones_map is not None else st.session_state.get("secciones_completadas", {})
    pid = participant_id if participant_id is not None else st.session_state.get("participant_id", "P01")
    lines = [
        "# Borrador del Núcleo Argumentativo — Estudio Previo de Mínima Cuantía (Secciones 1 a 4)",
        "",
        "## Datos Base del Caso Estandarizado",
        f"- **Entidad:** {CASO_MAESTRO_TI['entidad']}",
        f"- **Modalidad:** {CASO_MAESTRO_TI['modalidad']}",
        f"- **Objeto Base:** {CASO_MAESTRO_TI['objeto']}",
        "- **Códigos UNSPSC:** `81112300` (Mantenimiento de hardware informático), `43211600` (Accesorios de equipo informático)",
        f"- **CDP Máximo Disponible:** {_fmt_cop(CASO_MAESTRO_TI['cdp_maximo'])} (IVA incluido)",
        f"- **ID de Participante:** {pid}",
        f"- **Fecha de Generación:** {fecha_hoy}",
        "",
        "---",
        "",
    ]
    for idx, seccion in enumerate(SECCIONES_FRICCION, 1):
        texto = (sec_data.get(seccion.id, "") or "").strip()
        lines.append(f"## Sección {idx}. {seccion.nombre}")
        lines.append("")
        lines.append(texto if texto else "*Sección sin texto registrado.*")
        lines.append("")
        lines.append("---")
        lines.append("")
    return "\n".join(lines)


def _build_docx_export(
    secciones_map: dict[str, str] | None = None,
    participant_id: str | None = None,
) -> bytes:
    """Genera en memoria un documento Word (.docx) sobrio y limpio usando `python-docx`
    exclusivamente con los Datos Base del Caso Maestro TI y las Secciones 1 a 4 completadas.
    """
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt, RGBColor

    fecha_hoy = datetime.now().strftime("%Y-%m-%d")
    sec_data = secciones_map if secciones_map is not None else st.session_state.get("secciones_completadas", {})
    pid = participant_id if participant_id is not None else st.session_state.get("participant_id", "P01")

    doc = Document()
    for doc_sec in doc.sections:
        doc_sec.top_margin = Inches(1.0)
        doc_sec.bottom_margin = Inches(1.0)
        doc_sec.left_margin = Inches(1.0)
        doc_sec.right_margin = Inches(1.0)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(11)
    normal_style.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

    # Título principal
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_after = Pt(4)
    r_title = p_title.add_run(
        "Borrador del Núcleo Argumentativo — Estudio Previo de Mínima Cuantía (Secciones 1 a 4)"
    )
    r_title.bold = True
    r_title.font.name = "Calibri"
    r_title.font.size = Pt(15)
    r_title.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(14)
    r_sub = p_sub.add_run("Caso Estandarizado de Investigación en Contratación Estatal Colombiana (Dominio TI)")
    r_sub.italic = True
    r_sub.font.name = "Calibri"
    r_sub.font.size = Pt(10)
    r_sub.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    # Subtítulo de Datos Base
    p_base_hdr = doc.add_paragraph()
    p_base_hdr.paragraph_format.space_before = Pt(4)
    p_base_hdr.paragraph_format.space_after = Pt(6)
    r_base_hdr = p_base_hdr.add_run("Datos Base del Caso Estandarizado")
    r_base_hdr.bold = True
    r_base_hdr.font.name = "Calibri"
    r_base_hdr.font.size = Pt(12.5)
    r_base_hdr.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)

    datos_filas = [
        ("Entidad", CASO_MAESTRO_TI["entidad"]),
        ("Modalidad", CASO_MAESTRO_TI["modalidad"]),
        ("Objeto Base", CASO_MAESTRO_TI["objeto"]),
        (
            "Códigos UNSPSC",
            "81112300 (Mantenimiento de hardware informático), 43211600 (Accesorios de equipo informático)",
        ),
        ("CDP Máximo Disponible", f"{_fmt_cop(CASO_MAESTRO_TI['cdp_maximo'])} (IVA incluido)"),
        ("ID de Participante", str(pid)),
        ("Fecha de Generación", fecha_hoy),
    ]

    table = doc.add_table(rows=len(datos_filas), cols=2)
    table.style = "Table Grid"
    for row_idx, (label, val) in enumerate(datos_filas):
        cell_lbl, cell_val = table.rows[row_idx].cells
        cell_lbl.width = Inches(2.1)
        cell_val.width = Inches(4.4)

        tc_pr = cell_lbl._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:fill"), "F1F5F9")
        tc_pr.append(shd)

        p_l = cell_lbl.paragraphs[0]
        p_l.paragraph_format.space_before = Pt(3)
        p_l.paragraph_format.space_after = Pt(3)
        r_l = p_l.add_run(label)
        r_l.bold = True
        r_l.font.name = "Calibri"
        r_l.font.size = Pt(10.5)

        p_v = cell_val.paragraphs[0]
        p_v.paragraph_format.space_before = Pt(3)
        p_v.paragraph_format.space_after = Pt(3)
        r_v = p_v.add_run(str(val))
        r_v.font.name = "Calibri"
        r_v.font.size = Pt(10.5)

    doc.add_paragraph().paragraph_format.space_after = Pt(6)

    # Secciones 1 a 4
    for idx, seccion in enumerate(SECCIONES_FRICCION, 1):
        p_sec = doc.add_paragraph()
        p_sec.paragraph_format.space_before = Pt(12)
        p_sec.paragraph_format.space_after = Pt(5)
        p_sec.paragraph_format.keep_with_next = True
        r_sec = p_sec.add_run(f"Sección {idx}. {seccion.nombre}")
        r_sec.bold = True
        r_sec.font.name = "Calibri"
        r_sec.font.size = Pt(12.5)
        r_sec.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)

        texto_sec = (sec_data.get(seccion.id, "") or "").strip()
        if not texto_sec:
            p_empty = doc.add_paragraph()
            p_empty.paragraph_format.space_after = Pt(6)
            r_empty = p_empty.add_run("Sección sin texto registrado.")
            r_empty.italic = True
            r_empty.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)
        else:
            bloques = [b.strip() for b in texto_sec.split("\n\n") if b.strip()]
            if len(bloques) == 1 and "\n" in bloques[0]:
                bloques = [b.strip() for b in bloques[0].splitlines() if b.strip()]
            for bloque in bloques:
                p_body = doc.add_paragraph()
                p_body.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p_body.paragraph_format.line_spacing = 1.15
                p_body.paragraph_format.space_after = Pt(6)
                r_body = p_body.add_run(bloque)
                r_body.font.name = "Calibri"
                r_body.font.size = Pt(11)

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


# ===========================================================================
# ENCABEZADO SUPERIOR
# ===========================================================================
st.markdown(
    """
    <div class="top-banner">
        <h1>🏛️ Estructuración de Estudios Previos — Caso Piloto de Mínima Cuantía (TI)</h1>
        <p>Redacción del núcleo argumentativo (Secciones 1 a 4) a partir del Anexo Técnico y del Estudio de Mercado</p>
    </div>
    """,
    unsafe_allow_html=True,
)

# ===========================================================================
# 1. PANTALLA INICIAL MINIMALISTA (UN SOLO PASO)
# ===========================================================================
if st.session_state.step == "setup":
    _, center_col, _ = st.columns([0.15, 0.70, 0.15])
    with center_col:
        st.markdown(
            """
            <div class="card-box">
                <div class="card-title">🧑‍⚖️ Inicio de Sesión del Caso Piloto</div>
                <div class="card-subtitle">
                    Complete los 4 campos de identificación asignados para iniciar la estructuración del Caso Maestro de Mínima Cuantía en TI.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        col_f1, col_f2 = st.columns(2)
        with col_f1:
            pid_input = st.text_input(
                "ID de Participante:",
                value=st.session_state.get("participant_id", "P01"),
                placeholder="Ej. P01",
                key="setup_pid_input",
            ).strip()
            st.session_state["participant_id"] = pid_input

            curr_prof = st.session_state.get("perfil_participante", PERFILES_LIST[0])
            prof_idx = PERFILES_LIST.index(curr_prof) if curr_prof in PERFILES_LIST else 0
            st.session_state["perfil_participante"] = st.selectbox(
                "Perfil profesional:",
                PERFILES_LIST,
                index=prof_idx,
                key="setup_profile_select",
            )

        with col_f2:
            curr_exp = st.session_state.get("experiencia_anos", EXPERIENCIA_LIST[1])
            exp_idx = EXPERIENCIA_LIST.index(curr_exp) if curr_exp in EXPERIENCIA_LIST else 1
            st.session_state["experiencia_anos"] = st.selectbox(
                "Experiencia en contratación pública:",
                EXPERIENCIA_LIST,
                index=exp_idx,
                key="setup_exp_select",
            )

            cond_options = {
                "Condición A (Redacción Directa)": "A",
                "Condición B (Comité Evaluador)": "B",
            }
            curr_cond = st.session_state.get("condition", "B")
            default_cond_idx = 0 if curr_cond == "A" else 1
            cond_label = st.selectbox(
                "Condición asignada por el investigador:",
                list(cond_options.keys()),
                index=default_cond_idx,
                key="setup_cond_select",
            )
            st.session_state["condition"] = cond_options[cond_label]

        _render_case_inputs_expander(expanded=False)

        can_start = bool(st.session_state["participant_id"])
        if not can_start:
            st.warning("⚠️ Ingrese su **ID de Participante** (ej. `P01`) para continuar.")

        if st.button(
            "Iniciar Estructuración del Caso Piloto",
            type="primary",
            disabled=not can_start,
            use_container_width=True,
        ):
            # Cargar automáticamente el Caso Maestro Único de Mínima Cuantía TI
            st.session_state["entidad"] = CASO_MAESTRO_TI["entidad"]
            st.session_state["modalidad"] = CASO_MAESTRO_TI["modalidad"]
            st.session_state["objeto"] = CASO_MAESTRO_TI["objeto"]
            st.session_state["presupuesto"] = float(CASO_MAESTRO_TI["cdp_maximo"])
            st.session_state["codigos_unspsc"] = list(CASO_MAESTRO_TI["codigos_unspsc"])
            st.session_state["caso_piloto_id"] = CASO_MAESTRO_TI["id"]
            st.session_state["anexo_tecnico_insumo"] = CASO_MAESTRO_TI["resumen_anexo_tecnico"]
            st.session_state["cascada_estudio_mercado"] = CASO_MAESTRO_TI["cascada_estudio_mercado"]
            st.session_state["llm_model"] = DEFAULT_LLM_MODEL

            st.session_state.step = "ideacion"
            st.session_state.seccion_index = 0
            st.session_state.defensas = []
            st.session_state.observaciones = []
            st.session_state.observacion_actual = ""
            st.session_state.pregunta_adversario = ""
            st.session_state.auditor_idx = 0
            st.session_state.ultimo_motivo_rechazo = ""
            st.session_state.tutor_hint = ""
            st.session_state.tutor_activado = False
            st.session_state.draft_timer_started_for_section = None
            st.session_state.draft_start_ts = None
            st.session_state.friction_start_ts = None
            st.session_state.question_shown_at = None
            st.session_state.is_evaluating_defense = False
            st.session_state.pending_defense_submission = None
            st.session_state.defense_warning_msg = ""

            sid = tracker.start_session(
                modalidad=CASO_MAESTRO_TI["modalidad"],
                objeto=CASO_MAESTRO_TI["objeto"],
                presupuesto=float(CASO_MAESTRO_TI["cdp_maximo"]),
                total_secciones=len(SECCIONES_FRICCION),
                condition=st.session_state["condition"],
                participant_id=st.session_state["participant_id"],
                participant_profile=st.session_state["perfil_participante"],
                procurement_experience=st.session_state["experiencia_anos"],
                model_name=DEFAULT_LLM_MODEL,
                perfil_participante=st.session_state["perfil_participante"],
                experiencia_anos=st.session_state["experiencia_anos"],
                consentimiento_informado=True,
                caso_piloto=CASO_MAESTRO_TI["id"],
                modelo_llm=DEFAULT_LLM_MODEL,
            )
            st.session_state.telemetry_session_id = sid

            primera_seccion = SECCIONES_FRICCION[0]
            st.session_state.estado_mental.iniciar_seccion(primera_seccion.id)
            primer_auditor = (
                primera_seccion.agentes_friccion[0]
                if primera_seccion.agentes_friccion
                else "juridico"
            )
            st.session_state.auditor_actual = primer_auditor
            st.session_state.agente_actual = primer_auditor
            st.session_state.last_committee_agent = primer_auditor
            st.rerun()

        st.markdown(
            '<div class="anonymous-note">Sesión anónima con fines académicos — procesamiento 100% local</div>',
            unsafe_allow_html=True,
        )

# ===========================================================================
# 2. FLUJO DE LAS 4 SECCIONES Y CIERRE
# ===========================================================================
else:
    _render_participant_sidebar()

    seccion_actual = _get_current_section()
    if seccion_actual is None:
        st.session_state.step = "resumen_final"

    if st.session_state.step != "resumen_final" and seccion_actual is not None:
        # Barra superior de progreso de las 4 secciones
        pills_html = []
        for i, sec in enumerate(SECCIONES_FRICCION):
            if sec.id in st.session_state.secciones_completadas:
                cls = "step-pill done"
                prefix = f"✅ Sección {i + 1}"
            elif i == st.session_state.seccion_index:
                cls = "step-pill active"
                prefix = f"🔵 Sección {i + 1}"
            else:
                cls = "step-pill"
                prefix = f"⚪ Sección {i + 1}"
            pills_html.append(
                f'<div class="{cls}">{prefix}: {html.escape(sec.nombre)}</div>'
            )
        st.markdown(
            f'<div class="stepper-row">{"".join(pills_html)}</div>',
            unsafe_allow_html=True,
        )

        # Panel persistente de Insumos del Caso (Solo lectura, colapsado por defecto)
        _render_case_inputs_expander(expanded=False)

        idx = st.session_state.seccion_index
        st.markdown(
            f"""
            <div class="card-box">
                <div class="card-title">✍️ Sección {idx + 1} de {len(SECCIONES_FRICCION)}: {html.escape(seccion_actual.nombre)}</div>
                <div class="card-subtitle">{html.escape(seccion_actual.descripcion)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # -------------------------------------------------------------------
        # FASE A: IDEACIÓN / REDACCIÓN DEL BORRADOR INICIAL
        # -------------------------------------------------------------------
        if st.session_state.step == "ideacion":
            # Asegurar que el cronómetro de draft_writing_time_s arranque exactamente
            # cuando se renderiza cada sección por primera vez (aislado en st.session_state)
            if (
                st.session_state.get("draft_timer_started_for_section") != seccion_actual.id
                or st.session_state.get("draft_start_ts") is None
            ):
                st.session_state["draft_start_ts"] = time.time()
                tracker.start_draft_timer()
                st.session_state["draft_timer_started_for_section"] = seccion_actual.id

            if st.session_state.condition == "A":
                st.info(
                    "💡 **Instrucción:** Escriba sus ideas o indicaciones para esta sección y el asistente redactará el texto formal.\n\n"
                    f"*Guía temática de la sección:* {seccion_actual.instruccion_usuario}"
                )
            else:
                st.info(f"📌 **Guía para estructurar esta sección:**\n\n{seccion_actual.instruccion_usuario}")

            borrador = st.text_area(
                "Escriba aquí su borrador o indicaciones para esta sección (mínimo 10 palabras):",
                height=190,
                key=f"borrador_input_{seccion_actual.id}",
                placeholder="Redacte sus argumentos o indicaciones apoyándose en los Insumos del Caso (Anexo Técnico y Estudio de Mercado)...",
            )

            word_count_now = len(tokenize_words(borrador))
            st.caption(f"Palabras escritas: **{word_count_now}** (mínimo requerido: {MIN_DRAFT_WORDS} palabras).")

            btn_label = (
                "Enviar Borrador al Comité Evaluador →"
                if st.session_state.condition == "B"
                else "Generar Texto Formal de la Sección →"
            )
            if st.button(btn_label, type="primary", use_container_width=True):
                if word_count_now < MIN_DRAFT_WORDS:
                    st.warning(
                        f"⚠️ Por favor escriba al menos **{MIN_DRAFT_WORDS} palabras** antes de enviar "
                        f"(actualmente tiene {word_count_now})."
                    )
                else:
                    st.session_state.borrador_usuario = borrador
                    sid = st.session_state.get("telemetry_session_id")
                    cond = st.session_state.get("condition")
                    draft_ts = st.session_state.get("draft_start_ts")
                    elapsed_draft = (
                        max(0.0, time.time() - float(draft_ts))
                        if draft_ts is not None
                        else None
                    )
                    tracker.record_draft_writing_time(
                        seccion=seccion_actual.id,
                        elapsed_override_s=elapsed_draft,
                        session_id=sid,
                        condition=cond,
                    )
                    st.session_state["draft_start_ts"] = None
                    tracker.record_text_metrics(
                        seccion=seccion_actual.id,
                        fase="borrador",
                        texto=borrador,
                        session_id=sid,
                        condition=cond,
                    )

                    state = _build_graph_state()
                    state["borrador_usuario"] = borrador
                    next_entry = _route_by_condition(state)

                    if next_entry == "synthesis":
                        with st.spinner("Redactando el texto formal de la sección..."):
                            try:
                                synth_result = synthesis_node(state)
                                st.session_state.texto_final = synth_result["texto_final"]
                                st.session_state.estado_mental.finalizar(seccion_actual.id)
                                tracker.record_section_complete(
                                    seccion_actual.id,
                                    session_id=sid,
                                    condition=cond,
                                    texto_final=st.session_state.texto_final,
                                )
                                st.session_state.step = "sintesis"
                            except Exception as e:
                                logger.error("Error en síntesis directa (Condición A): %s", e)
                                st.error(f"Error: {e}. Verifique que Ollama esté corriendo.")
                                st.session_state.step = "ideacion"
                    else:
                        # Entrada inicial a la sección en Condición B: limpiar estado previo de fricción
                        auditores_sec = seccion_actual.agentes_friccion or ["juridico"]
                        primer_rol = auditores_sec[0]
                        st.session_state["defensas"] = []
                        st.session_state["observaciones"] = []
                        st.session_state["auditor_idx"] = 0
                        st.session_state["auditor_actual"] = primer_rol
                        st.session_state["agente_actual"] = primer_rol
                        st.session_state["last_committee_agent"] = primer_rol
                        st.session_state["ultimo_motivo_rechazo"] = ""
                        st.session_state["tutor_hint"] = ""
                        st.session_state["tutor_activado"] = False
                        st.session_state["defense_warning_msg"] = ""
                        st.session_state.step = "friccion"

                        with st.spinner("El Comité Evaluador está revisando su borrador..."):
                            try:
                                state = _build_graph_state()
                                state["borrador_usuario"] = borrador
                                state["agente_actual"] = primer_rol
                                state.update(retrieval_node(state))
                                state.update(committee_node(state))

                                obs_inicial = state["observaciones_auditor"][-1]
                                st.session_state["observacion_actual"] = obs_inicial
                                st.session_state["pregunta_adversario"] = obs_inicial
                                st.session_state["observaciones"] = list(state["observaciones_auditor"])
                                st.session_state["contexto_normativo"] = state.get("contexto_normativo", "")
                                st.session_state["fuentes"] = state.get("fuentes", [])

                                now_q = time.time()
                                st.session_state["question_shown_at"] = now_q
                                st.session_state["friction_start_ts"] = now_q
                                tracker.start_friction_timer()
                            except Exception as e:
                                logger.error("Error en auditoría inicial: %s", e)
                                st.error(f"Error: {e}. Verifique que Ollama esté corriendo.")
                                st.session_state.step = "ideacion"

                    st.rerun()

        # -------------------------------------------------------------------
        # FASE B: FRICCIÓN CON EL COMITÉ EVALUADOR (SOLO CONDICIÓN B)
        # -------------------------------------------------------------------
        elif st.session_state.step == "friccion":
            defensas_seccion = st.session_state["defensas"]

            # Resguardo determinista incondicional: jamás permitir una 4ª defensa
            if len(defensas_seccion) >= 3:
                with st.spinner("Consolidando redacción formal de la sección..."):
                    synth_state = _build_graph_state()
                    synth_result = synthesis_node(synth_state)
                    st.session_state.texto_final = synth_result["texto_final"]
                st.session_state.estado_mental.finalizar(seccion_actual.id)
                tracker.record_section_complete(
                    seccion_actual.id,
                    session_id=st.session_state.get("telemetry_session_id"),
                    condition=st.session_state.get("condition"),
                    texto_final=st.session_state.texto_final,
                )
                st.session_state.step = "sintesis"
                st.rerun()

            if st.session_state.get("question_shown_at") is None:
                now_q = time.time()
                st.session_state["question_shown_at"] = now_q
                st.session_state["friction_start_ts"] = now_q

            intentos_realizados = len(defensas_seccion)
            ronda_actual = min(intentos_realizados + 1, 3)
            st.progress(
                ronda_actual / 3.0,
                text=f"Ronda de Revisión {ronda_actual} de 3",
            )

            with st.expander("📄 Ver mi borrador inicial de esta sección", expanded=False):
                st.write(st.session_state.borrador_usuario)

            if st.session_state.fuentes or st.session_state.contexto_normativo:
                with st.expander("📚 Ver fragmentos y documentos normativos consultados por el Comité", expanded=False):
                    if st.session_state.fuentes:
                        st.markdown("**Fuentes normativas recuperadas:**")
                        for fuente in st.session_state.fuentes:
                            st.markdown(f"- `{Path(fuente).name}`")
                    if st.session_state.contexto_normativo:
                        st.markdown("**Extracto normativo:**")
                        st.caption(st.session_state.contexto_normativo[:2500])

            if st.session_state.get("ultimo_motivo_rechazo"):
                st.caption(
                    f"ℹ️ **Punto pendiente de la ronda anterior:** {st.session_state['ultimo_motivo_rechazo']}"
                )

            if st.session_state.get("tutor_hint"):
                st.info(st.session_state["tutor_hint"])

            auditor_rol = st.session_state.get("auditor_actual") or st.session_state.get("agente_actual") or "juridico"
            obs_mostrar = st.session_state.get("observacion_actual") or st.session_state.get("pregunta_adversario") or ""
            icon = AGENT_ICONS.get(auditor_rol, "🏛️")
            name = AGENT_NAMES.get(auditor_rol, auditor_rol.title())
            st.markdown(
                f'<span class="agent-badge agent-{auditor_rol}">{icon} {name}</span>',
                unsafe_allow_html=True,
            )
            st.markdown(f"**Observación del {name}:**")
            st.warning(obs_mostrar)

            defensa_widget_key = f"defensa_input_{seccion_actual.id}_{intentos_realizados}"
            is_locked = bool(st.session_state.get("is_evaluating_defense", False))

            defensa = st.text_area(
                "Escriba su respuesta o justificación (mínimo 12 palabras — haga clic fuera del cuadro o pulse Cmd/Ctrl+Enter para actualizar el contador):",
                height=160,
                key=defensa_widget_key,
                disabled=is_locked,
                placeholder="Argumente de manera concreta y fundamentada cómo resuelve el vacío señalado...",
            )

            def_word_count = len(tokenize_words(defensa))
            st.caption(
                f"Palabras escritas en su respuesta: **{def_word_count}** "
                f"(mínimo requerido: {MIN_DEFENSE_WORDS} palabras)."
            )

            if st.session_state.get("defense_warning_msg"):
                st.warning(st.session_state["defense_warning_msg"])

            def _on_submit_defense_click(widget_key: str) -> None:
                if st.session_state.get("is_evaluating_defense", False) or st.session_state.get("pending_defense_submission") is not None:
                    return
                raw_def = (st.session_state.get(widget_key) or "").strip()
                wc = len(tokenize_words(raw_def))
                if wc < MIN_DEFENSE_WORDS:
                    st.session_state["defense_warning_msg"] = (
                        f"⚠️ Por favor fundamente su respuesta con al menos **{MIN_DEFENSE_WORDS} palabras** "
                        f"antes de enviarla al Comité Evaluador (actualmente tiene {wc})."
                    )
                    return
                prev_defs = st.session_state.get("defensas") or []
                if prev_defs and prev_defs[-1].strip() == raw_def:
                    st.session_state["defense_warning_msg"] = (
                        "⚠️ Esta respuesta ya fue registrada en la ronda anterior. Por favor escriba una nueva argumentación para esta ronda."
                    )
                    return
                q_ts = st.session_state.get("question_shown_at") or st.session_state.get("friction_start_ts")
                elapsed = max(0.0, time.time() - float(q_ts)) if q_ts is not None else 0.0
                st.session_state["defense_warning_msg"] = ""
                st.session_state["is_evaluating_defense"] = True
                st.session_state["pending_defense_submission"] = {
                    "defensa": raw_def,
                    "elapsed_dwell": elapsed,
                    "auditor_evaluado": st.session_state.get("auditor_actual", "juridico"),
                    "con_tutor": bool(st.session_state.get("tutor_hint")),
                }

            st.button(
                "Evaluando respuesta en curso..." if is_locked else "Enviar Respuesta al Comité Evaluador →",
                type="primary",
                use_container_width=True,
                disabled=is_locked,
                on_click=_on_submit_defense_click,
                args=(defensa_widget_key,),
            )

            # Extracción atómica (.pop) ANTES de invocar Ollama para impedir doble ejecución si hay clics durante el spinner
            payload = st.session_state.pop("pending_defense_submission", None)
            if st.session_state.get("is_evaluating_defense") and payload is not None:
                defensa_enviada = str(payload["defensa"]).strip()
                if defensas_seccion and defensas_seccion[-1].strip() == defensa_enviada:
                    st.session_state["is_evaluating_defense"] = False
                    st.rerun()
                elapsed_dwell = float(payload["elapsed_dwell"])
                auditor_eval = str(payload["auditor_evaluado"])
                eval_agent_label = "tutor_followup" if payload.get("con_tutor") else auditor_eval
                sid = st.session_state.get("telemetry_session_id")
                cond = st.session_state.get("condition")

                with st.spinner("Evaluando su respuesta..."):
                    try:
                        # 1. Evaluar primero sin mutar aún defensas_seccion ni SQLite
                        eval_state = _build_graph_state()
                        eval_state["defensas_usuario"] = list(defensas_seccion) + [defensa_enviada]
                        eval_state["iteracion_actual"] = len(defensas_seccion) + 1
                        eval_result = evaluate_node(eval_state)

                        aprobada = bool(eval_result.get("friccion_aprobada", False))
                        veredicto = "APROBADO" if aprobada else "RECHAZADO"
                        fallback_used = bool(eval_result.get("eval_fallback_used", False))
                        motivo_breve = str(eval_result.get("motivo_evaluacion", "") or "")

                        criterio_inc = str(eval_result.get("criterio_incumplido", "ninguno") or "ninguno")
                        obs_evaluada = st.session_state.get("observacion_actual", "")

                        # 2. Bloque atómico de actualización de defensas_seccion y telemetría SQLite
                        defensas_seccion.append(defensa_enviada)
                        st.session_state["eval_fallback_used"] = fallback_used

                        tracker.record_dwell_time(
                            seccion=seccion_actual.id,
                            agente=eval_agent_label,
                            elapsed_override_s=elapsed_dwell,
                            session_id=sid,
                            condition=cond,
                            pregunta_auditor=obs_evaluada,
                        )
                        tracker.record_text_metrics(
                            seccion=seccion_actual.id,
                            fase="defensa",
                            texto=defensa_enviada,
                            agente=eval_agent_label,
                            session_id=sid,
                            condition=cond,
                        )
                        estado_mental = st.session_state.estado_mental
                        estado_mental.registrar_iteracion(
                            aprobada=aprobada,
                            agente=eval_agent_label,
                            observacion=obs_evaluada,
                            seccion=seccion_actual.id,
                        )
                        tracker.record_evaluation_result(
                            seccion=seccion_actual.id,
                            agente=eval_agent_label,
                            aprobada=aprobada,
                            eval_fallback_used=fallback_used,
                            session_id=sid,
                            condition=cond,
                            motivo=motivo_breve,
                            criterio=criterio_inc,
                        )

                        # 3. Regla de salida incondicional tras evaluar la defensa
                        if veredicto == "APROBADO" or len(defensas_seccion) >= 3:
                            st.session_state["ultimo_motivo_rechazo"] = ""
                            st.session_state["tutor_hint"] = ""
                            estado_mental.finalizar(seccion_actual.id)

                            with st.spinner("Consolidando redacción formal de la sección..."):
                                synth_state = _build_graph_state()
                                synth_result = synthesis_node(synth_state)
                                st.session_state.texto_final = synth_result["texto_final"]

                            tracker.record_section_complete(
                                seccion_actual.id,
                                session_id=sid,
                                condition=cond,
                                texto_final=st.session_state.texto_final,
                            )
                            st.session_state.step = "sintesis"
                        else:
                            # veredicto == "RECHAZADO" y len(defensas_seccion) < 3
                            # a) Guardar motivo de rechazo
                            st.session_state["ultimo_motivo_rechazo"] = motivo_breve

                            # b) Avanzar índice del auditor round-robin y actualizar auditor_actual
                            auditores_seccion = seccion_actual.agentes_friccion or ["juridico"]
                            auditor_idx = (int(st.session_state.get("auditor_idx", 0)) + 1) % len(auditores_seccion)
                            nuevo_auditor = auditores_seccion[auditor_idx]
                            st.session_state["auditor_idx"] = auditor_idx
                            st.session_state["auditor_actual"] = nuevo_auditor
                            st.session_state["agente_actual"] = nuevo_auditor
                            st.session_state["last_committee_agent"] = nuevo_auditor

                            # c) Ejecutar retrieval_node + committee_node con el nuevo auditor y sobrescribir observacion_actual
                            obs_anterior = (
                                st.session_state.get("observacion_actual")
                                or st.session_state.get("pregunta_adversario")
                                or ""
                            ).strip()
                            try:
                                next_state = _build_graph_state()
                                next_state["agente_actual"] = nuevo_auditor
                                next_state["motivo_evaluacion"] = motivo_breve
                                next_state.update(retrieval_node(next_state))
                                st.session_state["contexto_normativo"] = next_state.get("contexto_normativo", "")
                                st.session_state["fuentes"] = next_state.get("fuentes", [])

                                adv_result = committee_node(next_state)
                                nueva_obs = (adv_result["observaciones_auditor"][-1] or "").strip()
                                if not nueva_obs or nueva_obs == obs_anterior:
                                    nueva_obs = FALLBACK_COMMITTEE_OBSERVATIONS.get(
                                        (seccion_actual.id, nuevo_auditor),
                                        FALLBACK_COMMITTEE_OBSERVATIONS[("justificacion", "juridico")],
                                    )
                                    nuevas_obs_lista = list(st.session_state.get("observaciones", [])) + [nueva_obs]
                                else:
                                    nuevas_obs_lista = list(adv_result["observaciones_auditor"])
                            except Exception as comm_err:
                                logger.warning("Resguardo activado al regenerar observación (%s): %s", nuevo_auditor, comm_err)
                                nueva_obs = FALLBACK_COMMITTEE_OBSERVATIONS.get(
                                    (seccion_actual.id, nuevo_auditor),
                                    FALLBACK_COMMITTEE_OBSERVATIONS[("justificacion", "juridico")],
                                )
                                nuevas_obs_lista = list(st.session_state.get("observaciones", [])) + [nueva_obs]

                            st.session_state["observacion_actual"] = nueva_obs
                            st.session_state["pregunta_adversario"] = nueva_obs
                            st.session_state["observaciones"] = nuevas_obs_lista

                            # d) Si len(defensas_seccion) == 2 (va a iniciar Ronda 3 de 3), activar TutorNode arriba de la pregunta
                            if len(defensas_seccion) == 2:
                                try:
                                    tutor_state = _build_graph_state()
                                    tutor_state["motivo_evaluacion"] = motivo_breve
                                    tutor_result = tutor_node(tutor_state)
                                    pista_tutor = (tutor_result.get("observaciones_auditor") or [""])[-1].strip()
                                except Exception as tut_err:
                                    logger.warning("Resguardo activado en TutorNode: %s", tut_err)
                                    pista_tutor = ""
                                if not pista_tutor:
                                    pista_tutor = (
                                        "📚 PISTA DEL TUTOR:\nRevise usted el artículo aplicable del Decreto 1082 de 2015 "
                                        "en el extracto normativo superior y contraste su respuesta con los datos base de esta sección."
                                    )
                                st.session_state["tutor_hint"] = pista_tutor
                                st.session_state["tutor_activado"] = True
                                estado_mental.registrar_tutor(seccion_actual.id)
                                tracker.record_tutor_activated(
                                    seccion_actual.id,
                                    session_id=sid,
                                    condition=cond,
                                    pista_tutor=pista_tutor,
                                )
                            else:
                                st.session_state["tutor_hint"] = ""

                            now_next = time.time()
                            st.session_state["question_shown_at"] = now_next
                            st.session_state["friction_start_ts"] = now_next
                            tracker.start_friction_timer()

                    except Exception as e:
                        logger.error("Error en evaluación/consolidación: %s", e)
                        st.error(f"Error al procesar: {e}")
                    finally:
                        st.session_state["is_evaluating_defense"] = False
                        st.session_state["pending_defense_submission"] = None

                st.rerun()

        # -------------------------------------------------------------------
        # FASE C: SÍNTESIS DE LA SECCIÓN Y AVANCE A LA SIGUIENTE
        # -------------------------------------------------------------------
        elif st.session_state.step == "sintesis":
            st.success(f"✅ Texto formal generado para «{seccion_actual.nombre}».")

            with st.container(border=True):
                st.markdown(_escape_dollar_for_markdown(st.session_state.texto_final))

            st.session_state.secciones_completadas[seccion_actual.id] = (
                st.session_state.texto_final
            )

            has_next = st.session_state.seccion_index < len(SECCIONES_FRICCION) - 1
            if has_next:
                if st.button(
                    "➡️ Continuar a la siguiente sección",
                    type="primary",
                    use_container_width=True,
                ):
                    st.session_state.seccion_index += 1
                    next_sec = SECCIONES_FRICCION[st.session_state.seccion_index]
                    st.session_state.estado_mental.iniciar_seccion(next_sec.id)
                    primer_rol_sig = (
                        next_sec.agentes_friccion[0]
                        if next_sec.agentes_friccion
                        else "juridico"
                    )
                    st.session_state["auditor_actual"] = primer_rol_sig
                    st.session_state["agente_actual"] = primer_rol_sig
                    st.session_state["last_committee_agent"] = primer_rol_sig
                    _reset_section_state()
                    st.rerun()
            else:
                if st.button(
                    "🏁 Finalizar las 4 Secciones y Pasar al Cuestionario NASA-TLX →",
                    type="primary",
                    use_container_width=True,
                ):
                    st.session_state.step = "resumen_final"
                    if st.session_state.telemetry_session_id:
                        tracker.end_session(
                            completada=True,
                            secciones_completadas=len(
                                st.session_state.secciones_completadas
                            ),
                            session_id=st.session_state.telemetry_session_id,
                        )
                    st.rerun()

    # =======================================================================
    # 3. CIERRE CON NASA-TLX Y EXPORTACIÓN HONESTA DEL .MD
    # =======================================================================
    elif st.session_state.step == "resumen_final":
        st.success("🏁 Ha completado las 4 secciones del Estudio Previo. Por favor responda el cuestionario NASA-TLX y descargue su documento.")

        documento_md = _build_markdown_export()
        col_tlx, col_doc = st.columns([1.05, 1.25], gap="large")

        with col_tlx:
            st.markdown("### 🧠 Cuestionario de Carga Cognitiva (NASA-TLX)")
            st.caption(
                "Evalúe de 0 a 100 su experiencia durante la estructuración de las 4 secciones. "
                "Observe con atención las etiquetas de los extremos en cada escala:"
            )

            tlx_mental = st.slider(
                "1. Demanda Mental — ¿Cuánta actividad mental y de análisis fue necesaria? (0 = Muy baja — 100 = Muy alta):",
                min_value=0,
                max_value=100,
                value=50,
                key="tlx_mental",
            )
            tlx_fisica = st.slider(
                "2. Demanda Física — ¿Cuánta actividad física (escribir, interactuar) fue necesaria? (0 = Muy baja — 100 = Muy alta):",
                min_value=0,
                max_value=100,
                value=50,
                key="tlx_fisica",
            )
            tlx_temporal = st.slider(
                "3. Demanda Temporal — ¿Cuánta presión de tiempo o prisa sintió? (0 = Muy baja — 100 = Muy alta):",
                min_value=0,
                max_value=100,
                value=50,
                key="tlx_temporal",
            )
            tlx_rendimiento = st.slider(
                "4. Rendimiento (Performance) — ¿Qué tan exitoso/a considera que fue el resultado logrado? "
                "(0 = Muy deficiente / Bajo desempeño — 100 = Excelente desempeño):",
                min_value=0,
                max_value=100,
                value=50,
                key="tlx_rendimiento",
                help="Escala estándar Hart & Staveland (1988): 0 indica desempeño muy deficiente (alta carga) y 100 indica desempeño excelente (baja carga). El sistema calcula performance_workload = 100 - performance_raw para el índice RTLX.",
            )
            tlx_esfuerzo = st.slider(
                "5. Esfuerzo — ¿Cuánto tuvo que esforzarse para alcanzar su nivel de rendimiento? (0 = Muy bajo — 100 = Muy alto):",
                min_value=0,
                max_value=100,
                value=50,
                key="tlx_esfuerzo",
            )
            tlx_frustracion = st.slider(
                "6. Frustración — ¿Qué tan inseguro/a, estresado/a o frustrado/a se sintió? (0 = Muy baja — 100 = Muy alta):",
                min_value=0,
                max_value=100,
                value=50,
                key="tlx_frustracion",
            )

            if st.button("✅ Guardar Evaluación NASA-TLX", type="primary", use_container_width=True):
                sid = st.session_state.get("telemetry_session_id")
                ok = tracker.record_nasa_tlx(
                    mental=tlx_mental,
                    fisica=tlx_fisica,
                    temporal=tlx_temporal,
                    rendimiento=tlx_rendimiento,
                    esfuerzo=tlx_esfuerzo,
                    frustracion=tlx_frustracion,
                    session_id=sid,
                )
                if ok:
                    st.session_state["tlx_submitted"] = True
                    st.success("✅ Respuestas NASA-TLX registradas correctamente.")
                else:
                    st.warning("No se encontró una sesión activa para asociar las respuestas.")

        with col_doc:
            st.markdown("### 📄 Borrador del Núcleo Argumentativo — Estudio Previo de Mínima Cuantía (Secciones 1 a 4)")
            documento_docx_bytes = _build_docx_export()
            st.download_button(
                label="📥 Descargar Estudio Previo en Word (.docx)",
                data=documento_docx_bytes,
                file_name="Borrador_Nucleo_Argumentativo_Estudio_Previo_MC_Secciones_1_a_4.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                type="primary",
                use_container_width=True,
            )
            st.download_button(
                label="📄 Descargar Borrador en Markdown (.md)",
                data=documento_md.encode("utf-8"),
                file_name="Borrador_Nucleo_Argumentativo_Estudio_Previo_MC_Secciones_1_a_4.md",
                mime="text/markdown",
                type="secondary",
                use_container_width=True,
            )
            with st.container(border=True):
                st.markdown(_escape_dollar_for_markdown(documento_md))

            st.markdown("---")
            if st.button("🔄 Iniciar una Nueva Sesión", use_container_width=True):
                for key in list(st.session_state.keys()):
                    del st.session_state[key]
                st.rerun()
