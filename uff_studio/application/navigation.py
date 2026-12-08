"""Stable project-scoped references used by the explorer and workbench links."""

from dataclasses import dataclass
from enum import Enum


class ObjectKind(str, Enum):
    DEVICE = "devices"
    ARTIFACT = "firmware"
    RELEASE = "release_page"
    JOB = "history"
    RUN = "deployments"


@dataclass(frozen=True, slots=True)
class ObjectRef:
    kind: ObjectKind
    key: str
    generation: int
    task: str | None = None
    device: str | None = None
    attempt: str | None = None
