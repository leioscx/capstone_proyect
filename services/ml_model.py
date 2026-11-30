"""
Modelo Random Forest para clasificación de pertinencia de recursos.

Entrena con historial de interacciones, guarda/carga con Joblib.
"""

import os
import logging
from datetime import datetime

import numpy as np
import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import cross_val_score

from models.database import get_connection, get_all_interacciones, get_desempeno_area
from services.preprocessing import prepare_training_data, build_feature_vector

logger = logging.getLogger(__name__)

# Ruta por defecto del modelo serializado
_model_path = None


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
    """Carga el modelo desde disco. Devuelve None si no existe."""
    path = get_model_path()
    if os.path.exists(path):
        return joblib.load(path)
    return None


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
    model_data = load_model()
    if model_data is None:
        return 0.5

    clf = model_data['model']
    features = np.array([build_feature_vector(nivel_logro, ritmo, formato, dificultad)])

    try:
        proba = clf.predict_proba(features)[0]
        # Índice de la clase 1 (pertinente)
        if len(proba) == 2:
            return float(proba[1])
        return float(proba[0])
    except Exception:
        return 0.5
