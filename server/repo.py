from __future__ import annotations

from . import config


def make_repo():
    if config.STORE == "memory":
        from .repo_memory import MemoryRepo

        return MemoryRepo()
    if config.STORE == "lakebase":
        from .repo_lakebase import LakebaseRepo

        return LakebaseRepo()
    from .repo_sql import SqlRepo

    return SqlRepo()
