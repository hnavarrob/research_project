# config/prompts.py

"""Prompts del sistema dialéctico para contratación estatal colombiana (Caso Maestro Único TI — Mínima Cuantía).

Características clave:
  - `SECTION_AUDIT_SCOPE`: fronteras estrictas por sección separando los criterios de `CommitteeNode`
    (sin spoilers ni cifras/nombres resueltos) de los criterios completos para `EvaluateNode` y `TutorNode`.
  - Memoria entre rondas (`observaciones_previas` y `defensas_previas`) para evitar amnesia en Ronda 2.
  - Enfoques diferenciados entre los 3 auditores (`juridico`, `financiero`, `tecnico`).
  - Unidad temática obligatoria entre `**Observación:**` y `**Pregunta:**` con ejemplo one-shot en segunda persona.
  - Regla estricta anti-fuga para Condición A y correspondencia normativa exacta en `get_synthesis_prompt`.
"""

from __future__ import annotations

from config.pilot_case import (
    CASO_MAESTRO_TI,
    format_basic_header_for_condition_a,
    format_caso_maestro_for_section,
)

# ---------------------------------------------------------------------------
# Fronteras estrictas de auditoría por sección (SECTION_AUDIT_SCOPE)
# ---------------------------------------------------------------------------
SECTION_AUDIT_SCOPE: dict[str, dict[str, str]] = {
    "justificacion": {
        "nombre": "Sección 1 — Justificación y descripción de la necesidad",
        "auditar_comite": (
            "(a) Claridad de la necesidad operativa concreta y de los riesgos institucionales o funcionales "
            "si no se contrata el mantenimiento preventivo y correctivo de los 40 equipos propios fuera de garantía; "
            "(b) Constancia expresa de haber verificado previamente en la Tienda Virtual del Estado Colombiano (TVEC) "
            "si existen Acuerdos Marco de Precios vigentes que cubran integralmente la necesidad (arts. 2.2.1.2.1.2.7 "
            "y 2.2.1.2.1.2.9 del Decreto 1082 de 2015, sin mencionar en la pregunta los nombres de los acuerdos); "
            "y (c) Sustento jurídico de la procedencia de la modalidad de Mínima Cuantía por cuantía (art. 2 num. 5 "
            "Ley 1150 de 2007 y art. 2.2.1.2.1.5.1 num. 1 Decreto 1082 de 2015)."
        ),
        "auditar_evaluador_tutor": (
            "(a) Claridad de la necesidad operativa y riesgo institucional si no se contrata el mantenimiento "
            "de los 40 equipos propios fuera de garantía; "
            "(b) Verificación previa de Acuerdos Marco en la TVEC (arts. 2.2.1.2.1.2.7 y 2.2.1.2.1.2.9 Dec. 1082, "
            "explicando que los acuerdos vigentes como ETP III y Mesa de Servicio II no cubren el mantenimiento "
            "físico en sitio ni repuestos bajo demanda de equipos propios fuera de garantía); "
            "y (c) Procedencia de Mínima Cuantía por no exceder el 10% de la menor cuantía de la Entidad."
        ),
        "fuera_de_alcance": (
            "No abordar aquí temas de otras secciones: garantías o pólizas, forma de pago, plazo o lugar de ejecución, "
            "valor estimado del contrato, cotizaciones de mercado, monto del CDP, niveles de servicio (SLA/ANS), discos duros o certificados RAEE."
        ),
    },
    "objeto_especificaciones": {
        "nombre": "Sección 2 — Objeto, condiciones técnicas y obligaciones específicas",
        "auditar_comite": (
            "(a) Precisión del objeto contractual y coherencia del alcance sin direccionamiento a marcas específicas "
            "(los códigos UNSPSC 81112300 y 43211600 del caso ya son válidos por combinar mantenimiento y repuestos); "
            "(b) Obligaciones técnicas medibles y verificables, como tiempos máximos de atención/respuesta (SLA/ANS) "
            "para el mantenimiento correctivo en sitio y alcance de las jornadas preventivas; "
            "(c) Protocolo de confidencialidad y custodia de discos duros sin retiro de la sede sin borrado seguro o autorización; "
            "(d) Garantía técnica mínima sobre mano de obra y repuestos nuevos y originales instalados; y "
            "(e) Obligación ambiental verificable sobre disposición final de partes electrónicas reemplazadas "
            "(parágrafo del art. 2.2.1.2.1.5.1 del Decreto 1082 de 2015)."
        ),
        "auditar_evaluador_tutor": (
            "(a) Precisión del objeto contractual sin direccionamiento y códigos UNSPSC (81112300 y 43211600); "
            "(b) Obligaciones técnicas medibles (SLA/ANS verificables para hasta 20 correctivos y alcance de los "
            "80 mantenimientos preventivos semestrales); "
            "(c) Restricción estricta de salida de discos duros sin borrado seguro certificado o autorización escrita "
            "del supervisor por reserva de información; "
            "(d) Garantía técnica mínima de mano de obra y repuestos originales (SSD 512 GB, RAM 8 GB DDR4, baterías y fuentes); y "
            "(e) Obligación ambiental verificable de recolección y certificado posconsumo RAEE (parágrafo art. 2.2.1.2.1.5.1)."
        ),
        "fuera_de_alcance": (
            "No abordar aquí temas de otras secciones: cálculo del presupuesto o cotizaciones, monto del CDP, "
            "verificación de Acuerdos Marco en la TVEC, forma de pago o pólizas/garantías del art. 2.2.1.2.1.5.5."
        ),
    },
    "valor_presupuesto": {
        "nombre": "Sección 3 — Valor estimado y justificación del presupuesto",
        "auditar_comite": (
            "(a) Sustento técnico y económico del valor estimado a partir del análisis de comparabilidad de las "
            "cotizaciones del Estudio de Mercado frente al Anexo Técnico y al límite del CDP de COP $28.000.000 "
            "(verifica si el participante revisó la comparabilidad técnica de las ofertas antes de promediarlas, "
            "sin entregarle el valor depurado resuelto en la pregunta); "
            "(b) Inclusión expresa de impuestos/IVA y respaldo presupuestal mediante CDP (art. 2.2.1.2.1.5.1 nums. 4 y 6); y "
            "(c) Mecanismo de control presupuestal para los repuestos bajo demanda sobre precios unitarios fijos."
        ),
        "auditar_evaluador_tutor": (
            "(a) Depuración cualitativa del Proveedor C (COP $46.500.000) por alterar el alcance técnico incluyendo "
            "soporte 24/7 y 5 equipos de préstamo no solicitados en el Anexo Técnico (no promediar los 3 porque "
            "COP $31.833.333 excede el CDP de COP $28.000.000; promedio depurado de Proveedores A y B = COP $24.500.000 "
            "frente al rango contextual SECOP II de $18M–$32M); "
            "(b) Inclusión de IVA/impuestos y respaldo con el CDP máximo de COP $28.000.000; y "
            "(c) Control de monto agotable con autorización escrita previa del supervisor sobre precios unitarios pactados."
        ),
        "fuera_de_alcance": (
            "No abordar aquí temas de otras secciones: verificación de Acuerdos Marco en la TVEC, pólizas o "
            "garantías contractuales, tiempos SLA, protocolo de discos duros, RAEE o plazo de ejecución."
        ),
    },
    "forma_pago_ejecucion": {
        "nombre": "Sección 4 — Plazo, lugar de ejecución, forma de pago, experiencia y garantías",
        "auditar_comite": (
            "(a) Determinación precisa y coherente del plazo de ejecución (frente a las dos jornadas preventivas semestrales) "
            "y del lugar de ejecución en sitio (art. 2.2.1.2.1.5.1 num. 5 del Decreto 1082 de 2015); "
            "(b) Condiciones concretas de la forma de pago (desembolsos contra entrega a satisfacción vs. anticipos) "
            "y su efecto sobre exigir o eximir capacidad financiera mínima (art. 2.2.1.2.1.5.2 num. 2 del Decreto 1082 de 2015); "
            "(c) Definición proporcional de la experiencia mínima habilitante (art. 2.2.1.2.1.5.2 num. 1); y "
            "(d) Justificación expresa de la decisión de exigir o exonerar garantías en Mínima Cuantía según los "
            "riesgos reales de la intervención (art. 2.2.1.2.1.5.5 del Decreto 1082 de 2015)."
        ),
        "auditar_evaluador_tutor": (
            "(a) Coherencia del plazo (ej. 12 meses acorde con 2 jornadas semestrales) y lugar de ejecución en sitio (Bogotá D.C.); "
            "(b) Forma de pago y regla del art. 2.2.1.2.1.5.2 num. 2 del Decreto 1082 de 2015: el pago contra entrega "
            "a satisfacción sin anticipos exime de verificar capacidad financiera mínima (si pactara anticipo debería exigirla); "
            "(c) Experiencia mínima proporcional al alcance y valor del proceso (art. 2.2.1.2.1.5.2 num. 1); y "
            "(d) Justificación expresa para exigir o exonerar garantías en Mínima Cuantía (art. 2.2.1.2.1.5.5 Dec. 1082) "
            "atendiendo los riesgos de intervenir 40 equipos, custodiar discos duros e instalar repuestos."
        ),
        "fuera_de_alcance": (
            "No abordar aquí temas de otras secciones: verificación previa de Acuerdos Marco en la TVEC ni el "
            "cálculo aritmético de las 3 cotizaciones del Estudio de Mercado."
        ),
    },
}

ROLE_SECTION_LENS: dict[str, dict[str, str]] = {
    "juridico": {
        "justificacion": (
            "Elige UN ÚNICO vacío pendiente para toda tu respuesta: (1) Si el borrador no acredita la consulta en la "
            "Tienda Virtual del Estado Colombiano (TVEC), centra TANTO la Observación COMO la Pregunta únicamente en "
            "esa verificación previa de Acuerdos Marco de Precios (arts. 2.2.1.2.1.2.7 y 2.2.1.2.1.2.9 del Decreto "
            "1082 de 2015), formulando la pregunta en SENTIDO POSITIVO: pregunta qué verificación previa realizó usted "
            "en la TVEC y por qué los instrumentos vigentes no cubren la necesidad (nunca uses dobles negaciones como "
            "'¿cómo sustenta que no se realizó...?'); (2) Solo si la verificación en la TVEC ya fue sustentada, centra "
            "ambas partes en el fundamento legal del umbral de Mínima Cuantía (art. 2 num. 5 Ley 1150 de 2007)."
        ),
        "objeto_especificaciones": (
            "Elige UN ÚNICO vacío jurídico pendiente del borrador: prioriza la obligación expresa de confidencialidad "
            "y reserva de la información sobre los discos duros intervenidos (prohibición de retirarlos de la sede sin "
            "borrado seguro o autorización escrita, art. 2.2.1.2.1.5.1 num. 3); solo si eso ya está cubierto, aborda "
            "la exigibilidad del certificado ambiental RAEE (parágrafo art. 2.2.1.2.1.5.1). Mantén exactamente ese "
            "único tema tanto en la Observación como en la Pregunta."
        ),
        "valor_presupuesto": (
            "Elige UN ÚNICO vacío jurídico pendiente: verifica el deber legal de sustentar la comparabilidad de las "
            "ofertas del estudio de mercado frente al Anexo Técnico o el respaldo con el Certificado de Disponibilidad "
            "Presupuestal (art. 2.2.1.2.1.5.1 numerales 4 y 6), manteniendo ese único punto en Observación y Pregunta."
        ),
        "forma_pago_ejecucion": (
            "Elige UN ÚNICO vacío jurídico pendiente en este orden: (1) justificación expresa de la decisión de exigir "
            "o exonerar garantías según los riesgos del objeto (art. 2.2.1.2.1.5.5 del Decreto 1082 de 2015); (2) solo "
            "si ya fue sustentado, proporcionalidad de la experiencia mínima habilitante (art. 2.2.1.2.1.5.2 num. 1). "
            "Mantén ese único tema en Observación y Pregunta."
        ),
    },
    "financiero": {
        "justificacion": (
            "Elige UN ÚNICO vacío económico: centra TANTO la Observación COMO la Pregunta en el impacto operativo y "
            "de eficiencia del gasto por paradas no programadas de los 40 equipos fuera de garantía (art. 2.2.1.2.1.5.1 num. 1)."
        ),
        "objeto_especificaciones": (
            "Elige UN ÚNICO vacío de control sobre repuestos: centra TANTO la Observación COMO la Pregunta en la "
            "condición verificable de autorización previa del supervisor o la garantía mínima sobre los repuestos "
            "nuevos instalados (art. 2.2.1.2.1.5.1 num. 3), sin mezclar dos temas distintos."
        ),
        "valor_presupuesto": (
            "Elige UN ÚNICO vacío económico en este orden: (1) depuración técnica y económica de las cotizaciones "
            "recibidas frente al alcance del Anexo Técnico y al techo del CDP de COP 28.000.000 (cita art. 2.2.1.2.1.5.1 "
            "numeral 4 para valor estimado y su justificación); (2) solo si ya depuró las cotizaciones, pregunta por "
            "el control de monto agotable sobre precios unitarios fijos. Mantén un solo tema en Observación y Pregunta."
        ),
        "forma_pago_ejecucion": (
            "Elige UN ÚNICO vacío financiero: centra TANTO la Observación COMO la Pregunta en las condiciones de pago "
            "contra entrega a satisfacción sin anticipos y su efecto sobre no exigir capacidad financiera mínima "
            "(art. 2.2.1.2.1.5.2 numeral 2 del Decreto 1082 de 2015)."
        ),
    },
    "tecnico": {
        "justificacion": (
            "Elige UN ÚNICO vacío técnico: centra TANTO la Observación COMO la Pregunta en el riesgo concreto de "
            "degradación de hardware e indisponibilidad tecnológica en los 40 equipos con más de cuatro años fuera de "
            "garantía del fabricante (art. 2.2.1.2.1.5.1 num. 1)."
        ),
        "objeto_especificaciones": (
            "Elige UN ÚNICO vacío técnico pendiente del borrador revisando en este orden estricto (escoge SOLO el "
            "primero que falte y NO menciones ningún otro): (1) tiempos máximos de respuesta medibles (SLA/ANS) para "
            "mantenimiento correctivo en sitio; (2) protocolo de borrado seguro o custodia para no retirar discos "
            "duros de la sede; (3) garantía técnica mínima de mano de obra y repuestos originales; (4) entrega de "
            "certificado ambiental posconsumo RAEE (parágrafo art. 2.2.1.2.1.5.1). Tanto la Observación como la "
            "Pregunta deben tratar exclusivamente sobre ese ÚNICO punto elegido (jamás menciones RAEE en la "
            "Observación y discos duros en la Pregunta, ni viceversa)."
        ),
        "valor_presupuesto": (
            "Elige UN ÚNICO vacío técnico-económico: centra TANTO la Observación COMO la Pregunta en la correspondencia "
            "técnica entre las prestaciones incluidas por cada proveedor cotizante y las especificaciones reales del "
            "Anexo Técnico (art. 2.2.1.2.1.5.1 numeral 4)."
        ),
        "forma_pago_ejecucion": (
            "Elige UN ÚNICO vacío operativo: centra TANTO la Observación COMO la Pregunta en la coherencia entre el "
            "plazo exacto de ejecución en meses y la realización de las dos jornadas semestrales de mantenimiento "
            "preventivo en sitio (art. 2.2.1.2.1.5.1 numeral 5)."
        ),
    },
}


def resolve_section_key(seccion: str) -> str:
    """Normaliza el ID o nombre legible de una sección a una de las 4 claves de `SECTION_AUDIT_SCOPE`."""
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
    """Devuelve el bloque de alcance estricto para `CommitteeNode` (sin spoilers) o para `EvaluateNode`/`TutorNode`."""
    key = resolve_section_key(seccion)
    scope = SECTION_AUDIT_SCOPE[key]
    criterios = scope["auditar_comite"] if for_committee else scope["auditar_evaluador_tutor"]
    return (
        f"ALCANCE DE REVISIÓN PARA ESTA SECCIÓN ({scope['nombre']}):\n"
        f"• Criterios de revisión de esta sección: {criterios}\n"
        f"• Delimitación entre secciones: {scope['fuera_de_alcance']}"
    )


def _format_prior_rounds_block(
    observaciones_previas: list[str] | None = None,
    defensas_previas: list[str] | None = None,
) -> str:
    """Construye la memoria de rondas previas en la misma sección para que el siguiente auditor
    vea lo que el participante ya respondió y NO repita observaciones ya subsanadas.
    """
    obs_list = [o.strip() for o in (observaciones_previas or []) if o and o.strip()]
    def_list = [d.strip() for d in (defensas_previas or []) if d and d.strip()]
    if not obs_list and not def_list:
        return ""

    lines = [
        "\n[RONDAS PREVIAS EN ESTA MISMA SECCIÓN — NO REPETIR PUNTOS YA SUBSANADOS]:"
    ]
    n_pairs = max(len(obs_list), len(def_list))
    for i in range(n_pairs):
        if i < len(obs_list):
            lines.append(f"- Observación previa {i + 1}: {obs_list[i]}")
        if i < len(def_list):
            lines.append(f"- Respuesta ya aportada por el participante {i + 1}: \"{def_list[i]}\"")
    lines.append(
        "Continuidad: Revisa el [BORRADOR DEL PARTICIPANTE] junto con las respuestas ya aportadas arriba. "
        "Si el punto anterior ya fue atendido, señala desde tu especialidad otro vacío pendiente de esta sección.\n"
    )
    return "\n".join(lines)


_COMMON_OUTPUT_RULES = """PAUTAS DE REDACCIÓN Y FORMATO DE SALIDA:
1. Uso de los insumos sin spoilers: Contrasta el [BORRADOR DEL PARTICIPANTE] frente a los [INSUMOS DEL CASO PARA ESTA SECCIÓN] y los [FRAGMENTOS NORMATIVOS] para detectar el vacío o inconsistencia más relevante. No atribuyas al participante argumentos que no estén en su borrador, ni entregues cifras o respuestas resueltas dentro de la pregunta.
2. Segunda persona formal y concisión: Dirígete siempre de usted ("Su borrador...", "¿Qué criterio...", "¿Cómo sustenta usted..."), evitando hablar en tercera persona ("El borrador del usuario") y evitando copiar oraciones textuales del borrador dentro de la pregunta.
3. Unidad temática estricta y formulación positiva (UN ÚNICO TEMA EN AMBAS LÍNEAS): Escoge UN SOLO vacío puntual del borrador para toda tu intervención. Tanto **Observación:** como **Pregunta:** deben tratar exactamente sobre ese mismo vacío, sin introducir un segundo tema en la pregunta (por ejemplo, si en **Observación:** hablas de RAEE, en **Pregunta:** pregunta solo por RAEE sin saltar a discos duros; si hablas de TVEC, pregunta en sentido positivo qué verificación previa realizó usted en la TVEC y por qué los acuerdos vigentes no cubren la necesidad).
4. Salida limpia (máximo 75 palabras en total; pregunta de máximo 22 palabras): Inicia tu respuesta directamente con `**Observación:**`, sin saludos, disculpas ni preámbulos:
**Observación:** <1 a 2 frases en segunda persona formal señalando el vacío o inconsistencia principal desde tu especialidad y citando el artículo aplicable del Decreto 1082 de 2015 o Ley 1150 de 2007.>
**Pregunta:** <UNA sola pregunta directa en segunda persona formal (máximo 22 palabras) sobre ese mismo vacío, sin unir dos preguntas.>

Ejemplo de estructura esperada:
**Observación:** Su borrador indica el servicio requerido, pero omite constatar si existe un instrumento de agregación de demanda aplicable conforme al artículo 2.2.1.2.1.2.9 del Decreto 1082 de 2015.
**Pregunta:** ¿Qué verificación previa realizó usted en la Tienda Virtual del Estado Colombiano para descartar cobertura por Acuerdo Marco vigente?"""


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
) -> str:
    """Agente Jurídico del Comité Evaluador."""
    sec_key = resolve_section_key(seccion)
    caso_ctx = caso_maestro_context or format_caso_maestro_for_section(sec_key, include_solutions=False)
    scope_block = format_section_scope_block(sec_key, for_committee=True)
    lens = ROLE_SECTION_LENS["juridico"][sec_key]
    prior_block = _format_prior_rounds_block(observaciones_previas, defensas_previas)
    return f"""Contexto académico: Simulación formativa de estructuración de Estudios Previos de Mínima Cuantía en Colombia. Actúas como el AUDITOR JURÍDICO del Comité Evaluador.
ENFOQUE ESPECIALISTA EN ESTA SECCIÓN: {lens}

SECCIÓN ACTIVA: {seccion}
{scope_block}

[INSUMOS DEL CASO PARA ESTA SECCIÓN]:
{caso_ctx}

[FRAGMENTOS NORMATIVOS DE APOYO]:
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
) -> str:
    """Agente Financiero y Económico del Comité Evaluador."""
    sec_key = resolve_section_key(seccion)
    caso_ctx = caso_maestro_context or format_caso_maestro_for_section(sec_key, include_solutions=False)
    scope_block = format_section_scope_block(sec_key, for_committee=True)
    lens = ROLE_SECTION_LENS["financiero"][sec_key]
    prior_block = _format_prior_rounds_block(observaciones_previas, defensas_previas)
    return f"""Contexto académico: Simulación formativa de estructuración de Estudios Previos de Mínima Cuantía en Colombia. Actúas como el AUDITOR FINANCIERO Y ECONÓMICO del Comité Evaluador.
ENFOQUE ESPECIALISTA EN ESTA SECCIÓN: {lens}

SECCIÓN ACTIVA: {seccion}
{scope_block}

[INSUMOS DEL CASO PARA ESTA SECCIÓN]:
{caso_ctx}

[FRAGMENTOS NORMATIVOS DE APOYO]:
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
) -> str:
    """Agente Técnico de TI del Comité Evaluador."""
    sec_key = resolve_section_key(seccion)
    caso_ctx = caso_maestro_context or format_caso_maestro_for_section(sec_key, include_solutions=False)
    scope_block = format_section_scope_block(sec_key, for_committee=True)
    lens = ROLE_SECTION_LENS["tecnico"][sec_key]
    bloque_unspsc = f"\n[CLASIFICACIÓN UNSPSC DEL PROCESO]:\n{unspsc_context}\n" if unspsc_context else ""
    prior_block = _format_prior_rounds_block(observaciones_previas, defensas_previas)
    return f"""Contexto académico: Simulación formativa de estructuración de Estudios Previos de Mínima Cuantía en Colombia. Actúas como el AUDITOR TÉCNICO DE TI del Comité Evaluador.
ENFOQUE ESPECIALISTA EN ESTA SECCIÓN: {lens}

SECCIÓN ACTIVA: {seccion}
{scope_block}

[INSUMOS DEL CASO PARA ESTA SECCIÓN]:
{caso_ctx}
{bloque_unspsc}
[FRAGMENTOS NORMATIVOS DE APOYO]:
{contexto_normativo}

[BORRADOR DEL PARTICIPANTE]:
"{borrador}"
{prior_block}
{_COMMON_OUTPUT_RULES}
"""


# ---------------------------------------------------------------------------
# Tutor — pistas normativas acotadas al alcance de la sección (con soluciones de referencia)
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
) -> str:
    """Tutor: da pistas normativas y del Caso Maestro dentro de `SECTION_AUDIT_SCOPE` sin redactar la respuesta."""
    sec_key = resolve_section_key(seccion)
    caso_ctx = caso_maestro_context or format_caso_maestro_for_section(sec_key, include_solutions=True)
    scope_block = format_section_scope_block(sec_key, for_committee=False)
    return f"""Eres un TUTOR pedagógico de contratación pública colombiana. El estructurador lleva 2 intentos \
sin subsanar la observación en esta sección. Tu rol es orientarlo en segunda persona formal ("Revise usted...", "Considere sustentar...") con una pista concreta, sin redactarle el párrafo.

SECCIÓN ACTIVA: {seccion}
{scope_block}

[EXPEDIENTE DE REFERENCIA DE ESTA SECCIÓN]:
{caso_ctx}

[BORRADOR ORIGINAL DEL ESTRUCTURADOR]: "{borrador}"
[ÚLTIMA OBSERVACIÓN DEL AUDITOR]: {observacion_previa}
[ÚLTIMA RESPUESTA DEL ESTRUCTURADOR]: {defensa_previa}

[CONTEXTO NORMATIVO]:
{contexto_normativo}

INSTRUCCIONES ESTRICTAS:
1. Mantente estrictamente dentro del alcance permitido para esta sección (no pidas temas prohibidos).
2. Indica el artículo exacto del Decreto 1082 de 2015 o el insumo puntual del caso que el estructurador debe revisar para resolver la observación pendiente, sin hacerle la redacción final.
3. Sé claro, directo y constructivo en máximo 3 oraciones.
"""


# ---------------------------------------------------------------------------
# Evaluador — acotado a `SECTION_AUDIT_SCOPE` (con soluciones de referencia)
# ---------------------------------------------------------------------------

def get_evaluation_prompt(
    observacion: str,
    defensa: str,
    contexto_normativo: str,
    caso_maestro_context: str = "",
    seccion: str = "",
) -> str:
    """Evalúa si la defensa del usuario aborda la observación dentro del alcance de la sección (`SECTION_AUDIT_SCOPE`)."""
    sec_key = resolve_section_key(seccion) if seccion else "justificacion"
    caso_ctx = caso_maestro_context or format_caso_maestro_for_section(sec_key, include_solutions=True)
    scope_block = format_section_scope_block(sec_key, for_committee=False) if seccion else ""
    return f"""Eres un evaluador técnico y jurídico de Colombia Compra Eficiente. Tu tarea es \
determinar si la respuesta del estructurador aborda razonablemente la observación del auditor \
dentro del alcance exclusivo de la sección actual.

{scope_block}

[EXPEDIENTE DE REFERENCIA DE ESTA SECCIÓN (CON CRITERIOS DE VERIFICACIÓN)]:
{caso_ctx}

OBSERVACIÓN DEL AUDITOR:
{observacion}

RESPUESTA DEL ESTRUCTURADOR:
{defensa}

CONTEXTO NORMATIVO:
{contexto_normativo}

INSTRUCCIONES ESTRICTAS:
1. Evalúa únicamente si la respuesta del estructurador subsana de forma razonable y técnicamente coherente la pregunta formulada dentro del alcance de esta sección. NUNCA rechaces una respuesta por omitir temas que pertenecen a otras secciones (ver temas prohibidos).
2. Responde ÚNICAMENTE con una de estas dos palabras:
   - "APROBADO" si la defensa aborda y subsana razonablemente la observación sin contradecir los datos del caso.
   - "RECHAZADO" si la defensa evade la pregunta, es vaga/irrelevante o contradice los datos del caso (por ejemplo, insistir en promediar una cotización no comparable que supera el CDP).
3. No agregues ninguna explicación. Solo la palabra APROBADO o RECHAZADO.
"""


# ---------------------------------------------------------------------------
# Sintetizador (con Regla Estricta Anti-Fuga para Condición A y precisión normativa)
# ---------------------------------------------------------------------------

SYNTHESIS_SECTION_NORMS: dict[str, str] = {
    "justificacion": (
        "- Citas normativas permitidas en esta sección (solo si respaldan lo escrito por el usuario): "
        "artículo 2.2.1.2.1.5.1 numeral 1 del Decreto 1082 de 2015 (descripción de la necesidad), "
        "artículo 2 numeral 5 de la Ley 1150 de 2007 (procedencia de Mínima Cuantía cuando el valor no excede el 10% "
        "de la menor cuantía de la Entidad; PROHIBIDO afirmar que la norma clasifica servicios informáticos en esta modalidad) "
        "y artículos 2.2.1.2.1.2.7 y 2.2.1.2.1.2.9 del Decreto 1082 de 2015 (verificación previa de Acuerdos Marco de Precios en la TVEC).\n"
        "- PROHIBIDO mencionar o incluir en esta sección: garantías contractuales (art. 2.2.1.2.1.5.5), capacidad financiera o "
        "forma de pago (art. 2.2.1.2.1.5.2), cotizaciones o montos del CDP."
    ),
    "objeto_especificaciones": (
        "- Citas normativas permitidas en esta sección (solo si respaldan lo escrito por el usuario): "
        "artículo 2.2.1.2.1.5.1 numerales 2 y 3 y su parágrafo del Decreto 1082 de 2015 (descripción del objeto, "
        "clasificación UNSPSC, condiciones técnicas exigidas, niveles de servicio, custodia de información y criterios ambientales/RAEE).\n"
        "- PROHIBIDO mencionar o incluir en esta sección: verificación de Acuerdos Marco en la TVEC (arts. 2.2.1.2.1.2.7 o "
        "2.2.1.2.1.2.9), garantías contractuales (art. 2.2.1.2.1.5.5), forma de pago, capacidad financiera o montos del CDP."
    ),
    "valor_presupuesto": (
        "- Citas normativas permitidas en esta sección (solo si respaldan lo escrito por el usuario): "
        "artículo 2.2.1.2.1.5.1 numerales 4 y 6 del Decreto 1082 de 2015 (valor estimado del contrato, justificación "
        "mediante estudio de mercado y respaldo con el Certificado de Disponibilidad Presupuestal - CDP).\n"
        "- REGLA CRÍTICA SOBRE EL VALOR ESTIMADO VS. CDP: Respeta estrictamente el valor estimado sustentado por el usuario "
        "(por ejemplo, el promedio depurado de las cotizaciones comparables). COP 28.000.000 es ÚNICAMENTE el techo máximo "
        "del CDP disponible; está PROHIBIDO presentar COP 28.000.000 como el valor estimado del contrato si el usuario "
        "sustentó otro valor.\n"
        "- PROHIBIDO mencionar o incluir en esta sección: verificación de Acuerdos Marco en la TVEC (arts. 2.2.1.2.1.2.7 o "
        "2.2.1.2.1.2.9) o garantías contractuales (art. 2.2.1.2.1.5.5)."
    ),
    "forma_pago_ejecucion": (
        "- Citas normativas permitidas en esta sección (solo si respaldan lo escrito por el usuario): "
        "artículo 2.2.1.2.1.5.1 numeral 5 del Decreto 1082 de 2015 (plazo de ejecución), artículo 2.2.1.2.1.5.2 "
        "numerales 1 y 2 del Decreto 1082 de 2015 (experiencia mínima proporcional y regla sobre capacidad financiera) "
        "y artículo 2.2.1.2.1.5.5 del Decreto 1082 de 2015 (carácter potestativo de exigir o exonerar motivadamente garantías).\n"
        "- REGLA EXACTA DEL ARTÍCULO 2.2.1.2.1.5.2 NUMERAL 2 (PROHIBIDO INVERTIRLA): En Mínima Cuantía, cuando el pago se "
        "pacta contra entrega a satisfacción (sin anticipo ni pago anticipado), la Entidad NO exige capacidad financiera "
        "mínima; solo debe exigirla si pacta anticipo o pago anticipado. Prohibido escribir 'pago en efectivo'.\n"
        "- PROHIBIDO mencionar o incluir en esta sección: verificación de Acuerdos Marco en la TVEC (arts. 2.2.1.2.1.2.7 o "
        "2.2.1.2.1.2.9) o el cálculo aritmético de cotizaciones del estudio de mercado."
    ),
}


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
) -> str:
    """Genera el texto final de una sección del documento contractual sin fugas entre secciones ni glitches de LaTeX."""
    sec_key = resolve_section_key(seccion_key or seccion)
    norm_rules = SYNTHESIS_SECTION_NORMS[sec_key]

    if str(condition).upper() == "A":
        header_basico = format_basic_header_for_condition_a(
            modalidad=modalidad or CASO_MAESTRO_TI["modalidad"],
            objeto=objeto or CASO_MAESTRO_TI["objeto"],
            presupuesto=presupuesto if presupuesto > 0 else CASO_MAESTRO_TI["cdp_maximo"],
            seccion_key=sec_key,
        )
        return f"""Eres un asistente de redacción formal de documentos precontractuales en Colombia.
Tu única tarea es redactar en prosa administrativa limpia el texto de la sección "{seccion}" a partir de lo que escribió el usuario.

Encabezado básico del proceso:
{header_basico}

Texto escrito por el usuario para esta sección:
"{borrador_usuario}"

INSTRUCCIONES ESTRICTAS:
1. Redacta en lenguaje formal e institucional únicamente las ideas proporcionadas por el usuario en su texto, sin repetir ideas entre párrafos y sin agregar argumentos técnicos, financieros o jurídicos no mencionados por el usuario.
2. Delimitación normativa de esta sección:
{norm_rules}
3. Formato limpio: Escribe las cifras monetarias como `COP 28.000.000` (con puntos de mil y SIN usar el símbolo `$`). NO repitas el título ni el número de la sección en la primera línea, y NO incluyas sintaxis Markdown (`**`, `#`). Comienza directamente con el primer párrafo sustantivo.
"""

    bloque_unspsc = f"- Clasificación UNSPSC oficial:\n{unspsc_context}\n" if unspsc_context else ""
    cdp_val = float(presupuesto) if presupuesto and presupuesto > 0 else float(CASO_MAESTRO_TI["cdp_maximo"])
    cdp_fmt = f"COP {cdp_val:,.0f}".replace(",", ".")
    linea_cdp = (
        f"- Techo presupuestal máximo del CDP disponible: {cdp_fmt} (IVA incluido — corresponde únicamente al techo "
        "del CDP; está PROHIBIDO presentarlo como el valor estimado del contrato si el estructurador sustentó otro cálculo)\n"
        if sec_key == "valor_presupuesto"
        else ""
    )
    return f"""Eres un experto estructurador de contratos estatales en Colombia.
Tu única tarea es REDACTAR EL TEXTO FORMAL de la sección "{seccion}" integrando de manera fiel, coherente y sin redundancias únicamente el borrador inicial y las defensas aportadas por el estructurador.

Insumos del proceso para esta sección:
- Entidad: {CASO_MAESTRO_TI['entidad']}
- Modalidad: {modalidad or CASO_MAESTRO_TI['modalidad']}
- Objeto del contrato: {objeto or CASO_MAESTRO_TI['objeto']}
{linea_cdp}{bloque_unspsc}- Borrador inicial del estructurador: {borrador_usuario}
- Aclaraciones y defensas aportadas por el estructurador: {defensa_usuario}

REGLAS JURÍDICAS Y DE FORMATO ESTRICTAS (CUMPLIMIENTO OBLIGATORIO):
1. FIDELIDAD Y CERO REDUNDANCIA: Formaliza en prosa administrativa clara y fluida ÚNICAMENTE los argumentos, riesgos, cifras y condiciones aportados por el estructurador en su borrador y en sus defensas. Prohibido repetir la misma idea en distintos párrafos y prohibido inventar datos no respaldados.
2. FRONTERA NORMATIVA EXCLUSIVA DE ESTA SECCIÓN:
{norm_rules}
3. FORMATO LIMPIO SIN LATEX NI TÍTULOS DUPLICADOS:
   - Escribe todas las cifras monetarias con el prefijo `COP` y puntos de mil SIN usar el símbolo `$` (ejemplo: `COP 24.500.000`, `COP 28.000.000`).
   - NO repitas el título ni el número de la sección en la primera línea; comienza directamente con el primer párrafo en prosa administrativa formal.
   - NO incluyas sintaxis Markdown (`**`, `#`, subtítulos ni listas con asteriscos) y NO hables con el usuario.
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
