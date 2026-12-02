"""Insumos integrales para el Estudio Previo y Análisis del Sector (Caso Maestro Único Anonimizado — TI).

Re-exporta el Caso Maestro Único desde `config.pilot_case` manteniendo los nombres exactos de funciones
y constantes existentes (`CASOS_PILOTO_CON_ANEXO`, `get_pilot_case_by_id`, `get_macroeconomic_indicators`,
`fetch_trm_vigente`, `build_estudio_previo_docx_bytes`) sin referencias a entidades específicas
ni casos fuera del dominio de Tecnologías de la Información (TI).
"""

from __future__ import annotations

import io
import json
import urllib.request
import zipfile
from datetime import datetime
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from config.pilot_case import (
    AVAILABLE_LLM_MODELS,
    CASO_MAESTRO_TI,
    DEFAULT_LLM_MODEL,
    EMBEDDING_MODEL,
    format_basic_header_for_condition_a,
    format_caso_maestro_for_prompt,
    get_caso_maestro,
)

URL_TRM_DATOS_GOV = "https://www.datos.gov.co/resource/32sa-8pi3.json?$order=vigenciadesde%20DESC&$limit=1"


def fetch_trm_vigente(timeout: int = 2) -> dict[str, Any]:
    """Consulta la TRM oficial vigente en Datos Abiertos (Superfinanciera) con respaldo local inmediato."""
    try:
        req = urllib.request.Request(
            URL_TRM_DATOS_GOV,
            headers={"Accept": "application/json", "User-Agent": "research_project_ai/1.0"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            rows = json.loads(resp.read().decode("utf-8"))
            if rows and isinstance(rows, list):
                r = rows[0]
                val = float(r.get("valor", 4185.50))
                fecha = str(r.get("vigenciadesde", ""))[:10]
                return {
                    "valor": val,
                    "fecha": fecha or "Vigente",
                    "fuente": "Superintendencia Financiera / datos.gov.co (En vivo)",
                }
    except Exception:
        pass
    return {
        "valor": 4185.50,
        "fecha": "Referencia vigente",
        "fuente": "Banco de la República / Superfinanciera (Respaldo local)",
    }


def get_macroeconomic_indicators(objeto: str = "") -> dict[str, Any]:
    """Retorna el bloque de indicadores macroeconómicos y sectoriales (DANE, BanRep) para el dominio TI."""
    trm_info = fetch_trm_vigente()
    sector_nombre = "Sector de Tecnologías de la Información, Soporte y Mantenimiento de Hardware (UNSPSC 81112300 / 43211600)"
    situacion_sector = (
        "Según cifras del DANE y el Observatorio TI, el subsector de mantenimiento preventivo y correctivo "
        "de infraestructura de cómputo y suministro de repuestos críticos (unidades SSD, módulos de memoria RAM, "
        "baterías y fuentes de poder) cuenta con amplia pluralidad de oferentes Mipyme a nivel nacional. "
        "Sus costos operativos combinan servicios técnicos especializados en sitio (indexados al IPC y SMMLV) "
        "con componentes electrónicos importados sujetos a la Tasa Representativa del Mercado (TRM) y a "
        "regulaciones ambientales de gestión posconsumo de Residuos de Aparatos Eléctricos y Electrónicos (RAEE)."
    )

    return {
        "sector_nombre": sector_nombre,
        "trm_vigente": float(trm_info["valor"]),
        "trm_fecha": str(trm_info["fecha"]),
        "trm_proyeccion_mindefensa": 4250.0,
        "smmlv_2026": "COP 1.423.500",
        "ibr_banrep": "9,25% E.A.",
        "situacion_pais": (
            "De acuerdo con los reportes oficiales del DANE y del Banco de la República, la economía nacional "
            "presenta una senda de convergencia inflacionaria (IPC anual certificado por el DANE: 2023: 9,28%, "
            "2024: 5,20%, 2025: 5,10%). En los procesos de Mínima Cuantía del sector TI, el análisis del sector "
            "evalúa la comparabilidad técnica de las cotizaciones recibidas frente al Anexo Técnico y la cobertura "
            "de los Acuerdos Marco de Precios en la Tienda Virtual del Estado Colombiano (TVEC)."
        ),
        "situacion_sector": situacion_sector,
        "tabla_indicadores": [
            {
                "Indicador": "IPC Anual Certificado (2023 / 2024 / 2025)",
                "Valor Oficial": "2023: 9,28% | 2024: 5,20% | 2025: 5,10%",
                "Entidad Fuente": "DANE (Boletín Técnico IPC)",
                "Uso en el Estudio Previo": "Actualización de referencias históricas y tarifas de servicios técnicos en sitio",
            },
            {
                "Indicador": "TRM Oficial de Referencia",
                "Valor Oficial": f"COP {trm_info['valor']:,.2f} / USD ({trm_info['fecha']})",
                "Entidad Fuente": trm_info["fuente"],
                "Uso en el Estudio Previo": "Referencia cambiaria para repuestos críticos de hardware (SSD, RAM, baterías, fuentes)",
            },
            {
                "Indicador": "Rango Histórico SECOP II (Mantenimiento Cómputo)",
                "Valor Oficial": "COP 18.000.000 a COP 32.000.000",
                "Entidad Fuente": "SECOP II — Datos Abiertos",
                "Uso en el Estudio Previo": "Referencia contextual del sector (difiere en cantidades y alcance específico)",
            },
            {
                "Indicador": "CDP Máximo Disponible",
                "Valor Oficial": "COP 28.000.000 (IVA incluido)",
                "Entidad Fuente": "Presupuesto Oficial de la Entidad Estatal del Orden Nacional",
                "Uso en el Estudio Previo": "Techo presupuestal estricto del proceso de Mínima Cuantía",
            },
        ],
    }


# ---------------------------------------------------------------------------
# Caso Maestro Único Estandarizado (compatible con imports existentes)
# ---------------------------------------------------------------------------
_CASOS_PILOTO_DICT: dict[str, dict[str, Any]] = {
    CASO_MAESTRO_TI["id"]: CASO_MAESTRO_TI,
}

CASOS_PILOTO_CON_ANEXO: list[dict[str, Any]] = [CASO_MAESTRO_TI]


def get_pilot_case_by_id(case_id: str | None = None) -> dict[str, Any]:
    """Retorna siempre el Caso Maestro Único estandarizado y anonimizado de TI."""
    if case_id and case_id in _CASOS_PILOTO_DICT:
        return _CASOS_PILOTO_DICT[case_id]
    return CASO_MAESTRO_TI


# ---------------------------------------------------------------------------
# Generador nativo de Documento Word (.docx OpenXML) sin dependencias externas
# ---------------------------------------------------------------------------
def _docx_p(text: str, bold: bool = False, size_pt: int = 11, color_hex: str = "1E293B", space_after: int = 120) -> str:
    """Genera un párrafo WordprocessingML (<w:p>) con formato limpio."""
    sz = size_pt * 2
    b_tag = "<w:b/><w:bCs/>" if bold else ""
    lines = (text or "").split("\n")
    runs: list[str] = []
    for idx, line in enumerate(lines):
        br = "<w:br/>" if idx > 0 else ""
        runs.append(
            f"<w:r><w:rPr>{b_tag}<w:color w:val=\"{color_hex}\"/><w:sz w:val=\"{sz}\"/><w:szCs w:val=\"{sz}\"/></w:rPr>"
            f"{br}<w:t xml:space=\"preserve\">{xml_escape(line)}</w:t></w:r>"
        )
    return f"<w:p><w:pPr><w:spacing w:after=\"{space_after}\" w:line=\"276\" w:lineRule=\"auto\"/></w:pPr>{''.join(runs)}</w:p>"


def _docx_table(headers: list[str], rows: list[list[str]]) -> str:
    """Genera una tabla WordprocessingML (<w:tbl>) con bordes e encabezado sombreado."""
    tbl_pr = (
        "<w:tblPr>"
        "<w:tblW w:w=\"5000\" w:type=\"pct\"/>"
        "<w:tblBorders>"
        "<w:top w:val=\"single\" w:sz=\"6\" w:space=\"0\" w:color=\"CBD5E1\"/>"
        "<w:left w:val=\"single\" w:sz=\"6\" w:space=\"0\" w:color=\"CBD5E1\"/>"
        "<w:bottom w:val=\"single\" w:sz=\"6\" w:space=\"0\" w:color=\"CBD5E1\"/>"
        "<w:right w:val=\"single\" w:sz=\"6\" w:space=\"0\" w:color=\"CBD5E1\"/>"
        "<w:insideH w:val=\"single\" w:sz=\"4\" w:space=\"0\" w:color=\"E2E8F0\"/>"
        "<w:insideV w:val=\"single\" w:sz=\"4\" w:space=\"0\" w:color=\"E2E8F0\"/>"
        "</w:tblBorders>"
        "</w:tblPr>"
    )
    tr_head_cells = "".join(
        f"<w:tc><w:tcPr><w:shd w:val=\"clear\" w:color=\"auto\" w:fill=\"1E3A8A\"/></w:tcPr>"
        f"{_docx_p(h, bold=True, size_pt=9, color_hex='FFFFFF', space_after=40)}</w:tc>"
        for h in headers
    )
    tr_list = [f"<w:tr>{tr_head_cells}</w:tr>"]
    for r in rows:
        cells = "".join(
            f"<w:tc>{_docx_p(str(cell), bold=False, size_pt=9, color_hex='1E293B', space_after=40)}</w:tc>"
            for cell in r
        )
        tr_list.append(f"<w:tr>{cells}</w:tr>")
    return f"<w:tbl>{tbl_pr}{''.join(tr_list)}</w:tbl>"


def build_estudio_previo_docx_bytes(
    *,
    entidad: str,
    modalidad: str,
    objeto: str,
    presupuesto: float,
    codigos_unspsc_rows: list[dict[str, str]] | None = None,
    codigos_unspsc_info: list[dict[str, str]] | None = None,
    constancia_tvec: str = "",
    anexo_tecnico_texto: str = "",
    cascada_mercado_texto: str = "",
    macro_info: dict[str, Any] | None = None,
    referencias_historicas: list[dict[str, Any]] | None = None,
    referencias_seleccionadas: list[dict[str, Any]] | None = None,
    secciones_completadas: dict[str, Any] | None = None,
    secciones_def: list[Any] | None = None,
    condition: str = "B",
    participante_perfil: str = "Estructurador",
) -> bytes:
    """Construye el archivo Microsoft Word (`.docx`) estandarizado y 100% anonimizado para el Caso Maestro TI."""
    from config.sections import get_secciones_con_friccion

    fecha_hoy = datetime.now().strftime("%Y-%m-%d")
    body_parts: list[str] = []

    unspsc_list = codigos_unspsc_rows if codigos_unspsc_rows is not None else (codigos_unspsc_info or [])
    sec_defs = secciones_def or get_secciones_con_friccion()
    sec_comp = secciones_completadas or {}

    entidad_clean = entidad.strip() or CASO_MAESTRO_TI["entidad"]
    modalidad_clean = modalidad.strip() or CASO_MAESTRO_TI["modalidad"]
    objeto_clean = objeto.strip() or CASO_MAESTRO_TI["objeto"]
    presupuesto_val = float(presupuesto) if presupuesto > 0 else float(CASO_MAESTRO_TI["cdp_maximo"])

    body_parts.append(
        _docx_p(
            f"REPÚBLICA DE COLOMBIA — {entidad_clean.upper()}",
            bold=True,
            size_pt=13,
            color_hex="1E3A8A",
            space_after=60,
        )
    )
    body_parts.append(
        _docx_p(
            "DOCUMENTO DE ESTUDIOS PREVIOS Y ANÁLISIS DEL SECTOR — MÍNIMA CUANTÍA (DECRETO 1082 DE 2015)",
            bold=True,
            size_pt=11,
            color_hex="0F172A",
            space_after=140,
        )
    )

    body_parts.append(
        _docx_table(
            ["Campo del Proceso", "Información Estructurada"],
            [
                ["Entidad Estatal Contratante", entidad_clean],
                ["Modalidad de Selección", modalidad_clean],
                ["Objeto Contractual Base", objeto_clean],
                ["Códigos UNSPSC", "81112300 (Mantenimiento de hardware informático), 43211600 (Accesorios de equipo informático)"],
                ["CDP Máximo Disponible", f"COP {CASO_MAESTRO_TI['cdp_maximo']:,.0f} (IVA incluido)"],
                ["Valor Presupuestal Registrado", f"COP {presupuesto_val:,.0f} (IVA incluido)"],
                ["Fecha de Estructuración", fecha_hoy],
                ["Condición Experimental / Perfil", f"Condición {condition} — {participante_perfil}"],
            ],
        )
    )
    body_parts.append(_docx_p("", space_after=120))

    # Secciones redactadas por el participante
    body_parts.append(
        _docx_p(
            "I. SECCIONES ARGUMENTATIVAS DEL ESTUDIO PREVIO",
            bold=True,
            size_pt=12,
            color_hex="1E3A8A",
            space_after=80,
        )
    )
    for num, sec in enumerate(sec_defs, 1):
        datos_sec = sec_comp.get(sec.id, "")
        if isinstance(datos_sec, dict):
            texto_sec = datos_sec.get("texto_final", "Sección pendiente de generación.")
        else:
            texto_sec = str(datos_sec or "Sección pendiente de generación.")
        body_parts.append(
            _docx_p(
                f"{num}. {sec.nombre.upper()}",
                bold=True,
                size_pt=11,
                color_hex="0F172A",
                space_after=60,
            )
        )
        body_parts.append(_docx_p(texto_sec, bold=False, size_pt=10, space_after=140))

    # Anexo Técnico e Insumos del Caso Maestro
    body_parts.append(
        _docx_p(
            "II. INSUMO 1 — ANEXO TÉCNICO (4 ÍTEMS CUMPLE / NO CUMPLE)",
            bold=True,
            size_pt=11,
            color_hex="1E3A8A",
            space_after=60,
        )
    )
    body_parts.append(
        _docx_p(
            anexo_tecnico_texto.strip() or CASO_MAESTRO_TI["resumen_anexo_tecnico"],
            size_pt=9,
            space_after=120,
        )
    )

    body_parts.append(
        _docx_p(
            "III. INSUMO 2 — EXTRACTO DE ANÁLISIS DEL SECTOR Y ESTUDIO DE MERCADO",
            bold=True,
            size_pt=11,
            color_hex="1E3A8A",
            space_after=60,
        )
    )
    body_parts.append(
        _docx_p(
            cascada_mercado_texto.strip() or CASO_MAESTRO_TI["cascada_estudio_mercado"],
            size_pt=9,
            space_after=100,
        )
    )
    body_parts.append(
        _docx_table(
            ["Proveedor Cotizante", "Mant. Preventivo", "Mant. Correctivo", "Bolsa Repuestos", "Gestión RAEE", "Total (IVA Incluido)", "Observación Técnica"],
            [
                [
                    c["proveedor"],
                    f"COP {c['mantenimiento_preventivo']:,.0f}",
                    f"COP {c['mantenimiento_correctivo']:,.0f}",
                    f"COP {c['bolsa_repuestos']:,.0f}",
                    f"COP {c['gestion_raee']:,.0f}",
                    f"COP {c['total_iva_incluido']:,.0f}",
                    c["observacion"],
                ]
                for c in CASO_MAESTRO_TI["cotizaciones_mercado"]
            ],
        )
    )
    body_parts.append(_docx_p("", space_after=120))

    if unspsc_list:
        body_parts.append(
            _docx_table(
                ["Código UNSPSC", "Nivel", "Nombre Oficial"],
                [
                    [
                        r.get("Código") or r.get("codigo", ""),
                        r.get("Nivel") or r.get("nivel", "Clase / Producto"),
                        r.get("Nombre Oficial") or r.get("nombre", ""),
                    ]
                    for r in unspsc_list
                ],
            )
        )

    document_xml = (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<w:document xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\">"
        f"<w:body>{''.join(body_parts)}"
        "<w:sectPr><w:pgSz w:w=\"12240\" w:h=\"15840\"/><w:pgMar w:top=\"1440\" w:right=\"1440\" w:bottom=\"1440\" w:left=\"1440\"/></w:sectPr>"
        "</w:body></w:document>"
    )

    content_types_xml = (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">"
        "<Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/>"
        "<Default Extension=\"xml\" ContentType=\"application/xml\"/>"
        "<Override PartName=\"/word/document.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml\"/>"
        "</Types>"
    )

    rels_xml = (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">"
        "<Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" Target=\"word/document.xml\"/>"
        "</Relationships>"
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", rels_xml)
        zf.writestr("word/document.xml", document_xml)
    return buf.getvalue()
