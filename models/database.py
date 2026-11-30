"""
Capa de datos: esquema SQLite y funciones CRUD.

Tablas: usuarios, estudiantes, desempeno, recursos, recomendaciones.
Todas las consultas usan parámetros para prevenir inyección SQL.
Los estudiantes se identifican únicamente por código anonimizado (Ley 29733 / 27337).
"""

import sqlite3
import os
from datetime import datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT    UNIQUE NOT NULL,
    password_hash   TEXT    NOT NULL,
    rol             TEXT    NOT NULL CHECK(rol IN ('docente', 'estudiante')),
    estudiante_id   INTEGER,
    FOREIGN KEY (estudiante_id) REFERENCES estudiantes(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS estudiantes (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo                  TEXT    UNIQUE NOT NULL,
    grado                   TEXT    NOT NULL DEFAULT '6',
    seccion                 TEXT    DEFAULT 'A',
    ritmo_aprendizaje       TEXT    CHECK(ritmo_aprendizaje IN ('lento', 'moderado', 'rapido')),
    necesidades_aprendizaje TEXT    DEFAULT ''
);

CREATE TABLE IF NOT EXISTS desempeno (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    estudiante_id       INTEGER NOT NULL,
    area_curricular     TEXT    NOT NULL,
    nivel_logro         TEXT    NOT NULL CHECK(nivel_logro IN ('AD', 'A', 'B', 'C')),
    fecha_actualizacion TEXT,
    FOREIGN KEY (estudiante_id) REFERENCES estudiantes(id) ON DELETE CASCADE,
    UNIQUE(estudiante_id, area_curricular)
);

CREATE TABLE IF NOT EXISTS recursos (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    titulo            TEXT    NOT NULL,
    url               TEXT    NOT NULL,
    area_curricular   TEXT    NOT NULL,
    grado             TEXT    NOT NULL DEFAULT '6',
    competencia       TEXT    NOT NULL,
    tema              TEXT    NOT NULL,
    formato           TEXT    NOT NULL CHECK(formato IN ('video', 'juego interactivo', 'ficha', 'lectura')),
    nivel_dificultad  TEXT    NOT NULL CHECK(nivel_dificultad IN ('basico', 'intermedio', 'avanzado')),
    activo            INTEGER DEFAULT 1,
    fecha_creacion    TEXT
);

CREATE TABLE IF NOT EXISTS recomendaciones (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    estudiante_id           INTEGER NOT NULL,
    recurso_id              INTEGER NOT NULL,
    fecha_creacion          TEXT    NOT NULL,
    estado                  TEXT    NOT NULL DEFAULT 'asignado'
                            CHECK(estado IN ('asignado', 'completado')),
    valoracion_docente      INTEGER CHECK(valoracion_docente BETWEEN 1 AND 5),
    valoracion_estudiante   INTEGER CHECK(valoracion_estudiante BETWEEN 1 AND 5),
    puntaje_combinado       REAL,
    explicacion             TEXT,
    fecha_completado        TEXT,
    asignado_por            TEXT    DEFAULT 'sistema',
    FOREIGN KEY (estudiante_id) REFERENCES estudiantes(id) ON DELETE CASCADE,
    FOREIGN KEY (recurso_id)    REFERENCES recursos(id)    ON DELETE CASCADE
);
"""

# ---------------------------------------------------------------------------
# Conexión
# ---------------------------------------------------------------------------

_default_db_path = None


def set_default_db_path(path: str):
    """Permite que app.py configure la ruta de la BD al arrancar."""
    global _default_db_path
    _default_db_path = path


def get_default_db_path() -> str:
    if _default_db_path:
        return _default_db_path
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'database.db')


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or get_default_db_path(), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn


def init_db(db_path: str | None = None):
    conn = get_connection(db_path)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Usuarios
# ---------------------------------------------------------------------------

def get_user_by_id(db: sqlite3.Connection, user_id: int) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM usuarios WHERE id = ?", (user_id,)).fetchone()


def get_user_by_username(db: sqlite3.Connection, username: str) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM usuarios WHERE username = ?", (username,)).fetchone()


def create_user(db: sqlite3.Connection, username: str, password_hash: str,
                rol: str, estudiante_id: int | None = None) -> int:
    cur = db.execute(
        "INSERT INTO usuarios (username, password_hash, rol, estudiante_id) VALUES (?, ?, ?, ?)",
        (username, password_hash, rol, estudiante_id),
    )
    db.commit()
    return cur.lastrowid


# ---------------------------------------------------------------------------
# Estudiantes (anonimizados)
# ---------------------------------------------------------------------------

def get_all_estudiantes(db: sqlite3.Connection) -> list[sqlite3.Row]:
    return db.execute(
        "SELECT * FROM estudiantes ORDER BY codigo"
    ).fetchall()


def get_estudiante_by_id(db: sqlite3.Connection, est_id: int) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM estudiantes WHERE id = ?", (est_id,)).fetchone()


def get_estudiante_by_codigo(db: sqlite3.Connection, codigo: str) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM estudiantes WHERE codigo = ?", (codigo,)).fetchone()


def create_estudiante(db: sqlite3.Connection, codigo: str, grado: str = '6',
                      seccion: str = 'A', ritmo: str = 'moderado',
                      necesidades: str = '') -> int:
    cur = db.execute(
        "INSERT INTO estudiantes (codigo, grado, seccion, ritmo_aprendizaje, necesidades_aprendizaje) "
        "VALUES (?, ?, ?, ?, ?)",
        (codigo, grado, seccion, ritmo, necesidades),
    )
    db.commit()
    return cur.lastrowid


def update_estudiante(db: sqlite3.Connection, est_id: int, **kwargs):
    allowed = {'ritmo_aprendizaje', 'necesidades_aprendizaje', 'seccion'}
    fields = {k: v for k, v in kwargs.items() if k in allowed}
    if not fields:
        return
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [est_id]
    db.execute(f"UPDATE estudiantes SET {set_clause} WHERE id = ?", values)
    db.commit()


def delete_estudiante(db: sqlite3.Connection, est_id: int):
    db.execute("DELETE FROM estudiantes WHERE id = ?", (est_id,))
    db.commit()


# ---------------------------------------------------------------------------
# Desempeño académico
# ---------------------------------------------------------------------------

def get_desempeno(db: sqlite3.Connection, estudiante_id: int) -> list[sqlite3.Row]:
    return db.execute(
        "SELECT * FROM desempeno WHERE estudiante_id = ? ORDER BY area_curricular",
        (estudiante_id,),
    ).fetchall()


def get_desempeno_area(db: sqlite3.Connection, estudiante_id: int,
                       area: str) -> sqlite3.Row | None:
    return db.execute(
        "SELECT * FROM desempeno WHERE estudiante_id = ? AND area_curricular = ?",
        (estudiante_id, area),
    ).fetchone()


def set_desempeno(db: sqlite3.Connection, estudiante_id: int,
                  area: str, nivel_logro: str):
    ahora = datetime.now().isoformat()
    db.execute(
        """INSERT INTO desempeno (estudiante_id, area_curricular, nivel_logro, fecha_actualizacion)
           VALUES (?, ?, ?, ?)
           ON CONFLICT(estudiante_id, area_curricular)
           DO UPDATE SET nivel_logro = excluded.nivel_logro,
                         fecha_actualizacion = excluded.fecha_actualizacion""",
        (estudiante_id, area, nivel_logro, ahora),
    )
    db.commit()


# ---------------------------------------------------------------------------
# Recursos educativos
# ---------------------------------------------------------------------------

def get_all_recursos(db: sqlite3.Connection, filters: dict | None = None) -> list[sqlite3.Row]:
    query = "SELECT * FROM recursos WHERE activo = 1"
    params: list = []
    if filters:
        if filters.get('area_curricular'):
            query += " AND area_curricular = ?"
            params.append(filters['area_curricular'])
        if filters.get('formato'):
            query += " AND formato = ?"
            params.append(filters['formato'])
        if filters.get('nivel_dificultad'):
            query += " AND nivel_dificultad = ?"
            params.append(filters['nivel_dificultad'])
    query += " ORDER BY area_curricular, titulo"
    return db.execute(query, params).fetchall()


def get_recurso_by_id(db: sqlite3.Connection, recurso_id: int) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM recursos WHERE id = ?", (recurso_id,)).fetchone()


def create_recurso(db: sqlite3.Connection, titulo: str, url: str,
                   area_curricular: str, competencia: str, tema: str,
                   formato: str, nivel_dificultad: str,
                   grado: str = '6') -> int:
    cur = db.execute(
        """INSERT INTO recursos
           (titulo, url, area_curricular, grado, competencia, tema, formato,
            nivel_dificultad, fecha_creacion)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (titulo, url, area_curricular, grado, competencia, tema, formato,
         nivel_dificultad, datetime.now().isoformat()),
    )
    db.commit()
    return cur.lastrowid


def update_recurso(db: sqlite3.Connection, recurso_id: int, **kwargs):
    allowed = {'titulo', 'url', 'area_curricular', 'grado', 'competencia',
               'tema', 'formato', 'nivel_dificultad', 'activo'}
    fields = {k: v for k, v in kwargs.items() if k in allowed}
    if not fields:
        return
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [recurso_id]
    db.execute(f"UPDATE recursos SET {set_clause} WHERE id = ?", values)
    db.commit()


def delete_recurso(db: sqlite3.Connection, recurso_id: int):
    db.execute("UPDATE recursos SET activo = 0 WHERE id = ?", (recurso_id,))
    db.commit()


# ---------------------------------------------------------------------------
# Recomendaciones e interacciones
# ---------------------------------------------------------------------------

def create_recomendacion(db: sqlite3.Connection, estudiante_id: int,
                         recurso_id: int, explicacion: str = '',
                         asignado_por: str = 'sistema') -> int:
    cur = db.execute(
        """INSERT INTO recomendaciones
           (estudiante_id, recurso_id, fecha_creacion, estado, explicacion, asignado_por)
           VALUES (?, ?, ?, 'asignado', ?, ?)""",
        (estudiante_id, recurso_id, datetime.now().isoformat(), explicacion, asignado_por),
    )
    db.commit()
    return cur.lastrowid


def get_recomendaciones_estudiante(db: sqlite3.Connection, estudiante_id: int,
                                   estado: str | None = None) -> list[sqlite3.Row]:
    query = """SELECT r.*, rec.titulo, rec.url, rec.area_curricular, rec.competencia,
                      rec.tema, rec.formato, rec.nivel_dificultad
               FROM recomendaciones r
               JOIN recursos rec ON r.recurso_id = rec.id
               WHERE r.estudiante_id = ?"""
    params: list = [estudiante_id]
    if estado:
        query += " AND r.estado = ?"
        params.append(estado)
    query += " ORDER BY r.fecha_creacion DESC"
    return db.execute(query, params).fetchall()


def get_recomendacion_by_id(db: sqlite3.Connection, recom_id: int) -> sqlite3.Row | None:
    return db.execute(
        """SELECT r.*, rec.titulo, rec.url, rec.area_curricular, rec.competencia,
                  rec.tema, rec.formato, rec.nivel_dificultad
           FROM recomendaciones r
           JOIN recursos rec ON r.recurso_id = rec.id
           WHERE r.id = ?""",
        (recom_id,),
    ).fetchone()


def update_valoracion_docente(db: sqlite3.Connection, recom_id: int, valoracion: int):
    db.execute(
        "UPDATE recomendaciones SET valoracion_docente = ? WHERE id = ?",
        (valoracion, recom_id),
    )
    db.commit()
    _recalcular_puntaje(db, recom_id)


def update_valoracion_estudiante(db: sqlite3.Connection, recom_id: int, valoracion: int):
    db.execute(
        "UPDATE recomendaciones SET valoracion_estudiante = ? WHERE id = ?",
        (valoracion, recom_id),
    )
    db.commit()
    _recalcular_puntaje(db, recom_id)


def marcar_completado(db: sqlite3.Connection, recom_id: int):
    db.execute(
        "UPDATE recomendaciones SET estado = 'completado', fecha_completado = ? WHERE id = ?",
        (datetime.now().isoformat(), recom_id),
    )
    db.commit()


def _recalcular_puntaje(db: sqlite3.Connection, recom_id: int):
    """Puntaje combinado: 0.6 * docente + 0.4 * estudiante."""
    row = db.execute(
        "SELECT valoracion_docente, valoracion_estudiante FROM recomendaciones WHERE id = ?",
        (recom_id,),
    ).fetchone()
    if not row:
        return
    vd = row['valoracion_docente']
    ve = row['valoracion_estudiante']
    if vd is not None and ve is not None:
        puntaje = 0.6 * vd + 0.4 * ve
    elif vd is not None:
        puntaje = float(vd)
    elif ve is not None:
        puntaje = float(ve)
    else:
        puntaje = None
    db.execute(
        "UPDATE recomendaciones SET puntaje_combinado = ? WHERE id = ?",
        (puntaje, recom_id),
    )
    db.commit()


def get_historial(db: sqlite3.Connection, filters: dict | None = None) -> list[sqlite3.Row]:
    query = """SELECT r.*, rec.titulo, rec.url, rec.area_curricular, rec.competencia,
                      rec.tema, rec.formato, rec.nivel_dificultad,
                      e.codigo AS estudiante_codigo
               FROM recomendaciones r
               JOIN recursos rec ON r.recurso_id = rec.id
               JOIN estudiantes e ON r.estudiante_id = e.id
               WHERE 1=1"""
    params: list = []
    if filters:
        if filters.get('estudiante_id'):
            query += " AND r.estudiante_id = ?"
            params.append(filters['estudiante_id'])
        if filters.get('codigo'):
            query += " AND e.codigo = ?"
            params.append(filters['codigo'])
        if filters.get('area_curricular'):
            query += " AND rec.area_curricular = ?"
            params.append(filters['area_curricular'])
        if filters.get('nivel_dificultad'):
            query += " AND rec.nivel_dificultad = ?"
            params.append(filters['nivel_dificultad'])
        if filters.get('estado'):
            query += " AND r.estado = ?"
            params.append(filters['estado'])
    query += " ORDER BY r.fecha_creacion DESC"
    return db.execute(query, params).fetchall()


def get_all_interacciones(db: sqlite3.Connection) -> list[sqlite3.Row]:
    """Devuelve todas las interacciones con datos del estudiante y recurso para ML."""
    return db.execute(
        """SELECT r.id, r.estudiante_id, r.recurso_id, r.puntaje_combinado,
                  r.valoracion_docente, r.valoracion_estudiante,
                  rec.area_curricular, rec.formato, rec.nivel_dificultad, rec.competencia, rec.tema,
                  e.codigo, e.ritmo_aprendizaje
           FROM recomendaciones r
           JOIN recursos rec ON r.recurso_id = rec.id
           JOIN estudiantes e ON r.estudiante_id = e.id
           WHERE r.puntaje_combinado IS NOT NULL"""
    ).fetchall()


def get_dashboard_stats(db: sqlite3.Connection) -> dict:
    total_est = db.execute("SELECT COUNT(*) FROM estudiantes").fetchone()[0]
    total_rec = db.execute("SELECT COUNT(*) FROM recursos WHERE activo = 1").fetchone()[0]
    total_recom = db.execute("SELECT COUNT(*) FROM recomendaciones").fetchone()[0]
    avg_stars = db.execute(
        "SELECT AVG(puntaje_combinado) FROM recomendaciones WHERE puntaje_combinado IS NOT NULL"
    ).fetchone()[0]
    return {
        'total_estudiantes': total_est,
        'total_recursos': total_rec,
        'total_recomendaciones': total_recom,
        'promedio_estrellas': round(avg_stars, 2) if avg_stars else 0.0,
    }


def tiene_historial(db: sqlite3.Connection, estudiante_id: int) -> bool:
    """Verifica si un estudiante tiene interacciones (para detectar cold start)."""
    row = db.execute(
        "SELECT COUNT(*) FROM recomendaciones WHERE estudiante_id = ? AND puntaje_combinado IS NOT NULL",
        (estudiante_id,),
    ).fetchone()
    return row[0] > 0


def get_progreso_estudiante(db: sqlite3.Connection, estudiante_id: int) -> list[dict]:
    """Calcula el avance de recursos completados por área curricular."""
    rows = db.execute(
        """SELECT rec.area_curricular,
                  COUNT(*) AS total,
                  SUM(CASE WHEN r.estado = 'completado' THEN 1 ELSE 0 END) AS completados
           FROM recomendaciones r
           JOIN recursos rec ON r.recurso_id = rec.id
           WHERE r.estudiante_id = ?
           GROUP BY rec.area_curricular
           ORDER BY rec.area_curricular""",
        (estudiante_id,),
    ).fetchall()
    return [
        {
            'area': row['area_curricular'],
            'total': row['total'],
            'completados': row['completados'],
            'porcentaje': round(row['completados'] / row['total'] * 100) if row['total'] > 0 else 0,
        }
        for row in rows
    ]


def existe_recomendacion(db: sqlite3.Connection, estudiante_id: int, recurso_id: int) -> bool:
    """Verifica si ya existe una recomendación para ese estudiante y recurso."""
    row = db.execute(
        "SELECT COUNT(*) FROM recomendaciones WHERE estudiante_id = ? AND recurso_id = ?",
        (estudiante_id, recurso_id),
    ).fetchone()
    return row[0] > 0


def get_resource_ratings_by_profile(
    db: sqlite3.Connection,
    ritmo: str,
    desempenos: dict[str, str],
) -> dict[int, float]:
    """
    Calcula el promedio de puntaje_combinado por recurso para perfiles similares
    (mismo nivel de logro en el área o mismo ritmo de aprendizaje).
    Si no hay coincidencias exactas de perfil, usa el promedio general del recurso.
    """
    rows = db.execute(
        """SELECT r.recurso_id, r.puntaje_combinado,
                  rec.area_curricular,
                  e.ritmo_aprendizaje,
                  d.nivel_logro
           FROM recomendaciones r
           JOIN recursos rec ON r.recurso_id = rec.id
           JOIN estudiantes e ON r.estudiante_id = e.id
           LEFT JOIN desempeno d
             ON d.estudiante_id = e.id AND d.area_curricular = rec.area_curricular
           WHERE r.puntaje_combinado IS NOT NULL"""
    ).fetchall()

    profile_scores: dict[int, list[float]] = {}
    general_scores: dict[int, list[float]] = {}

    for row in rows:
        rid = row['recurso_id']
        score = float(row['puntaje_combinado'])
        general_scores.setdefault(rid, []).append(score)

        target_nivel = desempenos.get(row['area_curricular'])
        same_nivel = target_nivel is not None and row['nivel_logro'] == target_nivel
        same_ritmo = (row['ritmo_aprendizaje'] or 'moderado') == ritmo
        if same_nivel or same_ritmo:
            profile_scores.setdefault(rid, []).append(score)

    result: dict[int, float] = {}
    for rid, scores in general_scores.items():
        chosen = profile_scores.get(rid) or scores
        result[rid] = sum(chosen) / len(chosen)
    return result

