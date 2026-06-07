from sqlalchemy import text
from sqlalchemy.orm import Session


class HealthRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def database_is_reachable(self) -> bool:
        self.session.execute(text("SELECT 1"))
        return True

