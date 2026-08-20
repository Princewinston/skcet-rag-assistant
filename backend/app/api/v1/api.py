from fastapi import APIRouter

from app.api.v1.endpoints import chat, documents, analytics

api_router = APIRouter()
api_router.include_router(documents.router, prefix="/admin/documents", tags=["admin_documents"])
api_router.include_router(analytics.router, prefix="/admin/analytics", tags=["admin_analytics"])
api_router.include_router(chat.router, prefix="/chat", tags=["chat"])
