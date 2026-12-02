"""Módulo de integración con las APIs oficiales de SECOP II y TVEC (Datos Abiertos Colombia).

Consulta en vivo los endpoints de Colombia Compra Eficiente en `www.datos.gov.co`:
  - SECOP II Contratos Electrónicos: `https://www.datos.gov.co/resource/jbjy-vk9h.json`
  - SECOP II Procesos de Contratación: `https://www.datos.gov.co/resource/p6dx-8zbt.json`
  - TVEC Consolidado (Órdenes de Compra / Acuerdos Marco): `https://www.datos.gov.co/resource/rgxm-mmea.json`

Características metodológicas:
  1. Ventana histórica de los últimos 3 años (2023–2026) con año explícito.
  2. Separación en dos fuentes de referencia (Guía de Estudios del Sector CCE):
     - Contratos históricos de la PROPIA entidad contratante.
     - Contratos históricos de OTRAS entidades estatales comparables.
     - Órdenes de compra en la TVEC (Acuerdos Marco de Precios).
  3. Cruce por Código UNSPSC + palabras clave del Objeto (sin recortar el texto del objeto).
  4. Detector preventivo de Acuerdos Marco vigentes en la TVEC.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import statistics
import unicodedata
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

from config.unspsc import normalize_unspsc_code

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SECOP_DIR = PROJECT_ROOT / "data" / "secop"
SECOP_CACHE_DB = SECOP_DIR / "secop_cache.db"
SECOP_TESTS_JSON = SECOP_DIR / "secop_70_pruebas.json"

URL_CONTRATOS = "https://www.datos.gov.co/resource/jbjy-vk9h.json"
URL_PROCESOS = "https://www.datos.gov.co/resource/p6dx-8zbt.json"
URL_TVEC = "https://www.datos.gov.co/resource/rgxm-mmea.json"

# Año mínimo para el análisis histórico de los últimos 3 años
MIN_YEAR_3Y = 2023

# Palabras vacías que no aportan especificidad al filtrar el objeto contractual
STOPWORDS_OBJETO = {
    "de", "del", "la", "las", "el", "los", "en", "y", "o", "u", "a", "al", "por",
    "para", "con", "sin", "sobre", "entre", "hacia", "hasta", "desde", "como",
    "mas", "pero", "sus", "su", "un", "una", "unos", "unas", "este", "esta",
    "estos", "estas", "ese", "esa", "contrato", "contratar", "contratacion",
    "adquisicion", "adquirir", "compra", "comprar", "prestacion", "prestar",
    "servicio", "servicios", "suministro", "suministrar", "bienes", "bien",
    "entidad", "nacional", "colombia", "estado", "publica", "publico",
    "mediante", "través", "traves", "proceso", "objeto", "realizar", "ejecutar",
}

# Mapa oficial de Acuerdos Marco de Precios (AMP) e Instrumentos TVEC (con base en data/tvec/)
TVEC_CATALOGOS_DB = PROJECT_ROOT / "data" / "tvec" / "tvec_catalogos.db"

ACUERDOS_MARCO_TVEC: list[dict[str, Any]] = [
    {
        "id": "amp_nube_publica_v",
        "db_acuerdo_id": "AMP-NUBE-PUBLICA-V",
        "nombre": "Acuerdo Marco de Precios (AMP/SDA) de Servicios de Nube Pública V",
        "proceso_cce": "CCENEG-084-01-2025",
        "categoria_tvec": "Nube Pública V (7 CSP: Alibaba, AWS, GCP, Huawei, IBM, Azure, Oracle)",
        "fecha_inicio": "05/03/2026",
        "vigencia_ordenes": "05/03/2028",
        "vigencia_ejecucion": "05/03/2029",
        "estado_vigencia": "VIGENTE",
        "url_simulador": "https://simuladoresentidad.colombiacompra.gov.co/",
        "keywords": [
            "nube publica", "cloud", "aws", "amazon web services", "azure", "microsoft azure",
            "google cloud", "gcp", "oracle cloud", "huawei cloud", "ibm cloud", "alibaba cloud",
            "creditos de nube", "iaas", "paas", "recuperacion ante desastres", "backup y archivado",
        ],
        "clases_unspsc": ["811620", "811121", "811118", "811115"],
        "reglas_clave": (
            "Vigencia: 05/03/2026 al 05/03/2028 (ejecución hasta 05/03/2029). "
            "Obligatorio realizar RFI previo en TVEC (plantilla 207561) por mínimo 7 días hábiles "
            "(convocatoria limitada a Mipymes si < 125.000 USD), usar Calculadora del CSP + Simulador Web, "
            "y luego RFQ por mínimo 5 días hábiles adjudicando al menor precio. "
            "Catálogo indexado: 2.177 ítems (Tasas CO-TG-01/02/03 y Servicios Profesionales CO-AD / CO-EX). "
            "Excluye desarrollos a la medida, consultorías independientes, BPO y mantenimiento físico."
        ),
    },
    {
        "id": "iad_software_ii",
        "db_acuerdo_id": "IAD-SOFTWARE-CATALOGO-II",
        "nombre": "IAD/SDA de Software por Catálogo II",
        "proceso_cce": "CCE-SNG-IAD-002-2024 (Proceso # CCENEG-075-02-2024)",
        "categoria_tvec": "Software por Catálogo II (64.171 SKUs: Suite Corporativa, Software General, CPTeI)",
        "fecha_inicio": "22/11/2024",
        "vigencia_ordenes": "21/11/2027",
        "vigencia_ejecucion": "21/11/2028",
        "estado_vigencia": "VIGENTE",
        "url_simulador": "https://www.colombiacompra.gov.co/wp-content/uploads/2025/04/010._231.software_catalogo_ii_v49_22-10-2026.zip",
        "keywords": [
            "licencia", "licencias", "licenciamiento", "software", "ofimatica", "base de datos", "erp", "crm",
            "adobe", "autodesk", "esri", "arcgis", "microsoft", "dynamics", "oracle", "sap", "vmware", "ibm",
            "geolocalizacion", "gestion documental", "suscripcion", "suite corporativa", "antivirus",
        ],
        "clases_unspsc": [
            "432315", "432316", "432320", "432321", "432322", "432323",
            "432324", "432326", "432327", "432328", "432329", "432330", "432332",
            "811125",
        ],
        "reglas_clave": (
            "Vigencia: 22/11/2024 al 21/11/2027 (ejecución hasta 21/11/2028). "
            "Los precios del catálogo son PRECIOS TECHO (máximos) y deben complementarse con históricos de compras y cotizaciones. "
            "PROHIBICIONES EXPRESAS DEL CATÁLOGO: No se deben adquirir mediante este instrumento consultorías, hosting, BPO, "
            "mantenimiento físico de equipos, soluciones de ciberseguridad ni desarrollos a la medida (con excepción de la categoría CPTeI para prototipos). "
            "Exige usar las plantillas RFI/RFQ específicas por propósito/fabricante (ej. ESRI 181595/181596, Microsoft 181601/181603, ERP 181618/181619)."
        ),
    },
    {
        "id": "amp_nube_privada_iv",
        "db_acuerdo_id": "",
        "nombre": "Acuerdo Marco para la Adquisición de Servicios de Nube Privada IV",
        "proceso_cce": "CCE-308-AMP-2022 (Proceso: CCENEG-061-01-2022)",
        "categoria_tvec": "Nube Privada IV",
        "fecha_inicio": "30/12/2022",
        "vigencia_ordenes": "28/02/2027",
        "vigencia_ejecucion": "28/02/2028",
        "estado_vigencia": "VIGENTE",
        "url_simulador": "https://www.colombiacompra.gov.co/wp-content/uploads/2022/12/113.amp-nubeprivada4g_v8_09-06-2026.zip",
        "keywords": [
            "nube privada", "almacenamiento san", "hosting fisico", "hosting virtual",
            "datacenter virtual", "virtualcpu", "hiperconvergencia",
        ],
        "clases_unspsc": ["811121", "811118", "811620"],
        "reglas_clave": (
            "Vigencia: 30/12/2022 al 28/02/2027 (ejecución hasta 28/02/2028). "
            "El catálogo exige definir Código de servicio (ej. S1-IT-NP-IA), Categoría (IaaS almacenamiento/cómputo), "
            "Nivel de servicio (Oro/Plata), Elasticidad, Modalidad de entrega (Hosting Físico, Virtual o Nube Privada), "
            "Cantidad de cores/vCPU y Sistema Operativo."
        ),
    },
    {
        "id": "amp_conectividad_iv",
        "db_acuerdo_id": "AMP-CONECTIVIDAD-IV",
        "nombre": "Acuerdo Marco de Servicios de Conectividad IV",
        "proceso_cce": "CCENEG-074-01-2024 (Guía CCE-GAD-GI-75)",
        "categoria_tvec": "Conectividad IV (Segmento 1 Nacional, Segmento 2 Departamental, Segmento 3 Educación)",
        "fecha_inicio": "20/01/2025",
        "vigencia_ordenes": "Vigente en TVEC",
        "vigencia_ejecucion": "Vigente en TVEC",
        "estado_vigencia": "VIGENTE",
        "url_simulador": "https://www.colombiacompra.gov.co/tienda-virtual-del-estado-colombiano",
        "keywords": [
            "conectividad", "internet dedicado", "internet movil", "canal de datos",
            "mpls", "enlaces de comunicaciones", "enlace punto a punto", "satelital", "red wan", "sd-wan",
        ],
        "clases_unspsc": ["811121", "831116", "831122"],
        "reglas_clave": (
            "Estructurado en 3 catálogos indexados (10.741 ítems): Segmento 1 (Cobertura Nacional: S1-N-...), "
            "Segmento 2 (Departamental: S2-D-...) y Segmento 3 (Educación: S3-D-...). "
            "Exige definir Nivel de Servicio (Bronce, Plata, Oro), BW Down/Upload, Re-uso, Asimetría, "
            "Precio Periódico Mensual y Precio Único de Instalación/Aprovisionamiento."
        ),
    },
    {
        "id": "amp_servicios_confianza",
        "db_acuerdo_id": "AMP-SERVICIOS-CONFIANZA",
        "nombre": "Acuerdo Marco para la Adquisición de Productos y Servicios Electrónicos y Digitales de Confianza",
        "proceso_cce": "CCE-309-AMP-2022 (Guía CCE-GAD-GI-52)",
        "categoria_tvec": "Servicios Electrónicos y Digitales de Confianza (238 ítems: Lotes 1 y 2)",
        "fecha_inicio": "27/12/2022",
        "vigencia_ordenes": "27/12/2025",
        "vigencia_ejecucion": "27/12/2026",
        "estado_vigencia": "VENCIDO PARA NUEVAS ÓRDENES (Verificar prórroga o nuevo acuerdo)",
        "url_simulador": "https://supplier.coupahost.com/sessions/new",
        "keywords": [
            "firma electronica", "firma digital", "certificado digital", "certificados digitales",
            "estampado cronologico", "token fisico", "token virtual", "certicamara", "gse", "camerfirma", "olimpia",
        ],
        "clases_unspsc": ["811118", "432332", "811122"],
        "reglas_clave": (
            "⚠️ ALERTA DE VIGENCIA: Este Acuerdo Marco (CCE-309-AMP-2022) tuvo fecha máxima para colocar órdenes de compra "
            "hasta el 27/12/2025 (y fecha máxima de ejecución hasta el 27/12/2026). "
            "Si va a contratar en 2026, debe verificar si Colombia Compra Eficiente expidió prórroga o un nuevo acuerdo; "
            "si no hay acuerdo vigente para nuevas órdenes, está justificado acudir a Selección Abreviada / Mínima Cuantía usando los precios IPC 2025 del catálogo como referencia."
        ),
    },
    {
        "id": "amp_bpo_iii",
        "db_acuerdo_id": "AMP-BPO-III",
        "nombre": "Acuerdo Marco de Servicios BPO III",
        "proceso_cce": "TVEC — Servicios BPO III (Lote 1 y Lote 2)",
        "categoria_tvec": "Servicios BPO III (12.390 ítems: Contact Center, Troncal SIP, IVR)",
        "fecha_inicio": "14/02/2025",
        "vigencia_ordenes": "Vigente en TVEC",
        "vigencia_ejecucion": "Vigente en TVEC",
        "estado_vigencia": "VIGENTE",
        "url_simulador": "https://www.colombiacompra.gov.co/tienda-virtual-del-estado-colombiano",
        "keywords": [
            "bpo", "contact center", "call center", "mesa de ayuda", "troncal sip",
            "minuto ivr", "ivr", "atencion al ciudadano", "outbound", "inbound",
        ],
        "clases_unspsc": ["801116", "801417", "811620", "831115"],
        "guia_pdf": "CCE_Guia_TVEC_Servicios_BPO_III.pdf",
        "reglas_clave": (
            "Cubre servicios de BPO, Contact Center, Troncal SIP (IT-BPO-1-1), Minuto IVR Enrutador/Audiotexto/Transaccional "
            "y minutos de conexión Outbound/Inbound en Lote 1 y Lote 2."
        ),
    },
]

# Exclusiones expresas de las Guías TVEC cargadas (Software II, Nube Pública V, Conectividad IV, BPO III, Confianza)
EXCLUSIONES_EXPRESAS_TVEC = [
    "mantenimiento preventivo",
    "mantenimiento correctivo",
    "reparacion de maquinaria",
    "revisadoras de telas",
    "maquinaria industrial",
    "mantenimiento de vehiculos",
    "mantenimiento de instalaciones",
    "obra publica",
    "confeccion de",
    "suministro de repuestos",
]

# Segmentos UNSPSC de TI / Nube / Software / Telecomunicaciones / BPO cubiertos por los 6 instrumentos TVEC cargados
SEGMENTOS_UNSPSC_TVEC = {"43", "80", "81", "83"}


def _strip_accents(text: str) -> str:
    if not text:
        return ""
    return "".join(
        ch for ch in unicodedata.normalize("NFD", text.lower())
        if unicodedata.category(ch) != "Mn"
    )


def extract_keywords_from_objeto(objeto: str, max_keywords: int = 5) -> list[str]:
    """Extrae las palabras clave más representativas del objeto contractual."""
    if not objeto:
        return []
    clean = _strip_accents(objeto)
    words = re.findall(r"[a-z0-9]{3,}", clean)
    keywords: list[str] = []
    for w in words:
        if w not in STOPWORDS_OBJETO and w not in keywords:
            keywords.append(w)
        if len(keywords) >= max_keywords:
            break
    return keywords


def detect_tvec_agreement(objeto: str, codigos_unspsc: list[str]) -> list[dict[str, Any]]:
    """Verifica si el Objeto y los códigos UNSPSC coinciden con alguno de los 6 Acuerdos Marco
    realmente cargados en `data/tvec/` (Catálogos Excel en `tvec_catalogos.db` + Guías PDF en `ChromaDB`).

    Reglas de precisión para evitar falsos positivos:
    1. Solo evalúa los 6 instrumentos TVEC cargados en el sistema (Nube Pública V, Software por Catálogo II,
       Nube Privada IV, Conectividad IV, Servicios Electrónicos de Confianza y Servicios BPO III).
    2. Aplica las exclusiones expresas de las Guías TVEC: si el objeto es mantenimiento físico preventivo/correctivo
       de maquinaria, equipos o instalaciones (segmentos UNSPSC 23, 72, etc.) sin códigos de TI/Nube/Software,
       descarta automáticamente cualquier coincidencia accidental de palabras.
    3. Cruza contra la base `tvec_catalogos.db` (89.717 ítems) para adjuntar evidencia real del catálogo.
    """
    obj_norm = _strip_accents(objeto or "")
    clean_codes = [normalize_unspsc_code(c) for c in (codigos_unspsc or []) if normalize_unspsc_code(c)]
    clases_6d = {c[:6] for c in clean_codes if len(c) >= 6}
    segmentos_2d = {c[:2] for c in clean_codes if len(c) >= 2}

    # 1. Si todos los códigos UNSPSC pertenecen a maquinaria física/mantenimiento (ej. 23, 72) y ninguno es de TI/BPO (43, 80, 81, 83),
    #    o el objeto trata sobre mantenimiento preventivo/correctivo físico sin términos explícitos de software/nube/conectividad:
    es_exclusion_fisica = any(excl in obj_norm for excl in EXCLUSIONES_EXPRESAS_TVEC)
    tiene_segmento_tvec = bool(segmentos_2d.intersection(SEGMENTOS_UNSPSC_TVEC))
    if clean_codes and not tiene_segmento_tvec and es_exclusion_fisica:
        return []
    if es_exclusion_fisica and not any(
        term in obj_norm
        for term in ("nube publica", "nube privada", "licencia de software", "licenciamiento", "internet dedicado", "firma electronica", "contact center")
    ):
        return []

    matched: list[dict[str, Any]] = []
    for amp in ACUERDOS_MARCO_TVEC:
        # Coincidencia por palabra completa o frase técnica en el objeto
        kw_hits = []
        if obj_norm:
            for kw in amp["keywords"]:
                # Exigir límite de palabra para evitar subcadenas accidentales
                pattern = r"\b" + re.escape(kw) + r"\b"
                if re.search(pattern, obj_norm):
                    kw_hits.append(kw)
        code_hits = sorted(clases_6d.intersection(set(amp["clases_unspsc"])))

        # Si hay códigos UNSPSC de otro dominio distinto a TI/BPO y solo hubo 1 palabra genérica, no activar falso positivo
        if clean_codes and not tiene_segmento_tvec and not code_hits and len(kw_hits) < 2:
            continue

        if kw_hits or code_hits:
            amp_copy = dict(amp)
            amp_copy["matched_keywords"] = kw_hits
            amp_copy["matched_unspsc_classes"] = code_hits
            db_id = amp.get("db_acuerdo_id", "")
            if db_id:
                q_str = " ".join(kw_hits[:2]) if kw_hits else (objeto[:60] if objeto else "")
                sample = search_tvec_catalog_items(q_str, acuerdo_id=db_id, limit=5)
                if not sample:
                    sample = search_tvec_catalog_items("", acuerdo_id=db_id, limit=5)
                amp_copy["sample_catalog_items"] = sample
            else:
                amp_copy["sample_catalog_items"] = []
            matched.append(amp_copy)

    # Priorizar acuerdos donde coincida tanto palabra clave como código UNSPSC
    matched.sort(
        key=lambda a: (len(a.get("matched_keywords", [])) > 0 and len(a.get("matched_unspsc_classes", [])) > 0, len(a.get("matched_keywords", []))),
        reverse=True,
    )
    return matched


def verify_tvec_coverage_report(objeto: str, codigos_unspsc: list[str]) -> dict[str, Any]:
    """Genera un dictamen estructurado de verificación contra los 6 documentos/catálogos de la TVEC
    cargados en el sistema, incluyendo la constancia del Decreto 310 de 2021 cuando NO aplica.
    """
    acuerdos = detect_tvec_agreement(objeto, codigos_unspsc)
    clean_codes = [normalize_unspsc_code(c) for c in (codigos_unspsc or []) if normalize_unspsc_code(c)]
    obj_norm = _strip_accents(objeto or "")
    motivo_no_aplica = ""
    if not acuerdos:
        if any(excl in obj_norm for excl in EXCLUSIONES_EXPRESAS_TVEC):
            motivo_no_aplica = (
                "El objeto corresponde a mantenimiento físico preventivo/correctivo o intervención técnica sobre maquinaria/equipos, "
                "actividad expresamente excluida de los Catálogos de la TVEC cargados (Software por Catálogo II, Nube Pública V, "
                "Nube Privada IV, Conectividad IV, Servicios de Confianza y BPO III)."
            )
        else:
            motivo_no_aplica = (
                "Consultados los 6 instrumentos vigentes cargados de la TVEC (89.717 ítems en catálogos Excel y 4 Guías Oficiales CCE), "
                "ni el objeto contractual ni los códigos UNSPSC (" + (", ".join(clean_codes) if clean_codes else "sin código") + ") "
                "se encuentran cubiertos por un Acuerdo Marco de Precios vigente."
            )
    return {
        "aplica_tvec": len(acuerdos) > 0,
        "acuerdos_coincidentes": acuerdos,
        "motivo_dictamen": motivo_no_aplica,
        "constancia_decreto_310": (
            "En cumplimiento del artículo 2.2.1.2.1.2.7 del Decreto 1082 de 2015 y el Decreto 310 de 2021, "
            "se verificó en la Tienda Virtual del Estado Colombiano (TVEC) la existencia de Acuerdos Marco de Precios "
            "u otros instrumentos de agregación de demanda vigentes, evidenciándose que el objeto contractual "
            "NO se encuentra cubierto por los catálogos vigentes."
            if not acuerdos
            else "Se identificó coincidencia temática o de clase UNSPSC con un instrumento de la TVEC; el estructurador debe verificar si las fichas técnicas del catálogo suplen integralmente la necesidad."
        ),
    }


def search_tvec_catalog_items(
    query: str,
    acuerdo_id: str | None = None,
    limit: int = 25,
) -> list[dict[str, Any]]:
    """Busca ítems reales en la base local `tvec_catalogos.db` (89.717 ítems extraídos de los Excel de TVEC)."""
    if not TVEC_CATALOGOS_DB.exists():
        return []
    safe_limit = int(limit) if isinstance(limit, (int, float)) else 25
    q_clean = (query or "").strip()
    conn = sqlite3.connect(str(TVEC_CATALOGOS_DB))
    conn.row_factory = sqlite3.Row
    try:
        if not q_clean:
            if acuerdo_id:
                cur = conn.execute(
                    "SELECT * FROM tvec_items WHERE acuerdo_id = ? LIMIT ?",
                    (acuerdo_id, safe_limit),
                )
            else:
                cur = conn.execute("SELECT * FROM tvec_items LIMIT ?", (safe_limit,))
            return [dict(r) for r in cur.fetchall()]

        # 1. Intentar búsqueda por código de catálogo o FTS5
        tokens = re.findall(r"[A-Za-z0-9ÁÉÍÓÚáéíóúÑñ_-]{2,}", q_clean)
        rows: list[dict[str, Any]] = []
        seen_ids: set[int] = set()

        # Coincidencia directa por código SKU / Servicio
        if acuerdo_id:
            cur = conn.execute(
                """
                SELECT * FROM tvec_items
                WHERE acuerdo_id = ?
                  AND (upper(codigo_catalogo) LIKE ? OR upper(nombre_servicio) LIKE ? OR upper(fabricante_nube) LIKE ?)
                LIMIT ?
                """,
                (acuerdo_id, f"%{q_clean.upper()}%", f"%{q_clean.upper()}%", f"%{q_clean.upper()}%", safe_limit),
            )
        else:
            cur = conn.execute(
                """
                SELECT * FROM tvec_items
                WHERE upper(codigo_catalogo) LIKE ? OR upper(nombre_servicio) LIKE ? OR upper(fabricante_nube) LIKE ?
                LIMIT ?
                """,
                (f"%{q_clean.upper()}%", f"%{q_clean.upper()}%", f"%{q_clean.upper()}%", safe_limit),
            )
        for r in cur.fetchall():
            d = dict(r)
            seen_ids.add(d["id"])
            rows.append(d)

        # 2. Complementar con FTS5 si faltan resultados
        if len(rows) < safe_limit and tokens:
            fts_terms = [re.sub(r"[^A-Za-z0-9ÁÉÍÓÚáéíóúÑñ]", "", t) for t in tokens if len(t) >= 3]
            fts_terms = [f'"{t}"*' for t in fts_terms if t][:5]
            if fts_terms:
                fts_query = " OR ".join(fts_terms)
                sql_fts = """
                    SELECT i.* FROM tvec_items_fts f
                    JOIN tvec_items i ON i.id = f.rowid
                    WHERE tvec_items_fts MATCH ?
                """
                params: list[Any] = [fts_query]
                if acuerdo_id:
                    sql_fts += " AND i.acuerdo_id = ?"
                    params.append(acuerdo_id)
                sql_fts += " LIMIT ?"
                params.append(safe_limit)
                try:
                    for r in conn.execute(sql_fts, params).fetchall():
                        d = dict(r)
                        if d["id"] not in seen_ids:
                            seen_ids.add(d["id"])
                            rows.append(d)
                            if len(rows) >= safe_limit:
                                break
                except Exception:
                    pass
        return rows[:safe_limit]
    finally:
        conn.close()


def _init_cache_db() -> None:
    """Inicializa la base SQLite de caché de SECOP II y TVEC si no existe."""
    SECOP_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(SECOP_CACHE_DB))
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS secop_contratos (
                id_contrato TEXT PRIMARY KEY,
                proceso_de_compra TEXT,
                nombre_entidad TEXT,
                nit_entidad TEXT,
                departamento TEXT,
                ciudad TEXT,
                modalidad_de_contratacion TEXT,
                justificacion_modalidad_de TEXT,
                tipo_de_contrato TEXT,
                objeto_del_contrato TEXT,
                valor_del_contrato REAL,
                codigo_unspsc TEXT,
                codigo_clase_6d TEXT,
                es_pyme TEXT,
                fecha_de_firma TEXT,
                urlproceso TEXT
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_secop_clase ON secop_contratos(codigo_clase_6d)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_secop_unspsc ON secop_contratos(codigo_unspsc)"
        )
        conn.commit()
    finally:
        conn.close()


def _soda_get(base_url: str, params: dict[str, str | int], timeout: int = 8) -> list[dict[str, Any]]:
    """Ejecuta una petición GET contra la API Socrata (SODA)."""
    query_string = urllib.parse.urlencode(params)
    full_url = f"{base_url}?{query_string}"
    req = urllib.request.Request(
        full_url,
        headers={
            "Accept": "application/json",
            "User-Agent": "research_project_ai/1.0 (Academic Research Colombia)",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return data if isinstance(data, list) else []


def _parse_float(val: Any) -> float:
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace("$", "").replace(" ", "")
    # Si viene con coma decimal o separadores
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return 0.0


def _extract_url(url_field: Any) -> str:
    if isinstance(url_field, dict):
        return str(url_field.get("url", ""))
    if isinstance(url_field, str):
        return url_field
    return ""


def _extract_year(fecha_str: str, fallback: str = "2024") -> str:
    """Extrae el año (4 dígitos) de una fecha ISO o string."""
    if not fecha_str:
        return fallback
    m = re.search(r"(202[0-9]|201[0-9])", str(fecha_str))
    return m.group(1) if m else fallback


# Tasas oficiales de IPC anual certificadas por el DANE para indexar contratos históricos a Valor Presente (2026)
IPC_DANE_ANUAL: dict[int, float] = {
    2021: 5.62,
    2022: 13.12,
    2023: 9.28,
    2024: 5.20,
    2025: 5.10,
    2026: 0.00,
}


def indexar_valor_ipc_dane(valor_nominal: float, anio_str: str, anio_presente: int = 2026) -> dict[str, Any]:
    """Indexa un valor histórico al valor presente (2026) aplicando el % de IPC anual certificado por el DANE.
    Retorna el valor indexado, el porcentaje acumulado aplicado y la etiqueta explicativa.
    """
    if valor_nominal <= 0:
        return {
            "valor_indexado_ipc": 0.0,
            "ipc_pct_num": 0.0,
            "ipc_porcentaje_str": "0,00% (Vigencia actual)",
        }
    m = re.search(r"(202[0-9]|201[0-9])", str(anio_str or ""))
    anio = int(m.group(1)) if m else 2025
    if anio >= anio_presente:
        return {
            "valor_indexado_ipc": float(valor_nominal),
            "ipc_pct_num": 0.0,
            "ipc_porcentaje_str": "0,00% (Vigencia 2026)",
        }

    factor = 1.0
    anios_aplicados: list[str] = []
    for y in range(max(anio, 2021), anio_presente):
        tasa = IPC_DANE_ANUAL.get(y, 5.10)
        factor *= (1.0 + tasa / 100.0)
        anios_aplicados.append(f"{y}: {tasa:.2f}%")

    pct_acum = (factor - 1.0) * 100.0
    val_idx = round(float(valor_nominal) * factor, 0)
    detalle = ", ".join(anios_aplicados)
    pct_fmt = f"+{pct_acum:.2f}%".replace(".", ",")
    return {
        "valor_indexado_ipc": val_idx,
        "ipc_pct_num": round(pct_acum, 2),
        "ipc_porcentaje_str": f"{pct_fmt} IPC DANE ({detalle})",
    }


def _score_object_similarity(objeto_contrato: str, keywords: list[str]) -> int:
    """Calcula cuántas palabras clave nucleares del objeto buscado aparecen en el objeto del contrato histórico."""
    if not objeto_contrato or not keywords:
        return 0
    obj_norm = _strip_accents(objeto_contrato)
    return sum(1 for kw in keywords if kw in obj_norm)


def _format_contract_row(r: dict[str, Any], origen: str = "SECOP II") -> dict[str, Any]:
    """Normaliza un registro de contrato con su objeto 100% completo, año explícito e indexación IPC DANE."""
    fecha = str(r.get("fecha_de_firma") or r.get("fecha_de_inicio_del_contrato") or r.get("fecha") or "")[:10]
    anio = str(r.get("a_o") or _extract_year(fecha, fallback="2025"))
    raw_code = str(
        r.get("codigo_unspsc")
        or r.get("codigo_de_categoria_principal")
        or r.get("codigo_principal_de_categoria")
        or ""
    )
    clean_code = normalize_unspsc_code(raw_code)
    valor = _parse_float(r.get("valor_del_contrato") or r.get("precio_base") or r.get("total"))
    ipc_info = indexar_valor_ipc_dane(valor, anio)
    objeto_completo = str(
        r.get("objeto_del_contrato")
        or r.get("justificacion")
        or r.get("descripcion_del_procedimiento")
        or r.get("descripcion_del_proceso")
        or ""
    ).strip()

    return {
        "id_contrato": str(
            r.get("id_contrato")
            or r.get("identificador_de_la_orden")
            or r.get("proceso_de_compra")
            or ""
        ),
        "proceso_de_compra": str(
            r.get("proceso_de_compra")
            or r.get("identificador_de_la_orden")
            or r.get("referencia_del_contrato")
            or ""
        ),
        "origen": origen,
        "anio": anio,
        "fecha_de_firma": fecha if fecha else anio,
        "nombre_entidad": str(r.get("nombre_entidad") or r.get("entidad") or "").strip(),
        "nit_entidad": str(r.get("nit_entidad") or ""),
        "ciudad": str(r.get("ciudad") or r.get("departamento") or ""),
        "modalidad_de_contratacion": str(
            r.get("modalidad_de_contratacion")
            or (f"TVEC — {r.get('acuerdo_marco', 'Acuerdo Marco')}" if origen == "TVEC" else "")
        ),
        "justificacion_modalidad_de": str(
            r.get("justificacion_modalidad_de")
            or r.get("acuerdo_marco")
            or ""
        ),
        "tipo_de_contrato": str(r.get("tipo_de_contrato") or ("Orden de Compra TVEC" if origen == "TVEC" else "")),
        "objeto_del_contrato": objeto_completo,
        "valor_del_contrato": valor,
        "ipc_pct_num": ipc_info["ipc_pct_num"],
        "ipc_porcentaje_str": ipc_info["ipc_porcentaje_str"],
        "valor_indexado_ipc": ipc_info["valor_indexado_ipc"],
        "codigo_unspsc": clean_code,
        "es_pyme": str(r.get("es_pyme") or "No"),
        "proveedor": str(r.get("proveedor_adjudicado") or r.get("proveedor") or ""),
        "urlproceso": _extract_url(r.get("urlproceso")),
    }


def _save_contracts_to_cache(rows: list[dict[str, Any]]) -> None:
    """Guarda contratos descargados de SECOP II en la caché SQLite local."""
    if not rows:
        return
    _init_cache_db()
    conn = sqlite3.connect(str(SECOP_CACHE_DB))
    try:
        for r in rows:
            fmt = _format_contract_row(r, origen="SECOP II")
            if not fmt["id_contrato"] or fmt["valor_del_contrato"] <= 0:
                continue
            clase_6d = fmt["codigo_unspsc"][:6] if len(fmt["codigo_unspsc"]) >= 6 else fmt["codigo_unspsc"]
            conn.execute(
                """
                INSERT OR REPLACE INTO secop_contratos (
                    id_contrato, proceso_de_compra, nombre_entidad, nit_entidad,
                    departamento, ciudad, modalidad_de_contratacion,
                    justificacion_modalidad_de, tipo_de_contrato, objeto_del_contrato,
                    valor_del_contrato, codigo_unspsc, codigo_clase_6d,
                    es_pyme, fecha_de_firma, urlproceso
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    fmt["id_contrato"],
                    fmt["proceso_de_compra"],
                    fmt["nombre_entidad"],
                    fmt["nit_entidad"],
                    "",
                    fmt["ciudad"],
                    fmt["modalidad_de_contratacion"],
                    fmt["justificacion_modalidad_de"],
                    fmt["tipo_de_contrato"],
                    fmt["objeto_del_contrato"],
                    fmt["valor_del_contrato"],
                    fmt["codigo_unspsc"],
                    clase_6d,
                    fmt["es_pyme"],
                    fmt["fecha_de_firma"],
                    fmt["urlproceso"],
                ),
            )
        conn.commit()
    finally:
        conn.close()


def _query_cache(
    clases_6d: list[str],
    entidad_usuario: str = "",
    keywords: list[str] | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Consulta la caché SQLite local como respaldo cuando no hay red."""
    if not SECOP_CACHE_DB.exists():
        return []
    safe_limit = int(limit) if isinstance(limit, (int, float)) else 50
    conn = sqlite3.connect(str(SECOP_CACHE_DB))
    conn.row_factory = sqlite3.Row
    try:
        rows: list[dict[str, Any]] = []
        seen: set[str] = set()
        familias_4d = sorted({c[:4] for c in clases_6d if len(c) >= 4})
        segmentos_2d = sorted({c[:2] for c in clases_6d if len(c) >= 2})

        if clases_6d:
            placeholders = ",".join("?" for _ in clases_6d)
            cur = conn.execute(
                f"""
                SELECT * FROM secop_contratos
                WHERE codigo_clase_6d IN ({placeholders}) AND valor_del_contrato > 0
                ORDER BY fecha_de_firma DESC
                LIMIT ?
                """,
                [*clases_6d, safe_limit],
            )
            for r in cur.fetchall():
                fmt = _format_contract_row(dict(r), origen="SECOP II")
                if fmt["id_contrato"] not in seen:
                    seen.add(fmt["id_contrato"])
                    rows.append(fmt)

        if entidad_usuario.strip() and (clases_6d or keywords):
            ent_upper = entidad_usuario.strip().upper()
            # Si es FORPO, permitir coincidencia exacta por NIT 860020227 o por nombre
            es_forpo = "FONDO ROTATORIO DE LA POLICIA" in ent_upper or "860020227" in ent_upper
            ent_where = "(nit_entidad = '860020227' OR upper(nombre_entidad) LIKE '%FONDO ROTATORIO DE LA POLICIA%')" if es_forpo else "upper(nombre_entidad) LIKE ?"
            ent_params: list[Any] = [] if es_forpo else [f"%{ent_upper}%"]

            if clases_6d:
                placeholders = ",".join("?" for _ in clases_6d)
                cur = conn.execute(
                    f"""
                    SELECT * FROM secop_contratos
                    WHERE {ent_where}
                      AND codigo_clase_6d IN ({placeholders})
                      AND valor_del_contrato > 0
                    ORDER BY fecha_de_firma DESC
                    LIMIT ?
                    """,
                    [*ent_params, *clases_6d, safe_limit],
                )
                for r in cur.fetchall():
                    fmt = _format_contract_row(dict(r), origen="SECOP II")
                    if fmt["id_contrato"] not in seen:
                        seen.add(fmt["id_contrato"])
                        rows.append(fmt)

            # Si aún no hay suficientes contratos en la misma Clase (6d), buscar en la misma Familia UNSPSC (4 dígitos) de la entidad
            if familias_4d:
                fam_clauses = " OR ".join("codigo_clase_6d LIKE ?" for _ in familias_4d)
                fam_params = [f"{f4}%" for f4 in familias_4d]
                cur = conn.execute(
                    f"""
                    SELECT * FROM secop_contratos
                    WHERE {ent_where}
                      AND ({fam_clauses})
                      AND valor_del_contrato > 0
                    ORDER BY fecha_de_firma DESC
                    LIMIT ?
                    """,
                    [*ent_params, *fam_params, safe_limit],
                )
                for r in cur.fetchall():
                    fmt = _format_contract_row(dict(r), origen="SECOP II")
                    if fmt["id_contrato"] not in seen:
                        seen.add(fmt["id_contrato"])
                        rows.append(fmt)

            # Buscar también por similitud del OBJETO en la propia entidad
            if keywords:
                for kw in keywords[:3]:
                    kw_q = f"%{kw.upper()}%"
                    cur = conn.execute(
                        f"""
                        SELECT * FROM secop_contratos
                        WHERE {ent_where}
                          AND upper(objeto_del_contrato) LIKE ?
                          AND valor_del_contrato > 0
                        ORDER BY fecha_de_firma DESC
                        LIMIT ?
                        """,
                        (*ent_params, kw_q, safe_limit),
                    )
                    for r in cur.fetchall():
                        fmt = _format_contract_row(dict(r), origen="SECOP II")
                        if fmt["id_contrato"] not in seen:
                            seen.add(fmt["id_contrato"])
                            rows.append(fmt)

        # Buscar siempre por las palabras clave del OBJETO en el resto de entidades para priorizar similitud semántica del objeto
        if keywords:
            for kw in keywords[:3]:
                kw_q = f"%{kw.upper()}%"
                cur = conn.execute(
                    """
                    SELECT * FROM secop_contratos
                    WHERE upper(objeto_del_contrato) LIKE ? AND valor_del_contrato > 0
                    ORDER BY fecha_de_firma DESC
                    LIMIT ?
                    """,
                    (kw_q, safe_limit),
                )
                for r in cur.fetchall():
                    fmt = _format_contract_row(dict(r), origen="SECOP II")
                    if fmt["id_contrato"] not in seen:
                        seen.add(fmt["id_contrato"])
                        rows.append(fmt)

        if keywords:
            rows.sort(
                key=lambda x: (_score_object_similarity(x.get("objeto_del_contrato", ""), keywords), x.get("fecha_de_firma", "")),
                reverse=True,
            )
        return rows
    finally:
        conn.close()


def fetch_secop_market_reference(
    codigos_unspsc: list[str],
    keyword_fallback: str = "",
    entidad_usuario: str = "",
    limit: int = 40,
) -> dict[str, Any]:
    """Consulta contratos históricos de los ÚLTIMOS 3 AÑOS en SECOP II (`jbjy-vk9h`)
    y Órdenes de Compra en la TVEC (`rgxm-mmea`), priorizando la similitud del OBJETO + Familia UNSPSC
    e indexando todos los valores al Valor Presente (2026) según el % IPC del DANE.
    """
    _init_cache_db()
    clean_codes = [normalize_unspsc_code(c) for c in codigos_unspsc if normalize_unspsc_code(c)]
    clases_6d = list({c[:6] for c in clean_codes if len(c) >= 6})
    keywords = extract_keywords_from_objeto(keyword_fallback, max_keywords=5)
    entidad_clean = (entidad_usuario or "").strip().upper().replace("'", "")

    fuente_datos = "API en vivo SECOP II + TVEC (datos.gov.co — Últimos 3 años, indexado con IPC DANE)"
    select_secop = (
        "id_contrato, proceso_de_compra, referencia_del_contrato, nombre_entidad, nit_entidad, "
        "departamento, ciudad, modalidad_de_contratacion, justificacion_modalidad_de, "
        "tipo_de_contrato, objeto_del_contrato, valor_del_contrato, codigo_de_categoria_principal, "
        "es_pyme, fecha_de_firma, urlproceso"
    )

    contratos_mi_entidad: list[dict[str, Any]] = []
    contratos_otras_entidades: list[dict[str, Any]] = []
    ordenes_tvec: list[dict[str, Any]] = []

    # -----------------------------------------------------------------------
    # 1. Consultar contratos de MI ENTIDAD en los últimos 3 años (SECOP II)
    # -----------------------------------------------------------------------
    es_forpo = "FONDO ROTATORIO DE LA POLICIA" in entidad_clean or "860020227" in entidad_clean
    if entidad_clean and len(entidad_clean) >= 4:
        if es_forpo:
            ent_clauses = ["(nit_entidad = '860020227' OR upper(nombre_entidad) like '%FONDO ROTATORIO DE LA POLICIA%')"]
        else:
            ent_clauses = [f"upper(nombre_entidad) like '%{entidad_clean}%'"]
        if clases_6d:
            familias_4d = sorted({c[:4] for c in clases_6d if len(c) >= 4})
            or_codes = " OR ".join(
                f"starts_with(codigo_de_categoria_principal, 'V1.{f4}')" for f4 in familias_4d[:4]
            )
            ent_clauses.append(f"({or_codes})")
        where_mi_ent = (
            " AND ".join(ent_clauses)
            + f" AND valor_del_contrato > 0 AND fecha_de_firma >= '{MIN_YEAR_3Y}-01-01'"
        )
        try:
            params_ent: dict[str, str | int] = {
                "$where": where_mi_ent,
                "$select": select_secop,
                "$order": "fecha_de_firma DESC",
                "$limit": 20,
            }
            if not clases_6d and keywords:
                params_ent["$q"] = keywords[0]
            raw_ent = _soda_get(URL_CONTRATOS, params=params_ent, timeout=3)
            if raw_ent:
                _save_contracts_to_cache(raw_ent)
                for r in raw_ent:
                    fmt_e = _format_contract_row(r, "SECOP II")
                    obj_u = fmt_e["objeto_del_contrato"].upper()
                    if ("CONTRATO DE COMISION" in obj_u or "CONTRATO DE COMISIÓN" in obj_u or "SOCIEDAD COMISIONISTA DE LA BOLSA" in obj_u) and "BOLSA" not in (keyword_fallback or "").upper():
                        continue
                    contratos_mi_entidad.append(fmt_e)
        except Exception as e:
            logger.info("Consulta rápida SECOP II (Mi Entidad) omitida por latencia: %s", e)

    # -----------------------------------------------------------------------
    # 2. Consultar contratos de OTRAS ENTIDADES (Similitud de Objeto + UNSPSC, últimos 3 años)
    # -----------------------------------------------------------------------
    if clases_6d or keywords:
        raw_otras: list[dict[str, Any]] = []
        if clases_6d:
            or_codes = " OR ".join(
                f"starts_with(codigo_de_categoria_principal, 'V1.{c6}')" for c6 in clases_6d[:4]
            )
            where_code_3y = (
                f"({or_codes}) AND valor_del_contrato > 0 "
                f"AND fecha_de_firma >= '{MIN_YEAR_3Y}-01-01'"
            )
            if keywords:
                try:
                    raw_otras = _soda_get(
                        URL_CONTRATOS,
                        params={
                            "$where": where_code_3y,
                            "$q": " ".join(keywords[:2]),
                            "$select": select_secop,
                            "$order": "fecha_de_firma DESC",
                            "$limit": limit,
                        },
                        timeout=4,
                    )
                except Exception as e:
                    logger.info("Aviso consulta SECOP II con $q: %s", e)

            if len(raw_otras) < 5:
                try:
                    extra_rows = _soda_get(
                        URL_CONTRATOS,
                        params={
                            "$where": where_code_3y,
                            "$select": select_secop,
                            "$order": "fecha_de_firma DESC",
                            "$limit": limit,
                        },
                        timeout=4,
                    )
                    seen_ids = {str(r.get("id_contrato", "")) for r in raw_otras}
                    for r in extra_rows:
                        if str(r.get("id_contrato", "")) not in seen_ids:
                            raw_otras.append(r)
                except Exception as e:
                    logger.warning("Fallo consulta SECOP II (%s). Usando caché local.", e)
                    fuente_datos = "Caché local SECOP II (secop_cache.db — indexado con IPC DANE)"

        if raw_otras:
            _save_contracts_to_cache(raw_otras)
            for r in raw_otras:
                fmt = _format_contract_row(r, "SECOP II")
                obj_u = fmt["objeto_del_contrato"].upper()
                if ("CONTRATO DE COMISION" in obj_u or "CONTRATO DE COMISIÓN" in obj_u or "SOCIEDAD COMISIONISTA DE LA BOLSA" in obj_u) and "BOLSA" not in (keyword_fallback or "").upper():
                    continue
                es_mi_ent = (
                    (es_forpo and ("860020227" in fmt.get("nit_entidad", "") or "FONDO ROTATORIO DE LA POLICIA" in fmt["nombre_entidad"].upper()))
                    or (entidad_clean and entidad_clean in fmt["nombre_entidad"].upper())
                )
                if es_mi_ent:
                    if fmt["id_contrato"] not in {x["id_contrato"] for x in contratos_mi_entidad}:
                        contratos_mi_entidad.append(fmt)
                else:
                    contratos_otras_entidades.append(fmt)

    # Complementar con caché local priorizando similitud de Objeto
    if not contratos_mi_entidad or len(contratos_otras_entidades) < 10:
        cached = _query_cache(clases_6d, entidad_usuario=entidad_clean, keywords=keywords, limit=limit)
        seen_mi = {x["id_contrato"] for x in contratos_mi_entidad}
        seen_ot = {x["id_contrato"] for x in contratos_otras_entidades}
        for fmt in cached:
            obj_u = fmt["objeto_del_contrato"].upper()
            if ("CONTRATO DE COMISION" in obj_u or "CONTRATO DE COMISIÓN" in obj_u or "SOCIEDAD COMISIONISTA DE LA BOLSA" in obj_u) and "BOLSA" not in (keyword_fallback or "").upper():
                continue
            es_mi_ent = (
                (es_forpo and ("860020227" in fmt.get("nit_entidad", "") or "FONDO ROTATORIO DE LA POLICIA" in fmt["nombre_entidad"].upper()))
                or (entidad_clean and entidad_clean in fmt["nombre_entidad"].upper())
            )
            if es_mi_ent:
                if fmt["id_contrato"] not in seen_mi:
                    seen_mi.add(fmt["id_contrato"])
                    contratos_mi_entidad.append(fmt)
            elif fmt["id_contrato"] not in seen_ot:
                seen_ot.add(fmt["id_contrato"])
                contratos_otras_entidades.append(fmt)

    # Ordenar por similitud con las palabras clave del Objeto primero
    if keywords:
        contratos_mi_entidad.sort(
            key=lambda x: (_score_object_similarity(x.get("objeto_del_contrato", ""), keywords), x.get("fecha_de_firma", "")),
            reverse=True,
        )
        contratos_otras_entidades.sort(
            key=lambda x: (_score_object_similarity(x.get("objeto_del_contrato", ""), keywords), x.get("fecha_de_firma", "")),
            reverse=True,
        )

    # -----------------------------------------------------------------------
    # 3. Consultar Órdenes de Compra en la TVEC (`rgxm-mmea.json`, últimos 3 años)
    # -----------------------------------------------------------------------
    if keywords:
        try:
            raw_tvec = _soda_get(
                URL_TVEC,
                params={
                    "$q": keywords[0],
                    "$limit": 25,
                },
                timeout=3,
            )
            for r in raw_tvec:
                fmt_t = _format_contract_row(r, origen="TVEC")
                anio_str = str(fmt_t.get("anio", ""))
                if fmt_t["valor_del_contrato"] > 0 and (not anio_str.isdigit() or int(anio_str) >= MIN_YEAR_3Y):
                    ordenes_tvec.append(fmt_t)
        except Exception as e:
            logger.info("Consulta opcional a API TVEC (rgxm-mmea) omitida: %s", e)

    # Consolidar muestra total para estadísticas generales de respaldo
    all_contracts = contratos_mi_entidad + contratos_otras_entidades
    if not all_contracts and ordenes_tvec:
        all_contracts = ordenes_tvec

    if not all_contracts:
        return {
            "total_contratos": 0,
            "fuente": fuente_datos,
            "contratos_mi_entidad": [],
            "contratos_otras_entidades": [],
            "ordenes_tvec": [],
        }

    valores = [float(c["valor_del_contrato"]) for c in all_contracts if float(c["valor_del_contrato"]) > 0]
    valores_idx = [
        float(c.get("valor_indexado_ipc") or c["valor_del_contrato"])
        for c in all_contracts
        if float(c["valor_del_contrato"]) > 0
    ]
    total = len(valores)
    modalidades_cnt = Counter(
        c.get("modalidad_de_contratacion", "No especificada") for c in all_contracts
    )
    modalidades_resumen = [
        {
            "modalidad": mod,
            "cantidad": cnt,
            "porcentaje": round((cnt / total) * 100, 1),
        }
        for mod, cnt in modalidades_cnt.most_common()
    ]
    pymes = sum(
        1 for c in all_contracts
        if str(c.get("es_pyme", "")).strip().lower() in ("si", "sí", "true", "1")
    )

    return {
        "total_contratos": total,
        "fuente": fuente_datos,
        "clases_consultadas": clases_6d,
        "keywords_usadas": keywords,
        "valor_min": min(valores_idx) if valores_idx else 0.0,
        "valor_mediana": statistics.median(valores_idx) if valores_idx else 0.0,
        "valor_promedio": statistics.mean(valores_idx) if valores_idx else 0.0,
        "valor_max": max(valores_idx) if valores_idx else 0.0,
        "valor_mediana_nominal": statistics.median(valores) if valores else 0.0,
        "valor_promedio_nominal": statistics.mean(valores) if valores else 0.0,
        "porcentaje_pyme": round((pymes / total) * 100, 1) if total else 0.0,
        "modalidades": modalidades_resumen,
        "contratos_mi_entidad": contratos_mi_entidad[:20],
        "contratos_otras_entidades": contratos_otras_entidades[:25],
        "ordenes_tvec": ordenes_tvec[:20],
        "muestra_contratos": all_contracts[:10],
    }


def format_secop_for_prompt(
    codigos_unspsc: list[str],
    objeto: str = "",
    presupuesto_estimado: float = 0.0,
    modalidad_seleccionada: str = "",
    entidad_usuario: str = "",
    referencias_seleccionadas: list[dict[str, Any]] | None = None,
) -> str:
    """Genera el bloque de Estudio del Sector (SECOP II + TVEC + Referencias indexadas con % IPC del DANE)
    para alimentar al Comité Evaluador.
    """
    lines: list[str] = []

    # 1. Verificar si aplica algún Acuerdo Marco vigente de la TVEC (solo contra los 6 instrumentos cargados)
    tvec_report = verify_tvec_coverage_report(objeto, codigos_unspsc)
    acuerdos_tvec = tvec_report["acuerdos_coincidentes"]
    if acuerdos_tvec:
        lines.append("VERIFICACIÓN DE ACUERDOS MARCO E INSTRUMENTOS EN LA TVEC (Tienda Virtual del Estado Colombiano):")
        for amp in acuerdos_tvec:
            lines.append(
                f"  - Instrumento detectado: «{amp['nombre']}» (Proceso: {amp['proceso_cce']} | "
                f"Estado: {amp.get('estado_vigencia', 'VIGENTE')} | "
                f"Vigencia órdenes: {amp.get('fecha_inicio', '')} a {amp['vigencia_ordenes']} | "
                f"Ejecución: {amp['vigencia_ejecucion']}). Reglas: {amp['reglas_clave']}"
            )
            db_id = amp.get("db_acuerdo_id", "")
            if db_id:
                kws = extract_keywords_from_objeto(objeto, max_keywords=3)
                q_str = " ".join(kws) if kws else ""
                items_cat = search_tvec_catalog_items(q_str, acuerdo_id=db_id, limit=5)
                if items_cat:
                    lines.append(f"    Ítems de referencia en el Catálogo Oficial Excel ({db_id}):")
                    for it in items_cat:
                        p_str = (
                            f"{it['moneda']} {it['precio_min']:,.2f} - {it['precio_max']:,.2f}"
                            if it["precio_max"] > 0
                            else "Según simulador"
                        )
                        lines.append(
                            f"      • [{it['codigo_catalogo']}] {it['nombre_servicio']} "
                            f"({it['fabricante_nube']} | Unidad: {it['unidad']} | Precio Techo ref: {p_str})"
                        )
        if "TVEC" not in modalidad_seleccionada.upper() and "ACUERDO MARCO" not in modalidad_seleccionada.upper():
            lines.append(
                f"  ⚠️ ALERTA NORMATIVA TVEC (Ley 1150 Art. 2 / Decreto 1082): El estructurador seleccionó la modalidad "
                f"«{modalidad_seleccionada}» por fuera de la TVEC a pesar de existir un Acuerdo Marco relacionado. "
                f"Debe exigírsele que justifique técnicamente por qué el catálogo de la TVEC no suple su necesidad, si está vencido para nuevas órdenes o si corresponde a una exclusión."
            )
    else:
        lines.append(
            "VERIFICACIÓN DE ACUERDOS MARCO EN LA TVEC (Decreto 310 de 2021 / Art. 2.2.1.2.1.2.7 Decreto 1082 de 2015):\n"
            f"  - Dictamen: {tvec_report['motivo_dictamen']}\n"
            f"  - Constancia: {tvec_report['constancia_decreto_310']}"
        )

    # 2. Si el usuario seleccionó manualmente contratos de referencia específicos (Fricción Epistémica activa)
    if referencias_seleccionadas:
        valores_ref_idx = [
            float(r.get("valor_indexado_ipc") or r.get("valor_del_contrato", 0))
            for r in referencias_seleccionadas
            if float(r.get("valor_del_contrato", 0)) > 0
        ]
        lines.append(
            f"\nCONTRATOS HISTÓRICOS DE REFERENCIA SELECCIONADOS POR EL ESTRUCTURADOR ({len(referencias_seleccionadas)} referencias indexadas al Valor Presente 2026 según IPC DANE):"
        )
        for r in referencias_seleccionadas:
            val_nom = float(r.get("valor_del_contrato", 0))
            ipc_info = indexar_valor_ipc_dane(val_nom, str(r.get("anio", "2025")))
            val_idx = float(r.get("valor_indexado_ipc") or ipc_info["valor_indexado_ipc"])
            ipc_lbl = str(r.get("ipc_porcentaje_str") or ipc_info["ipc_porcentaje_str"])
            lines.append(
                f"  * [{r.get('anio', 'S/F')} | {r.get('origen', 'SECOP II')}] Entidad: {r.get('nombre_entidad', '')} | "
                f"Valor Nominal: COP {val_nom:,.0f} | Indexación: {ipc_lbl} -> VALOR PRESENTE INDEXADO (2026): COP {val_idx:,.0f} | "
                f"Modalidad: {r.get('modalidad_de_contratacion', '')} | "
                f"UNSPSC: {r.get('codigo_unspsc', '')} | "
                f"Objeto completo: «{r.get('objeto_del_contrato', '')}»"
            )
        if valores_ref_idx and presupuesto_estimado > 0:
            prom_ref = statistics.mean(valores_ref_idx)
            med_ref = statistics.median(valores_ref_idx)
            diff_pct = ((presupuesto_estimado - med_ref) / med_ref) * 100 if med_ref > 0 else 0.0
            lines.append(
                f"- Contraste frente al Presupuesto Oficial Estimado por el usuario (COP {presupuesto_estimado:,.0f}) usando VALORES INDEXADOS CON IPC DANE: "
                f"Mediana indexada (2026) = COP {med_ref:,.0f} | Promedio indexado (2026) = COP {prom_ref:,.0f} "
                f"(Diferencia frente a la mediana indexada: {diff_pct:+.1f}%)."
            )
        return "\n".join(lines)

    # 3. Si el usuario aún no marcó referencias específicas, usar resumen de búsqueda de 3 años indexado con IPC DANE
    stats = fetch_secop_market_reference(
        codigos_unspsc,
        keyword_fallback=objeto,
        entidad_usuario=entidad_usuario,
        limit=30,
    )
    if not stats or stats.get("total_contratos", 0) == 0:
        lines.append("Sin contratos históricos de referencia disponibles en SECOP II para los códigos actuales.")
        return "\n".join(lines)

    mods_str = ", ".join(
        f"{m['modalidad']} ({m['porcentaje']}%)" for m in stats.get("modalidades", [])[:3]
    )
    mediana = stats["valor_mediana"]
    promedio = stats["valor_promedio"]

    lines.append(
        f"\nDATOS HISTÓRICOS DE SECOP II / TVEC INDEXADOS AL VALOR PRESENTE (IPC DANE — Muestra: {stats['total_contratos']} contratos):"
    )
    lines.append(
        f"- Contratos encontrados de la propia entidad ({entidad_usuario or 'No indicada'}): {len(stats.get('contratos_mi_entidad', []))}"
    )
    lines.append(
        f"- Rango de valores INDEXADOS A 2026 (con % IPC DANE): Mínimo COP {stats['valor_min']:,.0f} | Mediana Indexada COP {mediana:,.0f} | Promedio Indexado COP {promedio:,.0f} | Máximo COP {stats['valor_max']:,.0f}"
    )
    lines.append(f"- Modalidades más usadas en los últimos 3 años: {mods_str}")

    for c in stats.get("muestra_contratos", [])[:3]:
        val_nom = float(c.get("valor_del_contrato", 0))
        val_idx = float(c.get("valor_indexado_ipc") or val_nom)
        ipc_lbl = c.get("ipc_porcentaje_str", "0,00%")
        lines.append(
            f"  * [{c.get('anio', 'S/F')}] {c.get('nombre_entidad', 'Entidad')}: "
            f"Nominal COP {val_nom:,.0f} ({ipc_lbl}) -> Indexado 2026: COP {val_idx:,.0f} | "
            f"Modalidad: {c.get('modalidad_de_contratacion', '')} | "
            f"Objeto: «{c.get('objeto_del_contrato', '')}»"
        )
    return "\n".join(lines)


def load_secop_70_tests() -> list[dict[str, Any]]:
    """Carga el banco local de 70 procesos reales de prueba extraídos de SECOP II."""
    if not SECOP_TESTS_JSON.exists():
        return []
    try:
        return json.loads(SECOP_TESTS_JSON.read_text(encoding="utf-8"))
    except Exception as e:
        logger.error("Error leyendo banco de 70 pruebas SECOP II: %s", e)
        return []


def get_secop_entities_catalog() -> list[dict[str, str]]:
    """Retorna el catálogo curado de entidades estatales disponibles en la caché local y el banco de pruebas,
    con FONDO ROTATORIO DE LA POLICIA NACIONAL (NIT 860020227) en primer lugar.
    """
    entities: dict[str, dict[str, str]] = {
        "FONDO ROTATORIO DE LA POLICIA NACIONAL": {
            "nombre_entidad": "FONDO ROTATORIO DE LA POLICIA NACIONAL",
            "nit_entidad": "860020227",
        }
    }
    if SECOP_CACHE_DB.exists():
        conn = sqlite3.connect(str(SECOP_CACHE_DB))
        try:
            cur = conn.execute(
                """
                SELECT DISTINCT nombre_entidad, nit_entidad, COUNT(*) as n
                FROM secop_contratos
                WHERE nombre_entidad IS NOT NULL AND trim(nombre_entidad) != ''
                GROUP BY nombre_entidad, nit_entidad
                ORDER BY n DESC
                LIMIT 120
                """
            )
            for name, nit, _ in cur.fetchall():
                clean_name = str(name).strip().rstrip("* /")
                if not clean_name:
                    continue
                if "FONDO ROTATORIO DE LA POLICIA" in clean_name.upper():
                    continue
                key = clean_name.upper()
                if key not in entities:
                    entities[key] = {
                        "nombre_entidad": clean_name,
                        "nit_entidad": str(nit or "").strip(),
                    }
        except Exception:
            pass
        finally:
            conn.close()

    for c in load_secop_70_tests():
        clean_name = str(c.get("nombre_entidad", "")).strip().rstrip("* /")
        if not clean_name or "FONDO ROTATORIO DE LA POLICIA" in clean_name.upper():
            continue
        key = clean_name.upper()
        if key not in entities:
            entities[key] = {
                "nombre_entidad": clean_name,
                "nit_entidad": str(c.get("nit_entidad", "")).strip(),
            }
    return list(entities.values())


def search_secop_entities_live(query: str, limit: int = 15) -> list[dict[str, str]]:
    """Busca entidades estatales en SECOP II (primero en catálogo local y luego en vivo en Socrata)."""
    q = (query or "").strip()
    local_cat = get_secop_entities_catalog()
    if not q:
        return local_cat[:limit]
    q_norm = _strip_accents(q)
    matched: list[dict[str, str]] = []
    seen: set[str] = set()
    for ent in local_cat:
        if q_norm in _strip_accents(ent["nombre_entidad"]) or q_norm in ent.get("nit_entidad", ""):
            matched.append(ent)
            seen.add(ent["nombre_entidad"].upper())

    if len(matched) < 5 and len(q) >= 3:
        q_safe = q.upper().replace("'", "")
        try:
            rows = _soda_get(
                URL_CONTRATOS,
                params={
                    "$select": "nombre_entidad, nit_entidad, count(*) as total",
                    "$where": f"upper(nombre_entidad) like '%{q_safe}%' OR nit_entidad like '%{q_safe}%'",
                    "$group": "nombre_entidad, nit_entidad",
                    "$order": "total DESC",
                    "$limit": limit,
                },
                timeout=3,
            )
            for r in rows:
                name = str(r.get("nombre_entidad", "")).strip().rstrip("* /")
                nit = str(r.get("nit_entidad", "")).strip()
                if name and name.upper() not in seen:
                    seen.add(name.upper())
                    matched.append({"nombre_entidad": name, "nit_entidad": nit})
        except Exception as e:
            logger.info("Búsqueda en vivo de entidad omitida: %s", e)

    return matched[:limit]
