"""Mock EHR API route composition."""

from fastapi import APIRouter

from mock_ehr.api.health import router as health_router
from mock_ehr.api.metadata import router as metadata_router

router = APIRouter()
router.include_router(health_router)
router.include_router(metadata_router)
