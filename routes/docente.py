"""
Rutas del docente: dashboard, gestión de estudiantes, recursos,
recomendaciones, historial y reentrenamiento del modelo.
"""

from functools import wraps
from flask import (Blueprint, render_template, redirect, url_for,
                   flash, request, current_app)
from flask_login import login_required, current_user

from models.database import (
    get_connection, get_all_estudiantes, get_estudiante_by_id,
    create_estudiante, update_estudiante, delete_estudiante,
    get_desempeno, set_desempeno, get_all_recursos, get_recurso_by_id,
    create_recurso, update_recurso, delete_recurso,
    create_recomendacion, update_valoracion_docente,
    get_historial, get_dashboard_stats, tiene_historial,
    existe_recomendacion, get_recomendacion_by_id,
)
from services.ml_model import train_model, get_model_status
from services.recommender import get_hybrid_recommendations
from config import Config

docente_bp = Blueprint('docente', __name__, url_prefix='/docente')


def docente_required(f):
    """Decorador que restringe acceso solo a docentes."""
    @wraps(f)
    @login_required
    def decorated(*args, **kwargs):
        if current_user.rol != 'docente':
            flash('Acceso denegado. Solo docentes.', 'danger')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated


def _get_db():
    return get_connection(current_app.config.get('DATABASE_PATH'))


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@docente_bp.route('/dashboard')
@docente_required
def dashboard():
    db = _get_db()
    try:
        stats = get_dashboard_stats(db)
        model_status = get_model_status()
        return render_template('docente/dashboard.html',
                               stats=stats, model_status=model_status)
    finally:
        db.close()


@docente_bp.route('/reentrenar', methods=['POST'])
@docente_required
def reentrenar():
    result = train_model(current_app.config.get('DATABASE_PATH'))
    if result['status'] == 'ok':
        flash(f"✅ {result['message']} Precisión: {result.get('accuracy', 'N/A')}", 'success')
    else:
        flash(f"⚠️ {result['message']}", 'warning')
    return redirect(url_for('docente.dashboard'))


# ---------------------------------------------------------------------------
# Estudiantes
# ---------------------------------------------------------------------------

@docente_bp.route('/estudiantes')
@docente_required
def estudiantes():
    db = _get_db()
    try:
        lista = get_all_estudiantes(db)
        # Enriquecer con desempeño y cold start
        estudiantes_data = []
        for est in lista:
            desemp = {d['area_curricular']: d['nivel_logro']
                      for d in get_desempeno(db, est['id'])}
            cold = not tiene_historial(db, est['id'])
            estudiantes_data.append({
                'estudiante': dict(est),
                'desempeno': desemp,
                'cold_start': cold,
            })
        return render_template('docente/estudiantes.html',
                               estudiantes=estudiantes_data,
                               areas=Config.AREAS_CURRICULARES,
                               escalas=Config.ESCALA_CALIFICACION,
                               ritmos=Config.RITMOS_APRENDIZAJE)
    finally:
        db.close()


@docente_bp.route('/estudiantes/crear', methods=['POST'])
@docente_required
def crear_estudiante():
    db = _get_db()
    try:
        codigo = request.form.get('codigo', '').strip()
        ritmo = request.form.get('ritmo_aprendizaje', 'moderado')
        necesidades = request.form.get('necesidades_aprendizaje', '')

        if not codigo:
            flash('El código del estudiante es obligatorio.', 'danger')
            return redirect(url_for('docente.estudiantes'))

        est_id = create_estudiante(db, codigo, '6', 'A', ritmo, necesidades)

        # Registrar desempeño por área
        for area in Config.AREAS_CURRICULARES:
            nivel = request.form.get(f'nivel_{area}', 'B')
            if nivel in Config.ESCALA_CALIFICACION:
                set_desempeno(db, est_id, area, nivel)

        flash(f'Estudiante {codigo} registrado correctamente.', 'success')
    except Exception as e:
        flash(f'Error al crear estudiante: {e}', 'danger')
    finally:
        db.close()
    return redirect(url_for('docente.estudiantes'))


@docente_bp.route('/estudiantes/editar/<int:est_id>', methods=['POST'])
@docente_required
def editar_estudiante(est_id):
    db = _get_db()
    try:
        ritmo = request.form.get('ritmo_aprendizaje', 'moderado')
        necesidades = request.form.get('necesidades_aprendizaje', '')
        update_estudiante(db, est_id,
                          ritmo_aprendizaje=ritmo,
                          necesidades_aprendizaje=necesidades)

        # Actualizar desempeño
        for area in Config.AREAS_CURRICULARES:
            nivel = request.form.get(f'nivel_{area}', '')
            if nivel in Config.ESCALA_CALIFICACION:
                set_desempeno(db, est_id, area, nivel)

        flash('Estudiante actualizado.', 'success')
    except Exception as e:
        flash(f'Error: {e}', 'danger')
    finally:
        db.close()
    return redirect(url_for('docente.estudiantes'))


@docente_bp.route('/estudiantes/eliminar/<int:est_id>', methods=['POST'])
@docente_required
def eliminar_estudiante(est_id):
    db = _get_db()
    try:
        delete_estudiante(db, est_id)
        flash('Estudiante eliminado.', 'success')
    except Exception as e:
        flash(f'Error: {e}', 'danger')
    finally:
        db.close()
    return redirect(url_for('docente.estudiantes'))


# ---------------------------------------------------------------------------
# Recursos
# ---------------------------------------------------------------------------

@docente_bp.route('/recursos')
@docente_required
def recursos():
    db = _get_db()
    try:
        filters = {}
        area = request.args.get('area', '')
        formato = request.args.get('formato', '')
        dificultad = request.args.get('dificultad', '')
        if area:
            filters['area_curricular'] = area
        if formato:
            filters['formato'] = formato
        if dificultad:
            filters['nivel_dificultad'] = dificultad

        lista = get_all_recursos(db, filters if filters else None)
        return render_template('docente/recursos.html',
                               recursos=lista,
                               areas=Config.AREAS_CURRICULARES,
                               formatos=Config.FORMATOS_RECURSO,
                               dificultades=Config.NIVELES_DIFICULTAD,
                               filter_area=area,
                               filter_formato=formato,
                               filter_dificultad=dificultad)
    finally:
        db.close()


@docente_bp.route('/recursos/crear', methods=['POST'])
@docente_required
def crear_recurso():
    db = _get_db()
    try:
        create_recurso(
            db,
            titulo=request.form.get('titulo', '').strip(),
            url=request.form.get('url', '').strip(),
            area_curricular=request.form.get('area_curricular', ''),
            competencia=request.form.get('competencia', '').strip(),
            tema=request.form.get('tema', '').strip(),
            formato=request.form.get('formato', 'video'),
            nivel_dificultad=request.form.get('nivel_dificultad', 'basico'),
        )
        flash('Recurso creado correctamente.', 'success')
    except Exception as e:
        flash(f'Error: {e}', 'danger')
    finally:
        db.close()
    return redirect(url_for('docente.recursos'))


@docente_bp.route('/recursos/editar/<int:rec_id>', methods=['POST'])
@docente_required
def editar_recurso(rec_id):
    db = _get_db()
    try:
        update_recurso(
            db, rec_id,
            titulo=request.form.get('titulo', '').strip(),
            url=request.form.get('url', '').strip(),
            area_curricular=request.form.get('area_curricular', ''),
            competencia=request.form.get('competencia', '').strip(),
            tema=request.form.get('tema', '').strip(),
            formato=request.form.get('formato', 'video'),
            nivel_dificultad=request.form.get('nivel_dificultad', 'basico'),
        )
        flash('Recurso actualizado.', 'success')
    except Exception as e:
        flash(f'Error: {e}', 'danger')
    finally:
        db.close()
    return redirect(url_for('docente.recursos'))


@docente_bp.route('/recursos/eliminar/<int:rec_id>', methods=['POST'])
@docente_required
def eliminar_recurso(rec_id):
    db = _get_db()
    try:
        delete_recurso(db, rec_id)
        flash('Recurso eliminado.', 'success')
    except Exception as e:
        flash(f'Error: {e}', 'danger')
    finally:
        db.close()
    return redirect(url_for('docente.recursos'))


# ---------------------------------------------------------------------------
# Recomendar
# ---------------------------------------------------------------------------

@docente_bp.route('/recomendar', methods=['GET', 'POST'])
@docente_required
def recomendar():
    db = _get_db()
    try:
        estudiantes_list = get_all_estudiantes(db)
        recomendaciones = []

        est_id = request.args.get('estudiante_id', type=int)
        area = request.args.get('area', '')

        if est_id:
            recomendaciones = get_hybrid_recommendations(
                db, est_id, area=area if area else None, top_n=15
            )
            # Marcar las que ya están asignadas
            for rec in recomendaciones:
                rec['ya_asignado'] = existe_recomendacion(
                    db, est_id, rec['recurso']['id']
                )

        return render_template('docente/recomendar.html',
                               estudiantes=estudiantes_list,
                               recomendaciones=recomendaciones,
                               areas=Config.AREAS_CURRICULARES,
                               selected_estudiante=est_id,
                               selected_area=area)
    finally:
        db.close()


@docente_bp.route('/asignar', methods=['POST'])
@docente_required
def asignar():
    db = _get_db()
    try:
        est_id = request.form.get('estudiante_id', type=int)
        recurso_id = request.form.get('recurso_id', type=int)
        explicacion = request.form.get('explicacion', '')
        valoracion = request.form.get('valoracion', type=int)

        if not est_id or not recurso_id:
            flash('Datos incompletos.', 'danger')
            return redirect(url_for('docente.recomendar'))

        if existe_recomendacion(db, est_id, recurso_id):
            flash('Este recurso ya fue asignado a este estudiante.', 'warning')
        else:
            recom_id = create_recomendacion(db, est_id, recurso_id,
                                            explicacion, 'docente')
            if valoracion and 1 <= valoracion <= 5:
                update_valoracion_docente(db, recom_id, valoracion)
            flash('Recurso asignado correctamente.', 'success')
    except Exception as e:
        flash(f'Error: {e}', 'danger')
    finally:
        db.close()
    return redirect(request.referrer or url_for('docente.recomendar'))


@docente_bp.route('/valorar', methods=['POST'])
@docente_required
def valorar_docente():
    db = _get_db()
    try:
        recom_id = request.form.get('recomendacion_id', type=int)
        valoracion = request.form.get('valoracion', type=int)
        if recom_id and valoracion and 1 <= valoracion <= 5:
            update_valoracion_docente(db, recom_id, valoracion)
            flash('Valoración registrada.', 'success')
        else:
            flash('Datos de valoración inválidos.', 'danger')
    except Exception as e:
        flash(f'Error: {e}', 'danger')
    finally:
        db.close()
    return redirect(request.referrer or url_for('docente.historial'))


# ---------------------------------------------------------------------------
# Historial
# ---------------------------------------------------------------------------

@docente_bp.route('/historial')
@docente_required
def historial():
    db = _get_db()
    try:
        filters = {}
        codigo = request.args.get('codigo', '')
        area = request.args.get('area', '')
        dificultad = request.args.get('dificultad', '')
        estado = request.args.get('estado', '')
        if codigo:
            filters['codigo'] = codigo
        if area:
            filters['area_curricular'] = area
        if dificultad:
            filters['nivel_dificultad'] = dificultad
        if estado:
            filters['estado'] = estado

        registros = get_historial(db, filters if filters else None)
        estudiantes_list = get_all_estudiantes(db)
        return render_template('docente/historial.html',
                               registros=registros,
                               estudiantes=estudiantes_list,
                               areas=Config.AREAS_CURRICULARES,
                               dificultades=Config.NIVELES_DIFICULTAD,
                               filter_codigo=codigo,
                               filter_area=area,
                               filter_dificultad=dificultad,
                               filter_estado=estado)
    finally:
        db.close()
