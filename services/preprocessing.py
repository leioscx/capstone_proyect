"""
Preprocesamiento de datos con Pandas.

Codificación de variables categóricas (escala literal AD/A/B/C, ritmo,
formato, dificultad) y construcción de vectores de características para
el modelo Random Forest.
"""

import pandas as pd
import numpy as np

# ---------------------------------------------------------------------------
# Mapeos de codificación
# ---------------------------------------------------------------------------

NIVEL_LOGRO_MAP = {'C': 1, 'B': 2, 'A': 3, 'AD': 4}
RITMO_MAP = {'lento': 1, 'moderado': 2, 'rapido': 3}
FORMATO_MAP = {'video': 0, 'juego interactivo': 1, 'ficha': 2, 'lectura': 3}
DIFICULTAD_MAP = {'basico': 1, 'intermedio': 2, 'avanzado': 3}

# Correspondencia nivel de logro → dificultades recomendadas
NIVEL_DIFICULTAD_RECOMENDADA = {
    'C':  ['basico'],
    'B':  ['basico', 'intermedio'],
    'A':  ['intermedio', 'avanzado'],
    'AD': ['avanzado'],
}


def encode_nivel_logro(nivel: str) -> int:
    """Codifica AD/A/B/C a numérico 4/3/2/1."""
    return NIVEL_LOGRO_MAP.get(nivel, 2)


def encode_ritmo(ritmo: str) -> int:
    return RITMO_MAP.get(ritmo, 2)


def encode_formato(formato: str) -> int:
    return FORMATO_MAP.get(formato, 0)


def encode_dificultad(dificultad: str) -> int:
    return DIFICULTAD_MAP.get(dificultad, 1)


# ---------------------------------------------------------------------------
# Vector de características para un par (estudiante, recurso)
# ---------------------------------------------------------------------------

def build_feature_vector(nivel_logro: str, ritmo: str,
                         formato: str, dificultad: str) -> list[float]:
    """
    Construye el vector de 7 características:
      [nivel_num, ritmo_num, formato_num, dificultad_num,
       dificultad_gap, formato_video, formato_interactivo]
    """
    nivel_num = encode_nivel_logro(nivel_logro)
    ritmo_num = encode_ritmo(ritmo)
    formato_num = encode_formato(formato)
    dificultad_num = encode_dificultad(dificultad)
    # Distancia entre nivel del estudiante y dificultad del recurso
    dificultad_gap = abs(nivel_num - dificultad_num)
    # Features binarias de formato preferido
    formato_video = 1.0 if formato == 'video' else 0.0
    formato_interactivo = 1.0 if formato == 'juego interactivo' else 0.0

    return [
        float(nivel_num),
        float(ritmo_num),
        float(formato_num),
        float(dificultad_num),
        float(dificultad_gap),
        formato_video,
        formato_interactivo,
    ]


FEATURE_NAMES = [
    'nivel_logro_num', 'ritmo_num', 'formato_num', 'dificultad_num',
    'dificultad_gap', 'formato_video', 'formato_interactivo',
]


# ---------------------------------------------------------------------------
# Preparación de datos de entrenamiento
# ---------------------------------------------------------------------------

def prepare_training_data(interacciones: list[dict]) -> tuple[np.ndarray, np.ndarray]:
    """
    Recibe la lista de interacciones (cada una con nivel de logro del
    estudiante en el área, ritmo, formato del recurso, dificultad y
    puntaje_combinado).  Devuelve X (features) e y (etiqueta binaria).
    """
    if not interacciones:
        return np.array([]), np.array([])

    X_list = []
    y_list = []

    for inter in interacciones:
        nivel = inter.get('nivel_logro', 'B')
        ritmo = inter.get('ritmo_aprendizaje', 'moderado')
        formato = inter.get('formato', 'video')
        dificultad = inter.get('nivel_dificultad', 'basico')
        puntaje = inter.get('puntaje_combinado', 0.0)

        features = build_feature_vector(nivel, ritmo, formato, dificultad)
        X_list.append(features)
        # Etiqueta: 1 si puntaje >= 3.5 (pertinente), 0 si no
        y_list.append(1 if puntaje >= 3.5 else 0)

    return np.array(X_list), np.array(y_list)


def clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """
    Limpieza general de un DataFrame:
    - Rellena nulos en nivel_logro con 'B' (en proceso).
    - Rellena nulos en ritmo con 'moderado'.
    - Rellena nulos en formato con 'video'.
    - Rellena nulos en nivel_dificultad con 'basico'.
    - Elimina filas donde puntaje_combinado es nulo (para entrenamiento).
    """
    df = df.copy()

    fill_map = {
        'nivel_logro': 'B',
        'ritmo_aprendizaje': 'moderado',
        'formato': 'video',
        'nivel_dificultad': 'basico',
    }
    for col, default in fill_map.items():
        if col in df.columns:
            df[col] = df[col].fillna(default)

    # Validar escala literal
    valid_niveles = set(NIVEL_LOGRO_MAP.keys())
    if 'nivel_logro' in df.columns:
        df['nivel_logro'] = df['nivel_logro'].apply(
            lambda x: x if x in valid_niveles else 'B'
        )

    if 'puntaje_combinado' in df.columns:
        df = df.dropna(subset=['puntaje_combinado'])

    return df
