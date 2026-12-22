# Contratos — `<modulo>`

> **Fuente de verdad** (`API-R001`). No se modifica un contrato existente sin
> autorización explícita. Añadir es posible; cambiar o quitar, no.

## Puertos

### `<NombrePort>`

```python
class NombrePort(Protocol):
    def metodo(self, ...) -> ...: ...
```

| Método | Precondiciones | Postcondiciones | Errores |
|---|---|---|---|

## Endpoints HTTP

### `GET /api/v1/<recurso>`

**Autorización:** sesión válida | rol `admin`

**Parámetros**

| Nombre | Tipo | Obligatorio | Descripción |
|---|---|---|---|

**Respuesta 200**

```json
{}
```

**Errores**

| Código | `error.code` | Cuándo |
|---|---|---|

## Esquema de datos

| Tabla | Columna | Tipo | Nulo | Notas |
|---|---|---|---|---|

## Eventos

| Evento | Cuándo se emite | Payload | Quién escucha |
|---|---|---|---|
