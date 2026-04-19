"""Repository for adapters."""

from uuid import UUID

from sqlalchemy import desc, select, update

from app.models.adapter import Adapter
from app.models.enums import AdapterStatus
from app.repositories.base import BaseRepository


class AdapterRepository(BaseRepository):
    def create(self, **kwargs) -> Adapter:
        adapter = Adapter(**kwargs)
        self.db.add(adapter)
        self.db.flush()
        return adapter

    def get_active_for_user(self, user_id: UUID) -> Adapter | None:
        stmt = (
            select(Adapter)
            .where(Adapter.user_id == user_id, Adapter.status == AdapterStatus.ACTIVE.value)
            .order_by(desc(Adapter.created_at))
        )
        return self.db.scalar(stmt)

    def deactivate_user_adapters(self, user_id: UUID) -> None:
        stmt = (
            update(Adapter)
            .where(Adapter.user_id == user_id, Adapter.status == AdapterStatus.ACTIVE.value)
            .values(status=AdapterStatus.INACTIVE.value)
        )
        self.db.execute(stmt)
