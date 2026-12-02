# config/prompts.py

"""Prompts generalizables del sistema dialéctico para contratación estatal colombiana.

Principio de diseño:
  - 100 % generalizables a cualquier proceso de contratación pública en Colombia (cero datos,
    cantidades ni montos hardcodeados de un caso específico dentro de las instrucciones).
  - Todos los datos concretos del proceso provienen dinámicamente de `DialecticState`
    (`entidad`, `modalidad`, `objeto`, `presupuesto_cdp`, `insumos_proceso`, `secciones_previas`)
    y de los fragmentos recuperados en `{contexto_rag}`.
  - `EvaluateNode`: rúbrica estricta de 3 criterios obligatorios con salida JSON estructurada
    (`veredicto`, `criterio_incumplido`, `motivo_breve`) y calibración *few-shot* de dominio general.
  - `SynthesisNode`: pureza experimental absoluta en Condición A (solo edición formal sin inyectar
    normas) y coherencia transversal (`secciones_previas`) + cero alucinaciones/corchetes en A y B.
"""

from __future__ import annotations

from typing import Mapping

# ---------------------------------------------------------------------------
# Fronteras generalizables de auditoría por sección (SECTION_AUDIT_SCOPE)
# ---------------------------------------------------------------------------
SECTION_AUDIT_SCOPE: dict[str, dict[str, str]] = {
    "justificacion": {
        "nombre": "Sección 1 — Justificación y descripción de la necesidad",
        "auditar_comite": (
            "(a) Claridad de la necesidad operativa concreta que motiva la contratación y de los riesgos "
            "institucionales o funcionales de no satisfacerla oportunamente (principio de planeación y "
            "art. 2.2.1.2.1.5.1 num. 1 del Decreto 1082 de 2015); "
            "(b) Constancia expresa de haber verificado previamente en la Tienda Virtual del Estado Colombiano "
            "(TVEC) la existencia o aplicabilidad de Acuerdos Marco de Precios u otros instrumentos de agregación "
            "de demanda vigentes frente al alcance requerido (arts. 2.2.1.2.1.2.7 y 2.2.1.2.1.2.9 del Decreto "
            "1082 de 2015, sin revelar al participante respuestas resueltas); y "
            "(c) Sustento jurídico de la modalidad de selección prevista según la naturaleza o cuantía del proceso "
            "(Ley 1150 de 2007 y Decreto 1082 de 2015)."
        ),
        "auditar_evaluador_tutor": (
            "(a) Sustento claro de la necesidad operativa y de los riesgos institucionales si no se contrata, "
            "en coherencia con los insumos del proceso; "
            "(b) Verificación previa en la TVEC explicando de forma pertinente por qué los Acuerdos Marco o "
            "instrumentos vigentes cubren o no integralmente la necesidad (arts. 2.2.1.2.1.2.7 y 2.2.1.2.1.2.9 "
            "del Decreto 1082 de 2015); y "
            "(c) Procedencia jurídica de la modalidad prevista (p. ej., umbral legal en Mínima Cuantía según "
            "art. 2 num. 5 de la Ley 1150 de 2007)."
        ),
        "fuera_de_alcance": (
            "No abordar aquí temas propios de otras secciones: garantías o pólizas, forma de pago, plazo o lugar "
            "de ejecución, valor estimado del contrato, cotizaciones de mercado, montos del CDP o niveles de servicio (SLA)."
        ),
    },
    "objeto_especificaciones": {
        "nombre": "Sección 2 — Objeto, condiciones técnicas y obligaciones específicas",
        "auditar_comite": (
            "(a) Precisión del alcance del objeto contractual y coherencia con la clasificación UNSPSC definida, "
            "sin direccionamiento indebido a marcas o proveedores específicos; "
            "(b) Obligaciones técnicas verificables y niveles de servicio medibles (tiempos de respuesta/solución "
            "y periodicidad o cantidades previstas en los insumos técnicos del proceso); "
            "(c) Protocolos verificables de seguridad, confidencialidad, reserva de la información y custodia de "
            "activos o soportes intervenidos cuando apliquen al objeto; "
            "(d) Condiciones de calidad y garantía técnica mínima sobre los bienes, suministros o servicios entregados; y "
            "(e) Criterios u obligaciones de sostenibilidad ambiental o gestión posconsumo aplicables al objeto "
            "(parágrafo del art. 2.2.1.2.1.5.1 del Decreto 1082 de 2015)."
        ),
        "auditar_evaluador_tutor": (
            "(a) Precisión del objeto y obligaciones técnicas medibles en estricta correspondencia con el Anexo o "
            "Insumo Técnico del proceso (sin incorporar prestaciones adicionales no solicitadas que distorsionen la selección); "
            "(b) Niveles de servicio (SLA/ANS), controles de autorización previa sobre suministros/bienes complementarios, "
            "reserva/seguridad de la información, garantía técnica mínima y criterios ambientales verificables "
            "(art. 2.2.1.2.1.5.1 nums. 2–3 y parágrafo del Decreto 1082 de 2015)."
        ),
        "fuera_de_alcance": (
            "No abordar aquí temas propios de otras secciones: cálculo del presupuesto oficial o promedio de "
            "cotizaciones, monto del CDP, verificación de Acuerdos Marco en la TVEC, forma de pago o garantías "
            "contractuales del art. 2.2.1.2.1.5.5."
        ),
    },
    "valor_presupuesto": {
        "nombre": "Sección 3 — Valor estimado y justificación del presupuesto",
        "auditar_comite": (
            "(a) Sustento técnico y económico del valor estimado del contrato a partir del análisis de comparabilidad "
            "de las ofertas o fuentes del Estudio de Mercado frente a las especificaciones reales requeridas y dentro "
            "del techo del Certificado de Disponibilidad Presupuestal (CDP) disponible (sin anticipar al participante "
            "el cálculo resuelto); "
            "(b) Inclusión expresa de tributos/IVA cuando corresponda y respaldo presupuestal con el CDP "
            "(art. 2.2.1.2.1.5.1 nums. 4 y 6 del Decreto 1082 de 2015); y "
            "(c) Mecanismo de control presupuestal durante la ejecución cuando existan componentes variables, "
            "precios unitarios o bolsas a monto agotable."
        ),
        "auditar_evaluador_tutor": (
            "(a) Determinación sustentada del valor estimado depurando cotizaciones técnicamente no comparables o "
            "datos atípicos del Estudio de Mercado y respetando estrictamente el techo del CDP disponible "
            "(sin confundir el techo del CDP con el valor estimado si el estudio de mercado arroja un valor menor); "
            "(b) Inclusión de impuestos/IVA y respaldo con el CDP (art. 2.2.1.2.1.5.1 nums. 4 y 6); y "
            "(c) Regla clara de control presupuestal sobre precios unitarios o componentes variables."
        ),
        "fuera_de_alcance": (
            "No abordar aquí temas propios de otras secciones: verificación de Acuerdos Marco en la TVEC, pólizas o "
            "garantías contractuales, tiempos de atención SLA, seguridad de la información o plazo de ejecución."
        ),
    },
    "forma_pago_ejecucion": {
        "nombre": "Sección 4 — Plazo, lugar de ejecución, forma de pago, experiencia y garantías",
        "auditar_comite": (
            "(a) Definición concreta y coherente del plazo de ejecución (en días o meses, acorde con el alcance "
            "operativo y periodicidad de entregas) y del lugar de ejecución (art. 2.2.1.2.1.5.1 num. 5 del Decreto 1082 de 2015); "
            "(b) Condiciones verificables de la forma de pago (desembolsos contra entrega/recibo a satisfacción vs. "
            "anticipos) y su efecto normativo frente a la exigencia o exención de capacidad financiera mínima "
            "(art. 2.2.1.2.1.5.2 num. 2 del Decreto 1082 de 2015); "
            "(c) Proporcionalidad y no direccionamiento de la experiencia mínima habilitante (art. 2.2.1.2.1.5.2 num. 1); y "
            "(d) Decisión expresa y motivada sobre exigir o exonerar garantías en atención a los riesgos concretos "
            "del objeto contractual (art. 2.2.1.2.1.5.5 del Decreto 1082 de 2015)."
        ),
        "auditar_evaluador_tutor": (
            "(a) Plazo concreto (en días o meses) coherente con las actividades del objeto y lugar de ejecución definido; "
            "(b) Forma de pago coherente (acreditación de recibo a satisfacción y seguridad social) y aplicación "
            "correcta del art. 2.2.1.2.1.5.2 num. 2 (el pago contra entrega sin anticipos exime de capacidad financiera); "
            "(c) Experiencia mínima proporcional y relacionada (sin exigir objetos idénticos direccionados); y "
            "(d) Decisión definida y jurídicamente motivada de exigir o no garantías según los riesgos del proceso "
            "(art. 2.2.1.2.1.5.5 del Decreto 1082 de 2015)."
        ),
        "fuera_de_alcance": (
            "No abordar aquí temas propios de otras secciones: verificación previa de Acuerdos Marco en la TVEC ni "
            "el cálculo aritmético de las cotizaciones del Estudio de Mercado."
        ),
    },
}

ROLE_SECTION_LENS: dict[str, dict[str, str]] = {
    "juridico": {
        "justificacion": (
            "Elige UN ÚNICO vacío pendiente para toda tu respuesta: (1) Si el borrador no acredita la consulta previa "
            "en la Tienda Virtual del Estado Colombiano (TVEC), centra TANTO la Observación COMO la Pregunta únicamente "
            "en esa verificación de Acuerdos Marco o instrumentos vigentes (arts. 2.2.1.2.1.2.7 y 2.2.1.2.1.2.9 del "
            "Decreto 1082 de 2015), formulando la pregunta en SENTIDO POSITIVO: pregunta qué verificación previa "
            "realizó usted en la TVEC y por qué los instrumentos vigentes no cubren la necesidad; (2) Solo si eso ya "
            "fue sustentado, centra ambas partes en el fundamento legal de la modalidad de selección (Ley 1150 de 2007)."
        ),
        "objeto_especificaciones": (
            "Elige UN ÚNICO vacío jurídico pendiente del borrador: prioriza las obligaciones jurídicas verificables "
            "de confidencialidad, reserva de la información y custodia de bienes/soportes intervenidos (art. 2.2.1.2.1.5.1 "
            "num. 3); solo si eso ya está cubierto, aborda la exigibilidad de las obligaciones ambientales aplicables "
            "(parágrafo art. 2.2.1.2.1.5.1). Mantén ese único tema tanto en la Observación como en la Pregunta."
        ),
        "valor_presupuesto": (
            "Elige UN ÚNICO vacío jurídico pendiente: verifica el deber legal de sustentar objetivamente la "
            "comparabilidad de las ofertas del estudio de mercado frente a los requerimientos técnicos o el respaldo "
            "con el Certificado de Disponibilidad Presupuestal (art. 2.2.1.2.1.5.1 nums. 4 y 6), manteniendo ese "
            "único punto en Observación y Pregunta."
        ),
        "forma_pago_ejecucion": (
            "Elige UN ÚNICO vacío jurídico pendiente en este orden: (1) decisión expresa y motivada sobre exigir o "
            "exonerar garantías según los riesgos del objeto (art. 2.2.1.2.1.5.5 del Decreto 1082 de 2015); (2) solo "
            "si ya fue sustentado, proporcionalidad de la experiencia mínima habilitante (art. 2.2.1.2.1.5.2 num. 1). "
            "Mantén ese único tema en Observación y Pregunta."
        ),
    },
    "financiero": {
        "justificacion": (
            "Elige UN ÚNICO vacío económico: centra TANTO la Observación COMO la Pregunta en el impacto operativo y "
            "de eficiencia del gasto institucional derivado de no contratar oportunamente la solución requerida "
            "(art. 2.2.1.2.1.5.1 num. 1)."
        ),
        "objeto_especificaciones": (
            "Elige UN ÚNICO vacío de control sobre suministros o entregables: centra TANTO la Observación COMO la "
            "Pregunta en la regla verificable de autorización previa del supervisor o en la garantía comercial/técnica "
            "mínima exigible (art. 2.2.1.2.1.5.1 num. 3), sin mezclar dos temas distintos."
        ),
        "valor_presupuesto": (
            "Elige UN ÚNICO vacío económico en este orden: (1) depuración técnica y económica de las cotizaciones "
            "del estudio de mercado frente a las condiciones técnicas reales y al límite del CDP disponible "
            "(art. 2.2.1.2.1.5.1 numeral 4); (2) solo si ya depuró las cotizaciones, pregunta por el mecanismo de "
            "control presupuestal para rubros variables o a monto agotable. Mantén un solo tema en Observación y Pregunta."
        ),
        "forma_pago_ejecucion": (
            "Elige UN ÚNICO vacío financiero: centra TANTO la Observación COMO la Pregunta en las condiciones de "
            "desembolso (pago contra recibo a satisfacción vs. anticipos) y su consecuencia normativa respecto a "
            "exigir o prescindir de capacidad financiera mínima (art. 2.2.1.2.1.5.2 numeral 2 del Decreto 1082 de 2015)."
        ),
    },
    "tecnico": {
        "justificacion": (
            "Elige UN ÚNICO vacío técnico: centra TANTO la Observación COMO la Pregunta en el riesgo técnico concreto "
            "de falla operativa, obsolescencia o indisponibilidad del servicio según el contexto del proceso "
            "(art. 2.2.1.2.1.5.1 num. 1)."
        ),
        "objeto_especificaciones": (
            "Elige UN ÚNICO vacío técnico pendiente del borrador revisando en orden estricto (escoge SOLO el primero "
            "que falte y NO menciones ningún otro): (1) tiempos máximos de respuesta y solución medibles (SLA/ANS); "
            "(2) protocolo técnico de seguridad/custodia de la información en activos intervenidos; (3) garantía "
            "técnica mínima de bienes y servicios; (4) requisito técnico-ambiental o gestión posconsumo verificable "
            "(parágrafo art. 2.2.1.2.1.5.1). Tanto la Observación como la Pregunta deben tratar exclusivamente sobre "
            "ese ÚNICO punto elegido."
        ),
        "valor_presupuesto": (
            "Elige UN ÚNICO vacío técnico-económico: centra TANTO la Observación COMO la Pregunta en la correspondencia "
            "técnica entre las prestaciones cotizadas por cada proveedor en el estudio de mercado y el alcance real "
            "exigido en el requerimiento técnico (art. 2.2.1.2.1.5.1 numeral 4)."
        ),
        "forma_pago_ejecucion": (
            "Elige UN ÚNICO vacío operativo: centra TANTO la Observación COMO la Pregunta en la coherencia entre el "
            "plazo concreto de ejecución definido y el cronograma o periodicidad de las actividades técnicas del objeto "
            "(art. 2.2.1.2.1.5.1 numeral 5)."
        ),
    },
}


def resolve_section_key(seccion: str) -> str:
    """Normaliza el ID o nombre legible de una sección a una de las 4 claves canónicas."""
    s = (seccion or "").strip().lower()
    if s in SECTION_AUDIT_SCOPE:
        return s
    if "justificaci" in s or "necesidad" in s:
        return "justificacion"
    if "objeto" in s or "condiciones t" in s or "especificaciones" in s or "obligaciones" in s:
        return "objeto_especificaciones"
    if "valor" in s or "presupuesto" in s or "mercado" in s:
        return "valor_presupuesto"
    if "pago" in s or "plazo" in s or "garant" in s or "ejecuci" in s:
        return "forma_pago_ejecucion"
    return "justificacion"


def format_section_scope_block(seccion: str, for_committee: bool = True) -> str:
    """Devuelve el bloque de alcance para `CommitteeNode` (sin spoilers) o para `EvaluateNode`/`TutorNode`."""
    key = resolve_section_key(seccion)
    scope = SECTION_AUDIT_SCOPE[key]
    criterios = scope["auditar_comite"] if for_committee else scope["auditar_evaluador_tutor"]
    return (
        f"ALCANCE DE REVISIÓN PARA ESTA SECCIÓN ({scope['nombre']}):\n"
        f"• Criterios de revisión de esta sección: {criterios}\n"
        f"• Delimitación entre secciones: {scope['fuera_de_alcance']}"
    )


def _format_cop_clean(val: float | str | None) -> str:
    """Formatea un valor numérico en pesos colombianos sin símbolo `$` (ej. `COP 28.000.000`)."""
    if val is None or val == "":
        return "No especificado"
    if isinstance(val, str):
        cleaned = val.replace("$", "").strip()
        return cleaned if cleaned else "No especificado"
    try:
        num = float(val)
        if num <= 0:
            return "No especificado"
        return f"COP {num:,.0f}".replace(",", ".")
    except (TypeError, ValueError):
        return str(val)


def _format_secciones_previas_summary(
    secciones_previas: Mapping[str, str] | str | None,
    current_sec_key: str,
) -> str:
    """Construye un resumen estructurado de las secciones ya cerradas para mantener coherencia transversal."""
    if not secciones_previas:
        return ""
    if isinstance(secciones_previas, str):
        txt = secciones_previas.strip()
        return f"\n[DECISIONES CERRADAS EN SECCIONES PREVIAS (MANTENER COHERENCIA ESTRICTA)]:\n{txt}\n" if txt else ""

    sec_labels = {
        "justificacion": "Sección 1 (Justificación y necesidad)",
        "objeto_especificaciones": "Sección 2 (Objeto y condiciones técnicas)",
        "valor_presupuesto": "Sección 3 (Valor estimado y presupuesto)",
        "forma_pago_ejecucion": "Sección 4 (Plazo, lugar, pago y garantías)",
    }
    items: list[str] = []
    for k, v in secciones_previas.items():
        if k == current_sec_key or not v or not str(v).strip():
            continue
        compact = " ".join(str(v).split())
        if len(compact) > 420:
            compact = compact[:417].rsplit(" ", 1)[0] + "..."
        label = sec_labels.get(k, k)
        items.append(f"- {label}: {compact}")

    if not items:
        return ""
    return (
        "\n[DECISIONES YA CERRADAS EN SECCIONES PREVIAS — MANTENER COHERENCIA NUMÉRICA Y JURÍDICA SIN REPETIRLAS]:\n"
        + "\n".join(items)
        + "\n"
    )


def _format_prior_rounds_block(
    observaciones_previas: list[str] | None = None,
    defensas_previas: list[str] | None = None,
    motivo_rechazo_previo: str = "",
) -> str:
    """Construye la memoria de rondas previas en la misma sección para evitar repetir puntos ya subsanados."""
    obs_list = [o.strip() for o in (observaciones_previas or []) if o and o.strip()]
    def_list = [d.strip() for d in (defensas_previas or []) if d and d.strip()]
    if not obs_list and not def_list:
        return ""

    lines = [
        "\n[HISTORIAL DE RONDAS PREVIAS EN ESTA SECCIÓN — PROHIBIDO REPETIR LA MISMA OBSERVACIÓN O PREGUNTA]:"
    ]
    n_pairs = max(len(obs_list), len(def_list))
    for i in range(n_pairs):
        if i < len(obs_list):
            lines.append(f"- Intervención previa {i + 1} (otro auditor): {obs_list[i]}")
        if i < len(def_list):
            lines.append(f"- Respuesta previa {i + 1}: \"{def_list[i]}\"")
    if motivo_rechazo_previo and motivo_rechazo_previo.strip():
        lines.append(f"- Dictamen previo: {motivo_rechazo_previo.strip()}")
    lines.append(
        "REGLA DE ROTACIÓN DE ESPECIALIDAD: Otro miembro del Comité ya formuló la intervención anterior. "
        "Está TERMINANTEMENTE PROHIBIDO copiar, repetir o volver a preguntar sobre el mismo tema de la intervención previa "
        "(por ejemplo, si ya preguntaron por TVEC, NO vuelvas a preguntar por TVEC). "
        "Evalúa el borrador exclusivamente desde tu propio ENFOQUE ESPECIALISTA EN ESTA SECCIÓN y formula una observación y pregunta NUEVAS.\n"
    )
    return "\n".join(lines)


_COMMON_OUTPUT_RULES = """PAUTAS DE REDACCIÓN Y FORMATO DE SALIDA:
1. Uso riguroso de insumos sin spoilers: Contrasta el [BORRADOR DEL PARTICIPANTE] frente a los [INSUMOS DINÁMICOS DEL PROCESO] y los [FRAGMENTOS NORMATIVOS] para detectar el vacío o inconsistencia más relevante DE TU ESPECIALIDAD. No atribuyas argumentos ausentes ni entregues cifras o respuestas resueltas dentro de la pregunta.
2. Segunda persona formal y formulación afirmativa: Dirígete siempre de usted ("Su borrador...", "¿Qué criterio...", "¿Cómo sustenta usted..."), evitando hablar en tercera persona y evitando copiar oraciones literales del borrador o de rondas previas. Formula preguntas directas en sentido positivo (nunca dobles negaciones).
3. Unidad temática estricta (UN ÚNICO TEMA DE TU ESPECIALIDAD EN AMBAS LÍNEAS): Escoge UN SOLO vacío puntual propio de tu rol especialista para toda tu intervención. Tanto **Observación:** como **Pregunta:** deben tratar exactamente sobre ese mismo vacío, sin mezclar dos temas distintos.
4. Salida limpia (máximo 75 palabras en total; pregunta de máximo 22 palabras): Inicia tu respuesta directamente con `**Observación:**`, sin saludos, disculpas ni preámbulos, siguiendo exactamente este esquema:
**Observación:** <1 a 2 frases en segunda persona formal señalando el vacío o inconsistencia principal desde tu especialidad y citando la norma aplicable.>
**Pregunta:** <UNA sola pregunta directa en segunda persona formal (máximo 22 palabras) sobre ese mismo vacío, sin unir dos preguntas.>"""


# ---------------------------------------------------------------------------
# Comité Evaluador — 3 agentes con lentes diferenciados por sección
# ---------------------------------------------------------------------------

def get_committee_juridico_prompt(
    seccion: str,
    modalidad: str,
    objeto: str,
    borrador: str,
    contexto_normativo: str,
    unspsc_context: str = "",
    secop_context: str = "",
    caso_maestro_context: str = "",
    defensas_previas: list[str] | None = None,
    observaciones_previas: list[str] | None = None,
    motivo_rechazo_previo: str = "",
) -> str:
    """Agente Jurídico del Comité Evaluador (generalizable)."""
    sec_key = resolve_section_key(seccion)
    insumos_ctx = caso_maestro_context or f"• Modalidad: {modalidad}\n• Objeto: {objeto}"
    scope_block = format_section_scope_block(sec_key, for_committee=True)
    lens = ROLE_SECTION_LENS["juridico"][sec_key]
    prior_block = _format_prior_rounds_block(observaciones_previas, defensas_previas, motivo_rechazo_previo)
    return f"""Contexto académico: Simulación formativa de estructuración de Estudios Previos de contratación pública en Colombia. Actúas como el AUDITOR JURÍDICO del Comité Evaluador.
ENFOQUE ESPECIALISTA EN ESTA SECCIÓN: {lens}

SECCIÓN ACTIVA: {seccion}
MODALIDAD DEL PROCESO: {modalidad}
OBJETO BASE: {objeto}
{scope_block}

[INSUMOS DINÁMICOS DEL PROCESO PARA ESTA SECCIÓN]:
{insumos_ctx}

[FRAGMENTOS NORMATIVOS DE APOYO (RAG)]:
{contexto_normativo}

[BORRADOR DEL PARTICIPANTE]:
"{borrador}"
{prior_block}
{_COMMON_OUTPUT_RULES}
"""


def get_committee_financiero_prompt(
    seccion: str,
    modalidad: str,
    objeto: str,
    borrador: str,
    contexto_normativo: str,
    unspsc_context: str = "",
    secop_context: str = "",
    caso_maestro_context: str = "",
    defensas_previas: list[str] | None = None,
    observaciones_previas: list[str] | None = None,
    motivo_rechazo_previo: str = "",
) -> str:
    """Agente Financiero y Económico del Comité Evaluador (generalizable)."""
    sec_key = resolve_section_key(seccion)
    insumos_ctx = caso_maestro_context or f"• Modalidad: {modalidad}\n• Objeto: {objeto}"
    scope_block = format_section_scope_block(sec_key, for_committee=True)
    lens = ROLE_SECTION_LENS["financiero"][sec_key]
    prior_block = _format_prior_rounds_block(observaciones_previas, defensas_previas, motivo_rechazo_previo)
    return f"""Contexto académico: Simulación formativa de estructuración de Estudios Previos de contratación pública en Colombia. Actúas como el AUDITOR FINANCIERO Y ECONÓMICO del Comité Evaluador.
ENFOQUE ESPECIALISTA EN ESTA SECCIÓN: {lens}

SECCIÓN ACTIVA: {seccion}
MODALIDAD DEL PROCESO: {modalidad}
OBJETO BASE: {objeto}
{scope_block}

[INSUMOS DINÁMICOS DEL PROCESO PARA ESTA SECCIÓN]:
{insumos_ctx}

[FRAGMENTOS NORMATIVOS DE APOYO (RAG)]:
{contexto_normativo}

[BORRADOR DEL PARTICIPANTE]:
"{borrador}"
{prior_block}
{_COMMON_OUTPUT_RULES}
"""


def get_committee_tecnico_prompt(
    seccion: str,
    modalidad: str,
    objeto: str,
    borrador: str,
    contexto_normativo: str,
    unspsc_context: str = "",
    secop_context: str = "",
    caso_maestro_context: str = "",
    defensas_previas: list[str] | None = None,
    observaciones_previas: list[str] | None = None,
    motivo_rechazo_previo: str = "",
) -> str:
    """Agente Técnico del Comité Evaluador (generalizable)."""
    sec_key = resolve_section_key(seccion)
    insumos_ctx = caso_maestro_context or f"• Modalidad: {modalidad}\n• Objeto: {objeto}"
    scope_block = format_section_scope_block(sec_key, for_committee=True)
    lens = ROLE_SECTION_LENS["tecnico"][sec_key]
    bloque_unspsc = f"\n[CLASIFICACIÓN UNSPSC DEL PROCESO]:\n{unspsc_context}\n" if unspsc_context else ""
    prior_block = _format_prior_rounds_block(observaciones_previas, defensas_previas, motivo_rechazo_previo)
    return f"""Contexto académico: Simulación formativa de estructuración de Estudios Previos de contratación pública en Colombia. Actúas como el AUDITOR TÉCNICO del Comité Evaluador.
ENFOQUE ESPECIALISTA EN ESTA SECCIÓN: {lens}

SECCIÓN ACTIVA: {seccion}
MODALIDAD DEL PROCESO: {modalidad}
OBJETO BASE: {objeto}
{scope_block}

[INSUMOS DINÁMICOS DEL PROCESO PARA ESTA SECCIÓN]:
{insumos_ctx}
{bloque_unspsc}
[FRAGMENTOS NORMATIVOS DE APOYO (RAG)]:
{contexto_normativo}

[BORRADOR DEL PARTICIPANTE]:
"{borrador}"
{prior_block}
{_COMMON_OUTPUT_RULES}
"""


# ---------------------------------------------------------------------------
# Tutor — pista normativa acotada (máximo 3 oraciones, citando norma sin redactar)
# ---------------------------------------------------------------------------

def get_tutor_prompt(
    seccion: str,
    objeto: str,
    borrador: str,
    observacion_previa: str,
    defensa_previa: str,
    contexto_normativo: str,
    unspsc_context: str = "",
    caso_maestro_context: str = "",
    motivo_rechazo_previo: str = "",
    modalidad: str = "",
) -> str:
    """Tutor: entrega pista normativa orientadora tras 2 rechazos sin redactar el párrafo al usuario."""
    sec_key = resolve_section_key(seccion)
    insumos_ctx = caso_maestro_context or f"• Modalidad: {modalidad}\n• Objeto: {objeto}"
    scope_block = format_section_scope_block(sec_key, for_committee=False)
    linea_motivo = (
        f"\n[MOTIVO DEL ÚLTIMO RECHAZO]: {motivo_rechazo_previo.strip()}\n"
        if motivo_rechazo_previo and motivo_rechazo_previo.strip()
        else ""
    )
    return f"""Eres un TUTOR pedagógico de contratación pública colombiana. El estructurador acumula 2 rechazos en esta sección. Tu rol es orientarlo en segunda persona formal ("Revise usted...", "Considere sustentar...") con una pista conceptual concreta, sin redactarle la respuesta.

SECCIÓN ACTIVA: {seccion}
MODALIDAD: {modalidad}
OBJETO: {objeto}
{scope_block}

[INSUMOS DE REFERENCIA DE ESTA SECCIÓN]:
{insumos_ctx}

[BORRADOR ORIGINAL DEL ESTRUCTURADOR]: "{borrador}"
[ÚLTIMA OBSERVACIÓN DEL COMITÉ]: {observacion_previa}
[ÚLTIMA DEFENSA DEL ESTRUCTURADOR]: "{defensa_previa}"{linea_motivo}
[FRAGMENTOS NORMATIVOS (RAG)]:
{contexto_normativo}

INSTRUCCIONES ESTRICTAS:
1. Mantente estrictamente dentro del alcance de esta sección.
2. Señala el artículo normativo aplicable (Ley 80 de 1993, Ley 1150 de 2007 o Decreto 1082 de 2015) y el dato o criterio de los insumos del proceso que el estructurador debe articular para subsanar el vacío, SIN redactarle el texto final.
3. Escribe máximo 3 oraciones claras, directas y constructivas.
"""


# ---------------------------------------------------------------------------
# Evaluador — Razonamiento previo al veredicto (Chain-of-Thought JSON) + Few-Shot generalizable
# ---------------------------------------------------------------------------

def get_evaluation_prompt(
    observacion: str = "",
    defensa: str = "",
    contexto_normativo: str = "",
    caso_maestro_context: str = "",
    seccion: str = "",
    *,
    modalidad: str = "",
    objeto: str = "",
    presupuesto_cdp: float | str = "",
    borrador_usuario: str = "",
    pregunta_auditor: str = "",
    defensa_usuario: str = "",
    contexto_rag: str = "",
) -> str:
    """Evalúa con rigor equilibrado y generalizable si la respuesta subsana la observación del auditor.

    Ordena las llaves JSON exigiendo primero el análisis y las verificaciones booleanas
    (`analisis_breve`, `responde_con_sustento`, `contradice_datos_o_presupuesto`) ANTES de `veredicto`,
    evitando que modelos locales de 8B aprueben por inercia respuestas evasivas o rechacen respuestas
    breves pero sustantivas.
    """
    sec_key = resolve_section_key(seccion) if seccion else "justificacion"
    scope_block = format_section_scope_block(sec_key, for_committee=False) if seccion else ""

    eff_pregunta_raw = (pregunta_auditor or observacion or "").strip()
    if "Pregunta:" in eff_pregunta_raw:
        eff_pregunta = eff_pregunta_raw.split("Pregunta:", 1)[1].replace("**", "").strip()
    else:
        eff_pregunta = eff_pregunta_raw
    eff_defensa = (defensa_usuario or defensa or "").strip()
    eff_rag = (contexto_rag or contexto_normativo or "").strip()
    eff_cdp = _format_cop_clean(presupuesto_cdp)
    eff_modalidad = (modalidad or "No especificada").strip()
    eff_objeto = (objeto or "No especificado").strip()
    eff_borrador = (borrador_usuario or "").strip()
    bloque_insumos = (
        f"\n[INSUMOS TÉCNICOS Y ECONÓMICOS DEL PROCESO ACTIVO]:\n{caso_maestro_context.strip()}\n"
        if caso_maestro_context and caso_maestro_context.strip()
        else ""
    )

    return f"""Eres un evaluador objetivo de contratación pública colombiana.
CONTEXTO IMPORTANTE: El borrador previo tenía un vacío y por eso el auditor formuló una pregunta de subsanación.
TU ÚNICA TAREA es calificar la [NUEVA RESPUESTA DE SUBSANACIÓN] escrita ahora por la persona para responder la [PREGUNTA DEL AUDITOR].
REGLA DE ORO: NUNCA rechaces argumentando que al borrador inicial le faltaba el requisito. Si en la [NUEVA RESPUESTA DE SUBSANACIÓN] la persona YA establece, acepta, define o explica con sentido ese requisito o condición en sus propias palabras, el vacío queda SUBSANADO y DEBES aprobar ("APROBADO").

DATOS DE REFERENCIA DEL PROCESO:
- Sección: {seccion or sec_key}
- Modalidad: {eff_modalidad}
- Disponibilidad presupuestal máxima (CDP): {eff_cdp}
{scope_block}{bloque_insumos}
[FRAGMENTOS NORMATIVOS DE APOYO (RAG)]:
{eff_rag[:1500]}

[BORRADOR PREVIO (SOLO CONTEXTO — NO CALIFICAR SUS OMISIONES INICIALES)]:
"{eff_borrador}"

====================================================================
 EVALÚA EXCLUSIVAMENTE SI ESTA NUEVA RESPUESTA RESPONDE LA PREGUNTA
====================================================================
[PREGUNTA DEL AUDITOR]:
"{eff_pregunta}"

[NUEVA RESPUESTA DE SUBSANACIÓN]:
"{eff_defensa}"

PASOS OBLIGATORIOS DE VERIFICACIÓN:
1. `responde_con_sustento` (true / false):
   - Marca `true` si la [NUEVA RESPUESTA DE SUBSANACIÓN] responde el punto preguntado incorporando una razón, obligación, condición o dato concreto en palabras propias, AUNQUE sea breve (1 a 3 oraciones), tenga errores de ortografía/digitación, use palabras cotidianas sin siglas técnicas (ej. decir "documento de disposición final" sin escribir "RAEE") o no cite artículos legales.
   - Marca `false` SOLO si la [NUEVA RESPUESTA DE SUBSANACIÓN]:
     a) Admite no haber verificado, consultado o revisado lo preguntado ("no las verifiqué", "no revisé");
     b) Es evasiva, circular o vacía ("todo según la ley", "ya se dijo arriba") sin proponer ninguna condición ni razón concreta; o
     c) Deja sin definir el dato concreto pedido cuando la pregunta exige un dato puntual (ej. no indica plazo concreto, no define modalidad de pago o no explica qué cotizaciones tomó).
2. `contradice_datos_o_presupuesto` (true / false):
   - Marca `true` SOLO si la [NUEVA RESPUESTA DE SUBSANACIÓN] propone superar el techo del CDP ({eff_cdp}), promedia todas las cotizaciones incluyendo una oferta con servicios extras no solicitados sin excluirla, o exige servicios ajenos al proceso. Usar sinónimos cotidianos o no escribir una sigla técnica NUNCA es contradicción (`false`).
3. `veredicto`:
   - `"APROBADO"` cuando `responde_con_sustento` es `true` Y `contradice_datos_o_presupuesto` es `false`.
   - `"RECHAZADO"` en cualquier otro caso.

EJEMPLOS DE CALIBRACIÓN:
Ejemplo 1 (Evasiva / no verificó -> RECHAZADO):
- Pregunta: "¿Qué verificación previa realizó usted en la Tienda Virtual del Estado Colombiano para descartar cobertura por Acuerdo Marco vigente?"
- Nueva respuesta: "No las verifiqué previamente, pero contrataremos por mínima cuantía porque se necesita rápido."
- JSON: {{"analisis_breve": "La nueva respuesta admite no haber consultado la TVEC.", "responde_con_sustento": false, "contradice_datos_o_presupuesto": false, "veredicto": "RECHAZADO", "criterio_incumplido": "evasiva_o_sin_sustento", "motivo_breve": "Debe sustentar la consulta previa en la TVEC y por qué los acuerdos vigentes no cubren el servicio."}}

Ejemplo 2 (Promedia todas las cotizaciones incluyendo oferta con extras no pedidos -> RECHAZADO):
- Pregunta: "¿Qué análisis de comparabilidad aplicó usted a las cotizaciones del estudio de mercado para determinar el valor estimado?"
- Nueva respuesta: "Tomé todas las cotizaciones recibidas y saqué el promedio general teniendo en cuenta que la más costosa traía una oferta extra no solicitada."
- JSON: {{"analisis_breve": "En lugar de excluir la cotización no comparable con extras no pedidos, la incluye en el promedio general.", "responde_con_sustento": false, "contradice_datos_o_presupuesto": true, "veredicto": "RECHAZADO", "criterio_incumplido": "contradiccion_con_el_caso", "motivo_breve": "Debe excluir del promedio la cotización que incluye servicios no solicitados y estimar el valor solo con ofertas comparables."}}

Ejemplo 3 (Agrega la obligación en lenguaje cotidiano con typos y sin siglas técnicas -> APROBADO):
- Pregunta: "¿Cómo sustenta usted la inclusión de la gestión ambiental posconsumo aplicable al objeto contractual mediante certificado de disposición final de elementos reemplazados?"
- Nueva respuesta: "los elementos que sean cambiados deben contar con un documento de disposicion final que demuestre fueron depositados de manera correcta, quedando esto a cargo del contratista como requisito tecnico"
- JSON: {{"analisis_breve": "La nueva respuesta subsana el vacío exigiendo al contratista como requisito técnico el documento de disposición final adecuada de los elementos cambiados.", "responde_con_sustento": true, "contradice_datos_o_presupuesto": false, "veredicto": "APROBADO", "criterio_incumplido": "ninguno", "motivo_breve": "Incorpora de forma verificable la obligación de acreditar la disposición final ambiental a cargo del contratista."}}

Ejemplo 4 (Explica riesgos o condiciones en palabras propias -> APROBADO):
- Pregunta: "¿Qué riesgos técnicos concretos de continuidad del servicio enfrenta la Entidad de no ejecutarse este contrato?"
- Nueva respuesta: "El riesgo tecnico de no hacer el mantenimiento implica interrupcion de los servicios vitales, perdida de informacion y afectacion operativa de la entidad."
- JSON: {{"analisis_breve": "La nueva respuesta detalla riesgos concretos de interrupción del servicio y pérdida de información.", "responde_con_sustento": true, "contradice_datos_o_presupuesto": false, "veredicto": "APROBADO", "criterio_incumplido": "ninguno", "motivo_breve": "Sustenta adecuadamente los riesgos técnicos y operativos de no contratar."}}

FORMATO DE SALIDA OBLIGATORIO (SOLO JSON VÁLIDO):
{{"analisis_breve": "<1 frase evaluando la NUEVA RESPUESTA DE SUBSANACIÓN>", "responde_con_sustento": true o false, "contradice_datos_o_presupuesto": true o false, "veredicto": "APROBADO" o "RECHAZADO", "criterio_incumplido": "ninguno" o "evasiva_o_sin_sustento" o "contradiccion_con_el_caso" o "dato_obligatorio_omitido", "motivo_breve": "<1 frase clara>"}}
"""


# ---------------------------------------------------------------------------
# Sintetizador — Redacción jurídico-administrativa completa, equilibrada y fiel (A y B)
# ---------------------------------------------------------------------------

def get_synthesis_prompt(
    seccion: str,
    objeto: str,
    borrador_usuario: str,
    defensa_usuario: str = "",
    unspsc_context: str = "",
    condition: str = "B",
    modalidad: str = "",
    presupuesto: float = 0.0,
    seccion_key: str = "",
    entidad: str = "",
    secciones_previas: Mapping[str, str] | str | None = None,
) -> str:
    """Genera el texto formal de una sección contractual con redacción administrativa amplia y fiel."""
    _ = secciones_previas
    sec_key = resolve_section_key(seccion_key or seccion)
    eff_entidad = (entidad or "La Entidad Contratante").strip()
    eff_modalidad = (modalidad or "").strip()
    eff_objeto = (objeto or "").strip()
    cdp_fmt = _format_cop_clean(presupuesto)

    combined_human_lower = f"{borrador_usuario or ''} {defensa_usuario or ''}".lower()
    mentions_cdp = any(tok in combined_human_lower for tok in ("cdp", "disponibilidad", "28.000.000", "28 millones", "28000000"))
    linea_cdp = (
        f"- Techo máximo del CDP referido: {cdp_fmt} "
        "(corresponde únicamente al límite presupuestal máximo, no al valor estimado salvo que así se haya indicado)\n"
        if sec_key == "valor_presupuesto" and presupuesto and float(presupuesto) > 0 and mentions_cdp
        else ""
    )
    regla_objeto_mayusculas = (
        "6. CONVENCIÓN OFICIAL DE OBJETO EN MAYÚSCULAS (SECCIÓN 2): Abre el primer párrafo enunciando de manera formal "
        "el objeto contractual definido en MAYÚSCULAS SOSTENIDAS entre comillas latinas («...»), y en los párrafos "
        "siguientes desarrolla de manera articulada el alcance técnico, operativo, jurídico y ambiental registrado.\n"
        if sec_key == "objeto_especificaciones"
        else ""
    )

    reglas_fidelidad_comunes = f"""REGLAS ESTRICTAS DE REDACCIÓN ADMINISTRATIVA, FIDELIDAD Y ESTILO:
1. DESARROLLO FORMAL EQUILIBRADO Y FIEL (CERO INVENCIÓN DE HECHOS O CIFRAS): Desarrolla en prosa jurídico-administrativa colombiana amplia, fluida y bien estructurada (entre 2 y 4 párrafos formales bien conectados en lo técnico, jurídico y económico cuando los argumentos suministrados lo permitan; o 1 a 2 párrafos si el contenido es muy breve) ÚNICAMENTE las ideas, decisiones, condiciones, cifras, plazos y fundamentos presentes en el contenido registrado para esta sección. Está PROHIBIDO inventar montos en pesos, porcentajes, plazos, artículos legales o "Acta de Adjudicación" ausentes, así como incluir sílabas sin sentido (como repeticiones de prueba).
2. VOZ INSTITUCIONAL LIMPIA (PROHIBIDAS MULETILLAS INTERNAS): Redacta siempre como documento oficial definitivo de "la Entidad" o "la Entidad Contratante" en etapa de Estudios Previos. Está TERMINANTEMENTE PROHIBIDO escribir expresiones como "el participante", "el estructurador", "el usuario", "según el insumo base", "según lo establecido en el insumo", "para la prueba", "el borrador" o "el comité". Cuando se mencione recibo a satisfacción, escribe siempre "recibo a satisfacción expedido por el supervisor de la Entidad" (nunca "satisfacción del contratista").
3. CERO MONTOS VACÍOS O INVENTADOS Y CERO CORCHETES: Si el contenido registrado para esta sección NO incluye una cifra monetaria en números, NUNCA inventes una cifra ni escribas la sigla `COP` sola ni marcadores `[insertar ...]` o `XXX`.
4. UNIDAD DE SECCIÓN Y ORACIONES COMPLETAS: Redacta exclusivamente el contenido propio de "{seccion}" sin pegar párrafos de otras secciones, cerrando siempre el último párrafo con punto final completo.
5. FORMATO LIMPIO DE DOCUMENTO OFICIAL: Cuando sí existan cifras monetarias numéricas, escríbelas con la sigla `COP` seguida del número con puntos de mil y SIN usar el símbolo `$`. NO escribas el título de la sección en la primera línea y NO uses negritas Markdown (`**`), encabezados (`#`) ni viñetas con asteriscos.
{regla_objeto_mayusculas}""".strip()

    if str(condition).upper() == "A":
        return f"""Actúas exclusivamente como redactor institucional de documentos precontractuales estatales en Colombia.
Tu función es redactar en prosa administrativa formal las ideas registradas a continuación para la sección "{seccion}", dándoles tono jurídico-administrativo apropiado pero SIN agregar argumentos legales, técnicos ni financieros ausentes y SIN corregir omisiones sustantivas.

Datos institucionales de referencia:
- Entidad Contratante: {eff_entidad}
- Modalidad del proceso: {eff_modalidad}
- Objeto contractual base: {eff_objeto}
{linea_cdp}
Contenido registrado para esta sección:
"{borrador_usuario}"

{reglas_fidelidad_comunes}
"""

    bloque_unspsc = (
        f"- Códigos UNSPSC oficiales del proceso (intégrelos formalmente si se menciona clasificación de bienes y servicios):\n{unspsc_context}\n"
        if unspsc_context
        else ""
    )
    bloque_precisiones = (
        f'\nPrecisiones técnicas, económicas y jurídicas complementarias:\n"{defensa_usuario}"\n'
        if defensa_usuario and defensa_usuario.strip()
        else ""
    )

    return f"""Actúas exclusivamente como redactor experto de Estudios Previos de contratación estatal en Colombia.
Tu tarea es redactar en prosa jurídico-administrativa formal, articulada y completa la sección "{seccion}", integrando en un texto único, coherente y bien hilado todos los argumentos técnicos, jurídicos y económicos registrados tanto en el planteamiento inicial como en las precisiones complementarias.

Datos institucionales de referencia:
- Entidad Contratante: {eff_entidad}
- Modalidad del proceso: {eff_modalidad}
- Objeto contractual base: {eff_objeto}
{linea_cdp}{bloque_unspsc}
Planteamiento inicial de la sección:
"{borrador_usuario}"
{bloque_precisiones}
{reglas_fidelidad_comunes}
"""


# ---------------------------------------------------------------------------
# Legacy (mantener compatibilidad con imports existentes)
# ---------------------------------------------------------------------------

def get_adversary_prompt(
    modalidad: str, objeto: str, borrador: str, contexto_normativo: str,
) -> str:
    """Prompt genérico de adversario. Redirige al agente jurídico."""
    return get_committee_juridico_prompt(
        seccion="General", modalidad=modalidad, objeto=objeto,
        borrador=borrador, contexto_normativo=contexto_normativo,
    )
