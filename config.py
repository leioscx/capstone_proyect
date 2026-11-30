"""Configuración central de la aplicación."""
import os
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-secret-key-cambiar-en-produccion')
    DATABASE_PATH = os.environ.get(
        'DATABASE_PATH',
        os.path.join(BASE_DIR, 'database.db')
    )
    WTF_CSRF_ENABLED = True
    MODEL_PATH = os.path.join(BASE_DIR, 'modelo_rf.joblib')
    # Áreas curriculares de 6.° grado de primaria
    AREAS_CURRICULARES = [
        'Matemática',
        'Comunicación',
        'Ciencia y Tecnología',
        'Personal Social',
        'Arte y Cultura',
        'Educación Religiosa',
    ]
    ESCALA_CALIFICACION = ['AD', 'A', 'B', 'C']
    RITMOS_APRENDIZAJE = ['lento', 'moderado', 'rapido']
    FORMATOS_RECURSO = ['video', 'juego interactivo', 'ficha', 'lectura']
    NIVELES_DIFICULTAD = ['basico', 'intermedio', 'avanzado']
