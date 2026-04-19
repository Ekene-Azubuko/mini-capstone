"""Preprocessing and manifest generation for user-specific datasets."""

from collections import defaultdict
from datetime import UTC, datetime
from hashlib import sha1
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.enums import SplitType
from app.repositories.dataset_snapshot_repository import DatasetSnapshotRepository
from app.repositories.recording_repository import RecordingRepository
from app.storage.local import LocalStorageBackend
from app.utils.manifests import recordings_to_manifest_lines


class PreprocessingService:
    """Builds train, validation, and test manifests from recordings."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.recordings = RecordingRepository(db)
        self.snapshots = DatasetSnapshotRepository(db)
        self.storage = LocalStorageBackend()

    def assign_splits(self, user_id: UUID) -> dict[str, int]:
        """Assign deterministic splits based on prompt identity for accepted recordings."""
        recordings = self.recordings.list_accepted_for_user(user_id)
        counts = {"train": 0, "val": 0, "test": 0}
        for recording in recordings:
            split_key = recording.prompt_id or recording.prompt_text or str(recording.id)
            bucket = int(sha1(split_key.encode("utf-8")).hexdigest()[:8], 16) % 100
            if bucket < 70:
                recording.split = SplitType.TRAIN.value
                counts["train"] += 1
            elif bucket < 85:
                recording.split = SplitType.VAL.value
                counts["val"] += 1
            else:
                recording.split = SplitType.TEST.value
                counts["test"] += 1
            self.db.add(recording)
        counts = self._ensure_minimum_split_coverage(recordings, counts)
        self.db.commit()
        return counts

    def _ensure_minimum_split_coverage(
        self,
        recordings: list,
        counts: dict[str, int],
    ) -> dict[str, int]:
        """Keep tiny smoke-test datasets from producing empty evaluation manifests."""
        required_splits = [SplitType.TRAIN.value]
        if len(recordings) >= 2:
            required_splits.append(SplitType.VAL.value)
        if len(recordings) >= 3:
            required_splits.append(SplitType.TEST.value)

        for required_split in required_splits:
            if counts[required_split] > 0:
                continue
            donor = next(
                recording
                for recording in recordings
                if counts.get(recording.split, 0) > 1
            )
            counts[donor.split] -= 1
            donor.split = required_split
            counts[required_split] += 1
            if self.db is not None:
                self.db.add(donor)
        return counts

    def build_manifests(self, user_id: UUID) -> dict[str, str]:
        """Write train, validation, and test manifests for one user."""
        recordings = self.recordings.list_accepted_for_user(user_id)
        if not recordings:
            raise ValueError("No accepted recordings available for manifest generation")

        self.assign_splits(user_id)
        recordings = self.recordings.list_accepted_for_user(user_id)
        grouped = {SplitType.TRAIN.value: [], SplitType.VAL.value: [], SplitType.TEST.value: []}
        for recording in recordings:
            if recording.split in grouped:
                grouped[recording.split].append(recording)

        snapshot_version = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
        uris: dict[str, str] = {}
        for split, items in grouped.items():
            content = recordings_to_manifest_lines(items)
            uris[split] = self.storage.save_text(
                f"manifests/{user_id}/{snapshot_version}/{split}.jsonl",
                content,
            )
        coverage_summary = self.build_coverage_summary(recordings)
        self.snapshots.create(
            user_id=user_id,
            snapshot_version=snapshot_version,
            train_manifest_uri=uris[SplitType.TRAIN.value],
            val_manifest_uri=uris[SplitType.VAL.value],
            test_manifest_uri=uris[SplitType.TEST.value],
            accepted_recording_count=len(recordings),
            coverage_summary=coverage_summary,
        )
        self.db.commit()
        uris["snapshot_version"] = snapshot_version
        return uris

    @staticmethod
    def build_coverage_summary(recordings: list) -> dict:
        by_prompt_type: dict[str, int] = defaultdict(int)
        unique_prompts: set[str] = set()
        for recording in recordings:
            by_prompt_type[recording.prompt_type] += 1
            if recording.prompt_id:
                unique_prompts.add(recording.prompt_id)
        return {
            "accepted_recordings": len(recordings),
            "unique_prompt_count": len(unique_prompts),
            "by_prompt_type": dict(by_prompt_type),
        }
