"""
Motor híbrido de recomendación.

Combina filtrado basado en contenido con predicciones del modelo
Random Forest. Incluye mitigación de cold start y generación
de explicaciones interpretables.
"""

from models.database import (
    get_all_recursos, get_desempeno, get_desempeno_area,
    get_estudiante_by_id, get_recomendaciones_estudiante,
    tiene_historial, existe_recomendacion, get_resource_ratings_by_profile,
)
from services.preprocessing import NIVEL_DIFICULTAD_RECOMENDADA, encode_nivel_logro
from services.ml_model import predict_pertinence, predict_pertinence_batch, load_model


# ---------------------------------------------------------------------------
# Filtrado basado en contenido
# ---------------------------------------------------------------------------

def get_content_filtered_resources(db, estudiante_id: int,
                                   area: str | None = None) -> list[dict]:
    """
    Filtra recursos respetando la secuencia curricular:
    - Mismo grado (6.°)
    - Área curricular específica (si se indica)
    - Nivel de dificultad acorde al nivel de logro del estudiante
    """
    estudiante = get_estudiante_by_id(db, estudiante_id)
    if not estudiante:
        return []

    # Obtener desempeño del estudiante
    desempenos = {d['area_curricular']: d['nivel_logro'] for d in get_desempeno(db, estudiante_id)}

    # Filtros base
    filters = {'area_curricular': area} if area else None
    recursos = get_all_recursos(db, filters)

    filtered = []
    for recurso in recursos:
        if str(recurso['grado']) != str(estudiante['grado']):
            continue

        rec_area = recurso['area_curricular']
        nivel_logro = desempenos.get(rec_area, 'B')  # Default: en proceso
        dificultades_ok = NIVEL_DIFICULTAD_RECOMENDADA.get(nivel_logro, ['basico', 'intermedio'])

        if recurso['nivel_dificultad'] in dificultades_ok:
            filtered.append({
                'recurso': dict(recurso),
                'nivel_logro_estudiante': nivel_logro,
                'area': rec_area,
            })

    return filtered


def _apply_profile_rating_boost(base_score: float, recurso_id: int,
                                ratings_map: dict[int, float]) -> float:
    """
    Combina el score base con el puntaje histórico para perfiles similares.
    Los recursos con puntaje combinado > 3.5 suben en el ranking y los < 3.5 bajan.
    """
    avg_rating = ratings_map.get(recurso_id)
    if avg_rating is None:
        # Prior neutro equivalente a 3.5/5.0 para no penalizar recursos nuevos
        return 0.7 * base_score + 0.3 * 0.7
    return 0.7 * base_score + 0.3 * (avg_rating / 5.0)


# ---------------------------------------------------------------------------
# Recomendaciones con modelo ML
# ---------------------------------------------------------------------------

def get_ml_recommendations(db, estudiante_id: int,
                           area: str | None = None,
                           top_n: int = 10) -> list[dict]:
    """
    Genera recomendaciones usando el modelo Random Forest.
    Puntúa cada recurso filtrado por contenido con la probabilidad
    de pertinencia predicha por el modelo y el puntaje histórico para
    perfiles similares.
    """
    estudiante = get_estudiante_by_id(db, estudiante_id)
    if not estudiante:
        return []

    ritmo = estudiante['ritmo_aprendizaje'] or 'moderado'
    desempenos = {d['area_curricular']: d['nivel_logro'] for d in get_desempeno(db, estudiante_id)}
    ratings_map = get_resource_ratings_by_profile(db, ritmo, desempenos)

    # Partir del filtrado por contenido
    candidatos = get_content_filtered_resources(db, estudiante_id, area)
    if not candidatos:
        return []

    batch_inputs = [
        (
            cand['nivel_logro_estudiante'],
            ritmo,
            cand['recurso']['formato'],
            cand['recurso']['nivel_dificultad'],
        )
        for cand in candidatos
    ]
    probs = predict_pertinence_batch(batch_inputs)

    scored = []
    for cand, prob in zip(candidatos, probs):
        recurso = cand['recurso']
        combined = _apply_profile_rating_boost(prob, recurso['id'], ratings_map)

        scored.append({
            **cand,
            'score_ml': round(combined, 4),
        })

    # Ordenar por score descendente
    scored.sort(key=lambda x: x['score_ml'], reverse=True)
    return scored[:top_n]


# ---------------------------------------------------------------------------
# Motor híbrido con mitigación de cold start
# ---------------------------------------------------------------------------

def get_hybrid_recommendations(db, estudiante_id: int,
                               area: str | None = None,
                               top_n: int = 10) -> list[dict]:
    """
    Motor híbrido:
    - Si hay historial → usa ML + contenido.
    - Si es cold start → usa solo filtrado por contenido + heurísticas.
    Genera explicación interpretable para cada recomendación.
    """
    estudiante = get_estudiante_by_id(db, estudiante_id)
    if not estudiante:
        return []

    is_cold_start = not tiene_historial(db, estudiante_id)
    model_data = load_model()
    has_model = model_data is not None

    ritmo = estudiante['ritmo_aprendizaje'] or 'moderado'
    desempenos = {d['area_curricular']: d['nivel_logro'] for d in get_desempeno(db, estudiante_id)}
    ratings_map = get_resource_ratings_by_profile(db, ritmo, desempenos)

    if is_cold_start or not has_model:
        # Cold start: filtrado basado en contenido + heurísticas
        candidatos = get_content_filtered_resources(db, estudiante_id, area)
        recomendaciones = []
        for cand in candidatos:
            recurso = cand['recurso']
            nivel = cand['nivel_logro_estudiante']

            # Heurística: preferir formatos interactivos para ritmo lento
            bonus = 0.0
            if ritmo == 'lento' and recurso['formato'] in ('juego interactivo', 'video'):
                bonus = 0.1
            elif ritmo == 'rapido' and recurso['formato'] in ('ficha', 'lectura'):
                bonus = 0.1

            # Score basado en heurísticas
            nivel_num = encode_nivel_logro(nivel)
            dif_map = {'basico': 1, 'intermedio': 2, 'avanzado': 3}
            dif_num = dif_map.get(recurso['nivel_dificultad'], 1)
            # Menor gap = mejor ajuste
            gap = abs(nivel_num - dif_num)
            base_score = min(1.0, max(0.0, 1.0 - gap * 0.25) + bonus)
            score = round(_apply_profile_rating_boost(base_score, recurso['id'], ratings_map), 4)

            explicacion = _generar_explicacion(
                estudiante, recurso, nivel, ritmo, is_cold_start=True
            )

            recomendaciones.append({
                **cand,
                'score_ml': score,
                'explicacion': explicacion,
                'is_cold_start': True,
            })

        recomendaciones.sort(key=lambda x: x['score_ml'], reverse=True)
        return recomendaciones[:top_n]
    else:
        # Tiene historial: usar ML + contenido
        candidatos = get_ml_recommendations(db, estudiante_id, area, top_n=top_n * 2)
        recomendaciones = []
        for cand in candidatos:
            recurso = cand['recurso']
            nivel = cand['nivel_logro_estudiante']
            explicacion = _generar_explicacion(
                estudiante, recurso, nivel, ritmo, is_cold_start=False,
                score=cand['score_ml']
            )
            cand['explicacion'] = explicacion
            cand['is_cold_start'] = False
            recomendaciones.append(cand)

        return recomendaciones[:top_n]


# ---------------------------------------------------------------------------
# Explicación interpretable
# ---------------------------------------------------------------------------

NIVEL_NOMBRE = {
    'AD': 'Logro destacado',
    'A': 'Logro esperado',
    'B': 'En proceso',
    'C': 'En inicio',
}

RITMO_NOMBRE = {
    'lento': 'ritmo lento',
    'moderado': 'ritmo moderado',
    'rapido': 'ritmo rápido',
}


def _generar_explicacion(estudiante, recurso, nivel_logro: str,
                         ritmo: str, is_cold_start: bool = False,
                         score: float | None = None) -> str:
    """Genera una explicación pedagógica de por qué se recomienda el recurso."""
    area = recurso['area_curricular']
    competencia = recurso['competencia']
    formato = recurso['formato']
    dificultad = recurso['nivel_dificultad']
    nivel_desc = NIVEL_NOMBRE.get(nivel_logro, nivel_logro)
    ritmo_desc = RITMO_NOMBRE.get(ritmo, ritmo)

    base = (
        f"Recomendado para 6.° grado en {area} ({competencia}); "
        f"ajustado al nivel literal {nivel_logro} ({nivel_desc}) "
        f"y {ritmo_desc} con formato {formato} "
        f"de dificultad {dificultad}."
    )

    if is_cold_start:
        base += (
            " [Perfil inicial] Este recurso fue seleccionado usando el perfil "
            "de desempeño y filtrado por contenido, ya que aún no hay historial "
            "de interacciones registrado."
        )
    elif score is not None and score >= 0.7:
        base += (
            f" [ML: {score:.0%} de pertinencia] El modelo predictivo indica "
            "alta probabilidad de que este recurso sea pertinente basándose "
            "en patrones de estudiantes con perfiles similares."
        )
    elif score is not None:
        base += (
            f" [ML: {score:.0%} de pertinencia] Sugerido como complemento "
            "basado en el análisis de interacciones previas."
        )

    return base


# ---------------------------------------------------------------------------
# Puntaje combinado
# ---------------------------------------------------------------------------

def calculate_combined_score(val_docente: int | None,
                             val_estudiante: int | None) -> float | None:
    """Calcula: 0.6 * docente + 0.4 * estudiante."""
    if val_docente is not None and val_estudiante is not None:
        return 0.6 * val_docente + 0.4 * val_estudiante
    elif val_docente is not None:
        return float(val_docente)
    elif val_estudiante is not None:
        return float(val_estudiante)
    return None
