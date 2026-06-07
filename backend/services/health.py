from sqlalchemy.exc import SQLAlchemyError

from backend.repositories.health import HealthRepository
from backend.schemas.health import HealthResponse


class HealthService:
    def __init__(self, repository: HealthRepository) -> None:
        self.repository = repository

    def get_health(self) -> HealthResponse:
        try:
            self.repository.database_is_reachable()
        except SQLAlchemyError:
            return HealthResponse(status="error", checks={"database": "error"})

        return HealthResponse(status="ok", checks={"database": "ok"})

