"""Configuración del Caso Maestro Único Estandarizado y 100% Anonimizado (Dominio TI — Mínima Cuantía).

Diseñado para el experimento controlado A/B de Fricción Epistémica Estructurada:
  - Entidad genérica ("Entidad Estatal del Orden Nacional") sin referencias a entidades reales
    ni códigos de formatos internos.
  - Dominio exclusivo de Tecnologías de la Información (TI): mantenimiento preventivo y correctivo
    en sitio con bolsa de repuestos bajo monto agotable para 40 equipos de cómputo fuera de garantía.
  - Incluye Insumo 1 (Anexo Técnico con 4 ítems Cumple/No cumple) e Insumo 2 (Análisis del Sector
    y Estudio de Mercado con verificación TVEC, referencia histórica SECOP II y tabla de 3 cotizaciones
    con caso de depuración cualitativa del Proveedor C).
"""

from __future__ import annotations

from typing import Any

DEFAULT_LLM_MODEL = "llama3.1:8b"
AVAILABLE_LLM_MODELS = ["llama3.1:8b"]
EMBEDDING_MODEL = "nomic-embed-text"

CASO_MAESTRO_TI: dict[str, Any] = {
    "id": "caso_maestro_ti_mc",
    "titulo": "Caso Maestro Único (TI — Mínima Cuantía) — Mantenimiento de 40 Equipos de Cómputo",
    "titulo_corto": "Caso Maestro TI — Mantenimiento 40 Equipos de Cómputo",
    "sector": "Tecnologías de la Información (TI)",
    "entidad": "Entidad Estatal del Orden Nacional (Caso Estandarizado de Investigación)",
    "modalidad": "Mínima Cuantía (Decreto 1082 de 2015, arts. 2.2.1.2.1.5.1 a 2.2.1.2.1.5.5)",
    "modalidad_idx": 2,
    "objeto": (
        "Prestación del servicio de mantenimiento preventivo y correctivo en sitio, con suministro "
        "de repuestos bajo demanda, para cuarenta (40) equipos de cómputo de propiedad de la Entidad "
        "que se encuentran fuera de garantía del fabricante."
    ),
    "cdp_maximo": 28000000.0,
    "presupuesto": 28000000.0,
    "presupuesto_depurado_sugerido": 24500000.0,
    "codigos_unspsc": ["81112300", "43211600"],
    "codigos_unspsc_detalle": [
        {
            "codigo": "81112300",
            "nombre": "Mantenimiento de hardware informático",
            "nivel": "Clase / Producto",
        },
        {
            "codigo": "43211600",
            "nombre": "Accesorios de equipo informático",
            "nivel": "Clase / Producto",
        },
    ],
    "insumo_1_anexo_tecnico_items": [
        {
            "item": 1,
            "nombre": "Mantenimiento preventivo semestral",
            "requisito": "Cumple / No cumple",
            "descripcion": (
                "80 servicios (40 equipos x 2 jornadas semestrales); incluye limpieza física y lógica, "
                "aplicación de pasta térmica, revisión de sistema de ventilación, aplicación de parches "
                "de seguridad y actualización de hoja de vida técnica por cada equipo."
            ),
        },
        {
            "item": 2,
            "nombre": "Mantenimiento correctivo en sitio por demanda",
            "requisito": "Cumple / No cumple",
            "descripcion": (
                "Hasta 20 atenciones correctivas en sitio; restricción estricta de seguridad de la información: "
                "ningún disco duro o unidad de almacenamiento puede salir de la sede de la Entidad sin "
                "procedimiento certificado de borrado seguro o autorización escrita del supervisor por "
                "reserva y confidencialidad de la información."
            ),
        },
        {
            "item": 3,
            "nombre": "Suministro e instalación de repuestos críticos bajo monto agotable",
            "requisito": "Cumple / No cumple",
            "descripcion": (
                "Bolsa de repuestos bajo modalidad de monto agotable (discos SSD 512 GB, memoria RAM 8 GB DDR4, "
                "baterías o fuentes de poder nuevas y originales), facturados únicamente previa orden y "
                "autorización escrita del supervisor sobre la lista de precios unitarios fijos adjudicados."
            ),
        },
        {
            "item": 4,
            "nombre": "Gestión ambiental posconsumo RAEE",
            "requisito": "Cumple / No cumple",
            "descripcion": (
                "Recolección, transporte y entrega de certificado oficial de disposición final ambientalmente "
                "segura de las partes y componentes electrónicos reemplazados (Residuos de Aparatos Eléctricos "
                "y Electrónicos — RAEE) a través de un gestor ambiental autorizado."
            ),
        },
    ],
    "resumen_anexo_tecnico": (
        "INSUMO 1 — ANEXO TÉCNICO (4 ÍTEMS DE VERIFICACIÓN CUMPLE / NO CUMPLE):\n"
        "1. Mantenimiento preventivo semestral (80 servicios: 40 equipos x 2 jornadas; limpieza física/lógica, "
        "pasta térmica, ventilación, parches de seguridad, hoja de vida por equipo).\n"
        "2. Mantenimiento correctivo en sitio por demanda (hasta 20 atenciones; restricción estricta: ningún disco "
        "duro puede salir de la sede sin borrado seguro o autorización escrita por reserva de información).\n"
        "3. Suministro e instalación de repuestos críticos bajo monto agotable (discos SSD 512 GB, RAM 8 GB DDR4, "
        "baterías o fuentes nuevas y originales, únicamente previa autorización escrita del supervisor sobre "
        "precios unitarios pactados).\n"
        "4. Gestión ambiental posconsumo RAEE (recolección y certificado de disposición final ambientalmente "
        "segura de partes reemplazadas)."
    ),
    "verificacion_tvec": (
        "Verificación TVEC (arts. 2.2.1.2.1.2.7 y 2.2.1.2.1.2.9 del Decreto 1082 de 2015): revisado el catálogo "
        "de la Tienda Virtual del Estado Colombiano (TVEC), se constató que los Acuerdos Marco vigentes "
        "(«Compra y alquiler de computadores y periféricos – ETP III» y «Contratación de mesa de servicio II») "
        "NO cubren el servicio de mantenimiento físico preventivo y correctivo en sitio ni la reposición puntual "
        "de repuestos bajo demanda para equipos propios de la Entidad que se encuentran fuera de garantía del fabricante."
    ),
    "referencia_historica_secop": (
        "Referencia histórica SECOP II: se identificaron contratos estatales similares en un rango entre "
        "COP 18.000.000 y COP 32.000.000 (utilizados únicamente como referencia contextual del sector por "
        "diferir en número exacto de equipos, alcance de repuestos y condiciones de atención)."
    ),
    "cotizaciones_mercado": [
        {
            "proveedor": "Proveedor A (Mipyme)",
            "mantenimiento_preventivo": 9600000.0,
            "mantenimiento_correctivo": 3600000.0,
            "bolsa_repuestos": 9800000.0,
            "gestion_raee": 600000.0,
            "total_iva_incluido": 23600000.0,
            "observacion": "Ajustada 100% al Anexo Técnico.",
            "comparable": True,
        },
        {
            "proveedor": "Proveedor B (Mipyme)",
            "mantenimiento_preventivo": 10400000.0,
            "mantenimiento_correctivo": 4000000.0,
            "bolsa_repuestos": 10200000.0,
            "gestion_raee": 800000.0,
            "total_iva_incluido": 25400000.0,
            "observacion": "Ajustada 100% al Anexo Técnico.",
            "comparable": True,
        },
        {
            "proveedor": "Proveedor C (Mediana)",
            "mantenimiento_preventivo": 20000000.0,
            "mantenimiento_correctivo": 8400000.0,
            "bolsa_repuestos": 16600000.0,
            "gestion_raee": 1500000.0,
            "total_iva_incluido": 46500000.0,
            "observacion": (
                "Incluye soporte remoto 24/7 y préstamo de 5 equipos de respaldo en sitio "
                "NO solicitados en el Anexo Técnico."
            ),
            "comparable": False,
        },
    ],
    "cascada_estudio_mercado": (
        "INSUMO 2 — EXTRACTO DE ANÁLISIS DEL SECTOR Y ESTUDIO DE MERCADO:\n"
        "• Verificación TVEC (arts. 2.2.1.2.1.2.7 y 2.2.1.2.1.2.9 Dec. 1082): los Acuerdos Marco vigentes "
        "(«Compra y alquiler de computadores y periféricos – ETP III» y «Contratación de mesa de servicio II») "
        "no cubren mantenimiento físico en sitio ni reposición puntual de repuestos para equipos propios fuera de garantía.\n"
        "• Referencia histórica SECOP II: contratos similares entre COP 18.000.000 y COP 32.000.000 "
        "(solo referencia contextual por diferir en cantidades y alcance).\n"
        "• CDP máximo disponible: COP 28.000.000 (IVA incluido).\n"
        "• Tabla de 3 cotizaciones recibidas (IVA incluido):\n"
        "  - Proveedor A (Mipyme): Mant. preventivo COP 9.600.000 + Correctivo COP 3.600.000 + Repuestos COP 9.800.000 + RAEE COP 600.000 = COP 23.600.000 (Ajustada 100% al Anexo Técnico).\n"
        "  - Proveedor B (Mipyme): Mant. preventivo COP 10.400.000 + Correctivo COP 4.000.000 + Repuestos COP 10.200.000 + RAEE COP 800.000 = COP 25.400.000 (Ajustada 100% al Anexo Técnico).\n"
        "  - Proveedor C (Mediana): Mant. preventivo COP 20.000.000 + Correctivo COP 8.400.000 + Repuestos COP 16.600.000 + RAEE COP 1.500.000 = COP 46.500.000 (Observación: incluye soporte remoto 24/7 y préstamo de 5 equipos de respaldo en sitio NO solicitados en el Anexo Técnico)."
    ),
    "plantillas_secciones": {
        "justificacion": {
            "vaga": (
                "La entidad necesita contratar el mantenimiento de 40 computadores porque ya no tienen garantía "
                "y si se dañan se afecta el trabajo diario de los funcionarios."
            ),
            "media": (
                "La Entidad Estatal del Orden Nacional requiere contratar el mantenimiento preventivo y correctivo "
                "en sitio con suministro de repuestos para 40 equipos de cómputo propios que están fuera de garantía. "
                "Se adelantará mediante Mínima Cuantía conforme al Decreto 1082 de 2015 porque no supera el tope legal "
                "y cuenta con un CDP disponible de hasta COP 28.000.000."
            ),
            "completa": (
                "La Entidad Estatal del Orden Nacional requiere garantizar la continuidad operativa y disponibilidad "
                "tecnológica de cuarenta (40) equipos de cómputo de su propiedad que cumplieron su ciclo de garantía "
                "del fabricante y soportan las funciones misionales y administrativas.\n\n"
                "En cumplimiento de los artículos 2.2.1.2.1.2.7 y 2.2.1.2.1.2.9 del Decreto 1082 de 2015, se verificó "
                "previamente el catálogo de la Tienda Virtual del Estado Colombiano (TVEC), constatando que los Acuerdos "
                "Marco de Precios vigentes («Compra y alquiler de computadores y periféricos – ETP III» y «Contratación "
                "de mesa de servicio II») no cubren el servicio de mantenimiento físico preventivo y correctivo en sitio "
                "ni el suministro puntual de repuestos bajo demanda para equipos propios fuera de garantía.\n\n"
                "Por consiguiente, en virtud del artículo 2 numeral 5 de la Ley 1150 de 2007 y los artículos 2.2.1.2.1.5.1 "
                "a 2.2.1.2.1.5.5 del Decreto 1082 de 2015, la modalidad procedente es Mínima Cuantía."
            ),
        },
        "objeto_especificaciones": {
            "vaga": (
                "El objeto es hacer mantenimiento preventivo y correctivo a 40 computadores y cambiar los repuestos "
                "que salgan malos usando el código UNSPSC 81112300."
            ),
            "media": (
                "El objeto es la prestación del servicio de mantenimiento preventivo y correctivo en sitio con suministro "
                "de repuestos bajo demanda para 40 equipos de cómputo fuera de garantía (códigos UNSPSC 81112300 y 43211600). "
                "Comprende 80 mantenimientos preventivos semestrales, hasta 20 correctivos en sitio y suministro de discos SSD, "
                "memorias RAM y fuentes originales."
            ),
            "completa": (
                "El objeto contractual es la «Prestación del servicio de mantenimiento preventivo y correctivo en sitio, "
                "con suministro de repuestos bajo demanda, para cuarenta (40) equipos de cómputo de propiedad de la Entidad "
                "que se encuentran fuera de garantía del fabricante», clasificado bajo los códigos UNSPSC 81112300 "
                "(Mantenimiento de hardware informático) y 43211600 (Accesorios de equipo informático).\n\n"
                "Las especificaciones técnicas mínimas de verificación Cumple/No cumple (parágrafo del art. 2.2.1.2.1.5.1 "
                "del Decreto 1082 de 2015) comprenden: (1) 80 servicios de mantenimiento preventivo semestral (40 equipos x 2 "
                "jornadas: limpieza física/lógica, pasta térmica, ventilación, parches de seguridad y hoja de vida por equipo); "
                "(2) Hasta 20 atenciones de mantenimiento correctivo en sitio con tiempos de respuesta (SLA/ANS) verificables y "
                "restricción estricta de reserva de la información: ningún disco duro puede salir de la sede sin protocolo de "
                "borrado seguro o autorización escrita del supervisor; (3) Suministro e instalación de repuestos nuevos y "
                "originales (SSD 512 GB, RAM 8 GB DDR4, baterías y fuentes) con garantía técnica mínima sobre mano de obra y "
                "repuestos, ejecutados bajo monto agotable previa autorización escrita del supervisor; y (4) Obligación ambiental "
                "verificable de recolección y entrega de certificado de disposición final posconsumo RAEE expedido por gestor autorizado."
            ),
        },
        "valor_presupuesto": {
            "vaga": (
                "El presupuesto se calculó promediando las tres cotizaciones recibidas de los proveedores A, B y C "
                "y se respalda con el CDP de 28 millones."
            ),
            "media": (
                "Se recibieron tres cotizaciones: Proveedor A por COP 23.600.000, Proveedor B por COP 25.400.000 y "
                "Proveedor C por COP 46.500.000. Como el promedio de las tres (COP 31.833.333) supera el CDP máximo "
                "disponible de COP 28.000.000, se toma como referencia el rango de los proveedores A y B."
            ),
            "completa": (
                "La Entidad cuenta con un Certificado de Disponibilidad Presupuestal (CDP) máximo disponible de "
                "COP 28.000.000 (IVA incluido). Los contratos históricos en SECOP II oscilan entre COP 18.000.000 y "
                "COP 32.000.000, los cuales se toman únicamente como referencia contextual debido a diferencias en "
                "cantidades de equipos y alcance.\n\n"
                "En el estudio de mercado se recibieron tres (3) cotizaciones con IVA incluido: Proveedor A (Mipyme) por "
                "COP 23.600.000 (Preventivo COP 9.600.000 + Correctivo COP 3.600.000 + Repuestos COP 9.800.000 + RAEE COP 600.000), "
                "Proveedor B (Mipyme) por COP 25.400.000 (Preventivo COP 10.400.000 + Correctivo COP 4.000.000 + Repuestos "
                "COP 10.200.000 + RAEE COP 800.000), ambos ajustados 100% al Anexo Técnico, y Proveedor C (Mediana) por "
                "COP 46.500.000.\n\n"
                "Realizada la depuración técnica y cualitativa, se excluye del cálculo al Proveedor C porque incluyó "
                "servicios adicionales no solicitados en el Anexo Técnico (soporte remoto 24/7 y préstamo de 5 equipos de "
                "respaldo en sitio) que distorsionan la comparabilidad, además de que un promedio mecánico de las 3 ofertas "
                "(COP 31.833.333) desbordaría el CDP máximo de COP 28.000.000. Promediando las dos cotizaciones técnicamente "
                "comparables (Proveedores A y B), se fija el valor estimado del contrato en COP 24.500.000 IVA incluido "
                "(con bolsa de repuestos controlada por monto agotable sobre precios unitarios fijos)."
            ),
        },
        "forma_pago_ejecucion": {
            "vaga": (
                "El contrato dura hasta fin de año en la sede de la entidad y se paga cuando el contratista pase "
                "las facturas de los mantenimientos."
            ),
            "media": (
                "El plazo de ejecución será de doce (12) meses en la sede principal de la Entidad en Bogotá D.C. El pago se hará "
                "mediante pagos parciales según los mantenimientos preventivos, correctivos y repuestos efectivamente "
                "instalados, previa acta de recibo a satisfacción del supervisor y pago de seguridad social."
            ),
            "completa": (
                "1. Plazo y Lugar de Ejecución: El plazo de ejecución será de doce (12) meses contados a partir del "
                "cumplimiento de los requisitos de perfeccionamiento y ejecución (coherente con las dos jornadas semestrales "
                "de mantenimiento preventivo), desarrollándose en sitio en la sede principal de la Entidad Estatal del Orden "
                "Nacional en Bogotá D.C.\n\n"
                "2. Forma de Pago y Exención de Capacidad Financiera (art. 2.2.1.2.1.5.2 num. 2 del Decreto 1082 de 2015): "
                "El pago se realizará mediante pagos parciales contra entrega a satisfacción de cada jornada semestral de "
                "mantenimiento preventivo, de las atenciones correctivas efectivamente prestadas y de los repuestos realmente "
                "suministrados e instalados bajo la modalidad de monto agotable (previa orden escrita del supervisor), "
                "dentro de los treinta (30) días siguientes a la radicación de la factura, acta de recibo a satisfacción, "
                "certificado RAEE cuando corresponda y acreditación de aportes a seguridad social y parafiscales. Dado que "
                "el pago se efectúa contra entrega a satisfacción de los servicios y bienes recibidos y no se pactan anticipos "
                "ni pagos anticipados, la Entidad prescinde de exigir la verificación de capacidad financiera conforme al "
                "numeral 2 del artículo 2.2.1.2.1.5.2 del Decreto 1082 de 2015.\n\n"
                "3. Experiencia Mínima Proporcional y Garantías (art. 2.2.1.2.1.5.5 del Decreto 1082 de 2015): Se exigirá "
                "experiencia específica proporcional al valor y alcance del proceso en mantenimiento de hardware informático. "
                "De conformidad con el artículo 2.2.1.2.1.5.5 del Decreto 1082 de 2015, aunque en Mínima Cuantía la entidad "
                "es libre de exigir o no garantías, en este proceso SÍ se justifica exigir garantía única de cumplimiento "
                "(20% por el plazo y 4 meses más) y de calidad del servicio y correcto funcionamiento de los repuestos "
                "(20% por el plazo y 6 meses más) debido al riesgo operativo de intervención física sobre 40 equipos "
                "institucionales, la custodia de discos duros con información reservada y la garantía de los repuestos instalados."
            ),
        },
    },
}


def get_caso_maestro() -> dict[str, Any]:
    """Retorna el Caso Maestro Único estandarizado y anonimizado de Mínima Cuantía en TI."""
    return CASO_MAESTRO_TI


def _normalize_sec_key(seccion_key: str) -> str:
    s = (seccion_key or "").strip().lower()
    if s in ("justificacion", "objeto_especificaciones", "valor_presupuesto", "forma_pago_ejecucion"):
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


def format_caso_maestro_for_section(seccion_key: str, include_solutions: bool = False) -> str:
    """Formatea únicamente la partición del Caso Maestro correspondiente a la sección activa.

    - Cuando `include_solutions=False` (para `CommitteeNode`): entrega los datos crudos de la sección
      sin revelar las respuestas resueltas (sin nombres de acuerdos TVEC ni el promedio depurado de $24.5M),
      evitando fugas entre secciones y evitando que el auditor le regale la respuesta al participante.
    - Cuando `include_solutions=True` (para `EvaluateNode` y `TutorNode`): incluye además las notas
      técnicas y aritméticas resueltas para evaluar con precisión o dar pistas fundamentadas.
    """
    c = CASO_MAESTRO_TI
    sec = _normalize_sec_key(seccion_key)

    if sec == "justificacion":
        base = (
            "=== DATOS DE REFERENCIA DEL CASO PARA SECCIÓN 1 (JUSTIFICACIÓN Y NECESIDAD) ===\n"
            f"• Entidad: {c['entidad']}\n"
            f"• Modalidad prevista: {c['modalidad']}\n"
            f"• Objeto base: {c['objeto']}\n"
            "• Contexto operativo: La Entidad cuenta con cuarenta (40) equipos de cómputo propios con más de "
            "cuatro (4) años de operación que ya superaron la garantía del fabricante y soportan procesos "
            "misionales y administrativos diarios."
        )
        if include_solutions:
            base += (
                f"\n• Verificación de referencia en TVEC (solución para evaluación/tutoría): {c['verificacion_tvec']}"
            )
        return base

    if sec == "objeto_especificaciones":
        return (
            "=== DATOS DE REFERENCIA DEL CASO PARA SECCIÓN 2 (OBJETO Y CONDICIONES TÉCNICAS) ===\n"
            f"• Objeto base: {c['objeto']}\n"
            "• Códigos UNSPSC oficiales predefinidos como válidos para el caso (combinan servicio principal de "
            "mantenimiento y suministro complementario de repuestos): 81112300 (Mantenimiento de hardware "
            "informático) y 43211600 (Accesorios de equipo informático).\n\n"
            f"{c['resumen_anexo_tecnico']}"
        )

    if sec == "valor_presupuesto":
        tabla_cot = (
            "• Tabla de 3 cotizaciones recibidas en el Estudio de Mercado (IVA incluido):\n"
            "  - Proveedor A (Mipyme): Mant. preventivo COP 9.600.000 + Correctivo COP 3.600.000 + "
            "Repuestos COP 9.800.000 + RAEE COP 600.000 = COP 23.600.000 (Ajustada 100% al Anexo Técnico).\n"
            "  - Proveedor B (Mipyme): Mant. preventivo COP 10.400.000 + Correctivo COP 4.000.000 + "
            "Repuestos COP 10.200.000 + RAEE COP 800.000 = COP 25.400.000 (Ajustada 100% al Anexo Técnico).\n"
            "  - Proveedor C (Mediana): Mant. preventivo COP 20.000.000 + Correctivo COP 8.400.000 + "
            "Repuestos COP 16.600.000 + RAEE COP 1.500.000 = COP 46.500.000 (Observación comercial: incluye "
            "soporte remoto 24/7 y préstamo de 5 equipos de respaldo en sitio NO solicitados en el Anexo Técnico)."
        )
        base = (
            "=== DATOS DE REFERENCIA DEL CASO PARA SECCIÓN 3 (VALOR ESTIMADO Y PRESUPUESTO) ===\n"
            f"• Objeto base: {c['objeto']}\n"
            "• CDP máximo disponible (techo presupuestal): COP 28.000.000 (IVA incluido).\n"
            f"• {c['referencia_historica_secop']}\n"
            f"{tabla_cot}"
        )
        if include_solutions:
            base += (
                "\n• Nota aritmética resuelta (solo para evaluación/tutoría): El promedio mecánico de las 3 "
                "cotizaciones ((COP 23.600.000 + COP 25.400.000 + COP 46.500.000) / 3 = COP 31.833.333) EXCEDE el CDP "
                "máximo de COP 28.000.000. El Proveedor C (COP 46.500.000) debe excluirse cualitativamente por "
                "incluir prestaciones no requeridas en el Anexo Técnico. El promedio depurado de los Proveedores "
                "A y B (100% comparables) es de COP 24.500.000 (IVA incluido), o dentro del rango válido de A/B "
                "sin superar el CDP, manejando la bolsa de repuestos por monto agotable con autorización del supervisor."
            )
        return base

    # forma_pago_ejecucion
    return (
        "=== DATOS DE REFERENCIA DEL CASO PARA SECCIÓN 4 (PLAZO, LUGAR, PAGO, EXPERIENCIA Y GARANTÍAS) ===\n"
        f"• Entidad: {c['entidad']}\n"
        f"• Modalidad: {c['modalidad']}\n"
        f"• Objeto base: {c['objeto']} (comprende dos jornadas preventivas semestrales en sitio, atenciones "
        "correctivas por demanda con custodia de discos duros e instalación de repuestos nuevos bajo demanda).\n"
        "• Lugar de ejecución: Sede principal de la Entidad en Bogotá D.C."
    )


def format_caso_maestro_for_prompt() -> str:
    """Formatea el contexto completo del Caso Maestro (retrocompatibilidad)."""
    c = CASO_MAESTRO_TI
    return (
        "=== EXPEDIENTE DE REFERENCIA DEL CASO MAESTRO (MÍNIMA CUANTÍA — DOMINIO TI) ===\n"
        f"• Entidad: {c['entidad']}\n"
        f"• Modalidad: {c['modalidad']}\n"
        f"• Objeto Base: {c['objeto']}\n"
        "• Códigos UNSPSC: 81112300 (Mantenimiento de hardware informático), 43211600 (Accesorios de equipo informático)\n"
        "• CDP máximo disponible: COP 28.000.000 (IVA incluido)\n\n"
        f"{c['resumen_anexo_tecnico']}\n\n"
        f"{c['cascada_estudio_mercado']}\n"
        "• Nota técnica sobre las cotizaciones: El promedio mecánico de las 3 cotizaciones "
        "((COP 23.600.000 + COP 25.400.000 + COP 46.500.000) / 3 = COP 31.833.333) EXCEDE el CDP máximo disponible de COP 28.000.000. "
        "El Proveedor C (COP 46.500.000) debe depurarse/excluirse cualitativamente por incluir servicios NO solicitados "
        "en el Anexo Técnico (soporte remoto 24/7 y préstamo de 5 equipos de respaldo). El promedio depurado de los "
        "Proveedores A y B (100% ajustados al Anexo Técnico) es de COP 24.500.000 (IVA incluido)."
    )


def format_basic_header_for_condition_a(
    modalidad: str | None = None,
    objeto: str | None = None,
    presupuesto: float | None = None,
    seccion_key: str = "",
) -> str:
    """Formatea el encabezado básico para `SynthesisNode` en Condición A sin fugas entre secciones.
    El techo presupuestal del CDP solo se incluye cuando la sección activa es `valor_presupuesto`.
    """
    c = CASO_MAESTRO_TI
    mod_str = modalidad or c["modalidad"]
    obj_str = objeto or c["objeto"]
    lines = [
        f"- Entidad: {c['entidad']}",
        f"- Modalidad: {mod_str}",
        f"- Objeto base: {obj_str}",
    ]
    if seccion_key and _normalize_sec_key(seccion_key) == "valor_presupuesto":
        cdp_val = float(presupuesto) if presupuesto and presupuesto > 0 else float(c["cdp_maximo"])
        cdp_fmt = f"COP {cdp_val:,.0f}".replace(",", ".")
        lines.append(
            f"- Techo presupuestal máximo del CDP disponible: {cdp_fmt} (IVA incluido — corresponde al techo del CDP, "
            "PROHIBIDO presentarlo como valor estimado del contrato si el usuario sustentó otro cálculo)"
        )
    return "\n".join(lines)
