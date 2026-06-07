from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from backend.db.session import get_db_session
from backend.repositories.health import HealthRepository
from backend.services.health import HealthService


DatabaseSession = Annotated[Session, Depends(get_db_session)]


def get_health_service(session: DatabaseSession) -> HealthService:
    return HealthService(HealthRepository(session))


HealthServiceDep = Annotated[HealthService, Depends(get_health_service)]

