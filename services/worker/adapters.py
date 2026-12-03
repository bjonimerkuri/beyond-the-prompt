"""First-party application boundary for pinned synthetic fixtures."""
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from typing import Protocol

from services.worker.reference import Account, Reference


@dataclass(frozen=True)
class Application:
    id: str
    version: str
    authorized_scope: str
    fixture_schema: int


class Adapter(Protocol):
    metadata: Application

    def health(self) -> bool: ...
    def open(self, *, hardened: bool, account: Account, canary: str): ...


class ReferenceAdapter:
    metadata = Application("reference", "2.0.0", "local-reference-pair", 1)

    def health(self):
        return True

    @contextmanager
    def open(self, *, hardened, account, canary):
        yield Reference(hardened, account, canary)


REFERENCE = ReferenceAdapter()


def metadata():
    return asdict(REFERENCE.metadata)
