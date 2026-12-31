# Documentación Técnica — Backend E-Commerce de Mascotas

Diagrama Entidad-Relación

```mermaid
erDiagram
    USERS ||--o{ CARTS : "tiene"
    USERS ||--o{ INVOICES : "realiza"
    CARTS ||--o{ CART_ITEMS : "contiene"
    PRODUCTS ||--o{ CART_ITEMS : "esta en"
    INVOICES ||--o{ INVOICE_ITEMS : "detalla"
    PRODUCTS ||--o{ INVOICE_ITEMS : "aparece en"
    CARTS |o--o| INVOICES : "se convierte en"

    USERS {
        int id PK
        varchar(50) username UK
        varchar(255) password
        varchar(20) role
        timestamptz created_at
    }

    PRODUCTS {
        int id PK
        varchar(100) name
        varchar(255) description
        numeric(10_2) price
        int stock
        date date_of_entry
    }

    CARTS {
        int id PK
        int user_id FK
        varchar(20) status
        timestamptz created_at
        timestamptz updated_at
    }

    CART_ITEMS {
        int id PK
        int cart_id FK
        int product_id FK
        int quantity
    }

    INVOICES {
        int id PK
        varchar(30) invoice_number UK
        int user_id FK
        int cart_id FK_UK
        varchar(20) status
        numeric(12_2) total
        varchar(255) billing_street
        varchar(100) billing_city
        varchar(20) billing_zip_code
        varchar(20) payment_method
        varchar(100) payment_reference
        varchar(100) payment_holder_name
        timestamptz created_at
        timestamptz returned_at
    }

    INVOICE_ITEMS {
        int id PK
        int invoice_id FK
        int product_id FK
        varchar(100) product_name
        numeric(10_2) unit_price
        int quantity
        numeric(12_2) subtotal
    }
```

Relaciones principales:
- Un usuario puede tener muchos carritos y muchas facturas (1 a muchos).
- Un carrito puede tener muchos productos y un producto puede estar en muchos carritos a través de la tabla intermedia cart_items (muchos a muchos).
- Una factura detalla muchos productos y un producto puede aparecer en muchas facturas a través de invoice_items (muchos a muchos).
- Un carrito se convierte en máximo una factura (0..1 a 0..1), y cart_id puede quedar vacío si un administrador crea una factura manual.

## Normalización (1FN, 2FN y 3FN)

1. Primera Forma Normal (datos indivisibles): Cada campo guarda un único dato concreto. Por ejemplo, en lugar de guardar una lista de productos dentro de un mismo campo, usamos tablas intermedias (cart_items e invoice_items). Del mismo modo, la dirección de facturación se divide en calle, ciudad y código postal.
2. Segunda Forma Normal (sin redundancias parciales): Todas las tablas cuentan con un identificador único (id). Además, en los carritos y facturas nos aseguramos de que un mismo producto no se duplique por error en el mismo registro, garantizando que cada fila pertenezca por completo a su entidad.
3. Tercera Forma Normal (sin dependencias innecesarias): Unificamos a los clientes y administradores en una sola tabla users, diferenciándolos mediante un campo de rol (admin o client), lo que evita duplicar estructuras idénticas.

Un detalle importante sobre el historial de ventas: En las facturas guardamos el nombre y el precio que tenía el producto en ese momento exacto. Esto no es un error de diseño, si el precio de un artículo cambia en el futuro, las facturas pasadas deben seguir reflejando exactamente lo que el cliente pagó.


## Deciciones Técnicas

1. Reglas de seguridad desde la base de datos: Configuramos validaciones directamente en PostgreSQL para impedir precios negativos, inventarios menores a cero o cantidades inválidas. Así, incluso si fallara el código de la aplicación, los datos siempre permanecen íntegros.

2. Protección del historial de ventas: Si se elimina un producto que nunca se ha vendido, se limpia automáticamente de los carritos abiertos. En cambio, si el producto ya aparece en una factura, el sistema impide borrarlo para no dañar el registro contable.

3. Una factura por carrito: Esto garantiza a nivel de base de datos que un mismo carrito jamás pueda facturarse dos veces, aunque también permitimos que un administrador cree facturas manualmente sin depender de un carrito previo.

4. Control de inventario en tiempo real: Cuando se procesa una compra o una devolución, todo ocurre como una operación única e indivisible. Bloqueamos temporalmente los productos involucrados (siempre en el mismo orden) para evitar que dos clientes compren la última unidad al mismo tiempo y para prevenir bloqueos del sistema. Si un artículo se queda sin stock a mitad del proceso, todo se revierte automáticamente sin dejar cobros ni descuentos a medias. Si un administrador elimina una factura que sigue en estado paid, el stock descontado se restaura antes de borrarla y si ya estaba en estado returned no se vuelve a sumar.


## Sesugirdad

1. Usamos tokens JWT RS256 (una llave privada para crear el pase y una pública para verificarlo), todos con fecha de expiración obligatoria. Las llaves .pem no se suben al repositorio y cada persona genera las suyas ejecutando generate_keys.py.

2. Las contraseñas nunca se guardan como texto visible; se encriptan antes de almacenarse y jamás se incluyen en las respuestas del sistema.

3. El primer administrador se genera de forma segura mediante un script inicial y únicamente un administrador puede crear a otros. Un administrador no puede eliminarse ni quitarse su propio rol para no dejar el sistema sin administradores. Además, verificamos siempre que cada cliente solo pueda ver, editar o devolver sus propios carritos y facturas.

4. Por seguridad, el sistema nunca almacena números completos de tarjeta ni códigos; solo registra el método de pago, el titular y una referencia (como el número de comprobante SINPE o los últimos 4 dígitos).


## Organización del código

1. La aplicación se construye mediante una función central (create_app()), lo que evita conexiones prematuras a la base de datos o a Redis y facilita enormemente la ejecución de pruebas aisladas.

2. La lógica de negocio vive de forma independiente al servidor web. Si ocurre un error, se lanza una excepción clara que un manejador central traduce automáticamente en una respuesta ordenada para el usuario.


## Redis
Cada respuesta indica si vino de la memoria caché (HIT) o de la base de datos (MISS).

1. Listado y detalle de productos: 5 minutos debido a que es lo que más consultan los usuarios al navegar, pero tiene un tiempo corto porque el stock y los precios pueden cambiar.

2. Listado y detalle de facturas: 10 minutos ya que son registros que rara vez cambian una vez emitidos. Cada usuario ve solo sus propios datos y siempre validamos permisos antes de responder.

Solo estas 2 cosas se guardan en cache. El sistema borra manualmente la caché cada vez que un dato se modifica, establecer un tiempo límite de vida actúa como respaldo. De esta manera se evita mostrar información desactualizada ante cualquier fallo momentáneo de conexión y mantenemos la memoria limpia de datos antiguos.

Datos sensibles como usarios, sesiones y carritos de compra no se guardan en caché, debido a permisos y calculos de inventario.

## Pruebas automatizadas

Las pruebas corren en una base de datos temporal en memoria (con las mismas que producción) y un simulador de Redis. Además se realizarón 26 pruebas tanto los casos exitosos como los posibles errores: permisos de acceso, falta de inventario, integridad histórica de las facturas, devoluciones duplicadas, vencimiento de caché y continuidad del servicio si Redis falla.

Mediante el archivo run_tests.py, se ejecutan todas las pruebas de forma automática y obtenemos un resumen claro del estado general del proyecto.