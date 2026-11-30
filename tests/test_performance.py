"""
Pruebas de rendimiento y concurrencia para 50 usuarios simultáneos.

Simula 50 usuarios concurrentes reales mediante ThreadPoolExecutor +
barrera de sincronización (threading.Barrier) contra un servidor Flask
multihilo activo (Werkzeug make_server), midiendo latencias (promedio,
p95, máximo), throughput (req/s) y tasa de éxito sin bloqueos SQLite.

Ejecución:
    pytest tests/test_performance.py -v -s
"""

import os
import re
import sys
import time
import statistics
import threading
import urllib.request
import urllib.parse
import http.cookiejar
from concurrent.futures import ThreadPoolExecutor

import pytest
from werkzeug.security import generate_password_hash
from werkzeug.serving import make_server

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app import create_app
from models.database import (
    get_connection, create_user, create_estudiante, set_desempeno,
    create_recurso, create_recomendacion, update_valoracion_docente,
    update_valoracion_estudiante,
)
from services.ml_model import train_model, set_model_path
from services.recommender import get_hybrid_recommendations

NUM_USERS = 50


# ---------------------------------------------------------------------------
# Utilidades HTTP con soporte de cookies y CSRF
# ---------------------------------------------------------------------------

def _extract_csrf(html: str) -> str:
    match = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html)
    return match.group(1) if match else ''


class _HttpSession:
    """Cliente HTTP ligero por hilo con CookieJar propio."""

    def __init__(self, base_url: str):
        self.base_url = base_url
        self.cj = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cj)
        )

    def get(self, path: str, timeout: float = 30.0) -> tuple[int, str]:
        req = urllib.request.Request(f"{self.base_url}{path}", method='GET')
        with self.opener.open(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode('utf-8')

    def post(self, path: str, data: dict, timeout: float = 30.0) -> tuple[int, str]:
        encoded = urllib.parse.urlencode(data).encode('utf-8')
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=encoded,
            method='POST',
            headers={'Content-Type': 'application/x-www-form-urlencoded'},
        )
        with self.opener.open(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode('utf-8')


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(round((pct / 100.0) * (len(ordered) - 1))))
    return ordered[idx]


def _summarize(latencies: list[float], total_elapsed: float) -> dict:
    return {
        'count': len(latencies),
        'avg_ms': round(statistics.mean(latencies) * 1000, 1),
        'p50_ms': round(_percentile(latencies, 50) * 1000, 1),
        'p95_ms': round(_percentile(latencies, 95) * 1000, 1),
        'max_ms': round(max(latencies) * 1000, 1),
        'rps': round(len(latencies) / total_elapsed, 2) if total_elapsed > 0 else 0.0,
        'total_s': round(total_elapsed, 2),
    }


# ---------------------------------------------------------------------------
# Fixture: Servidor Flask multihilo + BD poblada para 50 usuarios
# ---------------------------------------------------------------------------

@pytest.fixture(scope='module')
def perf_env(tmp_path_factory):
    """Levanta un servidor HTTP multihilo con 50 estudiantes y modelo entrenado."""
    tmp_dir = tmp_path_factory.mktemp('perf')
    db_path = str(tmp_dir / 'perf.db')
    model_path = str(tmp_dir / 'perf_model.joblib')

    app = create_app({
        'TESTING': False,
        'DATABASE_PATH': db_path,
        'MODEL_PATH': model_path,
        'WTF_CSRF_ENABLED': True,
        'SECRET_KEY': 'perf-test-secret-key',
    })

    db = get_connection(db_path)
    create_user(db, 'docente1', generate_password_hash('docente123'), 'docente')

    areas = [
        'Matemática', 'Comunicación', 'Ciencia y Tecnología',
        'Personal Social', 'Arte y Cultura', 'Educación Religiosa',
    ]
    escalas = ['AD', 'A', 'B', 'C']
    ritmos = ['lento', 'moderado', 'rapido']
    formatos = ['video', 'juego interactivo', 'ficha', 'lectura']
    dificultades = ['basico', 'intermedio', 'avanzado']

    # Crear 30 recursos educativos
    rec_ids = []
    for i in range(30):
        rid = create_recurso(
            db,
            titulo=f'Recurso Perf {i + 1}',
            url=f'https://example.com/rec/{i + 1}',
            area_curricular=areas[i % len(areas)],
            competencia=f'Competencia {i % 3 + 1}',
            tema=f'Tema {i + 1}',
            formato=formatos[i % len(formatos)],
            nivel_dificultad=dificultades[i % len(dificultades)],
        )
        rec_ids.append(rid)

    # Crear 50 estudiantes (EST-001 a EST-050), cada uno con usuario y asignación
    est_ids = []
    recom_ids = []
    pwd_hash = generate_password_hash('est123')
    for i in range(1, NUM_USERS + 1):
        codigo = f'EST-{i:03d}'
        est_id = create_estudiante(
            db, codigo, '6', 'A', ritmos[i % len(ritmos)], ''
        )
        create_user(db, codigo, pwd_hash, 'estudiante', est_id)
        for idx, area in enumerate(areas):
            set_desempeno(db, est_id, area, escalas[(i + idx) % len(escalas)])

        # Historial previo para los primeros 40 (y entrenar RF); 41..50 sin historial (cold start)
        if i <= 40:
            hist_rec = create_recomendacion(
                db, est_id, rec_ids[i % len(rec_ids)], 'Asignación previa', 'docente'
            )
            update_valoracion_docente(db, hist_rec, 4 if i % 2 == 0 else 2)
            update_valoracion_estudiante(db, hist_rec, 5 if i % 2 == 0 else 2)

        # Recurso asignado pendiente para pruebas de escritura concurrente
        pend_rec = create_recomendacion(
            db, est_id, rec_ids[(i + 5) % len(rec_ids)], 'Actividad asignada', 'docente'
        )
        est_ids.append(est_id)
        recom_ids.append(pend_rec)

    db.close()

    set_model_path(model_path)
    train_res = train_model(db_path)
    assert train_res['status'] == 'ok'

    server = make_server('127.0.0.1', 0, app, threaded=True)
    port = server.server_port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        yield {
            'base_url': f'http://127.0.0.1:{port}',
            'db_path': db_path,
            'model_path': model_path,
            'est_ids': est_ids,
            'recom_ids': recom_ids,
        }
    finally:
        server.shutdown()
        server.server_close()


# ---------------------------------------------------------------------------
# Pruebas de rendimiento (50 usuarios simultáneos)
# ---------------------------------------------------------------------------

class TestRendimiento50Usuarios:
    """Pruebas de carga y concurrencia para 50 usuarios simultáneos."""

    def test_pr01_50_logins_y_vista_inicio_simultaneos(self, perf_env):
        """PR01: 50 usuarios simultáneos inician sesión y cargan /estudiante/inicio."""
        base_url = perf_env['base_url']
        barrier = threading.Barrier(NUM_USERS)

        def worker(idx: int) -> tuple[bool, float, str]:
            codigo = f'EST-{idx:03d}'
            session = _HttpSession(base_url)
            barrier.wait(timeout=15)
            t0 = time.perf_counter()
            try:
                status_get, html_login = session.get('/login')
                if status_get != 200:
                    return False, time.perf_counter() - t0, f'GET /login -> {status_get}'
                token = _extract_csrf(html_login)
                status_post, html_inicio = session.post('/login', {
                    'username': codigo,
                    'password': 'est123',
                    'csrf_token': token,
                })
                ok = (status_post == 200) and (codigo in html_inicio)
                return ok, time.perf_counter() - t0, '' if ok else f'Respuesta inesperada ({status_post})'
            except Exception as exc:
                return False, time.perf_counter() - t0, repr(exc)

        t_start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=NUM_USERS) as pool:
            results = list(pool.map(worker, range(1, NUM_USERS + 1)))
        total_elapsed = time.perf_counter() - t_start

        errors = [err for ok, _, err in results if not ok]
        latencies = [lat for _, lat, _ in results]
        stats = _summarize(latencies, total_elapsed)
        print(f"\n[PR01 - 50 logins + inicio] {stats}")

        assert not errors, f"Fallos en login simultáneo: {errors[:5]}"
        assert stats['p95_ms'] < 10000, f"p95 demasiado alto: {stats['p95_ms']} ms"

    def test_pr02_50_recomendaciones_http_simultaneas(self, perf_env):
        """PR02: 50 sesiones autenticadas consultan recomendaciones y progreso a la vez."""
        base_url = perf_env['base_url']
        sessions: list[tuple[str, _HttpSession]] = []

        # Autenticar primero las 50 sesiones para aislar el rendimiento de recomendación
        for idx in range(1, NUM_USERS + 1):
            codigo = f'EST-{idx:03d}'
            s = _HttpSession(base_url)
            _, html_login = s.get('/login')
            s.post('/login', {
                'username': codigo,
                'password': 'est123',
                'csrf_token': _extract_csrf(html_login),
            })
            sessions.append((codigo, s))

        barrier = threading.Barrier(NUM_USERS)

        def worker(item: tuple[str, _HttpSession]) -> tuple[bool, float, str]:
            codigo, s = item
            barrier.wait(timeout=15)
            t0 = time.perf_counter()
            try:
                st1, body1 = s.get('/estudiante/inicio?area=Matem%C3%A1tica')
                st2, body2 = s.get('/estudiante/progreso')
                ok = (st1 == 200 and st2 == 200 and codigo in body1 and codigo in body2)
                return ok, time.perf_counter() - t0, '' if ok else f'Status {st1}/{st2}'
            except Exception as exc:
                return False, time.perf_counter() - t0, repr(exc)

        t_start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=NUM_USERS) as pool:
            results = list(pool.map(worker, sessions))
        total_elapsed = time.perf_counter() - t_start

        errors = [err for ok, _, err in results if not ok]
        latencies = [lat for _, lat, _ in results]
        stats = _summarize(latencies, total_elapsed)
        print(f"\n[PR02 - 50 recomendaciones + progreso HTTP] {stats}")

        assert not errors, f"Errores bajo carga: {errors[:5]}"
        assert stats['p95_ms'] < 5000, f"p95 demasiado alto: {stats['p95_ms']} ms"

    def test_pr03_50_escrituras_concurrentes_valoracion_y_completado(self, perf_env):
        """PR03: 50 estudiantes simultáneos valoran (1-5⭐) y completan recursos en SQLite."""
        base_url = perf_env['base_url']
        recom_ids = perf_env['recom_ids']
        sessions_with_csrf: list[tuple[int, int, _HttpSession, str]] = []

        for idx in range(1, NUM_USERS + 1):
            codigo = f'EST-{idx:03d}'
            s = _HttpSession(base_url)
            _, html_login = s.get('/login')
            _, html_inicio = s.post('/login', {
                'username': codigo,
                'password': 'est123',
                'csrf_token': _extract_csrf(html_login),
            })
            csrf = _extract_csrf(html_inicio)
            sessions_with_csrf.append((idx, recom_ids[idx - 1], s, csrf))

        barrier = threading.Barrier(NUM_USERS)

        def worker(item: tuple[int, int, _HttpSession, str]) -> tuple[bool, float, str]:
            idx, recom_id, s, csrf = item
            rating = (idx % 5) + 1
            barrier.wait(timeout=15)
            t0 = time.perf_counter()
            try:
                st1, _ = s.post(f'/estudiante/valorar/{recom_id}', {
                    'valoracion': str(rating),
                    'csrf_token': csrf,
                })
                st2, _ = s.post(f'/estudiante/completar/{recom_id}', {
                    'csrf_token': csrf,
                })
                ok = (st1 == 200 and st2 == 200)
                return ok, time.perf_counter() - t0, '' if ok else f'Status {st1}/{st2}'
            except Exception as exc:
                return False, time.perf_counter() - t0, repr(exc)

        t_start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=NUM_USERS) as pool:
            results = list(pool.map(worker, sessions_with_csrf))
        total_elapsed = time.perf_counter() - t_start

        errors = [err for ok, _, err in results if not ok]
        latencies = [lat for _, lat, _ in results]
        stats = _summarize(latencies, total_elapsed)
        print(f"\n[PR03 - 50 escrituras concurrentes valorar+completar] {stats}")

        assert not errors, f"Errores de escritura concurrente: {errors[:5]}"
        assert stats['p95_ms'] < 5000, f"p95 demasiado alto: {stats['p95_ms']} ms"

        # Verificar persistencia íntegra en SQLite para las 50 filas
        db = get_connection(perf_env['db_path'])
        try:
            placeholders = ','.join('?' for _ in recom_ids)
            rows = db.execute(
                f"SELECT id, estado, valoracion_estudiante, puntaje_combinado "
                f"FROM recomendaciones WHERE id IN ({placeholders})",
                recom_ids,
            ).fetchall()
            assert len(rows) == NUM_USERS
            assert all(r['estado'] == 'completado' for r in rows)
            assert all(r['valoracion_estudiante'] is not None for r in rows)
            assert all(r['puntaje_combinado'] is not None for r in rows)
        finally:
            db.close()

    def test_pr04_throughput_motor_recomendacion_50_hilos(self, perf_env):
        """PR04: Benchmark directo del motor híbrido (ML + contenido) con 50 hilos."""
        db_path = perf_env['db_path']
        est_ids = perf_env['est_ids']
        set_model_path(perf_env['model_path'])
        barrier = threading.Barrier(NUM_USERS)

        def worker(est_id: int) -> tuple[bool, float, str]:
            barrier.wait(timeout=15)
            t0 = time.perf_counter()
            db = get_connection(db_path)
            try:
                recs = get_hybrid_recommendations(db, est_id, area=None, top_n=10)
                ok = len(recs) > 0 and all('explicacion' in r for r in recs)
                return ok, time.perf_counter() - t0, '' if ok else 'Sin recomendaciones'
            except Exception as exc:
                return False, time.perf_counter() - t0, repr(exc)
            finally:
                db.close()

        t_start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=NUM_USERS) as pool:
            results = list(pool.map(worker, est_ids))
        total_elapsed = time.perf_counter() - t_start

        errors = [err for ok, _, err in results if not ok]
        latencies = [lat for _, lat, _ in results]
        stats = _summarize(latencies, total_elapsed)
        print(f"\n[PR04 - 50 hilos motor híbrido directo] {stats}")

        assert not errors, f"Errores en motor híbrido: {errors[:5]}"
        assert stats['p95_ms'] < 1500, f"p95 demasiado alto: {stats['p95_ms']} ms"
