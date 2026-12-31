"""Punto de entrada de la API.

    uvicorn app.main:create_app --factory --no-access-log

Los routers de cada contexto se registran aqui conforme se implementan (E2-E12), siempre
dentro de `protected_router`. Este modulo no contiene logica de negocio (ARCH-R006).
"""

from __future__ import annotations

from fastapi import APIRouter, FastAPI

from app.config import Settings, get_settings
from app.container import Container
from app.contexts.customers.adapters.routes import (
    create_customer_searches_router,
    create_customers_router,
)
from app.contexts.documents.adapters.annotation_routes import create_annotations_router
from app.contexts.documents.adapters.document_routes import (
    create_category_counts_router,
    create_documents_router,
)
from app.contexts.documents.adapters.expiry_routes import create_expiry_router
from app.contexts.documents.adapters.preparation_routes import create_preparation_router
from app.contexts.documents.adapters.search_routes import (
    create_document_searches_router,
    create_inner_searches_router,
)
from app.contexts.documents.adapters.upload_routes import (
    create_document_settings_router,
    create_uploads_router,
)
from app.contexts.identity.adapters.access_routes import (
    create_access_router,
    protected_router,
)
from app.contexts.identity.adapters.installation_routes import (
    create_installation_admin_router,
    create_installation_router,
)
from app.contexts.identity.adapters.management_routes import (
    create_accounts_router,
    create_workshops_router,
)
from app.contexts.identity.domain.session import LIFETIME as SESSION_LIFETIME
from app.contexts.jobs.adapters.routes import create_jobs_router
from app.contexts.ops.adapters.destination_routes import (
    create_destination_router,
    create_remote_backups_router,
)
from app.contexts.ops.adapters.import_routes import create_imports_router
from app.contexts.ops.adapters.routes import create_backups_router
from app.contexts.ops.adapters.system_routes import create_system_router
from app.contexts.taxonomy.adapters.routes import create_categories_router
from app.contexts.vehicles.adapters.model_routes import create_brands_router, create_models_router
from app.contexts.vehicles.adapters.photo_routes import create_photos_router
from app.contexts.vehicles.adapters.unit_routes import (
    create_vehicle_searches_router,
    create_vehicles_router,
)
from app.platform.auth import SessionCookieMiddleware
from app.platform.health import check_database, check_storage, create_health_router
from app.platform.http import install_http_conventions
from app.platform.logging import configure_logging

# La de la API, que solo cambia si cambia la API. La de la entrega es la de app.version (ADR-0028):
# si fuera esa, el contrato congelado cambiaria en cada entrega.
_API_VERSION = "0.1.0"


def create_app(settings: Settings | None = None, container: Container | None = None) -> FastAPI:
    container = container or Container(settings or get_settings())
    settings = container.settings
    configure_logging(settings.log_level)

    # SEC-R005: la documentacion interactiva no exige sesion, asi que solo existe
    # en desarrollo.
    docs = settings.is_development
    app = FastAPI(
        title="Open Garage",
        description="Repositorio local de documentacion tecnica de automocion",
        version=_API_VERSION,
        docs_url="/api/docs" if docs else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs else None,
    )
    install_http_conventions(app, container.maintenance.is_on)
    # Al anadirla la ultima envuelve a todo: la cookie va tambien con un error inesperado.
    app.add_middleware(
        SessionCookieMiddleware,
        secure=settings.session_cookie_secure,
        max_age=int(SESSION_LIFETIME.total_seconds()),
    )
    app.include_router(
        create_health_router(
            {
                "database": lambda: check_database(container.engine),
                "storage": lambda: check_storage(settings.storage_root),
            }
        )
    )
    app.include_router(create_access_router(container.access))
    # El nombre y el logo se ven antes de entrar (IDN-R018).
    app.include_router(create_installation_router(container.branding))
    app.include_router(_protected_routes(container))
    return app


def _protected_routes(container: Container) -> APIRouter:
    """Todo lo que exige haber entrado, de cualquier contexto (IDN-R012)."""
    router = protected_router(container.access)
    router.include_router(create_accounts_router(container.accounts))
    router.include_router(create_workshops_router(container.workshops))
    router.include_router(create_installation_admin_router(container.branding))
    router.include_router(create_categories_router(container.categories))
    router.include_router(create_brands_router(container.vehicle_models))
    router.include_router(create_models_router(container.vehicle_models))
    router.include_router(create_vehicles_router(container.vehicle_units))
    router.include_router(create_vehicle_searches_router(container.vehicle_units))
    router.include_router(create_photos_router(container.vehicle_photos))
    router.include_router(create_customers_router(container.customers))
    router.include_router(create_customer_searches_router(container.customers))
    preparations = container.preparations
    router.include_router(create_documents_router(container.documents, preparations))
    router.include_router(create_expiry_router(container.documents, preparations))
    router.include_router(create_category_counts_router(container.documents))
    router.include_router(create_document_searches_router(container.searches, preparations))
    router.include_router(create_inner_searches_router(container.searches))
    router.include_router(create_uploads_router(container.uploads, preparations))
    router.include_router(create_preparation_router(preparations))
    router.include_router(create_annotations_router(container.annotations))
    router.include_router(create_document_settings_router(container.uploads))
    router.include_router(create_jobs_router(container.queue))
    router.include_router(create_backups_router(container.backup_panel, container.export_backup))
    router.include_router(create_imports_router(container.import_backup))
    router.include_router(create_destination_router(container.manage_destination))
    router.include_router(create_remote_backups_router(container.fetch_backup))
    router.include_router(create_system_router(container.system_status, container.admin_action_log))
    return router
