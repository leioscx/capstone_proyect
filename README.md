# 📚 Sistema de Recomendación de Recursos Educativos Digitales

**Colegio María Reiche – Chorrillos**
*6.° Grado de Educación Primaria*

Sistema web basado en Machine Learning que recomienda recursos educativos digitales personalizados según el perfil de desempeño de cada estudiante, respetando la escala de calificación literal del Currículo Nacional del Perú (AD, A, B, C) y las leyes de protección de datos de menores.

---

## 🏗️ Arquitectura

```
capstone_proyect/
├── app.py                  # Punto de entrada Flask
├── config.py               # Configuración central
├── seed.py                 # Datos semilla
├── requirements.txt        # Dependencias
├── Procfile                # Despliegue en Render/Gunicorn
├── .env.example            # Variables de entorno
│
├── models/                 # Capa de datos (SQLite)
│   └── database.py
│
├── services/               # Capa de inteligencia (ML)
│   ├── preprocessing.py    # Preprocesamiento con Pandas
│   ├── ml_model.py         # Random Forest (Scikit-learn)
│   └── recommender.py      # Motor híbrido de recomendación
│
├── routes/                 # Capa de aplicación
│   ├── auth.py             # Autenticación (Flask-Login)
│   ├── docente.py          # Rutas del docente
│   └── estudiante.py       # Rutas del estudiante
│
├── templates/              # Capa de presentación (Jinja2 + Bootstrap 5)
│   ├── base.html
│   ├── login.html
│   ├── docente/
│   │   ├── dashboard.html
│   │   ├── estudiantes.html
│   │   ├── recursos.html
│   │   ├── recomendar.html
│   │   └── historial.html
│   └── estudiante/
│       ├── inicio.html
│       ├── progreso.html
│       └── historial.html
│
├── static/css/style.css    # Estilos personalizados
│
└── tests/                  # Pruebas (Pytest)
    ├── conftest.py
    └── test_app.py
```

---

## 🚀 Instalación y Ejecución Local

### Requisitos previos
- Python 3.10 o superior
- pip

### Pasos

```bash
# 1. Clonar o descargar el proyecto
cd capstone_proyect

# 2. Crear entorno virtual (recomendado)
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # Linux/Mac

# 3. Instalar dependencias
pip install -r requirements.txt

# 4. Configurar variables de entorno (opcional)
copy .env.example .env
# Editar .env si se desea cambiar SECRET_KEY

# 5. Cargar datos semilla
python seed.py

# 6. Ejecutar la aplicación
python app.py

# 7. Abrir en el navegador
# http://127.0.0.1:5000
```

---

## 🔐 Credenciales de Prueba

| Rol        | Usuario     | Contraseña  | Acceso                      |
|------------|-------------|-------------|-----------------------------|
| Docente    | `docente1`  | `docente123`| `/docente/dashboard`        |
| Estudiante | `EST-001`   | `est001`    | `/estudiante/inicio`        |

> Todos los estudiantes (EST-001 a EST-015) tienen contraseña `est###` donde `###` es su número (ej: `est002`, `est003`, etc.)

---

## 🧪 Ejecutar Pruebas

```bash
pytest tests/ -v
```

### Pruebas implementadas (8 PU)

| ID   | Descripción                                              |
|------|----------------------------------------------------------|
| PU01 | Hashing de contraseñas y validación de login             |
| PU02 | Persistencia anonimizada sin datos personales            |
| PU03 | Preprocesamiento con Pandas (nulos, escala literal)      |
| PU04 | Predicción válida del modelo Random Forest               |
| PU05 | Recomendaciones en escenario de cold start               |
| PU06 | Filtrado basado en contenido (área, grado, dificultad)   |
| PU07 | Reordenamiento dinámico tras valoraciones (1-5 ⭐)       |
| PU08 | Registro histórico de recomendaciones y asignaciones     |

### Pruebas de rendimiento (50 usuarios simultáneos)

```bash
pytest tests/test_performance.py -v -s
```

| ID   | Descripción                                                           |
|------|-----------------------------------------------------------------------|
| PR01 | 50 inicios de sesión y carga de `/estudiante/inicio` simultáneos      |
| PR02 | 50 solicitudes HTTP simultáneas a recomendaciones y progreso          |
| PR03 | 50 escrituras concurrentes en SQLite (valoración 1-5 ⭐ + completado) |
| PR04 | Benchmark de throughput del motor híbrido con 50 hilos simultáneos    |

---

## 📋 Funcionalidades

### Docente
- **Dashboard** con estadísticas y estado del modelo ML
- **Gestión de estudiantes** anonimizados (CRUD)
- **Catálogo de recursos** educativos digitales (CRUD)
- **Recomendación inteligente** con caja de interpretabilidad pedagógica
- **Asignación** de recursos con valoración de pertinencia (1-5 ⭐)
- **Historial** completo con filtros y puntaje combinado
- **Reentrenamiento** del modelo Random Forest

### Estudiante
- **Inicio** con recursos asignados y recomendados
- **Apertura** de recursos en nueva pestaña
- **Marcar completado** y valorar de 1-5 ⭐
- **Progreso** con barras de avance por área
- **Historial** de recursos completados

### Motor de Recomendación
- **Filtrado basado en contenido**: Respeta área, grado, competencia y nivel de logro
- **Random Forest**: Clasifica pertinencia usando historial de interacciones
- **Mitigación de cold start**: Funciona sin historial usando perfil inicial
- **Puntaje combinado**: `0.6 × docente + 0.4 × estudiante`
- **Interpretabilidad**: Cada recomendación explica por qué fue sugerida

---

## 🔒 Privacidad

Cumple con:
- **Ley N.° 29733** (Protección de Datos Personales)
- **Ley N.° 27337** (Código de los Niños y Adolescentes)

Los estudiantes se identifican **únicamente** por código anonimizado (`EST-001`, `EST-002`, etc.). No se almacenan nombres, apellidos, DNI ni ningún dato personal.

---

## 🌐 Despliegue en Render

El proyecto incluye `Procfile` para despliegue con Gunicorn:

```
web: gunicorn app:app
```

Variables de entorno requeridas en producción:
- `SECRET_KEY`: Clave secreta segura
- `DATABASE_PATH`: Ruta a la base de datos

---

## 🛠️ Stack Tecnológico

| Componente        | Tecnología                          |
|-------------------|-------------------------------------|
| Backend           | Python 3.10+, Flask 3.0             |
| Autenticación     | Flask-Login, Werkzeug Security      |
| Seguridad         | Flask-WTF (CSRF)                    |
| Machine Learning  | Scikit-learn (Random Forest)        |
| Datos             | Pandas, Joblib                      |
| Base de datos     | SQLite                              |
| Frontend          | Bootstrap 5, Jinja2, HTML5, CSS3    |
| Pruebas           | Pytest                              |
| Producción        | Gunicorn                            |
