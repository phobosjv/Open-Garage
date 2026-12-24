# PARAMETROS.md — Ficha central del proyecto

> Fuente única de verdad de los parámetros. Cualquier valor `{{PENDIENTE}}` se
> considera **No especificado**: si una decisión depende de él, hay que preguntar
> antes de asumir.

| Parámetro | Valor |
|---|---|
| Nombre | Taller Docs |
| Slug / carpeta | `taller-docs` |
| Versión actual | `v0.1.0` |
| Descripción | Repositorio local de documentación técnica de automoción para talleres de aficionados, con búsqueda, indexación y organización offline. |
| Tipo de proyecto | Aplicación web privada autoalojada (PWA + API) |
| Dominio | Automoción / gestión documental técnica |
| Lenguaje principal | Python 3.12 |
| Lenguajes secundarios | TypeScript, SQL |
| Framework backend | FastAPI |
| Framework frontend | React 18 + Vite |
| Base de datos | SQLite (WAL) + FTS5 + sqlite-vec (Fase 2) |
| ORM / migraciones | SQLAlchemy 2 + Alembic |
| Patrón arquitectónico | Monolito modular hexagonal (Ports & Adapters) + Clean Architecture + worker asíncrono |
| Gestor de paquetes | `uv` (backend), `npm` (frontend) |
| Runtime / versión | Python 3.12, Node 24 |
| Framework de tests | pytest (backend), Vitest + Testing Library + Playwright (frontend/E2E) |
| Linter / formateador | ruff (backend), ESLint + Prettier (frontend) |
| Type checker | mypy (backend), tsc (frontend) |
| Verificación de capas | import-linter |
| CI/CD | GitHub Actions |
| Cobertura mínima | 70 % global · 100 % en `domain/` |
| Máx. líneas por función | 40 |
| Máx. líneas por fichero | 400 |
| Complejidad ciclomática | ≤ 10 |
| Convención de commits | Conventional Commits |
| Estrategia de ramas | `main` estable + `feat/*`, `fix/*` |
| Licencia | UNLICENSED (uso privado) |
| Despliegue | Docker Compose en cualquier equipo; hoy, un servidor doméstico compartido de 4 GB (ADR-0017) |
| Acceso remoto | Red privada con Tailscale, plan gratuito (ADR-0015) |
| Presupuesto | Cero: solo servicios gratuitos |
| IA | Opcional. Local (Ollama + Qwen) si el equipo puede; si no, externa con claves de API: OpenAI, Anthropic, Gemini, NVIDIA (ADR-0011). En la instalación actual, externa (ADR-0017). La app funciona íntegramente sin ella. |
| Usuarios | Varios talleres de aficionados, aislados entre sí; documentos privados salvo que se compartan (ADR-0012, ADR-0014) |
| Repositorio | GitHub, público |
| Stakeholder técnico | Propietario de la instalación (administrador) |
| URL de documentación | `docs/` en este repositorio |
