from fastapi import APIRouter

from app.modules.delivery import router as delivery_router
from app.modules.pharmacy import router as pharmacy_router
from app.routes import auth, medicines, rag, reports

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(reports.router)
api_router.include_router(medicines.router)
api_router.include_router(rag.router)
api_router.include_router(delivery_router.router)
api_router.include_router(pharmacy_router.router)

__all__ = ["api_router"]
