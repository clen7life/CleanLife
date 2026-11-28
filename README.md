# BrilloPlus – API RESTful (Python) + Frontend Vue.js

Proyecto de una empresa de productos de limpieza, dividido en dos partes:

```
brilloplus-vue/
├── server.py          ← Backend: API RESTful + base de datos SQLite (Python)
└── public/
    ├── index.html     ← HTML base
    ├── app.js         ← Frontend en Vue 3 (consume la API)
    └── style.css      ← Estilos
```

## Ejecutar en Visual Studio Code
1. Instala Python 3 (marca "Add Python to PATH") y la extensión **Python** en VS Code.
2. *Archivo → Abrir carpeta* → `brilloplus-vue`.
3. En la terminal (`Ctrl+ñ` o `` Ctrl+` ``): `python server.py`
4. Abre http://localhost:8000 (necesitas internet: Vue se carga desde un CDN).
5. Panel de administración: botón "Administración" del pie de página. Clave de ejemplo: `cambiar123`.

## API RESTful
| Método | Ruta | Descripción | ¿Requiere login? |
|---|---|---|---|
| GET | `/api/categorias` | Lista de categorías | No |
| GET | `/api/productos?cat=Hogar&q=cloro` | Lista/filtra productos | No |
| GET | `/api/productos/{id}` | Un producto | No |
| POST | `/api/productos` | Crear producto | Sí |
| PUT | `/api/productos/{id}` | Actualizar producto | Sí |
| DELETE | `/api/productos/{id}` | Eliminar producto | Sí |
| POST | `/api/mensajes` | Enviar mensaje de contacto | No (limitado) |
| GET | `/api/mensajes` | Ver mensajes recibidos | Sí |
| DELETE | `/api/mensajes/{id}` | Borrar mensaje | Sí |
| POST | `/api/login` | Body `{"clave": "..."}` → devuelve `{"token": "..."}` | No (limitado) |

Los datos viajan en JSON. Los códigos de estado siguen el estándar: 200 OK, 201 creado,
204 sin contenido, 400 datos inválidos, 401 no autorizado, 404 no existe, 429 demasiados intentos.

Probar la API sin el frontend (por ejemplo con curl):
```
curl http://localhost:8000/api/productos
curl -X POST http://localhost:8000/api/login -H "Content-Type: application/json" -d "{\"clave\":\"cambiar123\"}"
```

## Seguridad aplicada (para tu informe)
| Amenaza | Defensa en el proyecto |
|---|---|
| **Inyección SQL** | Todas las consultas usan parámetros (`?`), nunca se concatena texto del usuario |
| **XSS** (scripts inyectados) | Vue escapa todo con `{{ }}`; no se usa `v-html`; cabecera **Content-Security-Policy** |
| **Fuerza bruta** | Máx. 5 intentos de login fallidos por IP cada 5 min (error 429) |
| **Spam** | Máx. 5 mensajes por minuto por IP |
| **Acceso no autorizado** | Token firmado con HMAC-SHA256 que expira en 8 h; rutas de admin lo exigen |
| **Datos inválidos** | Validación de tipo, longitud y rango en el servidor (no solo en el navegador) |
| **Path traversal** (`../`) | Los archivos estáticos solo se sirven dentro de `public/` |
| **Clickjacking** | `X-Frame-Options: DENY` y `frame-ancestors 'none'` |
| **Sniffing de tipos** | `X-Content-Type-Options: nosniff` |
| **Filtración de errores** | Los fallos internos devuelven un mensaje genérico, el detalle va al log |
| **Secretos en el código** | Contraseña y clave secreta se leen de variables de entorno |
| **Tráfico en claro** | Al publicar, usar **HTTPS** (el hosting lo ofrece) |

Limitaciones que conviene mencionar: el token se guarda en `sessionStorage` (un XSS podría leerlo;
por eso la CSP y no usar `v-html`); la contraseña de admin es única; en producción se
añadiría hash de contraseñas con usuarios en base de datos, 2FA y respaldos.

## Variables de entorno (cambiarlas al publicar)
`ADMIN_PASSWORD`, `SECRET_KEY` (texto largo aleatorio), `DB_PATH`, `PORT`, y `TRUST_PROXY=1`
si el hosting usa proxy inverso.

Windows (PowerShell): `$env:ADMIN_PASSWORD="mi-clave-fuerte"; python server.py`

## Cambiar el frontend por React o Angular
La API es independiente del frontend: React, Angular o Vue solo necesitan hacer `fetch` a los
mismos endpoints. Con Angular o React (Vite) se compila a `dist/` y esa carpeta se copia a `public/`.
Del mismo modo, el backend `server.py` podría reescribirse en Java (Spring Boot) manteniendo
la misma tabla de endpoints.

## Publicar
Ver el README anterior: hosting con Python (Render, Railway, Fly.io o VPS), comando `python server.py`,
disco persistente para `DB_PATH` (o PostgreSQL) y dominio con HTTPS.
