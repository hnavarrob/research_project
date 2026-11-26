"""Módulo de consulta SQL para el Clasificador UNSPSC V.14 (Colombia Compra Eficiente).

Consulta `data/unspsc/unspsc.db` para:
  - Filtrar por los Grupos oficiales de Colombia Compra Eficiente ([A] a [G]).
  - Buscar códigos por palabra clave (multi-término, insensible a tildes/mayúsculas)
    o por código numérico de Segmento, Familia, Clase (XXXXXX00) o Producto (XXXXXXXX).
  - Formatear la jerarquía completa (Segmento -> Familia -> Clase -> Producto) para la UI
    y para el Comité Evaluador.
"""

from __future__ import annotations

import sqlite3
import unicodedata
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
UNSPSC_DB_PATH = PROJECT_ROOT / "data" / "unspsc" / "unspsc.db"

# Grupos oficiales del Clasificador de Bienes y Servicios de Colombia Compra Eficiente (Guía G-CBS-02, pág. 3)
GRUPOS_CCE: dict[str, tuple[int, int] | None] = {
    "Todos los grupos": None,
    "[A] Materia Prima (Segmentos 10 a 15)": (10, 15),
    "[B] Equipo Industrial (Segmentos 20 a 27)": (20, 27),
    "[C] Componentes y Suministros (Segmentos 30 a 41)": (30, 41),
    "[E] Productos de Uso Final (Segmentos 42 a 60)": (42, 60),
    "[F] Servicios (Segmentos 70 a 94)": (70, 94),
    "[G] Terrenos, Edificios, Estructuras y Vías (Segmento 95)": (95, 95),
}


def get_grupo_cce(codigo_segmento: str) -> str:
    """Retorna el Grupo oficial de Colombia Compra Eficiente según los 2 dígitos del Segmento."""
    try:
        seg = int(str(codigo_segmento).strip()[:2])
        if 10 <= seg <= 15:
            return "[A] Materia Prima"
        if 20 <= seg <= 27:
            return "[B] Equipo Industrial"
        if 30 <= seg <= 41:
            return "[C] Componentes y Suministros"
        if 42 <= seg <= 60:
            return "[E] Productos de Uso Final"
        if 70 <= seg <= 94:
            return "[F] Servicios"
        if seg == 95:
            return "[G] Terrenos y Edificios"
    except ValueError:
        pass
    return "General"


def _strip_accents(text: str) -> str:
    """Elimina tildes para búsqueda flexible en español."""
    if not text:
        return ""
    return "".join(
        ch for ch in unicodedata.normalize("NFD", text.lower())
        if unicodedata.category(ch) != "Mn"
    )


def normalize_unspsc_code(raw_code: str) -> str:
    """Limpia prefijos como 'V1.' y deja únicamente los dígitos del código UNSPSC."""
    if not raw_code:
        return ""
    s = str(raw_code).strip().upper()
    if s.startswith("V1."):
        s = s[3:]
    s = s.split()[0].split("-")[0].split("—")[0]
    return "".join(ch for ch in s if ch.isdigit())


def get_unspsc_by_code(raw_code: str) -> dict[str, Any] | None:
    """Busca un código UNSPSC exacto (nivel Producto 8 dígitos o nivel Clase 6/8 dígitos)."""
    code = normalize_unspsc_code(raw_code)
    if not code or not UNSPSC_DB_PATH.exists():
        return None

    conn = sqlite3.connect(str(UNSPSC_DB_PATH))
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()

        # 1. Si tiene 6 dígitos, o 8 dígitos terminados en '00', buscar primero en Clases (Nivel 3)
        if len(code) == 6 or (len(code) == 8 and code.endswith("00")):
            clase_6d = code[:6]
            cur.execute(
                """
                SELECT
                    codigo_clase_8d AS codigo,
                    'Clase (Nivel 3)' AS nivel,
                    nombre_clase AS nombre,
                    codigo_clase,
                    nombre_clase,
                    codigo_familia,
                    nombre_familia,
                    codigo_segmento,
                    nombre_segmento,
                    tipo_bien_servicio
                FROM unspsc_clases
                WHERE codigo_clase = ?
                """,
                (clase_6d,),
            )
            row = cur.fetchone()
            if row:
                d = dict(row)
                d["grupo_cce"] = get_grupo_cce(d["codigo_segmento"])
                return d

        # 2. Buscar en nivel Producto (8 dígitos)
        if len(code) == 8:
            cur.execute(
                """
                SELECT
                    codigo_producto AS codigo,
                    'Producto (Nivel 4)' AS nivel,
                    nombre_producto AS nombre,
                    codigo_clase,
                    nombre_clase,
                    codigo_familia,
                    nombre_familia,
                    codigo_segmento,
                    nombre_segmento,
                    tipo_bien_servicio
                FROM unspsc_catalogo
                WHERE codigo_producto = ?
                """,
                (code,),
            )
            row = cur.fetchone()
            if row:
                d = dict(row)
                d["grupo_cce"] = get_grupo_cce(d["codigo_segmento"])
                return d

        return None
    finally:
        conn.close()


def search_unspsc(
    query: str,
    limit: int = 30,
    nivel: str = "todos",
    grupo_label: str = "Todos los grupos",
) -> list[dict[str, Any]]:
    """Busca códigos UNSPSC por palabra clave o por código numérico, filtrando opcionalmente por Grupo CCE."""
    q = (query or "").strip()
    if not q or not UNSPSC_DB_PATH.exists():
        return []

    seg_range = GRUPOS_CCE.get(grupo_label)
    seg_filter_sql = ""
    seg_params: list[Any] = []
    if seg_range is not None:
        seg_filter_sql = " AND CAST(codigo_segmento AS INTEGER) BETWEEN ? AND ? "
        seg_params = [seg_range[0], seg_range[1]]

    conn = sqlite3.connect(str(UNSPSC_DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.create_function("norm", 1, _strip_accents)
    try:
        cur = conn.cursor()
        digits = normalize_unspsc_code(q)

        # Caso 1: Búsqueda por código numérico (ej. 43231600, 8111, V1.81111800)
        if digits and len(digits) >= 2 and (digits == q or q.upper().startswith("V1.")):
            # Si el usuario buscó un código de 8 dígitos terminado en 00 (ej. 43231600),
            # usar el prefijo de 6 dígitos (432316) para encontrar tanto la Clase como sus Productos
            prefix = digits[:6] if (len(digits) == 8 and digits.endswith("00")) else digits
            results: list[dict[str, Any]] = []
            if nivel in ("todos", "clase"):
                cur.execute(
                    f"""
                    SELECT
                        codigo_clase_8d AS codigo,
                        'Clase (Nivel 3)' AS nivel,
                        nombre_clase AS nombre,
                        codigo_clase,
                        nombre_clase,
                        codigo_familia,
                        nombre_familia,
                        codigo_segmento,
                        nombre_segmento,
                        tipo_bien_servicio
                    FROM unspsc_clases
                    WHERE (codigo_clase_8d LIKE ? OR codigo_clase LIKE ?)
                    {seg_filter_sql}
                    ORDER BY codigo_clase_8d
                    LIMIT ?
                    """,
                    [f"{prefix}%", f"{prefix}%", *seg_params, limit],
                )
                for r in cur.fetchall():
                    d = dict(r)
                    d["grupo_cce"] = get_grupo_cce(d["codigo_segmento"])
                    results.append(d)

            if nivel in ("todos", "producto") and len(results) < limit:
                rem = limit - len(results)
                cur.execute(
                    f"""
                    SELECT
                        codigo_producto AS codigo,
                        'Producto (Nivel 4)' AS nivel,
                        nombre_producto AS nombre,
                        codigo_clase,
                        nombre_clase,
                        codigo_familia,
                        nombre_familia,
                        codigo_segmento,
                        nombre_segmento,
                        tipo_bien_servicio
                    FROM unspsc_catalogo
                    WHERE (codigo_producto LIKE ? OR codigo_clase_8d LIKE ?)
                    {seg_filter_sql}
                    ORDER BY codigo_producto
                    LIMIT ?
                    """,
                    [f"{prefix}%", f"{prefix}%", *seg_params, rem],
                )
                for r in cur.fetchall():
                    d = dict(r)
                    d["grupo_cce"] = get_grupo_cce(d["codigo_segmento"])
                    results.append(d)
            return results

        # Caso 2: Búsqueda multi-palabra insensible a tildes
        tokens = [t for t in _strip_accents(q).split() if len(t) >= 2]
        if not tokens:
            return []

        results = []
        if nivel in ("todos", "clase"):
            where_clauses = [
                "norm(nombre_clase || ' ' || nombre_familia || ' ' || nombre_segmento) LIKE ?"
                for _ in tokens
            ]
            params = [f"%{t}%" for t in tokens] + seg_params + [limit]
            sql = f"""
                SELECT
                    codigo_clase_8d AS codigo,
                    'Clase (Nivel 3)' AS nivel,
                    nombre_clase AS nombre,
                    codigo_clase,
                    nombre_clase,
                    codigo_familia,
                    nombre_familia,
                    codigo_segmento,
                    nombre_segmento,
                    tipo_bien_servicio
                FROM unspsc_clases
                WHERE {" AND ".join(where_clauses)}
                {seg_filter_sql}
                ORDER BY codigo_clase_8d
                LIMIT ?
            """
            cur.execute(sql, params)
            for r in cur.fetchall():
                d = dict(r)
                d["grupo_cce"] = get_grupo_cce(d["codigo_segmento"])
                results.append(d)

        if nivel in ("todos", "producto") and len(results) < limit:
            rem = limit - len(results)
            where_clauses = [
                "norm(nombre_producto || ' ' || nombre_clase || ' ' || nombre_familia) LIKE ?"
                for _ in tokens
            ]
            params = [f"%{t}%" for t in tokens] + seg_params + [rem]
            sql = f"""
                SELECT
                    codigo_producto AS codigo,
                    'Producto (Nivel 4)' AS nivel,
                    nombre_producto AS nombre,
                    codigo_clase,
                    nombre_clase,
                    codigo_familia,
                    nombre_familia,
                    codigo_segmento,
                    nombre_segmento,
                    tipo_bien_servicio
                FROM unspsc_catalogo
                WHERE {" AND ".join(where_clauses)}
                {seg_filter_sql}
                ORDER BY codigo_producto
                LIMIT ?
            """
            cur.execute(sql, params)
            for r in cur.fetchall():
                d = dict(r)
                d["grupo_cce"] = get_grupo_cce(d["codigo_segmento"])
                results.append(d)

        return results
    finally:
        conn.close()


def format_unspsc_option(item: dict[str, Any]) -> str:
    """Formatea un registro UNSPSC para mostrarlo en selectores."""
    return f"[{item['codigo']}] {item['nombre']} ({item['nivel']})"


def format_unspsc_for_prompt(codes: list[str]) -> str:
    """Genera un bloque descriptivo de los códigos UNSPSC seleccionados para los prompts del Comité."""
    if not codes:
        return (
            "⚠️ NINGÚN CÓDIGO UNSPSC REGISTRADO POR EL ESTRUCTURADOR "
            "(Incumple obligación del Plan Anual de Adquisiciones y Guía G-CBS-02 de CCE)."
        )

    lines: list[str] = []
    tipos_detectados: set[str] = set()
    for raw in codes:
        info = get_unspsc_by_code(raw)
        if info:
            tipos_detectados.add(info["tipo_bien_servicio"])
            lines.append(
                f"- Código {info['codigo']} ({info['nivel']} — Grupo {info['grupo_cce']}): "
                f"«{info['nombre']}» | Jerarquía: "
                f"Segmento [{info['codigo_segmento']}000000] {info['nombre_segmento']} > "
                f"Familia [{info['codigo_familia']}0000] {info['nombre_familia']} > "
                f"Clase [{info['codigo_clase']}00] {info['nombre_clase']}"
            )
        else:
            lines.append(
                f"- Código '{raw}': ❌ NO EXISTE en el Clasificador UNSPSC V.14 oficial de Colombia Compra Eficiente."
            )

    if len(tipos_detectados) > 1:
        lines.append(
            "Nota técnica UNSPSC: El proceso combina de forma válida códigos de Servicios (mantenimiento principal) "
            "y de Bienes (suministro complementario de repuestos/accesorios bajo demanda), conforme a la Guía G-CBS-02 de CCE."
        )
    return "\n".join(lines)
