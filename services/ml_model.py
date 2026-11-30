"""
Modelo Random Forest para clasificación de pertinencia de recursos.

Entrena con historial de interacciones, guarda/carga con Joblib.
"""

import os
import logging
import threading
from datetime import datetime

import numpy as np
import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import cross_val_score

from models.database import get_connection, get_all_interacciones, get_desempeno_area
from services.preprocessing import prepare_training_data, build_feature_vector

logger = logging.getLogger(__name__)

# Ruta por defecto del modelo serializado y caché en memoria thread-safe
_model_path = None
_model_lock = threading.Lock()
_model_cache: dict = {'path': None, 'mtime': None, 'data': None}


def set_model_path(path: str):
    global _model_path
    _model_path = path


def get_model_path() -> str:
    if _model_path:
        return _model_path
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        'modelo_rf.joblib')


# ---------------------------------------------------------------------------
# Entrenamiento
# ---------------------------------------------------------------------------

def train_model(db_path: str | None = None) -> dict:
    """
    Entrena el modelo Random Forest con las interacciones de la BD.
    Devuelve métricas y estado.
    """
    db = get_connection(db_path)
    try:
        rows = get_all_interacciones(db)

        # Enriquecer con nivel de logro por área
        interacciones = []
        for row in rows:
            nivel_row = get_desempeno_area(db, row['estudiante_id'], row['area_curricular'])
            nivel = nivel_row['nivel_logro'] if nivel_row else 'B'
            interacciones.append({
                'nivel_logro': nivel,
                'ritmo_aprendizaje': row['ritmo_aprendizaje'] or 'moderado',
                'formato': row['formato'],
                'nivel_dificultad': row['nivel_dificultad'],
                'puntaje_combinado': row['puntaje_combinado'],
            })

        if len(interacciones) < 5:
            return {
                'status': 'error',
                'message': 'Se necesitan al menos 5 interacciones calificadas para entrenar.',
                'n_samples': len(interacciones),
            }

        X, y = prepare_training_data(interacciones)

        if len(np.unique(y)) < 2:
            # Solo una clase: entrenar de todos modos pero advertir
            clf = RandomForestClassifier(
                n_estimators=100,
                max_depth=5,
                random_state=42,
                class_weight='balanced',
            )
            clf.fit(X, y)
            accuracy = 1.0
            logger.warning("Solo una clase en los datos de entrenamiento.")
        else:
            clf = RandomForestClassifier(
                n_estimators=100,
                max_depth=5,
                random_state=42,
                class_weight='balanced',
            )
            # Validación cruzada (máximo 5 folds o n_samples si es menor)
            n_folds = min(5, len(X))
            if n_folds >= 2:
                scores = cross_val_score(clf, X, y, cv=n_folds, scoring='accuracy')
                accuracy = round(float(scores.mean()), 4)
            else:
                accuracy = None

            clf.fit(X, y)

        # Guardar modelo
        model_data = {
            'model': clf,
            'trained_at': datetime.now().isoformat(),
            'n_samples': len(X),
            'accuracy': accuracy,
            'feature_importances': dict(zip(
                ['nivel_logro', 'ritmo', 'formato', 'dificultad',
                 'dificultad_gap', 'fmt_video', 'fmt_interactivo'],
                [round(fi, 4) for fi in clf.feature_importances_],
            )),
        }
        joblib.dump(model_data, get_model_path())

        return {
            'status': 'ok',
            'message': f'Modelo entrenado con {len(X)} muestras.',
            'n_samples': len(X),
            'accuracy': accuracy,
            'feature_importances': model_data['feature_importances'],
        }
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Carga y predicción
# ---------------------------------------------------------------------------

def load_model() -> dict | None:
    """Carga el modelo desde disco usando caché thread-safe en memoria."""
    path = get_model_path()
    if not os.path.exists(path):
        with _model_lock:
            _model_cache.update({'path': None, 'mtime': None, 'data': None})
        return None

    mtime = os.path.getmtime(path)
    with _model_lock:
        if _model_cache['path'] == path and _model_cache['mtime'] == mtime and _model_cache['data'] is not None:
            return _model_cache['data']

        data = joblib.load(path)
        _model_cache.update({'path': path, 'mtime': mtime, 'data': data})
        return data


def get_model_status() -> dict:
    """Devuelve el estado actual del modelo."""
    model_data = load_model()
    if model_data is None:
        return {
            'trained': False,
            'message': 'Modelo no entrenado aún.',
        }
    return {
        'trained': True,
        'trained_at': model_data.get('trained_at', 'Desconocido'),
        'n_samples': model_data.get('n_samples', 0),
        'accuracy': model_data.get('accuracy'),
        'feature_importances': model_data.get('feature_importances', {}),
    }


def predict_pertinence(nivel_logro: str, ritmo: str,
                       formato: str, dificultad: str) -> float:
    """
    Predice la probabilidad de que un recurso sea pertinente
    para un estudiante con el perfil dado.
    Devuelve probabilidad entre 0.0 y 1.0.
    Si el modelo no está entrenado, devuelve 0.5 (neutro).
    """
    return predict_pertinence_batch([(nivel_logro, ritmo, formato, dificultad)])[0]


def predict_pertinence_batch(items: list[tuple[str, str, str, str]]) -> list[float]:
    """
    Predice en lote las probabilidades de pertinencia para una lista de
    tuplas (nivel_logro, ritmo, formato, dificultad).
    """
    if not items:
        return []

    model_data = load_model()
    if model_data is None:
        return [0.5] * len(items)

    clf = model_data['model']
    features = np.array([build_feature_vector(*item) for item in items])

    try:
        probas = clf.predict_proba(features)
        if probas.shape[1] == 2:
            return [float(p[1]) for p in probas]
        return [float(p[0]) for p in probas]
    except Exception:
        return [0.5] * len(items)
