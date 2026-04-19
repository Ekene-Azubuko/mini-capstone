"""Repository for dataset snapshots."""

from uuid import UUID

from sqlalchemy import desc, select

from app.models.dataset_snapshot import DatasetSnapshot
from app.repositories.base import BaseRepository


class DatasetSnapshotRepository(BaseRepository):
    def create(self, **kwargs) -> DatasetSnapshot:
        snapshot = DatasetSnapshot(**kwargs)
        self.db.add(snapshot)
        self.db.flush()
        return snapshot

    def get_latest_for_user(self, user_id: UUID) -> DatasetSnapshot | None:
        stmt = (
            select(DatasetSnapshot)
            .where(DatasetSnapshot.user_id == user_id)
            .order_by(desc(DatasetSnapshot.created_at))
        )
        return self.db.scalar(stmt)
