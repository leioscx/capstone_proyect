"""
Pruebas unitarias y de integración del Sistema de Recomendación María Reiche.

PU01 – PU08: Las 8 pruebas unitarias clave.
"""

import os
import sys
import pytest
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from werkzeug.security import generate_password_hash, check_password_hash
from models.database import (
    get_connection, create_user, get_user_by_username,
    create_estudiante, get_estudiante_by_id, get_all_estudiantes,
    set_desempeno, get_desempeno,
    create_recurso, get_recurso_by_id,
    create_recomendacion, update_valoracion_docente, update_valoracion_estudiante,
    get_recomendaciones_estudiante, get_historial, marcar_completado,
    tiene_historial, get_all_interacciones,
)
from services.preprocessing import (
    encode_nivel_logro, encode_ritmo, build_feature_vector,
    prepare_training_data, clean_dataframe, NIVEL_LOGRO_MAP,
)
from services.ml_model import train_model, predict_pertinence, get_model_status, set_model_path
from services.recommender import (
    get_content_filtered_resources, get_hybrid_recommendations,
    calculate_combined_score,
)


# ============================================================================
# PU01: Hashing de contraseñas y validación de login
# ============================================================================

class TestPU01_Autenticacion:
    """PU01: Hashing de contraseñas (Werkzeug Security) y login (Flask-Login)."""

    def test_password_hash_generation(self):
        """Las contraseñas se almacenan como hash, no en texto plano."""
        password = 'docente123'
        hashed = generate_password_hash(password)
        assert hashed != password
        assert hashed.startswith('scrypt:') or hashed.startswith('pbkdf2:')

    def test_password_hash_verification(self):
        """El hash verifica la contraseña correcta."""
        password = 'docente123'
        hashed = generate_password_hash(password)
        assert check_password_hash(hashed, password) is True
        assert check_password_hash(hashed, 'contraseña_incorrecta') is False

    def test_login_valid_credentials(self, client, seeded_db):
        """Login exitoso con credenciales válidas redirige al rol correcto."""
        response = client.post('/login', data={
            'username': 'docente_test',
            'password': 'pass123',
        }, follow_redirects=False)
        assert response.status_code in (302, 303)
        assert '/docente/dashboard' in response.headers.get('Location', '')

    def test_login_invalid_credentials(self, client, seeded_db):
        """Login con credenciales inválidas muestra error."""
        response = client.post('/login', data={
            'username': 'docente_test',
            'password': 'wrongpassword',
        }, follow_redirects=True)
        assert b'incorrectos' in response.data

    def test_login_estudiante_redirect(self, client, seeded_db):
        """Login de estudiante redirige a /estudiante/inicio."""
        response = client.post('/login', data={
            'username': 'EST-T01',
            'password': 'pass123',
        }, follow_redirects=False)
        assert response.status_code in (302, 303)
        assert '/estudiante/inicio' in response.headers.get('Location', '')


# ============================================================================
# PU02: Persistencia de estudiante anonimizado sin datos personales
# ============================================================================

class TestPU02_Anonimizacion:
    """PU02: Los estudiantes se almacenan SIN nombre, apellido ni DNI."""

    def test_estudiante_sin_datos_personales(self, db):
        """El esquema de estudiantes no contiene campos de datos personales."""
        cursor = db.execute("PRAGMA table_info(estudiantes)")
        columnas = {row['name'] for row in cursor.fetchall()}
        # No debe haber columnas con datos personales
        campos_prohibidos = {'nombre', 'apellido', 'dni', 'nombre_completo',
                             'email', 'telefono', 'direccion'}
        assert columnas.isdisjoint(campos_prohibidos), \
            f"Se encontraron campos de datos personales: {columnas & campos_prohibidos}"

    def test_estudiante_identificado_por_codigo(self, db):
        """Los estudiantes se identifican por código anonimizado (EST-xxx)."""
        est_id = create_estudiante(db, 'EST-099', '6', 'A', 'moderado', '')
        est = get_estudiante_by_id(db, est_id)
        assert est is not None
        assert est['codigo'] == 'EST-099'
        # Verificar que solo tiene campos permitidos
        columnas = set(est.keys())
        assert 'nombre' not in columnas
        assert 'apellido' not in columnas
        assert 'dni' not in columnas

    def test_codigo_unico(self, db):
        """El código anonimizado es único."""
        create_estudiante(db, 'EST-100', '6', 'A', 'moderado', '')
        with pytest.raises(Exception):
            create_estudiante(db, 'EST-100', '6', 'A', 'rapido', '')


# ============================================================================
# PU03: Limpieza y preprocesamiento con Pandas
# ============================================================================

class TestPU03_Preprocesamiento:
    """PU03: Limpieza y codificación con Pandas ante nulos y escala literal."""

    def test_encode_nivel_logro(self):
        """La escala literal AD/A/B/C se codifica correctamente a numérico."""
        assert encode_nivel_logro('AD') == 4
        assert encode_nivel_logro('A') == 3
        assert encode_nivel_logro('B') == 2
        assert encode_nivel_logro('C') == 1

    def test_encode_nivel_logro_invalido(self):
        """Un nivel inválido retorna valor por defecto (2 = B)."""
        assert encode_nivel_logro('X') == 2
        assert encode_nivel_logro('') == 2

    def test_build_feature_vector_shape(self):
        """El vector de características tiene 7 dimensiones."""
        vec = build_feature_vector('A', 'moderado', 'video', 'intermedio')
        assert len(vec) == 7
        assert all(isinstance(v, float) for v in vec)

    def test_clean_dataframe_null_handling(self):
        """clean_dataframe rellena nulos correctamente."""
        df = pd.DataFrame({
            'nivel_logro': ['A', None, 'C', 'INVALIDO'],
            'ritmo_aprendizaje': ['rapido', None, 'lento', 'moderado'],
            'formato': [None, 'video', 'ficha', None],
            'nivel_dificultad': ['basico', None, None, 'avanzado'],
            'puntaje_combinado': [4.0, 3.0, None, 5.0],
        })
        cleaned = clean_dataframe(df)
        # Las filas con puntaje_combinado nulo se eliminan
        assert len(cleaned) == 3
        # Los nulos se rellenaron
        assert cleaned['ritmo_aprendizaje'].iloc[1] == 'moderado'
        assert cleaned['formato'].iloc[0] == 'video'
        # El nivel inválido se reemplazó por 'B'
        assert cleaned['nivel_logro'].iloc[2] == 'B'

    def test_prepare_training_data(self):
        """prepare_training_data produce X e y con dimensiones correctas."""
        interacciones = [
            {'nivel_logro': 'A', 'ritmo_aprendizaje': 'rapido',
             'formato': 'video', 'nivel_dificultad': 'intermedio',
             'puntaje_combinado': 4.5},
            {'nivel_logro': 'C', 'ritmo_aprendizaje': 'lento',
             'formato': 'ficha', 'nivel_dificultad': 'basico',
             'puntaje_combinado': 2.0},
        ]
        X, y = prepare_training_data(interacciones)
        assert X.shape == (2, 7)
        assert y.shape == (2,)
        assert y[0] == 1  # 4.5 >= 3.5 → pertinente
        assert y[1] == 0  # 2.0 < 3.5 → no pertinente


# ============================================================================
# PU04: Predicción válida del modelo Random Forest
# ============================================================================

class TestPU04_RandomForest:
    """PU04: Predicción válida del modelo Random Forest (Scikit-learn)."""

    def test_train_and_predict(self, app, seeded_db):
        """El modelo se entrena y produce predicciones válidas."""
        db = get_connection(seeded_db['db_path'])
        set_model_path(seeded_db['model_path'])

        # Crear recursos y interacciones suficientes para entrenar
        for i in range(10):
            fmt = ['video', 'juego interactivo', 'ficha', 'lectura'][i % 4]
            dif = ['basico', 'intermedio', 'avanzado'][i % 3]
            rid = create_recurso(db, f'Recurso {i}', f'https://example.com/{i}',
                                 'Matemática', 'Competencia test', f'Tema {i}',
                                 fmt, dif)
            recom_id = create_recomendacion(db, seeded_db['est_id'], rid,
                                           'Test', 'docente')
            # Calificaciones variadas
            update_valoracion_docente(db, recom_id, 5 if i < 5 else 2)
            update_valoracion_estudiante(db, recom_id, 4 if i < 5 else 1)

        db.close()

        result = train_model(seeded_db['db_path'])
        assert result['status'] == 'ok'
        assert result['n_samples'] >= 5

        # Predicción
        prob = predict_pertinence('A', 'moderado', 'video', 'intermedio')
        assert 0.0 <= prob <= 1.0

    def test_predict_without_model(self, app, seeded_db):
        """Sin modelo entrenado, la predicción retorna 0.5 (neutro)."""
        set_model_path(seeded_db['model_path'])
        # Eliminar modelo si existe
        if os.path.exists(seeded_db['model_path']):
            os.remove(seeded_db['model_path'])

        prob = predict_pertinence('B', 'moderado', 'video', 'basico')
        assert prob == 0.5


# ============================================================================
# PU05: Generación de recomendaciones en cold start
# ============================================================================

class TestPU05_ColdStart:
    """PU05: Recomendaciones se generan incluso sin historial (cold start)."""

    def test_cold_start_detection(self, app, seeded_db, db):
        """Se detecta correctamente un estudiante sin historial."""
        # El estudiante seeded no tiene recomendaciones con puntaje aún
        assert tiene_historial(db, seeded_db['est_id']) is False

    def test_cold_start_recommendations(self, app, seeded_db, db):
        """El motor genera recomendaciones para un estudiante sin historial."""
        # Crear algunos recursos
        for dif in ['basico', 'intermedio']:
            create_recurso(db, f'Recurso CS {dif}', f'https://example.com/cs-{dif}',
                           'Matemática', 'Resuelve problemas de cantidad',
                           'Fracciones', 'video', dif)

        recomendaciones = get_hybrid_recommendations(
            db, seeded_db['est_id'], area='Matemática', top_n=5
        )
        assert len(recomendaciones) > 0
        # Todas deben estar marcadas como cold start
        for rec in recomendaciones:
            assert rec['is_cold_start'] is True
            assert rec['explicacion'] != ''
            assert 'Perfil inicial' in rec['explicacion']


# ============================================================================
# PU06: Filtrado basado en contenido
# ============================================================================

class TestPU06_FiltradoContenido:
    """PU06: Filtrado respetando área, grado y secuencia curricular."""

    def test_filtrado_por_area(self, app, seeded_db, db):
        """Solo se devuelven recursos del área solicitada."""
        create_recurso(db, 'Rec Mat', 'https://ex.com/1', 'Matemática',
                       'Comp1', 'T1', 'video', 'basico')
        create_recurso(db, 'Rec Com', 'https://ex.com/2', 'Comunicación',
                       'Comp2', 'T2', 'video', 'basico')

        filtered = get_content_filtered_resources(db, seeded_db['est_id'],
                                                  area='Matemática')
        areas = {r['area'] for r in filtered}
        assert areas == {'Matemática'}

    def test_filtrado_por_dificultad_nivel(self, app, seeded_db, db):
        """La dificultad del recurso corresponde al nivel del estudiante."""
        # EST-T01 tiene nivel C en Ciencia → solo debe recibir 'basico'
        create_recurso(db, 'Ciencia Basico', 'https://ex.com/cb', 'Ciencia y Tecnología',
                       'Comp', 'T', 'video', 'basico')
        create_recurso(db, 'Ciencia Avanzado', 'https://ex.com/ca', 'Ciencia y Tecnología',
                       'Comp', 'T', 'video', 'avanzado')

        filtered = get_content_filtered_resources(db, seeded_db['est_id'],
                                                  area='Ciencia y Tecnología')
        dificultades = {r['recurso']['nivel_dificultad'] for r in filtered}
        # Nivel C → solo basico
        assert 'basico' in dificultades
        assert 'avanzado' not in dificultades

    def test_filtrado_nivel_A(self, app, seeded_db, db):
        """Estudiante con nivel A recibe recursos intermedio y avanzado."""
        # EST-T01 tiene nivel A en Comunicación
        create_recurso(db, 'Com Basico', 'https://ex.com/cob', 'Comunicación',
                       'Comp', 'T', 'lectura', 'basico')
        create_recurso(db, 'Com Intermedio', 'https://ex.com/coi', 'Comunicación',
                       'Comp', 'T', 'lectura', 'intermedio')
        create_recurso(db, 'Com Avanzado', 'https://ex.com/coa', 'Comunicación',
                       'Comp', 'T', 'lectura', 'avanzado')

        filtered = get_content_filtered_resources(db, seeded_db['est_id'],
                                                  area='Comunicación')
        dificultades = {r['recurso']['nivel_dificultad'] for r in filtered}
        assert 'intermedio' in dificultades
        assert 'avanzado' in dificultades
        assert 'basico' not in dificultades

    def test_filtrado_por_grado(self, app, seeded_db, db):
        """Solo se devuelven recursos del grado del estudiante (6.°)."""
        create_recurso(db, 'Mat 6to', 'https://ex.com/m6', 'Matemática',
                       'Comp', 'T', 'video', 'basico', grado='6')
        create_recurso(db, 'Mat 5to', 'https://ex.com/m5', 'Matemática',
                       'Comp', 'T', 'video', 'basico', grado='5')

        filtered = get_content_filtered_resources(db, seeded_db['est_id'],
                                                  area='Matemática')
        grados = {r['recurso']['grado'] for r in filtered}
        assert grados == {'6'}


# ============================================================================
# PU07: Reordenamiento dinámico tras actualizar valoraciones
# ============================================================================

class TestPU07_Reordenamiento:
    """PU07: Puntaje combinado se recalcula y reordena las recomendaciones."""

    def test_puntaje_combinado_formula(self):
        """El puntaje combinado sigue la fórmula 0.6*doc + 0.4*est."""
        assert calculate_combined_score(5, 5) == 5.0
        assert calculate_combined_score(4, 3) == pytest.approx(3.6)
        assert calculate_combined_score(3, 5) == pytest.approx(3.8)

    def test_puntaje_solo_docente(self):
        """Si solo el docente calificó, se usa su valoración."""
        assert calculate_combined_score(4, None) == 4.0

    def test_puntaje_solo_estudiante(self):
        """Si solo el estudiante calificó, se usa su valoración."""
        assert calculate_combined_score(None, 3) == 3.0

    def test_puntaje_actualizado_en_db(self, app, seeded_db, db):
        """El puntaje se actualiza en la BD al registrar valoraciones."""
        rid = create_recurso(db, 'Rec Test', 'https://ex.com/t', 'Matemática',
                             'Comp', 'T', 'video', 'basico')
        recom_id = create_recomendacion(db, seeded_db['est_id'], rid, 'Test', 'docente')

        # Sin valoraciones
        row = db.execute("SELECT puntaje_combinado FROM recomendaciones WHERE id = ?",
                         (recom_id,)).fetchone()
        assert row['puntaje_combinado'] is None

        # Valoración docente
        update_valoracion_docente(db, recom_id, 4)
        row = db.execute("SELECT puntaje_combinado FROM recomendaciones WHERE id = ?",
                         (recom_id,)).fetchone()
        assert row['puntaje_combinado'] == 4.0

        # Valoración estudiante → recalcula
        update_valoracion_estudiante(db, recom_id, 5)
        row = db.execute("SELECT puntaje_combinado FROM recomendaciones WHERE id = ?",
                         (recom_id,)).fetchone()
        expected = 0.6 * 4 + 0.4 * 5  # 4.4
        assert row['puntaje_combinado'] == pytest.approx(expected)

    def test_reordenamiento_por_valoracion_y_desempeno(self, app, seeded_db, db):
        """Las valoraciones y cambios de desempeño reordenan dinámicamente el ranking."""
        rid_a = create_recurso(db, 'Recurso A', 'https://ex.com/a', 'Matemática',
                               'Comp', 'T1', 'video', 'basico')
        rid_b = create_recurso(db, 'Recurso B', 'https://ex.com/b', 'Matemática',
                               'Comp', 'T2', 'video', 'basico')
        rid_adv = create_recurso(db, 'Recurso Avanzado', 'https://ex.com/adv', 'Matemática',
                                 'Comp', 'T3', 'lectura', 'avanzado')

        # Registrar valoraciones opuestas para perfil similar
        est_sim = create_estudiante(db, 'EST-SIM', '6', 'A', 'moderado', '')
        set_desempeno(db, est_sim, 'Matemática', 'B')

        rec_a = create_recomendacion(db, est_sim, rid_a, 'Test', 'docente')
        update_valoracion_docente(db, rec_a, 1)
        update_valoracion_estudiante(db, rec_a, 1)

        rec_b = create_recomendacion(db, est_sim, rid_b, 'Test', 'docente')
        update_valoracion_docente(db, rec_b, 5)
        update_valoracion_estudiante(db, rec_b, 5)

        recs = get_hybrid_recommendations(db, seeded_db['est_id'], area='Matemática', top_n=10)
        ids_ordenados = [r['recurso']['id'] for r in recs]
        assert ids_ordenados.index(rid_b) < ids_ordenados.index(rid_a)
        assert rid_adv not in ids_ordenados

        # Al actualizar desempeño del estudiante de 'B' a 'AD', cambia a recursos avanzados
        set_desempeno(db, seeded_db['est_id'], 'Matemática', 'AD')
        recs_ad = get_hybrid_recommendations(db, seeded_db['est_id'], area='Matemática', top_n=10)
        ids_ad = [r['recurso']['id'] for r in recs_ad]
        assert rid_adv in ids_ad
        assert rid_a not in ids_ad


# ============================================================================
# PU08: Registro histórico de recomendaciones y asignaciones
# ============================================================================

class TestPU08_Historial:
    """PU08: Registro histórico completo de recomendaciones y valoraciones."""

    def test_registro_recomendacion(self, app, seeded_db, db):
        """Se registra correctamente una recomendación con sus metadatos."""
        rid = create_recurso(db, 'Hist Test', 'https://ex.com/h', 'Matemática',
                             'Comp', 'Tema', 'video', 'basico')
        recom_id = create_recomendacion(db, seeded_db['est_id'], rid,
                                        'Explicación de prueba', 'docente')
        assert recom_id > 0

        recomendaciones = get_recomendaciones_estudiante(db, seeded_db['est_id'])
        assert len(recomendaciones) >= 1
        rec = recomendaciones[0]
        assert rec['estado'] == 'asignado'
        assert rec['asignado_por'] == 'docente'

    def test_marcar_completado(self, app, seeded_db, db):
        """Se actualiza el estado a 'completado' con fecha."""
        rid = create_recurso(db, 'Comp Test', 'https://ex.com/c', 'Comunicación',
                             'Comp', 'T', 'ficha', 'basico')
        recom_id = create_recomendacion(db, seeded_db['est_id'], rid, 'Test', 'sistema')

        marcar_completado(db, recom_id)

        row = db.execute("SELECT estado, fecha_completado FROM recomendaciones WHERE id = ?",
                         (recom_id,)).fetchone()
        assert row['estado'] == 'completado'
        assert row['fecha_completado'] is not None

    def test_historial_filtrado(self, app, seeded_db, db):
        """El historial se filtra correctamente por código y área."""
        rid1 = create_recurso(db, 'H1', 'https://ex.com/h1', 'Matemática',
                              'C1', 'T1', 'video', 'basico')
        rid2 = create_recurso(db, 'H2', 'https://ex.com/h2', 'Comunicación',
                              'C2', 'T2', 'ficha', 'intermedio')
        create_recomendacion(db, seeded_db['est_id'], rid1, 'E1', 'docente')
        create_recomendacion(db, seeded_db['est_id'], rid2, 'E2', 'docente')

        # Filtrar por área
        hist = get_historial(db, {'area_curricular': 'Matemática'})
        assert all(r['area_curricular'] == 'Matemática' for r in hist)

    def test_valoraciones_registradas_en_historial(self, app, seeded_db, db):
        """Las valoraciones de docente y estudiante se reflejan en el historial."""
        rid = create_recurso(db, 'Val Test', 'https://ex.com/v', 'Matemática',
                             'C', 'T', 'video', 'basico')
        recom_id = create_recomendacion(db, seeded_db['est_id'], rid, 'Test', 'docente')
        update_valoracion_docente(db, recom_id, 5)
        update_valoracion_estudiante(db, recom_id, 4)

        hist = get_historial(db, {'codigo': 'EST-T01'})
        found = [r for r in hist if r['id'] == recom_id]
        assert len(found) == 1
        assert found[0]['valoracion_docente'] == 5
        assert found[0]['valoracion_estudiante'] == 4
        assert found[0]['puntaje_combinado'] == pytest.approx(0.6 * 5 + 0.4 * 4)
