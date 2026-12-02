"""Nodos del grafo dialéctico con Comité Evaluador Multi-Agente (Caso Maestro Único TI — Mínima Cuantía).

Nodos:
  - retrieval_node:     busca contexto en ChromaDB (k=15 + anclaje jurídico por sección) y aplica post-filtro
  - committee_node:     agente del comité genera observación con Caso Maestro particionado (sin spoilers) y memoria de Ronda 2
  - tutor_node:         da pistas normativas cuando el usuario falla 2 veces dentro de SECTION_AUDIT_SCOPE
  - evaluate_node:      evalúa realmente toda defensa (incluida la Ronda 3 tras Tutor) devolviendo `friccion_aprobada`,
                        `eval_fallback_used` y `force_synthesis`
  - synthesis_node:     genera texto final de la sección (con regla estricta anti-fuga en Condición A)
"""

from __future__ import annotations

import json
import logging
import re
from typing import TYPE_CHECKING, Any

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_ollama import OllamaEmbeddings, OllamaLLM

import config.prompts as _prompts_module
from config.pilot_case import (
    CASO_MAESTRO_TI,
    format_caso_maestro_for_section,
)
from config.prompts import (
    get_committee_financiero_prompt,
    get_committee_juridico_prompt,
    get_committee_tecnico_prompt,
    get_evaluation_prompt,
    get_synthesis_prompt,
    get_tutor_prompt,
    resolve_section_key,
)
from config.unspsc import format_unspsc_for_prompt

if TYPE_CHECKING:
    from agents.state import DialecticState

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Dependencias inyectadas
# ---------------------------------------------------------------------------
_llm: OllamaLLM | None = None
_db: Chroma | None = None
_retrievers: dict[str, object] = {}

# Temperaturas bajas estandarizadas para reducir varianza aleatoria entre sesiones
TEMP_COMMITTEE = 0.15
TEMP_EVAL_SYNTH = 0.10

# Mapeo agente → dominio de data
AGENT_DOMAIN_MAP = {
    "juridico": "juridico",
    "financiero": "financiero",
    "tecnico": "tecnico",
}

# Mapeo agente → función de prompt
AGENT_PROMPT_MAP = {
    "juridico": get_committee_juridico_prompt,
    "financiero": get_committee_financiero_prompt,
    "tecnico": get_committee_tecnico_prompt,
}

# Secuencia de agentes para round-robin
COMMITTEE_SEQUENCE = ["juridico", "financiero", "tecnico"]

# ---------------------------------------------------------------------------
# Consultas RAG dirigidas por sección y filtro de ruido
# ---------------------------------------------------------------------------
RETRIEVAL_TOP_K = 15
FILTERED_TOP_K = 5

SECTION_RETRIEVAL_QUERIES: dict[str, str] = {
    "justificacion": (
        "estudios previos minima cuantia descripcion de la necesidad articulo 2.2.1.2.1.5.1 "
        "verificacion acuerdo marco de precios tienda virtual TVEC articulo 2.2.1.2.1.2.7 "
        "articulo 2.2.1.2.1.2.9 planeacion"
    ),
    "objeto_especificaciones": (
        "condiciones tecnicas exigidas obligaciones especificas niveles de servicio SLA "
        "calidad seguridad informacion criterios ambientales sociales parágrafo articulo 2.2.1.2.1.5.1"
    ),
    "valor_presupuesto": (
        "valor estimado del contrato justificacion estudio de mercado cotizaciones datos atipicos "
        "precios unitarios certificado disponibilidad presupuestal CDP articulo 2.2.1.2.1.5.1"
    ),
    "forma_pago_ejecucion": (
        "plazo ejecucion forma de pago contra entrega capacidad financiera minima articulo 2.2.1.2.1.5.2 "
        "experiencia minima garantias potestativas minima cuantia articulo 2.2.1.2.1.5.5"
    ),
}

# Artículos/frases ancla por sección en Decreto 1082 de 2015 (tolerando variantes con y sin espacio tras ARTÍCULO)
SECTION_ANCHOR_ARTICLES: dict[str, list[tuple[str, ...]]] = {
    "justificacion": [
        ("ARTÍCULO2.2.1.2.1.5.1.", "ARTÍCULO 2.2.1.2.1.5.1."),
        ("ARTÍCULO 2.2.1.2.1.2.7.", "ARTÍCULO2.2.1.2.1.2.7."),
        ("ARTÍCULO 2.2.1.2.1.2.9.", "ARTÍCULO2.2.1.2.1.2.9."),
    ],
    "objeto_especificaciones": [
        ("ARTÍCULO2.2.1.2.1.5.1.", "ARTÍCULO 2.2.1.2.1.5.1."),
        ("Dentro de las condiciones técnicas exigidas se podrán incluir aspectos ambientales",),
    ],
    "valor_presupuesto": [
        ("ARTÍCULO2.2.1.2.1.5.1.", "ARTÍCULO 2.2.1.2.1.5.1."),
    ],
    "forma_pago_ejecucion": [
        ("ARTÍCULO2.2.1.2.1.5.1.", "ARTÍCULO 2.2.1.2.1.5.1."),
        ("ARTÍCULO 2.2.1.2.1.5.2.", "ARTÍCULO2.2.1.2.1.5.2."),
        ("pago contra entrega a satisfacci",),
        ("ARTÍCULO 2.2.1.2.1.5.5.", "ARTÍCULO2.2.1.2.1.5.5."),
    ],
}

# Términos de ruido ajenos al contrato (comparados en minúsculas)
NOISE_TERMS_LOWER: tuple[str, ...] = (
    "sistema general de regalías",
    "sistema general de regalias",
    "spgr",
    "asociación público privada",
    "asociacion publico privada",
    "mujer cabeza de familia",
    "desempate",
    "iniciativa privada",
    "ley 1508",
    "prefactibilidad",
    "órgano colegiado",
    "organo colegiado",
    "acueducto",
    "arrendamiento de bienes inmuebles",
    "mercado inmobiliario",
    "ferias de negocios inclusivas",
    "personas con discapacidad",
    "obligaciones tributarias",
    "régimen común",
    "regimen comun",
    "información exógena",
    "informacion exogena",
    "actualizar la información del rut",
    "actualizar la informacion del rut",
    "registro único tributario",
    "registro unico tributario",
    "remisión del proyecto",
    "remision del proyecto",
    "entidad a la cual se encuentre adscrita",
    "artículo 2.2.6.7.",
    "articulo 2.2.6.7.",
)

# Fuentes excluidas en las secciones 1 a 4 por ser ajenas a Mínima Cuantía TI
EXCLUDED_SOURCES_LOWER: tuple[str, ...] = (
    "decreto_19_de_2012.pdf",
    "ley_1508_de_2012.pdf",
    "ley_1882_de_2018.pdf",
    "cce_guia_capacidad_residual_obra.pdf",
)


def _normalize_chunk_text(text: str) -> str:
    """Corrige ligaduras tipográficas rotas del PDF (ﬁ -> fi, ﬂ -> fl) para lectura y filtrado limpios."""
    if not text:
        return ""
    return text.replace("\ufb01", "fi").replace("\ufb02", "fl")


FALLBACK_COMMITTEE_OBSERVATIONS: dict[tuple[str, str], str] = {
    ("justificacion", "juridico"): (
        "**Observación:** Su borrador describe la necesidad general, pero omite dejar constancia expresa de la "
        "consulta previa en la Tienda Virtual del Estado Colombiano conforme a los artículos 2.2.1.2.1.2.7 y "
        "2.2.1.2.1.2.9 del Decreto 1082 de 2015.\n"
        "**Pregunta:** ¿Qué verificación previa realizó usted en la Tienda Virtual del Estado Colombiano y por qué "
        "los instrumentos vigentes no cubren esta necesidad?"
    ),
    ("justificacion", "financiero"): (
        "**Observación:** Su borrador plantea el requerimiento general, pero no dimensiona el impacto operativo y "
        "económico que tendría para la Entidad no contratar oportunamente esta solución según el artículo "
        "2.2.1.2.1.5.1 numeral 1 del Decreto 1082 de 2015.\n"
        "**Pregunta:** ¿Qué afectación operativa y de eficiencia del gasto sufriría la Entidad si no adelanta "
        "oportunamente esta contratación?"
    ),
    ("justificacion", "tecnico"): (
        "**Observación:** Su borrador no detalla el riesgo técnico concreto de indisponibilidad o falla operativa "
        "que motiva la contratación conforme al artículo 2.2.1.2.1.5.1 numeral 1 del Decreto 1082 de 2015.\n"
        "**Pregunta:** ¿Qué riesgos técnicos concretos de continuidad del servicio enfrenta la Entidad de no "
        "ejecutarse este contrato?"
    ),
    ("objeto_especificaciones", "tecnico"): (
        "**Observación:** Su borrador enuncia las actividades generales del objeto, pero no fija tiempos máximos "
        "de atención y solución verificables (SLA/ANS) conforme al artículo 2.2.1.2.1.5.1 numeral 3 del Decreto "
        "1082 de 2015.\n"
        "**Pregunta:** ¿Qué niveles de servicio y tiempos máximos de atención exigirá usted al contratista para "
        "verificar el cumplimiento técnico?"
    ),
    ("objeto_especificaciones", "juridico"): (
        "**Observación:** Su borrador no incorpora una obligación expresa de confidencialidad, reserva de la "
        "información y custodia sobre los activos o soportes intervenidos conforme al artículo 2.2.1.2.1.5.1 "
        "numeral 3 del Decreto 1082 de 2015.\n"
        "**Pregunta:** ¿Qué protocolo jurídico y técnico de custodia y reserva de la información exigirá usted "
        "durante la ejecución?"
    ),
    ("objeto_especificaciones", "financiero"): (
        "**Observación:** Su borrador menciona entregables o suministros asociados, pero no precisa la regla "
        "verificable de autorización previa del supervisor y garantía mínima exigible según el artículo "
        "2.2.1.2.1.5.1 numeral 3 del Decreto 1082 de 2015.\n"
        "**Pregunta:** ¿Qué condición de autorización previa y garantía mínima establecerá usted para reconocer "
        "los bienes o servicios entregados?"
    ),
    ("valor_presupuesto", "financiero"): (
        "**Observación:** Su borrador no sustenta la depuración técnica y económica de las cotizaciones del "
        "estudio de mercado frente a los requerimientos reales antes de fijar el valor estimado conforme al "
        "artículo 2.2.1.2.1.5.1 numeral 4 del Decreto 1082 de 2015.\n"
        "**Pregunta:** ¿Qué análisis de comparabilidad aplicó usted a las cotizaciones del estudio de mercado "
        "para determinar el valor estimado?"
    ),
    ("valor_presupuesto", "juridico"): (
        "**Observación:** Su borrador no precisa el mecanismo de control presupuestal para asegurar que la "
        "ejecución respete los precios pactados y el respaldo del CDP conforme al artículo 2.2.1.2.1.5.1 "
        "numerales 4 y 6 del Decreto 1082 de 2015.\n"
        "**Pregunta:** ¿Qué regla de control presupuestal y sujeción al CDP establecerá usted para la ejecución "
        "financiera del contrato?"
    ),
    ("valor_presupuesto", "tecnico"): (
        "**Observación:** Su borrador no verifica si todas las ofertas consideradas en el estudio de mercado se "
        "ajustan estrictamente al alcance técnico exigido según el artículo 2.2.1.2.1.5.1 numeral 4 del Decreto "
        "1082 de 2015.\n"
        "**Pregunta:** ¿Cómo depuró usted las cotizaciones que incluyen prestaciones técnicas distintas a las "
        "solicitadas por la Entidad?"
    ),
    ("forma_pago_ejecucion", "juridico"): (
        "**Observación:** Su borrador no motiva jurídicamente la decisión de exigir o exonerar garantías de "
        "contratación frente a los riesgos del objeto conforme al artículo 2.2.1.2.1.5.5 del Decreto 1082 de 2015.\n"
        "**Pregunta:** ¿Cómo sustenta usted la decisión sobre exigir o exonerar garantías en función de los "
        "riesgos concretos del contrato?"
    ),
    ("forma_pago_ejecucion", "financiero"): (
        "**Observación:** Su borrador no articula las condiciones de desembolso contra entrega a satisfacción con "
        "el tratamiento de la capacidad financiera mínima previsto en el artículo 2.2.1.2.1.5.2 numeral 2 del "
        "Decreto 1082 de 2015.\n"
        "**Pregunta:** ¿Qué modalidad de pago pactará usted y cómo incide ello en la exigencia o exención de "
        "capacidad financiera mínima?"
    ),
    ("forma_pago_ejecucion", "tecnico"): (
        "**Observación:** Su borrador no precisa un plazo concreto de ejecución en días o meses que guarde "
        "coherencia operativa con la periodicidad de las actividades previstas conforme al artículo 2.2.1.2.1.5.1 "
        "numeral 5 del Decreto 1082 de 2015.\n"
        "**Pregunta:** ¿Qué plazo exacto de ejecución definirá usted para asegurar el cumplimiento completo del "
        "alcance técnico?"
    ),
}


def _clean_committee_output(raw: str) -> str:
    """Elimina cualquier preámbulo accidental anterior a `**Observación:**` preservando los asteriscos Markdown.
    Garantiza NUNCA vaciar una respuesta útil: si el modelo omitió el prefijo o si tras recortar quedan menos
    de 25 caracteres, conserva el texto crudo saneado del LLM.
    """
    raw_clean = (raw or "").strip()
    if not raw_clean:
        return ""

    candidate = raw_clean
    for marker in ("**Observación:**", "**Observacion:**", "Observación:", "Observacion:"):
        idx = candidate.find(marker)
        if idx == 0:
            if not candidate.startswith("**"):
                candidate = "**" + candidate
            break
        if idx > 0:
            sliced = candidate[idx:].strip()
            if not sliced.startswith("**"):
                sliced = "**" + sliced
            candidate = sliced
            break

    if len(candidate.strip()) < 25:
        return raw_clean
    return candidate.strip()


_COMMITTEE_STOPWORDS = {
    "observación", "observacion", "pregunta", "borrador", "usted", "decreto",
    "1082", "2015", "artículo", "articulo", "numeral", "para", "como", "este",
    "esta", "proceso", "entidad", "contratación", "contratacion", "qué", "que",
    "cómo", "como", "cuál", "cual", "por", "del", "las", "los", "una", "con",
    "sin", "sobre", "según", "segun", "conforme", "omite", "indica", "describe",
}


def _is_duplicate_observation(obs: str, prev_list: list[str] | None) -> bool:
    """Detecta si una nueva observación repite sustancialmente alguna observación previa de la sección."""
    if not prev_list:
        return False
    cur_norm = re.sub(r"\W+", " ", (obs or "").lower()).strip()
    cur_tokens = {w for w in cur_norm.split() if len(w) > 3 and w not in _COMMITTEE_STOPWORDS}
    if not cur_tokens:
        return False
    for prev in prev_list:
        prev_norm = re.sub(r"\W+", " ", (prev or "").lower()).strip()
        if cur_norm == prev_norm:
            return True
        prev_tokens = {w for w in prev_norm.split() if len(w) > 3 and w not in _COMMITTEE_STOPWORDS}
        if not prev_tokens:
            continue
        union = cur_tokens | prev_tokens
        if union and (len(cur_tokens & prev_tokens) / len(union)) >= 0.50:
            return True
    return False


def _is_valid_committee_observation(obs: str) -> bool:
    """Verifica que la observación del comité no esté vacía, truncada (<25 chars) ni sea un falso rechazo."""
    txt = (obs or "").strip()
    if len(txt) < 25:
        return False
    low = txt.lower()
    if "lo siento" in low or "no puedo generar" in low or "no puedo ayudar" in low:
        return False
    return True


def _has_synthesis_defect(raw_text: str, modalidad: str = "", human_text: str = "") -> bool:
    """Detecta defectos formales conocidos antes del posprocesamiento para disparar 1 reintento limpio:
    - Sigla `COP` huérfana sin dígitos numéricos a continuación (ej. `COP ,`).
    - Cifras monetarias `COP <número>` inventadas cuando el insumo humano no aportó ningún dígito.
    - Marcadores de plantilla entre corchetes `[...]`.
    - Fugas metadiscursivas (`participante`, `estructurador`, `comité evaluador`).
    - Mención impropia de `Acta de Adjudicación` en procesos de Mínima Cuantía.
    """
    txt = (raw_text or "").strip()
    if not txt:
        return True
    if re.search(r"\[[^\]]{2,80}\]", txt):
        return True
    if re.search(r"\bCOP\b(?!\s*\$?\s*\d)", txt):
        return True
    if human_text and not re.search(r"\d", human_text) and re.search(r"\bCOP\s*\$?\s*\d", txt):
        return True
    if re.search(r"\b(?:participante|estructurador|comit[eé]\s+evaluador)\b", txt, flags=re.IGNORECASE):
        return True
    if "mínima cuantía" in (modalidad or "").lower() or "minima cuantia" in (modalidad or "").lower():
        if re.search(r"\bacta\s+de\s+adjudicaci[oó]n\b", txt, flags=re.IGNORECASE):
            return True
    return False


def _clean_synthesis_output(raw: str, seccion_nombre: str = "", modalidad: str = "") -> str:
    """Limpia el texto generado por `SynthesisNode`:
    - Elimina la repetición del título de la sección si aparece como primera línea aislada.
    - Reemplaza el signo `$` monetario por formato `COP ` limpio para evitar ecuaciones LaTeX en Streamlit.
    - Elimina marcadores con corchetes, siglas `COP` huérfanas sin número y fugas de rol (`el participante`).
    """
    txt = (raw or "").strip()
    if not txt:
        return ""

    lines = [ln.strip() for ln in txt.splitlines()]
    while lines and not lines[0]:
        lines.pop(0)

    if len(lines) > 1:
        first_plain = re.sub(r"^[#*\-\d.\s:]+", "", lines[0]).strip().lower()
        sec_plain = (seccion_nombre or "").strip().lower()
        if (
            lines[0].startswith("#")
            or first_plain.startswith("sección ")
            or first_plain.startswith("seccion ")
            or (sec_plain and (first_plain == sec_plain or sec_plain in first_plain) and len(lines[0]) <= 110)
        ):
            lines.pop(0)
            while lines and not lines[0]:
                lines.pop(0)

    cleaned = "\n".join(lines).strip()
    cleaned = cleaned.replace("**", "")
    # Eliminar marcadores de plantilla con corchetes si el modelo llegara a emitir alguno
    cleaned = re.sub(r"\[[^\]]{1,90}\]", "", cleaned)
    # Corregir fugas metadiscursivas residuales hacia voz institucional
    cleaned = re.sub(r"\b[Dd]el\s+(?:participante|estructurador)\b", "de la Entidad", cleaned)
    cleaned = re.sub(r"\b[Aa]l\s+(?:participante|estructurador)\b", "a la Entidad", cleaned)
    cleaned = re.sub(r"\b[Ee]l\s+(?:participante|estructurador)\b", "la Entidad", cleaned)
    cleaned = re.sub(
        r",?\s*seg[uú]n\s+(?:lo\s+establecido\s+en\s+)?el\s+insumo(?:\s+base)?(?:\s+de\s+la\s+secci[oó]n)?",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\b(?:la\s+)?recepci[oó]n\s+de\s+la\s+satisfacci[oó]n\s+del\s+contratista\b",
        "recibo a satisfacción expedido por el supervisor de la Entidad",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\bsatisfacci[oó]n\s+del\s+contratista\b",
        "recibo a satisfacción por parte del supervisor de la Entidad",
        cleaned,
        flags=re.IGNORECASE,
    )
    if "mínima cuantía" in (modalidad or "").lower() or "minima cuantia" in (modalidad or "").lower():
        cleaned = re.sub(
            r"\b[Aa]cta\s+de\s+[Aa]djudicaci[oó]n\b",
            "comunicación de aceptación de la oferta",
            cleaned,
        )
    # Normalizar montos monetarios con $ a COP sin signo $
    cleaned = re.sub(r"\bCOP\s*\$\s*", "COP ", cleaned)
    cleaned = re.sub(r"\$\s*(?=\d)", "COP ", cleaned)
    cleaned = re.sub(r"\bCOP\s+COP\b", "COP", cleaned)
    # Eliminar cualquier `COP` huérfano no seguido de dígitos (ej. `por un monto de COP ,`)
    cleaned = re.sub(
        r"\b(?:por\s+)?(?:un\s+)?(?:monto|valor)\s+(?:estimado\s+)?de\s+COP\b(?!\s*\d)\s*[,;:]?",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\bCOP\b(?!\s*\d)", "", cleaned)
    # Limpiar espacios dobles y signos de puntuación precedidos de espacio
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\s+([,.;:])", r"\1", cleaned)
    cleaned = re.sub(r"([,;:])\s*\1+", r"\1", cleaned)
    return cleaned.strip()


_EVASION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\bno\s+(?:las?\s+|los?\s+|la\s+|lo\s+)?(?:verifiqu[eé]|revis[eé]|consult[eé]|valid[eé]|comprob[eé]|calcul[eé])\b",
        flags=re.IGNORECASE,
    ),
    re.compile(
        r"\bsin\s+haber\s+(?:verificado|revisado|consultado|calculado)\b",
        flags=re.IGNORECASE,
    ),
    re.compile(
        r"\bno\s+hay\s+nada\s+m[aá]s\s+que\s+(?:agregar|decir|a[nñ]adir|aportar)\b",
        flags=re.IGNORECASE,
    ),
    re.compile(
        r"\bya\s+(?:se\s+)?(?:revis[oó]|dijo|expliqu[eé]|indic[oó])\s+(?:todo\s+)?(?:lo\s+anterior|arriba|antes|en\s+el\s+borrador)\b",
        flags=re.IGNORECASE,
    ),
)


def _detect_explicit_evasion(defensa: str) -> str | None:
    """Detecta de forma determinista admisiones explícitas de falta de verificación o respuestas circulares vacías."""
    txt = (defensa or "").strip()
    if not txt:
        return "La respuesta está vacía y no aporta sustento frente a la pregunta formulada."
    for pat in _EVASION_PATTERNS:
        if pat.search(txt):
            return (
                "La respuesta admite no haber realizado la verificación requerida o remite de forma circular "
                "sin sustentar el punto consultado por el Comité."
            )
    return None


def _parse_evaluation_response(raw_text: str) -> dict[str, Any]:
    """Parsea la respuesta estructurada JSON de `EvaluateNode` verificando consistencia booleana."""
    txt = (raw_text or "").strip()
    if not txt:
        return {
            "aprobada": True,
            "fallback_used": True,
            "motivo_breve": "",
            "criterio_incumplido": "ninguno",
        }

    # 1. Intentar extraer objeto JSON `{...}`
    json_match = re.search(r"\{.*\}", txt, flags=re.DOTALL)
    if json_match:
        try:
            data = json.loads(json_match.group(0))
            veredicto_raw = str(data.get("veredicto", "")).strip().upper()
            motivo = str(data.get("motivo_breve", "") or data.get("analisis_breve", "") or "").strip()
            criterio = str(data.get("criterio_incumplido", "ninguno") or "ninguno").strip()
            resp_sustento = data.get("responde_con_sustento")
            contradice = data.get("contradice_datos_o_presupuesto")

            # Consistencia lógica determinista sobre las banderas de razonamiento previo
            if contradice is True:
                return {
                    "aprobada": False,
                    "fallback_used": False,
                    "motivo_breve": motivo,
                    "criterio_incumplido": (
                        criterio if criterio not in ("", "ninguno") else "contradiccion_con_el_caso"
                    ),
                }
            if resp_sustento is False:
                return {
                    "aprobada": False,
                    "fallback_used": False,
                    "motivo_breve": motivo,
                    "criterio_incumplido": (
                        criterio if criterio not in ("", "ninguno") else "evasiva_o_sin_sustento"
                    ),
                }

            if "RECHAZAD" in veredicto_raw and "APROBAD" not in veredicto_raw:
                return {
                    "aprobada": False,
                    "fallback_used": False,
                    "motivo_breve": motivo,
                    "criterio_incumplido": criterio if criterio != "ninguno" else "evasiva_o_sin_sustento",
                }
            if "APROBAD" in veredicto_raw and "RECHAZAD" not in veredicto_raw:
                return {
                    "aprobada": True,
                    "fallback_used": False,
                    "motivo_breve": motivo,
                    "criterio_incumplido": "ninguno",
                }
            if resp_sustento is True and contradice is False:
                return {
                    "aprobada": True,
                    "fallback_used": False,
                    "motivo_breve": motivo,
                    "criterio_incumplido": "ninguno",
                }
        except Exception:
            pass

    # 2. Resguardo por regex sobre campo `veredicto` o palabra explícita
    ver_match = re.search(r'"?veredicto"?\s*[:=]\s*"?(APROBAD[OA]|RECHAZAD[OA])"?', txt, flags=re.IGNORECASE)
    mot_match = re.search(r'"?motivo_breve"?\s*[:=]\s*"([^"]+)"', txt, flags=re.IGNORECASE)
    crit_match = re.search(r'"?criterio_incumplido"?\s*[:=]\s*"([^"]+)"', txt, flags=re.IGNORECASE)
    motivo_fb = mot_match.group(1).strip() if mot_match else ""
    criterio_fb = crit_match.group(1).strip() if crit_match else "ninguno"

    if ver_match:
        v_up = ver_match.group(1).upper()
        is_aprob = v_up.startswith("APROBAD")
        return {
            "aprobada": is_aprob,
            "fallback_used": False,
            "motivo_breve": motivo_fb,
            "criterio_incumplido": "ninguno" if is_aprob else criterio_fb,
        }

    up = txt.upper()
    has_aprobado = "APROBADO" in up or "APROBADA" in up
    has_rechazado = "RECHAZADO" in up or "RECHAZADA" in up
    if has_rechazado and not has_aprobado:
        return {
            "aprobada": False,
            "fallback_used": False,
            "motivo_breve": motivo_fb,
            "criterio_incumplido": criterio_fb if criterio_fb != "ninguno" else "evasiva_o_sin_sustento",
        }
    if has_aprobado and not has_rechazado:
        return {
            "aprobada": True,
            "fallback_used": False,
            "motivo_breve": motivo_fb,
            "criterio_incumplido": "ninguno",
        }

    return {
        "aprobada": True,
        "fallback_used": True,
        "motivo_breve": "",
        "criterio_incumplido": "ninguno",
    }


def _invoke_llm_with_temp(
    llm: Any,
    prompt: str,
    temperature: float,
    json_mode: bool = False,
    max_tokens: int | None = None,
) -> str:
    """Invoca el LLM con la temperatura indicada, `format='json'` opcional y tope `num_predict`
    para evitar divagaciones largas en `OllamaLLM`, manteniendo compatibilidad con mocks.
    """
    if hasattr(llm, "model_copy") and hasattr(llm, "temperature"):
        try:
            updates: dict[str, Any] = {"temperature": temperature}
            if json_mode and hasattr(llm, "format"):
                updates["format"] = "json"
            if max_tokens is not None and hasattr(llm, "num_predict"):
                updates["num_predict"] = max_tokens
            bound_llm = llm.model_copy(update=updates)
            return str(bound_llm.invoke(prompt))
        except Exception:
            pass
    if hasattr(llm, "bind"):
        try:
            bind_kwargs: dict[str, Any] = {"temperature": temperature}
            if json_mode:
                bind_kwargs["format"] = "json"
            if max_tokens is not None:
                bind_kwargs["num_predict"] = max_tokens
            return str(llm.bind(**bind_kwargs).invoke(prompt))
        except Exception:
            pass
    return str(llm.invoke(prompt))


def init_dependencies(llm: OllamaLLM, retriever, db: Chroma | None = None) -> None:
    """Inicializar LLM, retriever general y (opcionalmente) la DB para filtros con k=15."""
    global _llm, _db, _retrievers  # noqa: PLW0603
    _llm = llm
    _db = db

    _retrievers["general"] = retriever

    if db is not None:
        for agent_name, domain in AGENT_DOMAIN_MAP.items():
            try:
                _retrievers[agent_name] = db.as_retriever(
                    search_kwargs={"k": RETRIEVAL_TOP_K, "filter": {"dominio": domain}},
                )
                logger.info(
                    "Retriever filtrado creado para '%s' (dominio=%s, k=%d).",
                    agent_name,
                    domain,
                    RETRIEVAL_TOP_K,
                )
            except Exception as e:
                logger.warning(
                    "No se pudo crear retriever filtrado para '%s': %s. "
                    "Usando retriever general.",
                    agent_name,
                    e,
                )
                _retrievers[agent_name] = retriever
    else:
        for agent_name in AGENT_DOMAIN_MAP:
            _retrievers[agent_name] = retriever


def _require_deps():
    if _llm is None:
        raise RuntimeError("Llamar init_dependencies() antes de ejecutar nodos.")
    return _llm


def _get_retriever(agent: str = "general"):
    """Obtiene el retriever para un agente. Fallback al general."""
    return _retrievers.get(agent, _retrievers.get("general"))


def _fetch_anchor_documents(section_key: str) -> list[Document]:
    """Recupera de ChromaDB los fragmentos exactos de los artículos ancla del Decreto 1082 de 2015
    usando `dominio="juridico"` independientemente del agente activo, tolerando variantes con y sin
    espacio tras `ARTÍCULO`.
    """
    if _db is None:
        return []
    anchor_groups = SECTION_ANCHOR_ARTICLES.get(section_key, [])
    if not anchor_groups:
        return []

    anchor_docs: list[Document] = []
    seen_snippets: set[str] = set()

    for variants in anchor_groups:
        for art_variant in variants:
            try:
                res = _db.get(
                    where={"dominio": "juridico"},
                    where_document={"$contains": art_variant},
                )
                docs_raw = res.get("documents") or []
                metas_raw = res.get("metadatas") or []
                found_in_variant = False
                for txt, meta in zip(docs_raw, metas_raw):
                    if txt:
                        norm_txt = _normalize_chunk_text(txt)
                        sig = norm_txt[:180].lower()
                        if sig not in seen_snippets:
                            seen_snippets.add(sig)
                            anchor_docs.append(Document(page_content=norm_txt, metadata=meta or {}))
                            found_in_variant = True
                if found_in_variant:
                    break
            except Exception as e:
                logger.debug("Aviso en búsqueda de artículo ancla '%s': %s", art_variant, e)
    return anchor_docs


def _post_filter_retrieved_docs(
    docs: list[Document],
    section_key: str,
    max_chunks: int = FILTERED_TOP_K,
) -> list[Document]:
    """Filtra fragmentos ruidosos (en minúsculas) y excluye `CCE_Guia_Garantias_Contratacion.pdf`
    cuando `section_key != "forma_pago_ejecucion"`, con resguardo para nunca retornar vacío.
    """
    if not docs:
        return []

    filtered: list[Document] = []
    non_garantias_fallback: list[Document] = []
    seen_texts: set[str] = set()

    for doc in docs:
        norm_text = _normalize_chunk_text(doc.page_content or "").strip()
        if not norm_text:
            continue
        dedup_key = norm_text[:220].lower()
        if dedup_key in seen_texts:
            continue

        source_lower = str(doc.metadata.get("source", "")).lower()
        text_lower = norm_text.lower()

        # Regla 1: Descartar fuentes excluidas (Decreto 19 antitrámites/tributario, Ley 1508 APP, Ley 1882 obra)
        if any(excl_src in source_lower for excl_src in EXCLUDED_SOURCES_LOWER):
            continue

        # Regla 2: En secciones distintas a forma_pago_ejecucion, descartar Guía de Garantías
        if section_key != "forma_pago_ejecucion" and "cce_guia_garantias_contratacion.pdf" in source_lower:
            continue

        # Regla 2b: En valor_presupuesto priorizar Decreto 1082 y Guía de Estudios del Sector (evitar ruido de riesgos/habilitantes)
        if section_key == "valor_presupuesto" and (
            "cce_manual_requisitos_habilitantes_v3.pdf" in source_lower
            or "cce_manual_riesgos_m_icr_01.pdf" in source_lower
        ):
            continue

        clean_doc = Document(page_content=norm_text, metadata=dict(doc.metadata or {}))
        non_garantias_fallback.append(clean_doc)

        # Regla 3: Descartar fragmentos cuyo texto trate de temas ajenos al contrato
        if any(term in text_lower for term in NOISE_TERMS_LOWER):
            continue

        seen_texts.add(dedup_key)
        filtered.append(clean_doc)
        if len(filtered) >= max_chunks:
            break

    # Resguardo: si el filtro descartara todos los resultados, no retornar contexto vacío
    if not filtered:
        if non_garantias_fallback:
            logger.warning(
                "Post-filtro RAG descartó todos los candidatos en '%s'; activando resguardo sin garantías (%d docs).",
                section_key,
                min(len(non_garantias_fallback), max_chunks),
            )
            return non_garantias_fallback[:max_chunks]
        logger.warning(
            "Post-filtro RAG descartó todos los candidatos en '%s'; activando resguardo bruto (%d docs).",
            section_key,
            min(len(docs), max_chunks),
        )
        return [
            Document(page_content=_normalize_chunk_text(d.page_content or ""), metadata=dict(d.metadata or {}))
            for d in docs[:max_chunks]
        ]

    return filtered


# ---------------------------------------------------------------------------
# Nodo 1: Retrieval (Consultas dirigidas por sección + k=15 + post-filtro)
# ---------------------------------------------------------------------------
def retrieval_node(state: DialecticState) -> dict:
    """Recupera contexto normativo combinando `SECTION_RETRIEVAL_QUERIES`, artículos ancla (dominio jurídico)
    y `k=15` del dominio del agente activo con post-filtro de ruido.
    """
    _require_deps()
    agente = state.get("agente_actual", "general")
    domain = AGENT_DOMAIN_MAP.get(agente, "juridico")
    retriever = _get_retriever(agente)

    if retriever is None and _db is None:
        return {
            "contexto_normativo": "",
            "fuentes": [],
            "errores": state.get("errores", []) + ["Sin retriever disponible"],
        }

    raw_section = state.get("seccion_actual") or state.get("seccion_nombre") or "justificacion"
    section_key = resolve_section_key(raw_section)
    section_query_terms = SECTION_RETRIEVAL_QUERIES.get(
        section_key,
        SECTION_RETRIEVAL_QUERIES["justificacion"],
    )

    cfg = state.get("config", {})
    codigos_unspsc = cfg.get("codigos_unspsc") or CASO_MAESTRO_TI["codigos_unspsc"]
    unspsc_hint = ""
    if section_key == "objeto_especificaciones":
        unspsc_hint = (
            " clasificador de bienes y servicios UNSPSC G-CBS-02 "
            + " ".join(codigos_unspsc)
        )

    borrador_txt = (state.get("borrador_usuario") or "").strip()
    query = f"{borrador_txt} {section_query_terms}{unspsc_hint}".strip()

    try:
        # 1. Anclar artículos normativos exactos del Decreto 1082 (dominio="juridico" para cualquier agente)
        anchor_docs = _fetch_anchor_documents(section_key)

        # 2. Recuperar k=15 candidatos por similitud vectorial en ChromaDB sobre el dominio del agente activo
        vector_docs: list[Document] = []
        if _db is not None:
            try:
                vector_docs = _db.similarity_search(
                    query,
                    k=RETRIEVAL_TOP_K,
                    filter={"dominio": domain},
                )
            except Exception:
                if retriever is not None:
                    vector_docs = list(retriever.invoke(query))
        elif retriever is not None:
            vector_docs = list(retriever.invoke(query))

        candidate_docs = anchor_docs + vector_docs
        filtered_docs = _post_filter_retrieved_docs(
            candidate_docs,
            section_key=section_key,
            max_chunks=FILTERED_TOP_K,
        )

        contexto = "\n\n".join(doc.page_content for doc in filtered_docs)
        fuentes = []
        for doc in filtered_docs:
            src = doc.metadata.get("source", "desconocido")
            if src not in fuentes:
                fuentes.append(src)

        logger.info(
            "Retrieval (%s | %s): %d candidatos (k=%d + %d anclas) -> %d filtrados, %d fuentes.",
            agente,
            section_key,
            len(candidate_docs),
            len(vector_docs),
            len(anchor_docs),
            len(filtered_docs),
            len(fuentes),
        )
        return {"contexto_normativo": contexto, "fuentes": fuentes}
    except Exception as e:
        logger.error("Error en retrieval (%s): %s", agente, e)
        return {
            "errores": state.get("errores", []) + [f"Retrieval falló: {e}"],
            "contexto_normativo": "",
            "fuentes": [],
        }


# ---------------------------------------------------------------------------
# Nodo 2: Committee — agente del comité genera observación (sin spoilers + memoria Ronda 2)
# ---------------------------------------------------------------------------
def committee_node(state: DialecticState) -> dict:
    """El agente actual del comité genera una observación crítica dentro de `SECTION_AUDIT_SCOPE`."""
    llm = _require_deps()
    agente = state.get("agente_actual", "juridico")

    dynamic_prompt_map = {
        "juridico": _prompts_module.get_committee_juridico_prompt,
        "financiero": _prompts_module.get_committee_financiero_prompt,
        "tecnico": _prompts_module.get_committee_tecnico_prompt,
    }
    prompt_fn = dynamic_prompt_map.get(agente, _prompts_module.get_committee_juridico_prompt)

    cfg = state.get("config", {})
    seccion_ref = state.get("seccion_actual") or state.get("seccion_nombre", "justificacion")
    section_key = resolve_section_key(seccion_ref)

    codigos_unspsc = cfg.get("codigos_unspsc") or CASO_MAESTRO_TI["codigos_unspsc"]
    unspsc_context = (
        format_unspsc_for_prompt(codigos_unspsc)
        if section_key == "objeto_especificaciones"
        else ""
    )
    caso_maestro_context = format_caso_maestro_for_section(section_key, include_solutions=False)

    prompt = prompt_fn(
        seccion=seccion_ref,
        modalidad=cfg.get("modalidad") or CASO_MAESTRO_TI["modalidad"],
        objeto=cfg.get("objeto") or CASO_MAESTRO_TI["objeto"],
        borrador=state.get("borrador_usuario", ""),
        contexto_normativo=state.get("contexto_normativo", ""),
        unspsc_context=unspsc_context,
        secop_context="",
        caso_maestro_context=caso_maestro_context,
        defensas_previas=state.get("defensas_usuario", []),
        observaciones_previas=state.get("observaciones_auditor", []),
        motivo_rechazo_previo=state.get("motivo_evaluacion", ""),
    )

    fallback_obs = FALLBACK_COMMITTEE_OBSERVATIONS.get(
        (section_key, agente),
        FALLBACK_COMMITTEE_OBSERVATIONS.get(
            (section_key, "juridico"),
            FALLBACK_COMMITTEE_OBSERVATIONS[("justificacion", "juridico")],
        ),
    )

    prev_obs_list = state.get("observaciones_auditor", [])
    try:
        observacion = _clean_committee_output(
            _invoke_llm_with_temp(llm, prompt, temperature=TEMP_COMMITTEE, max_tokens=190)
        )
        if not _is_valid_committee_observation(observacion) or _is_duplicate_observation(observacion, prev_obs_list):
            logger.warning(
                "Committee [%s | %s] devolvió salida corta o repetida respecto a ronda previa; reintentando.",
                agente,
                section_key,
            )
            anti_dup_prompt = (
                prompt
                + "\nCORRECCIÓN OBLIGATORIA: NO repitas el tema de la intervención anterior; formula una observación "
                "y pregunta completamente nuevas desde tu especialidad actual."
            )
            observacion = _clean_committee_output(
                _invoke_llm_with_temp(llm, anti_dup_prompt, temperature=0.25, max_tokens=190)
            )
        if not _is_valid_committee_observation(observacion) or _is_duplicate_observation(observacion, prev_obs_list):
            logger.warning(
                "Committee [%s | %s] mantuvo salida inválida/repetida tras reintento; aplicando fallback especialista.",
                agente,
                section_key,
            )
            observacion = fallback_obs

        observaciones = state.get("observaciones_auditor", []) + [observacion]
        historial = state.get("historial_agentes", []) + [agente]
        iteracion = state.get("iteracion_actual", 0) + 1
        logger.info("Committee [%s] iteración %d: observación generada (%d chars).", agente, iteracion, len(observacion))
        return {
            "observaciones_auditor": observaciones,
            "historial_agentes": historial,
            "iteracion_actual": iteracion,
        }
    except Exception as e:
        logger.error("Error en committee [%s | %s]: %s. Aplicando fallback determinista.", agente, section_key, e)
        observaciones = state.get("observaciones_auditor", []) + [fallback_obs]
        historial = state.get("historial_agentes", []) + [agente]
        iteracion = state.get("iteracion_actual", 0) + 1
        return {
            "observaciones_auditor": observaciones,
            "historial_agentes": historial,
            "iteracion_actual": iteracion,
            "errores": state.get("errores", []) + [f"Committee [{agente}] falló: {e}"],
        }


# ---------------------------------------------------------------------------
# Nodo 3: Tutor — pista normativa (con soluciones de referencia de la sección)
# ---------------------------------------------------------------------------
def tutor_node(state: DialecticState) -> dict:
    """Da una pista normativa al usuario dentro de `SECTION_AUDIT_SCOPE` sin redactar la respuesta."""
    llm = _require_deps()
    observaciones = state.get("observaciones_auditor", [])
    defensas = state.get("defensas_usuario", [])

    cfg = state.get("config", {})
    seccion_ref = state.get("seccion_actual") or state.get("seccion_nombre", "justificacion")
    section_key = resolve_section_key(seccion_ref)

    codigos_unspsc = cfg.get("codigos_unspsc") or CASO_MAESTRO_TI["codigos_unspsc"]
    unspsc_context = (
        format_unspsc_for_prompt(codigos_unspsc)
        if section_key == "objeto_especificaciones"
        else ""
    )
    caso_maestro_context = format_caso_maestro_for_section(section_key, include_solutions=True)

    prompt = _prompts_module.get_tutor_prompt(
        seccion=seccion_ref,
        objeto=cfg.get("objeto") or CASO_MAESTRO_TI["objeto"],
        borrador=state.get("borrador_usuario", ""),
        observacion_previa=observaciones[-1] if observaciones else "",
        defensa_previa=defensas[-1] if defensas else "",
        contexto_normativo=state.get("contexto_normativo", ""),
        unspsc_context=unspsc_context,
        caso_maestro_context=caso_maestro_context,
        motivo_rechazo_previo=state.get("motivo_evaluacion", ""),
        modalidad=cfg.get("modalidad") or CASO_MAESTRO_TI["modalidad"],
    )

    try:
        pista = _invoke_llm_with_temp(llm, prompt, temperature=TEMP_COMMITTEE, max_tokens=190).strip()
        observaciones_new = state.get("observaciones_auditor", []) + [f"📚 PISTA DEL TUTOR:\n{pista}"]
        historial = state.get("historial_agentes", []) + ["tutor"]
        iteracion = state.get("iteracion_actual", 0) + 1
        logger.info("Tutor activado en iteración %d.", iteracion)
        return {
            "observaciones_auditor": observaciones_new,
            "historial_agentes": historial,
            "iteracion_actual": iteracion,
            "tutor_activado": True,
        }
    except Exception as e:
        logger.error("Error en tutor: %s", e)
        return {"errores": state.get("errores", []) + [f"Tutor falló: {e}"]}


# ---------------------------------------------------------------------------
# Nodo 4: Evaluate (evalúa realmente toda defensa, incluida la Ronda 3 tras Tutor)
# ---------------------------------------------------------------------------
def evaluate_node(state: DialecticState) -> dict:
    """Evalúa realmente la defensa del usuario con el LLM (incluso cuando `iteracion >= max_iter`)
    para registrar el veredicto genuino en telemetría, retornando `force_synthesis = (iteracion >= max_iter)`
    para permitir avanzar a síntesis al cumplir el límite de intentos sin inflar aprobaciones.
    """
    llm = _require_deps()
    defensas = state.get("defensas_usuario", [])
    observaciones = state.get("observaciones_auditor", [])
    iteracion = state.get("iteracion_actual", 0)
    max_iter = state.get("max_iteraciones", 3)
    force_synth = bool(iteracion >= max_iter)

    if not defensas or not observaciones:
        return {
            "friccion_aprobada": False,
            "eval_fallback_used": False,
            "force_synthesis": force_synth,
            "motivo_evaluacion": "",
            "criterio_incumplido": "pertinencia_directa",
        }

    # Pre-filtro determinista para admisiones explícitas de falta de verificación o evasión circular
    evasion_reason = _detect_explicit_evasion(defensas[-1])
    if evasion_reason is not None:
        logger.info(
            "Evaluación iteración %d/%d: RECHAZADA por pre-filtro determinista de evasión (force_synthesis=%s).",
            iteracion,
            max_iter,
            force_synth,
        )
        return {
            "friccion_aprobada": False,
            "eval_fallback_used": False,
            "force_synthesis": force_synth,
            "motivo_evaluacion": evasion_reason,
            "criterio_incumplido": "evasiva_o_sin_sustento",
        }

    cfg = state.get("config", {})
    seccion_ref = state.get("seccion_actual") or state.get("seccion_nombre", "justificacion")
    seccion_label = state.get("seccion_nombre") or seccion_ref
    section_key = resolve_section_key(seccion_ref)
    caso_maestro_context = format_caso_maestro_for_section(section_key, include_solutions=True)

    prompt = _prompts_module.get_evaluation_prompt(
        observacion=observaciones[-1],
        defensa=defensas[-1],
        contexto_normativo=state.get("contexto_normativo", ""),
        caso_maestro_context=caso_maestro_context,
        seccion=seccion_label,
        modalidad=cfg.get("modalidad") or CASO_MAESTRO_TI["modalidad"],
        objeto=cfg.get("objeto") or CASO_MAESTRO_TI["objeto"],
        presupuesto_cdp=float(cfg.get("presupuesto") or CASO_MAESTRO_TI["cdp_maximo"]),
        borrador_usuario=state.get("borrador_usuario", ""),
        pregunta_auditor=observaciones[-1],
        defensa_usuario=defensas[-1],
        contexto_rag=state.get("contexto_normativo", ""),
    )

    try:
        raw_eval = _invoke_llm_with_temp(llm, prompt, temperature=0.0, json_mode=True, max_tokens=180)
        parsed = _parse_evaluation_response(raw_eval)
        if parsed["fallback_used"]:
            raw_eval = _invoke_llm_with_temp(llm, prompt, temperature=TEMP_EVAL_SYNTH, json_mode=False, max_tokens=180)
            parsed = _parse_evaluation_response(raw_eval)
        aprobada = bool(parsed["aprobada"])
        fallback_used = bool(parsed["fallback_used"])
        motivo_breve = str(parsed["motivo_breve"])
        criterio_inc = str(parsed["criterio_incumplido"])

        if fallback_used:
            logger.warning(
                "EvaluateNode no pudo parsear respuesta del LLM ('%s'). "
                "Activando fallback de aprobación (eval_fallback_used=True).",
                raw_eval.strip()[:140],
            )

        logger.info(
            "Evaluación iteración %d/%d: %s (criterio=%s, force_synthesis=%s, eval_fallback_used=%s)",
            iteracion,
            max_iter,
            "APROBADA" if aprobada else "RECHAZADA",
            criterio_inc,
            force_synth,
            fallback_used,
        )
        return {
            "friccion_aprobada": aprobada,
            "eval_fallback_used": fallback_used,
            "force_synthesis": force_synth,
            "motivo_evaluacion": motivo_breve,
            "criterio_incumplido": criterio_inc,
        }
    except Exception as e:
        logger.error("Error en evaluate: %s. Activando fallback (eval_fallback_used=True).", e)
        return {
            "friccion_aprobada": True,
            "eval_fallback_used": True,
            "force_synthesis": force_synth,
            "motivo_evaluacion": "",
            "criterio_incumplido": "ninguno",
            "errores": state.get("errores", []) + [f"Evaluate falló: {e}"],
        }


# ---------------------------------------------------------------------------
# Nodo 5: Synthesis (pureza en Condición A + coherencia transversal + cero alucinaciones)
# ---------------------------------------------------------------------------
def synthesis_node(state: DialecticState) -> dict:
    """Genera el texto final de la sección manteniendo pureza en Condición A y coherencia transversal."""
    llm = _require_deps()
    condition = str(state.get("condition", "B") or "B").upper()
    cfg = state.get("config", {})
    entidad = cfg.get("entidad") or CASO_MAESTRO_TI["entidad"]
    objeto = cfg.get("objeto") or CASO_MAESTRO_TI["objeto"]
    modalidad = cfg.get("modalidad") or CASO_MAESTRO_TI["modalidad"]
    presupuesto = float(cfg.get("presupuesto") or CASO_MAESTRO_TI["cdp_maximo"])
    borrador_usuario = state.get("borrador_usuario", "")
    seccion_nombre = state.get("seccion_nombre", "General")
    seccion_ref = state.get("seccion_actual") or seccion_nombre
    section_key = resolve_section_key(seccion_ref)
    secciones_previas = state.get("secciones_completadas") or {}

    if condition == "A":
        human_combined = borrador_usuario
        prompt = _prompts_module.get_synthesis_prompt(
            seccion=seccion_nombre,
            objeto=objeto,
            borrador_usuario=borrador_usuario,
            defensa_usuario="",
            unspsc_context="",
            condition="A",
            modalidad=modalidad,
            presupuesto=presupuesto,
            seccion_key=section_key,
            entidad=entidad,
            secciones_previas=secciones_previas,
        )
    else:
        defensas = state.get("defensas_usuario", [])
        defensa_consolidada = "\n".join(defensas) if defensas else ""
        human_combined = f"{borrador_usuario}\n{defensa_consolidada}".strip()
        codigos_unspsc = cfg.get("codigos_unspsc") or CASO_MAESTRO_TI["codigos_unspsc"]
        unspsc_context = (
            format_unspsc_for_prompt(codigos_unspsc)
            if section_key == "objeto_especificaciones"
            else ""
        )
        prompt = _prompts_module.get_synthesis_prompt(
            seccion=seccion_nombre,
            objeto=objeto,
            borrador_usuario=borrador_usuario,
            defensa_usuario=defensa_consolidada,
            unspsc_context=unspsc_context,
            condition="B",
            modalidad=modalidad,
            presupuesto=presupuesto,
            seccion_key=section_key,
            entidad=entidad,
            secciones_previas=secciones_previas,
        )

    try:
        raw_texto = _invoke_llm_with_temp(llm, prompt, temperature=TEMP_EVAL_SYNTH, max_tokens=650)
        if _has_synthesis_defect(raw_texto, modalidad=modalidad, human_text=human_combined):
            logger.warning(
                "SynthesisNode detectó defecto formal en primer intento (%s); reintentando con corrección estricta.",
                section_key,
            )
            retry_prompt = (
                prompt
                + "\nCORRECCIÓN OBLIGATORIA: Reescribe el texto completo en prosa institucional formal ('la Entidad'), "
                "cerrando el último párrafo con punto final, sin usar 'participante', 'estructurador' ni 'insumo base', "
                "sin inventar cifras monetarias que no estén en el texto, sin escribir 'COP' sin número, sin corchetes "
                "y sin mencionar 'Acta de Adjudicación'."
            )
            raw_texto = _invoke_llm_with_temp(llm, retry_prompt, temperature=0.05, max_tokens=600)
        texto = _clean_synthesis_output(raw_texto, seccion_nombre=seccion_nombre, modalidad=modalidad)
        if human_combined and not re.search(r"\d", human_combined):
            texto = re.sub(r"\bCOP\s*[\d.,]+", "", texto)
            texto = re.sub(r"[ \t]{2,}", " ", texto).strip()
        logger.info("Síntesis generada (condition=%s, seccion=%s): %d caracteres.", condition, section_key, len(texto))
        return {"texto_final": texto}
    except Exception as e:
        logger.error("Error en synthesis: %s", e)
        return {
            "texto_final": "Error al generar la síntesis. Intente nuevamente.",
            "errores": state.get("errores", []) + [f"Synthesis falló: {e}"],
        }


# ---------------------------------------------------------------------------
# Helpers para el frontend
# ---------------------------------------------------------------------------
def get_next_agent(iteracion: int, agentes_disponibles: list[str]) -> str:
    """Determina el siguiente agente del comité en round-robin."""
    if not agentes_disponibles:
        return "juridico"
    idx = iteracion % len(agentes_disponibles)
    return agentes_disponibles[idx]


def should_activate_tutor(iteracion: int, max_iteraciones: int) -> bool:
    """Determina si se debe activar el tutor (en la penúltima iteración tras rechazo)."""
    return iteracion >= 2 and iteracion < max_iteraciones
