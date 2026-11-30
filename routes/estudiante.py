"""
Rutas del estudiante: inicio, progreso, historial, completar y valorar.
Interfaz amigable para estudiantes de 6.° grado de primaria.
"""

from functools import wraps
from flask import (Blueprint, render_template, redirect, url_for,
                   flash, request, current_app)
from flask_login import login_required, current_user

from models.database import (
    get_connection, get_estudiante_by_id, get_desempeno,
    get_recomendaciones_estudiante, marcar_completado,
    update_valoracion_estudiante, get_progreso_estudiante,
    get_recomendacion_by_id,
)
from services.recommender import get_hybrid_recommendations
from config import Config

estudiante_bp = Blueprint('estudiante', __name__, url_prefix='/estudiante')


def estudiante_required(f):
    """Decorador que restringe acceso solo a estudiantes."""
    @wraps(f)
    @login_required
    def decorated(*args, **kwargs):
        if current_user.rol != 'estudiante':
            flash('Acceso denegado. Solo estudiantes.', 'danger')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated


def _get_db():
    return get_connection(current_app.config.get('DATABASE_PATH'))


# ---------------------------------------------------------------------------
# Inicio
# ---------------------------------------------------------------------------

@estudiante_bp.route('/inicio')
@estudiante_required
def inicio():
    db = _get_db()
    try:
        est_id = current_user.estudiante_id
        estudiante = get_estudiante_by_id(db, est_id)
        area_filter = request.args.get('area', '')

        # Recursos asignados por el docente (estado 'asignado')
        asignados = get_recomendaciones_estudiante(db, est_id, estado='asignado')
        if area_filter:
            asignados = [r for r in asignados if r['area_curricular'] == area_filter]

        # Recomendaciones del sistema
        recomendados = get_hybrid_recommendations(
            db, est_id, area=area_filter if area_filter else None, top_n=10
        )

        return render_template('estudiante/inicio.html',
                               estudiante=estudiante,
                               asignados=asignados,
                               recomendados=recomendados,
                               areas=Config.AREAS_CURRICULARES,
                               selected_area=area_filter)
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Completar recurso
# ---------------------------------------------------------------------------

@estudiante_bp.route('/completar/<int:recom_id>', methods=['POST'])
@estudiante_required
def completar(recom_id):
    db = _get_db()
    try:
        # Verificar que la recomendación pertenece al estudiante
        recom = get_recomendacion_by_id(db, recom_id)
        if not recom or recom['estudiante_id'] != current_user.estudiante_id:
            flash('Recurso no encontrado.', 'danger')
            return redirect(url_for('estudiante.inicio'))

        marcar_completado(db, recom_id)
        flash('¡Felicidades! Recurso marcado como completado. 🎉', 'success')
    except Exception as e:
        flash(f'Error: {e}', 'danger')
    finally:
        db.close()
    return redirect(url_for('estudiante.inicio'))


# ---------------------------------------------------------------------------
# Valorar recurso
# ---------------------------------------------------------------------------

@estudiante_bp.route('/valorar/<int:recom_id>', methods=['POST'])
@estudiante_required
def valorar(recom_id):
    db = _get_db()
    try:
        recom = get_recomendacion_by_id(db, recom_id)
        if not recom or recom['estudiante_id'] != current_user.estudiante_id:
            flash('Recurso no encontrado.', 'danger')
            return redirect(url_for('estudiante.inicio'))

        valoracion = request.form.get('valoracion', type=int)
        if valoracion and 1 <= valoracion <= 5:
            update_valoracion_estudiante(db, recom_id, valoracion)
            flash('¡Gracias por tu valoración! ⭐', 'success')
        else:
            flash('Selecciona entre 1 y 5 estrellas.', 'warning')
    except Exception as e:
        flash(f'Error: {e}', 'danger')
    finally:
        db.close()
    return redirect(url_for('estudiante.inicio'))


# ---------------------------------------------------------------------------
# Progreso
# ---------------------------------------------------------------------------

@estudiante_bp.route('/progreso')
@estudiante_required
def progreso():
    db = _get_db()
    try:
        est_id = current_user.estudiante_id
        estudiante = get_estudiante_by_id(db, est_id)
        progreso_data = get_progreso_estudiante(db, est_id)
        desempeno_data = {d['area_curricular']: d['nivel_logro']
                         for d in get_desempeno(db, est_id)}
        return render_template('estudiante/progreso.html',
                               estudiante=estudiante,
                               progreso=progreso_data,
                               desempeno=desempeno_data,
                               areas=Config.AREAS_CURRICULARES)
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Historial
# ---------------------------------------------------------------------------

@estudiante_bp.route('/historial')
@estudiante_required
def historial():
    db = _get_db()
    try:
        est_id = current_user.estudiante_id
        estudiante = get_estudiante_by_id(db, est_id)
        completados = get_recomendaciones_estudiante(db, est_id, estado='completado')
        return render_template('estudiante/historial.html',
                               estudiante=estudiante,
                               completados=completados)
    finally:
        db.close()
