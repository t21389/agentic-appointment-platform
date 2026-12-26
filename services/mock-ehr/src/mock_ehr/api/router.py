"""Mock EHR API route composition."""

from fastapi import APIRouter

from mock_ehr.api.appointments import router as appointments_router
from mock_ehr.api.availability import router as availability_router
from mock_ehr.api.health import router as health_router
from mock_ehr.api.metadata import router as metadata_router
from mock_ehr.api.resources import router as resources_router

router = APIRouter()
router.include_router(health_router)
router.include_router(metadata_router)
router.include_router(resources_router)
router.include_router(availability_router)
router.include_router(appointments_router)
