"""SQLAlchemy models.

Delivery models are imported here so Alembic autogenerate and the SQLite test
schema see their metadata, even though their code lives in the delivery module.
"""

from app.models.chat import ChatMessage
from app.models.doctor import Doctor
from app.models.explanation import Explanation
from app.models.medicine import Medicine, MedicineAlias
from app.models.report import Report, TestResult
from app.models.user import User
from app.modules.delivery.models import (
    DeliveryAddress,
    DeliveryAssignment,
    DeliveryOrder,
    DeliveryTracking,
    OrderItem,
    OrderStatusHistory,
    Payment,
    PharmacistReview,
    Pharmacy,
    PharmacyInventory,
    Prescription,
)

__all__ = [
    "User",
    "Report",
    "TestResult",
    "Explanation",
    "ChatMessage",
    "Medicine",
    "MedicineAlias",
    "Doctor",
    "DeliveryAddress",
    "Pharmacy",
    "PharmacyInventory",
    "Prescription",
    "DeliveryOrder",
    "OrderItem",
    "PharmacistReview",
    "DeliveryAssignment",
    "DeliveryTracking",
    "Payment",
    "OrderStatusHistory",
]
