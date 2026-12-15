"""FastAPI application entrypoint for the Norris HL7 Integration Gateway."""

from fastapi import FastAPI

from app import __version__
from app.api.routes import router as api_router


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    application = FastAPI(
        title="Norris HL7 Integration Gateway",
        description=(
            "Translates HL7 v2.5 ADT messages over MLLP into a live ward/bed roster "
            "for the Norris Smart Nurse Call System and syncs outbound ORU^R01 & FHIR R4."
        ),
        version=__version__,
    )
    application.include_router(api_router)
    return application


app = create_app()
