# dwebs01BackBananaScript
## [EC-28] Informe Técnico: Pasarelas de Pago Sandbox (CLP) y Dimensionamiento de Hosting

### 1. Evaluación y Configuración de Pasarelas de Pago (Moneda CLP)
Para cubrir el flujo de transacciones en moneda local (Pesos Chilenos), se evaluaron e integraron tres modalidades complementarias:

* **Transbank Webpay Plus (Sandbox Oficial Chile):**
  * **Uso:** Pasarela online principal para tarjetas de débito, crédito y prepago.
  * **Modo:** Integración en ambiente `TEST` con credenciales de prueba estándar (`COMMERCE_CODE: 597055555532`).
  * **Mecanismo:** Flujo síncrono mediante `init_transaction` (redirección) y confirmación vía `commit_transaction` tras el retorno del cliente.
* **Mercado Pago Chile (Sandbox):**
  * **Uso:** Pasarela de checkout alternativo con soporte nativo en `CLP`.
  * **Mecanismo:** Creación de preferencias de pago con `sandbox_init_point` y gestión de estados de retorno (`success`, `failure`, `pending`).
* **Transferencia Bancaria Directa:**
  * **Uso:** Método manual/offline.
  * **Mecanismo:** Emisión de orden en estado `PENDIENTE_COMPROBANTE` con entrega de datos bancarios para depósito o transferencia electrónica.

---

### 2. Verificación y Factibilidad de Cuotas de Hosting

Se realizó el análisis de consumo y límites de cuota para la arquitectura distribuida del backend compuesta por 3 microservicios y persistencia mixta:

| Componente | Plataforma Evaluada | Cuota del Plan Gratuito / Sandbox | Consumo Proyectado y Factibilidad |
| :--- | :--- | :--- | :--- |
| **Microservicios** (`ms-catalogo`, `ms-comercio`, `ms-gestion`) | Railway / Render (Docker/Python) | • 512 MB RAM por servicio.<br>• 0.5 - 1 vCPU compartida.<br>• Hasta $5 USD crédito mensual o tier gratuito. | **Factible:** Cada microservicio Django consume entre 80 MB y 130 MB de RAM en reposo/carga moderada, manteniéndose holgadamente bajo el límite de 512 MB. |
| **Base de Datos NoSQL** (`ms-catalogo`) | MongoDB Atlas | • Cluster M0 Sandbox.<br>• 512 MB de almacenamiento.<br>• RAM y CPU compartidas sin fecha de expiración. | **Óptima:** El catálogo de productos en formato documento BSON ocupa menos de 20 MB en fase de desarrollo y evaluación académica. |
| **Base de Datos Relacional** (`ms-comercio`, `ms-gestion`) | PostgreSQL (Esquemas Segregados) | • 1 GB de almacenamiento.<br>• Conexiones concurrentes limitadas (máx 20-50). | **Factible:** La separación lógica mediante esquemas (`esquema_comercio`, `esquema_gestion`) sobre una única instancia optimiza el consumo de conexiones y almacenamiento. |

**Conclusión de Factibilidad:**  
El dimensionamiento técnico garantiza la operación continua del sistema sin incurrir en costos de infraestructura ni superar los umbrales de uso de los proveedores seleccionados.

## [EC-29] Arquitectura, Modelo de Datos y Máquina de Estados

### Versiones Oficiales Fijadas
* **Django:** `5.2.4`
* **Django REST Framework (DRF):** `3.18.3`
* **drf-spectacular (OpenAPI 3.0):** `0.30.0`
* **djangorestframework-simplejwt (Auth JWT):** `5.5.1`

---

### 1. Diagrama de Arquitectura de Microservicios

```mermaid
graph TD
    subgraph Frontend ["Capa de Presentación (Vite + React)"]
        UI["SPA React (dwebs01FrontBananaScript)"]
    end

    subgraph API_Gateway ["Capa de Comunicación"]
        GW["Reverse Proxy / API Gateway (HTTP/REST + JWT)"]
    end

    subgraph Microservicios ["Capa de Lógica de Negocio (Django DRF 5.2.4)"]
        MS_G["ms-gestion<br>(Auth, Usuarios, Auditoría)"]
        MS_C["ms-catalogo<br>(Productos, Categorías, Stock)"]
        MS_COM["ms-comercio<br>(Carritos, Órdenes, Pagos)"]
    end

    subgraph Persistencia ["Capa de Datos"]
        DB_PG[("PostgreSQL")]
        SCHEMA_G[("esquema_gestion")]
        SCHEMA_COM[("esquema_comercio")]
        DB_MGO[("MongoDB")]
        COLL_CAT[("bananascript_catalogo")]
    end

    subgraph Pasarelas_Externas ["Servicios Externos (Sandbox CLP)"]
        TBK["Transbank Webpay Plus"]
        MP["Mercado Pago API"]
    end

    UI -->|REST / JSON| GW
    GW -->|/api/v1/auth/| MS_G
    GW -->|/api/v1/catalogo/| MS_C
    GW -->|/api/v1/comercio/| MS_COM

    MS_G -->|psycopg2| SCHEMA_G
    SCHEMA_G --- DB_PG

    MS_COM -->|psycopg2| SCHEMA_COM
    SCHEMA_COM --- DB_PG

    MS_C -->|pymongo| COLL_CAT
    COLL_CAT --- DB_MGO

    MS_COM -.->|Validar Stock| MS_C
    MS_COM -.->|Validar Usuario| MS_G
    MS_COM -->|Init / Commit Transaction| TBK
    MS_COM -->|Preference Checkout| MP
```

---

### 2. Diagrama de Datos (Modelo Híbrido PostgreSQL + MongoDB)

```mermaid
erDiagram
    %% ESQUEMA GESTIÓN (PostgreSQL)
    USUARIOS {
        uuid id PK
        string email UK
        string password_hash
        string nombre
        string rol
        boolean is_active
        datetime created_at
    }

    LOGS_AUDITORIA {
        int id PK
        uuid usuario_id FK
        string accion
        string ip_origen
        datetime timestamp
    }

    USUARIOS ||--o{ LOGS_AUDITORIA : "registra"

    %% ESQUEMA COMERCIO (PostgreSQL)
    ORDENES {
        uuid id PK
        uuid usuario_id
        int total_clp
        string estado
        string metodo_pago
        string transaccion_token
        datetime created_at
    }

    ITEMS_ORDEN {
        int id PK
        uuid orden_id FK
        string producto_id
        int cantidad
        int precio_unitario_clp
        int subtotal_clp
    }

    TRANSACCIONES_PAGO {
        int id PK
        uuid orden_id FK
        string pasarela
        string codigo_autorizacion
        int monto_clp
        string estado_pasarela
        datetime fecha_pago
    }

    ORDENES ||--|{ ITEMS_ORDEN : "contiene"
    ORDENES ||--o{ TRANSACCIONES_PAGO : "procesa"

    %% CATÁLOGO (MongoDB Collection)
    PRODUCTOS_CATALOGO {
        ObjectId _id PK
        string sku UK
        string nombre
        string descripcion
        int precio_clp
        int stock_actual
        array categorias
        array imagenes
        boolean activo
    }

    ITEMS_ORDEN }o..|| PRODUCTOS_CATALOGO : "referencia (ObjectId/SKU)"
```

---

### 3. Diagrama de Estados (Ciclo de Vida de Órdenes y Pagos)

```mermaid
stateDiagram-v2
    [*] --> CARRITO_CREADO : Cliente selecciona productos

    CARRITO_CREADO --> ORDEN_PENDIENTE : Iniciar Checkout

    state ORDEN_PENDIENTE {
        [*] --> SELECCION_METODO
        SELECCION_METODO --> REDIRECCION_WEBPAY : Webpay Plus
        SELECCION_METODO --> REDIRECCION_MP : Mercado Pago
        SELECCION_METODO --> ESPERANDO_TRANSFERENCIA : Transferencia Bancaria
    }

    REDIRECCION_WEBPAY --> PAGO_APROBADO : Retorno OK (commit_token response_code = 0)
    REDIRECCION_WEBPAY --> PAGO_RECHAZADO : Tarjeta sin saldo / Cancelada
    
    REDIRECCION_MP --> PAGO_APROBADO : Webhook/IPN status = approved
    REDIRECCION_MP --> PAGO_RECHAZADO : Webhook/IPN status = rejected

    ESPERANDO_TRANSFERENCIA --> PAGO_EN_REVISION : Cliente sube comprobante
    PAGO_EN_REVISION --> PAGO_APROBADO : Admin valida depósito
    PAGO_EN_REVISION --> PAGO_RECHAZADO : Comprobante inválido

    PAGO_RECHAZADO --> ORDEN_CANCELADA : Liberar stock reservado
    ORDEN_CANCELADA --> [*]

    PAGO_APROBADO --> EN_PREPARACION : Descontar stock definitivo
    EN_PREPARACION --> ENVIADO : Despacho generado
    ENVIADO --> ENTREGADO : Recepción confirmada por cliente
    ENTREGADO --> [*]
```