from fastapi import APIRouter

from app.routes import auth, medicines, reports

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(reports.router)
api_router.include_router(medicines.router)

__all__ = ["api_router"]
