"""Definición de las secciones contractuales para el flujo multi-sección (Caso Maestro TI — Mínima Cuantía).

Cada sección define qué tipo de input requiere, qué agentes del comité
participan en la fricción, y cómo se muestra en la interfaz.
Las descripciones e instrucciones están redactadas en tono neutral y abierto
para no sesgar ni entregar respuestas resueltas a la Condición A frente a la Condición B.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SeccionContractual:
    """Definición de una sección del documento de Estudios Previos."""

    id: str
    nombre: str
    descripcion: str
    instruccion_usuario: str
    agentes_friccion: list[str] = field(default_factory=lambda: ["juridico", "financiero", "tecnico"])
    requiere_friccion: bool = True


# Las 4 secciones argumentativas del Estudio Previo + resumen final
SECCIONES: list[SeccionContractual] = [
    SeccionContractual(
        id="justificacion",
        nombre="Justificación y descripción de la necesidad",
        descripcion=(
            "Descripción de la necesidad operativa institucional, riesgos de no contratar "
            "y fundamento de planeación y selección para adelantar la Mínima Cuantía."
        ),
        instruccion_usuario=(
            "Explique la necesidad operativa que motiva la contratación, los riesgos institucionales "
            "de no intervenir los equipos y el sustento jurídico y de planeación que respalda "
            "adelantar el proceso por la modalidad de Mínima Cuantía con base en los insumos del caso."
        ),
        agentes_friccion=["juridico", "financiero", "tecnico"],
    ),
    SeccionContractual(
        id="objeto_especificaciones",
        nombre="Objeto, condiciones técnicas y obligaciones específicas",
        descripcion=(
            "Definición del alcance del objeto contractual, clasificación de bienes y servicios "
            "y obligaciones técnicas verificables exigibles al contratista."
        ),
        instruccion_usuario=(
            "Precise el alcance del objeto contractual, su clasificación en el catálogo de bienes y servicios "
            "y las condiciones y obligaciones técnicas verificables que deberá cumplir el contratista "
            "durante la ejecución, tomando como base el Insumo 1 del caso."
        ),
        agentes_friccion=["tecnico", "juridico", "financiero"],
    ),
    SeccionContractual(
        id="valor_presupuesto",
        nombre="Valor estimado y justificación del presupuesto",
        descripcion=(
            "Determinación y sustento económico del valor estimado del contrato "
            "y mecanismos de control presupuestal a partir del Estudio de Mercado."
        ),
        instruccion_usuario=(
            "Defina y sustente el valor oficial estimado del contrato y las reglas de manejo "
            "y control presupuestal aplicables al proceso, utilizando la información del Estudio de Mercado "
            "y la disponibilidad presupuestal (CDP) registrada en el Insumo 2."
        ),
        agentes_friccion=["financiero", "juridico"],
    ),
    SeccionContractual(
        id="forma_pago_ejecucion",
        nombre="Plazo, lugar de ejecución, forma de pago, experiencia y garantías",
        descripcion=(
            "Definición del plazo, lugar de ejecución, condiciones de desembolso, "
            "requisitos habilitantes y cobertura de riesgos contractuales."
        ),
        instruccion_usuario=(
            "Establezca el plazo y el lugar de ejecución del contrato, las condiciones y requisitos "
            "de la forma de pago, la experiencia mínima requerida para los oferentes y la decisión "
            "justificada de la Entidad respecto a la exigencia o exoneración de garantías."
        ),
        agentes_friccion=["juridico", "financiero", "tecnico"],
    ),
    SeccionContractual(
        id="resumen_final",
        nombre="Resumen, Encuesta NASA-TLX y Descarga en Word (.docx) / Markdown (.md)",
        descripcion="Consolidación de las 4 secciones del Estudio Previo y exportación limpia en Word (.docx) y Markdown (.md).",
        instruccion_usuario="",
        requiere_friccion=False,
    ),
]


def get_seccion_by_id(seccion_id: str) -> SeccionContractual | None:
    """Busca una sección por su ID."""
    for s in SECCIONES:
        if s.id == seccion_id:
            return s
    return None


def get_secciones_con_friccion() -> list[SeccionContractual]:
    """Retorna solo las secciones que requieren ciclo dialéctico."""
    return [s for s in SECCIONES if s.requiere_friccion]
