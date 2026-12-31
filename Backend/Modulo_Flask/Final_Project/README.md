

## Estructura del proyecto

Final_Project/
├── config.py          # Variables de entorno y configuración
├── db_connection.py   # Conexión a PostgreSQL y creación de tablas
├── models.py          # Tablas de la base de datos (SQLAlchemy)
├── exceptions.py      # Errores personalizados
├── generate_keys.py   # Genera las llaves RSA para los tokens (se corre una vez)
├── jwt_manager.py     # Crea y valida los tokens JWT
├── auth.py            # Protección de rutas y permisos por rol
├── validators.py      # Validación de datos de entrada
├── cache.py           # Manejo de caché con Redis
├── managers/          # Lógica principal del negocio
├── routes/            # Endpoints separados por módulo
├── main.py            # Archivo principal para levantar el servidor
├── seed_admin.py      # Crea el usuario admin inicial
├── tests/             # Pruebas unitarias
├── run_tests.py       # Corre todas las pruebas y muestra un resumen
├── requirements.txt   # Librerías necesarias
└── DOCS.md            # Documentación técnica y ERD
```

---

## Qué necesitas antes de empezar

* **Python 3.14 o superior
* **PostgreSQL** corriendo en tu máquina con una base de datos vacía (por defecto se llama `final_project`).
* **Redis** *(opcional: si no lo tienes instalado o encendido, la API igual funciona usando solo PostgreSQL)*.

---

## Instalación

Entra a la carpeta `Final_Project/` y crea el entorno virtual:

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Linux / macOS:**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

---

## Configuración

Todo se configura en `config.py` usando variables de entorno. Ya trae valores por defecto para trabajar en local (incluyendo localhost y 6379 para Redis), así que solo tienes que cambiarlos si tu base de datos o Redis usan otras credenciales:

| Variable | Por defecto | Para qué sirve |
| --- | --- | --- |
| `DB_NAME` / `DB_USER` / `DB_PASSWORD` | `final_project` / `postgres` / `1234` | Credenciales de PostgreSQL |
| `DB_HOST` / `DB_PORT` | `localhost` / `5432` | Ubicación de PostgreSQL |
| `REDIS_HOST` / `REDIS_PORT` / `REDIS_DB` | `localhost` / `6379` / `0` | Conexión a Redis (opcional) |
| `REDIS_PASSWORD` | *(vacío)* | Contraseña de Redis (si tiene) |
| `PRODUCT_CACHE_TTL` / `INVOICE_CACHE_TTL` | `300` / `600` | Tiempo en caché (segundos) para productos y facturas |
| `JWT_TOKEN_DURATION_MINUTES` | `60` | Duración de la sesión en minutos |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | `admin` / `1234` | Datos del primer administrador |

Si necesitas cambiar algo rápido en PowerShell antes de correr el proyecto:

```powershell
$env:DB_NAME = "final_project"
$env:DB_PASSWORD = "tu_password"
$env:REDIS_HOST = "tu_host_redis"
$env:REDIS_PORT = "6379"
$env:REDIS_PASSWORD = "tu_password_redis"
```

> **Ojo con PostgreSQL:** Solo crea la base de datos vacía. No hace falta crear tablas a mano ni correr scripts SQL; el proyecto las crea solas al arrancar.

---

## Cómo levantar el servidor

Con el entorno virtual activo dentro de `Final_Project/`, corre estos 3 pasos en orden:

1. **Generar las llaves de seguridad (solo la primera vez):**

   ```powershell
   python generate_keys.py
   ```

   Esto crea la carpeta `keys/` con `private_key.pem` y `public_key.pem`. Estas llaves no vienen en el repositorio porque el `.gitignore` ignora los archivos `*.pem` para no subir la llave privada a GitHub, así que cada persona genera las suyas al clonar el proyecto. Funcionan en pareja con RS256: `private_key.pem` firma los tokens al registrarse o iniciar sesión y `public_key.pem` verifica que los tokens sean válidos en cada petición.

2. **Crear las tablas y el admin inicial:**

   ```powershell
   python seed_admin.py
   ```

   Crea el usuario `admin` (clave `1234`). Si lo corres varias veces no pasa nada, no lo duplica.

3. **Iniciar el servidor:**

   ```powershell
   python main.py
   ```

   Listo, queda corriendo en `http://127.0.0.1:5000`. Puedes abrir esa dirección en el navegador o Postman para confirmar que responde.

---

## Endpoints principales

Para las rutas protegidas hay que enviar el header `Authorization: Bearer <token>`.

**Autenticación y Usuarios**

* `GET /` *(Público)* — Revisa si el servidor está activo.
* `POST /register` y `POST /login` *(Público)* — Registro de clientes e inicio de sesión (devuelven el JWT).
* `GET /me` *(Admin, Cliente)* — Datos del usuario logueado.
* `GET`, `POST`, `PUT`, `DELETE /users` y `/users/<id>` *(Solo Admin)* — Gestión completa de usuarios (un admin no puede eliminarse ni quitarse su propio rol).

**Productos** *(las consultas `GET` usan caché de 5 min; crear, editar o borrar lo limpia)*

* `GET /products` y `GET /products/<id>` *(Admin, Cliente)* — Ver catálogo o un producto puntual.
* `POST /products`, `PUT /products/<id>`, `DELETE /products/<id>` *(Solo Admin)* — Crear, editar o borrar productos (no deja borrar si ya está en una factura).

**Carritos**

* `POST /carts` y `GET /carts` *(Admin, Cliente)* — Crear carrito o listar los existentes (puedes filtrar con `?status=open` o `completed`).
* `GET /carts/<cart_id>` y `DELETE /carts/<cart_id>` *(Admin o dueño)* — Ver detalle/total estimado o borrar carrito abierto.
* `POST /carts/<cart_id>/items`, `PUT` y `DELETE /carts/<cart_id>/items/<product_id>` *(Admin o dueño)* — Agregar, cambiar cantidad o quitar productos.

**Facturas y Devoluciones** *(los `GET` usan caché de 10 min)*

* `POST /carts/<cart_id>/checkout` *(Admin o dueño)* — Cierra el carrito, descuenta stock y genera la factura.
* `GET /invoices` y `GET /invoices/<invoice_number>` *(Admin o dueño)* — Ver historial o detalle de factura (admin puede filtrar por `?user_id=` y `?status=`).
* `POST /invoices/<invoice_number>/return` *(Admin o dueño)* — Procesa una devolución y devuelve el stock.
* `POST /invoices`, `PUT` y `DELETE /invoices/<invoice_number>` *(Solo Admin)* — Crear factura directa, editar datos de pago/dirección o eliminarla (si sigue en estado paid, devuelve el stock antes de borrarla).

**Ejemplo de JSON para el checkout (`POST /carts/<cart_id>/checkout`):**

```json
{
  "billing_address": {
    "street": "Avenida Central 123",
    "city": "San José",
    "zip_code": "10101"
  },
  "payment": {
    "method": "sinpe",
    "reference": "SINPE-20261226-001",
    "holder_name": "Oscar Pérez"
  }
}
```

---

## Pruebas unitarias

Las pruebas usan una base de datos SQLite en memoria y un Redis simulado, así que puedes correrlas sin miedo: no tocan tu PostgreSQL ni necesitan que tengas servicios encendidos.

Para correrlas y ver un resumen limpio:

```powershell
python run_tests.py
```

Si quieres guardar ese resultado en un archivo:

```powershell
python run_tests.py --output test_report.txt
```

O directamente con pytest:

```powershell
pytest -v
```