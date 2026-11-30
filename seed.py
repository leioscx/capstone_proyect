"""
Script de datos semilla para el Sistema de Recomendación María Reiche.

Crea 15 estudiantes anonimizados, 2 usuarios de prueba,
30+ recursos educativos digitales e interacciones históricas.

Uso: python seed.py
"""

import os
import sys
import random
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash

# Asegurar que el directorio raíz está en el path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from models.database import (
    get_connection, init_db, create_user, create_estudiante,
    set_desempeno, create_recurso, create_recomendacion,
    update_valoracion_docente, update_valoracion_estudiante,
)

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'database.db')


def seed():
    # Eliminar BD existente
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
        print("🗑  Base de datos anterior eliminada.")

    # Inicializar tablas
    init_db(DB_PATH)
    print("✅ Tablas creadas.")

    db = get_connection(DB_PATH)

    # =========================================================================
    # 1. Estudiantes anonimizados (EST-001 a EST-015)
    # =========================================================================
    estudiantes_config = [
        # (codigo, ritmo, necesidades, desempeño {area: nivel})
        ('EST-001', 'moderado', '', {
            'Matemática': 'B', 'Comunicación': 'A', 'Ciencia y Tecnología': 'B',
            'Personal Social': 'A', 'Arte y Cultura': 'A', 'Educación Religiosa': 'A',
        }),
        ('EST-002', 'rapido', '', {
            'Matemática': 'AD', 'Comunicación': 'AD', 'Ciencia y Tecnología': 'A',
            'Personal Social': 'AD', 'Arte y Cultura': 'A', 'Educación Religiosa': 'AD',
        }),
        ('EST-003', 'lento', 'Requiere apoyo en lectura comprensiva', {
            'Matemática': 'C', 'Comunicación': 'C', 'Ciencia y Tecnología': 'B',
            'Personal Social': 'B', 'Arte y Cultura': 'B', 'Educación Religiosa': 'B',
        }),
        ('EST-004', 'moderado', '', {
            'Matemática': 'A', 'Comunicación': 'B', 'Ciencia y Tecnología': 'A',
            'Personal Social': 'B', 'Arte y Cultura': 'AD', 'Educación Religiosa': 'A',
        }),
        ('EST-005', 'rapido', '', {
            'Matemática': 'A', 'Comunicación': 'AD', 'Ciencia y Tecnología': 'AD',
            'Personal Social': 'A', 'Arte y Cultura': 'A', 'Educación Religiosa': 'A',
        }),
        ('EST-006', 'lento', 'Dificultad con operaciones matemáticas', {
            'Matemática': 'C', 'Comunicación': 'B', 'Ciencia y Tecnología': 'C',
            'Personal Social': 'B', 'Arte y Cultura': 'A', 'Educación Religiosa': 'B',
        }),
        ('EST-007', 'moderado', '', {
            'Matemática': 'B', 'Comunicación': 'B', 'Ciencia y Tecnología': 'B',
            'Personal Social': 'A', 'Arte y Cultura': 'B', 'Educación Religiosa': 'A',
        }),
        ('EST-008', 'rapido', '', {
            'Matemática': 'AD', 'Comunicación': 'A', 'Ciencia y Tecnología': 'AD',
            'Personal Social': 'AD', 'Arte y Cultura': 'AD', 'Educación Religiosa': 'AD',
        }),
        ('EST-009', 'moderado', '', {
            'Matemática': 'A', 'Comunicación': 'A', 'Ciencia y Tecnología': 'A',
            'Personal Social': 'A', 'Arte y Cultura': 'B', 'Educación Religiosa': 'A',
        }),
        ('EST-010', 'lento', 'Necesita refuerzo en ciencias', {
            'Matemática': 'B', 'Comunicación': 'C', 'Ciencia y Tecnología': 'C',
            'Personal Social': 'C', 'Arte y Cultura': 'B', 'Educación Religiosa': 'B',
        }),
        ('EST-011', 'moderado', '', {
            'Matemática': 'A', 'Comunicación': 'B', 'Ciencia y Tecnología': 'B',
            'Personal Social': 'A', 'Arte y Cultura': 'A', 'Educación Religiosa': 'B',
        }),
        ('EST-012', 'rapido', '', {
            'Matemática': 'AD', 'Comunicación': 'A', 'Ciencia y Tecnología': 'A',
            'Personal Social': 'A', 'Arte y Cultura': 'AD', 'Educación Religiosa': 'A',
        }),
        ('EST-013', 'moderado', '', {
            'Matemática': 'B', 'Comunicación': 'A', 'Ciencia y Tecnología': 'B',
            'Personal Social': 'B', 'Arte y Cultura': 'B', 'Educación Religiosa': 'A',
        }),
        # EST-014 y EST-015: SIN historial → cold start
        ('EST-014', 'moderado', 'Estudiante nuevo, sin evaluaciones previas', {
            'Matemática': 'B', 'Comunicación': 'B', 'Ciencia y Tecnología': 'B',
            'Personal Social': 'B', 'Arte y Cultura': 'B', 'Educación Religiosa': 'B',
        }),
        ('EST-015', 'lento', 'Recién transferido', {
            'Matemática': 'C', 'Comunicación': 'C', 'Ciencia y Tecnología': 'C',
            'Personal Social': 'C', 'Arte y Cultura': 'C', 'Educación Religiosa': 'C',
        }),
    ]

    est_ids = {}
    for codigo, ritmo, necesidades, desempeno in estudiantes_config:
        est_id = create_estudiante(db, codigo, '6', 'A', ritmo, necesidades)
        est_ids[codigo] = est_id
        for area, nivel in desempeno.items():
            set_desempeno(db, est_id, area, nivel)

    print(f"✅ {len(est_ids)} estudiantes anonimizados creados.")

    # =========================================================================
    # 2. Usuarios de prueba
    # =========================================================================
    create_user(db, 'docente1', generate_password_hash('docente123'), 'docente')
    create_user(db, 'EST-001', generate_password_hash('est001'), 'estudiante', est_ids['EST-001'])

    # Crear usuarios para todos los estudiantes
    for i in range(2, 16):
        codigo = f'EST-{i:03d}'
        create_user(db, codigo, generate_password_hash(f'est{i:03d}'), 'estudiante', est_ids[codigo])

    print("✅ Usuarios de prueba creados (docente1 / docente123, EST-001 / est001).")

    # =========================================================================
    # 3. Recursos educativos digitales (30+)
    # =========================================================================
    recursos = [
        # --- MATEMÁTICA ---
        ('Fracciones equivalentes – Explicación animada', 'https://www.youtube.com/watch?v=5dqN_cOlETs',
         'Matemática', 'Resuelve problemas de cantidad', 'Fracciones equivalentes', 'video', 'basico'),
        ('Problemas de fracciones con solución paso a paso', 'https://es.khanacademy.org/math/arithmetic/fraction-arithmetic',
         'Matemática', 'Resuelve problemas de cantidad', 'Operaciones con fracciones', 'lectura', 'intermedio'),
        ('Juego: Carrera de fracciones', 'https://www.educaplay.com/learning-resources/2456789/fracciones.html',
         'Matemática', 'Resuelve problemas de cantidad', 'Comparación de fracciones', 'juego interactivo', 'basico'),
        ('Ecuaciones para 6to grado', 'https://www.youtube.com/watch?v=Qyd_v3DGzTM',
         'Matemática', 'Resuelve problemas de regularidad, equivalencia y cambio', 'Ecuaciones simples', 'video', 'intermedio'),
        ('Geometría: Área y perímetro', 'https://es.khanacademy.org/math/geometry/area-and-perimeter',
         'Matemática', 'Resuelve problemas de forma, movimiento y localización', 'Área y perímetro', 'lectura', 'intermedio'),
        ('Estadística para niños – Gráficos de barras', 'https://www.youtube.com/watch?v=09Cx7xuIXig',
         'Matemática', 'Resuelve problemas de gestión de datos e incertidumbre', 'Gráficos estadísticos', 'video', 'basico'),
        ('Retos matemáticos avanzados', 'https://www.cokitos.com/juegos-de-matematicas/',
         'Matemática', 'Resuelve problemas de cantidad', 'Problemas de lógica matemática', 'juego interactivo', 'avanzado'),

        # --- COMUNICACIÓN ---
        ('Comprensión lectora – Textos narrativos', 'https://www.youtube.com/watch?v=grLGsSTidKI',
         'Comunicación', 'Lee diversos tipos de textos escritos', 'Textos narrativos', 'video', 'basico'),
        ('Tipos de texto: informativo, narrativo, argumentativo', 'https://es.khanacademy.org/ela/cc-6th-reading-vocab',
         'Comunicación', 'Lee diversos tipos de textos escritos', 'Clasificación de textos', 'lectura', 'intermedio'),
        ('Redacción de textos argumentativos', 'https://www.youtube.com/watch?v=mVpVIhXt7jY',
         'Comunicación', 'Escribe diversos tipos de textos', 'Texto argumentativo', 'video', 'avanzado'),
        ('Juego de ortografía interactivo', 'https://www.educaplay.com/learning-resources/3456789/ortografia.html',
         'Comunicación', 'Escribe diversos tipos de textos', 'Ortografía y gramática', 'juego interactivo', 'basico'),
        ('Expresión oral: Cómo hacer una exposición', 'https://www.youtube.com/watch?v=X1eNfFkxwOc',
         'Comunicación', 'Se comunica oralmente en su lengua materna', 'Exposición oral', 'video', 'intermedio'),
        ('Ficha de comprensión lectora – Fábulas', 'https://drive.google.com/file/d/1abc_comprension_lectora/view',
         'Comunicación', 'Lee diversos tipos de textos escritos', 'Fábulas y moralejas', 'ficha', 'basico'),

        # --- CIENCIA Y TECNOLOGÍA ---
        ('El sistema solar – Documental educativo', 'https://www.youtube.com/watch?v=libKVRa01L8',
         'Ciencia y Tecnología', 'Explica el mundo físico', 'Sistema solar', 'video', 'basico'),
        ('Método científico para niños', 'https://www.youtube.com/watch?v=J4vRqODTJqk',
         'Ciencia y Tecnología', 'Indaga mediante métodos científicos', 'Método científico', 'video', 'intermedio'),
        ('Ecosistemas del Perú – Lectura interactiva', 'https://es.khanacademy.org/science/biology/ecology',
         'Ciencia y Tecnología', 'Explica el mundo físico', 'Ecosistemas', 'lectura', 'intermedio'),
        ('Juego: Clasifica los seres vivos', 'https://www.educaplay.com/learning-resources/4567890/seres-vivos.html',
         'Ciencia y Tecnología', 'Explica el mundo físico', 'Clasificación de seres vivos', 'juego interactivo', 'basico'),
        ('Energías renovables – Proyecto tecnológico', 'https://www.youtube.com/watch?v=1kUE0BZtTRc',
         'Ciencia y Tecnología', 'Diseña y construye soluciones tecnológicas', 'Energías renovables', 'video', 'avanzado'),

        # --- PERSONAL SOCIAL ---
        ('Historia del Perú: Culturas preincaicas', 'https://www.youtube.com/watch?v=PE8GKKmjLvQ',
         'Personal Social', 'Construye interpretaciones históricas', 'Culturas preincaicas', 'video', 'basico'),
        ('Convivencia democrática en la escuela', 'https://www.youtube.com/watch?v=3B4kS9PkDqQ',
         'Personal Social', 'Convive y participa democráticamente', 'Convivencia escolar', 'video', 'basico'),
        ('Geografía del Perú: Regiones naturales', 'https://es.khanacademy.org/humanities/world-history',
         'Personal Social', 'Gestiona responsablemente el espacio y el ambiente', 'Regiones naturales del Perú', 'lectura', 'intermedio'),
        ('Ficha: Derechos y deberes del niño', 'https://drive.google.com/file/d/2def_derechos_nino/view',
         'Personal Social', 'Construye su identidad', 'Derechos del niño', 'ficha', 'basico'),
        ('Quiz: Historia del Tahuantinsuyo', 'https://www.educaplay.com/learning-resources/5678901/tahuantinsuyo.html',
         'Personal Social', 'Construye interpretaciones históricas', 'El Tahuantinsuyo', 'juego interactivo', 'avanzado'),

        # --- ARTE Y CULTURA ---
        ('Técnicas de dibujo para niños', 'https://www.youtube.com/watch?v=U7F4Y31VFBo',
         'Arte y Cultura', 'Crea proyectos desde los lenguajes artísticos', 'Dibujo artístico', 'video', 'basico'),
        ('Música andina del Perú – Instrumentos', 'https://www.youtube.com/watch?v=d9u5wJVPZ8Y',
         'Arte y Cultura', 'Aprecia de manera crítica manifestaciones artístico-culturales', 'Música andina', 'video', 'intermedio'),
        ('Manualidades con material reciclado', 'https://www.youtube.com/watch?v=5S2htPxp3SA',
         'Arte y Cultura', 'Crea proyectos desde los lenguajes artísticos', 'Arte con reciclaje', 'video', 'basico'),
        ('Ficha: Apreciación de obras de arte peruano', 'https://drive.google.com/file/d/3ghi_arte_peruano/view',
         'Arte y Cultura', 'Aprecia de manera crítica manifestaciones artístico-culturales', 'Arte peruano', 'ficha', 'avanzado'),

        # --- EDUCACIÓN RELIGIOSA ---
        ('Parábolas de Jesús para niños', 'https://www.youtube.com/watch?v=4uGRB5nMepg',
         'Educación Religiosa', 'Construye su identidad como persona humana', 'Parábolas', 'video', 'basico'),
        ('Valores cristianos en la vida diaria', 'https://www.youtube.com/watch?v=EZ-5gv3Xrpw',
         'Educación Religiosa', 'Asume la experiencia del encuentro personal y comunitario con Dios', 'Valores cristianos', 'video', 'basico'),
        ('Lectura: La vida de los santos', 'https://drive.google.com/file/d/4jkl_santos/view',
         'Educación Religiosa', 'Construye su identidad como persona humana', 'Vida de santos', 'lectura', 'intermedio'),
        ('Quiz: Conociendo la Biblia', 'https://www.educaplay.com/learning-resources/6789012/biblia.html',
         'Educación Religiosa', 'Asume la experiencia del encuentro personal y comunitario con Dios', 'Conocimiento bíblico', 'juego interactivo', 'intermedio'),
    ]

    rec_ids = {}
    for idx, (titulo, url, area, competencia, tema, formato, dificultad) in enumerate(recursos, 1):
        rid = create_recurso(db, titulo, url, area, competencia, tema, formato, dificultad)
        rec_ids[idx] = rid

    print(f"✅ {len(rec_ids)} recursos educativos creados.")

    # =========================================================================
    # 4. Interacciones históricas (asignaciones + valoraciones)
    # =========================================================================
    random.seed(42)
    base_date = datetime(2026, 9, 1)
    total_interacciones = 0

    # Generar interacciones para EST-001 a EST-013 (no para EST-014/015: cold start)
    for est_code in [f'EST-{i:03d}' for i in range(1, 14)]:
        est_id = est_ids[est_code]
        # Cada estudiante recibe 3-6 recursos aleatorios
        n_recursos = random.randint(3, 6)
        recurso_indices = random.sample(range(1, len(rec_ids) + 1), n_recursos)

        for rec_idx in recurso_indices:
            recurso_id = rec_ids[rec_idx]
            fecha_offset = random.randint(0, 60)
            explicacion = f"Recurso asignado automáticamente para {est_code}"

            recom_id = create_recomendacion(db, est_id, recurso_id, explicacion, 'docente')

            # Simular valoración del docente (80% de las veces)
            if random.random() < 0.8:
                val_doc = random.choice([2, 3, 3, 4, 4, 4, 5, 5])
                update_valoracion_docente(db, recom_id, val_doc)

            # Simular completado y valoración del estudiante (60% de las veces)
            if random.random() < 0.6:
                db.execute(
                    "UPDATE recomendaciones SET estado = 'completado', fecha_completado = ? WHERE id = ?",
                    ((base_date + timedelta(days=fecha_offset + random.randint(1, 7))).isoformat(), recom_id),
                )
                db.commit()
                val_est = random.choice([2, 3, 3, 4, 4, 5, 5])
                update_valoracion_estudiante(db, recom_id, val_est)

            total_interacciones += 1

    print(f"✅ {total_interacciones} interacciones históricas creadas.")

    db.close()

    # =========================================================================
    # 5. Entrenar el modelo inicial
    # =========================================================================
    try:
        from services.ml_model import train_model
        result = train_model(DB_PATH)
        if result['status'] == 'ok':
            print(f"✅ Modelo Random Forest entrenado: {result['message']}")
            if result.get('accuracy'):
                print(f"   Precisión: {result['accuracy']:.2%}")
        else:
            print(f"⚠️  Modelo: {result['message']}")
    except Exception as e:
        print(f"⚠️  No se pudo entrenar el modelo: {e}")

    print("\n🎉 ¡Datos semilla cargados exitosamente!")
    print("=" * 50)
    print("Credenciales de prueba:")
    print("  Docente:     docente1  / docente123")
    print("  Estudiante:  EST-001   / est001")
    print("=" * 50)
    print("Ejecuta: python app.py")


if __name__ == '__main__':
    seed()
