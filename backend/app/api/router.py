from fastapi import APIRouter
from app.api.auth import router as auth_router
from app.api.workspaces import router as workspaces_router
from app.api.documents import router as documents_router
from app.api.categories import router as categories_router
from app.api.tags import router as tags_router
from app.api.files import router as files_router
from app.api.comments import router as comments_router
from app.api.notifications import router as notifications_router
from app.api.search import router as search_router
from app.api.admin import router as admin_router
from app.api.ws import router as ws_router
from app.api.reviews import router as reviews_router
from app.api.graph import router as graph_router
from app.api.export_import import router as export_import_router
from app.api.favorites import router as favorites_router
from app.api.popularity import router as popularity_router
from app.api.qa import router as qa_router
from app.api.collaboration import router as collaboration_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth_router)
api_router.include_router(workspaces_router)
api_router.include_router(documents_router)
api_router.include_router(categories_router)
api_router.include_router(tags_router)
api_router.include_router(files_router)
api_router.include_router(comments_router)
api_router.include_router(notifications_router)
api_router.include_router(search_router)
api_router.include_router(admin_router)
api_router.include_router(ws_router)
api_router.include_router(reviews_router)
api_router.include_router(graph_router)
api_router.include_router(export_import_router)
api_router.include_router(favorites_router)
api_router.include_router(popularity_router)
api_router.include_router(qa_router)
api_router.include_router(collaboration_router)
