from __future__ import annotations

from .. import models as m

_ROLE = {
    m.DocKind.expansion: m.DocRole.expansion,
    m.DocKind.appendix: m.DocRole.appendix,
    m.DocKind.standalone_compatible: m.DocRole.compatible,
}


def role_for_kind(kind: m.DocKind, is_base: bool = False) -> m.DocRole:
    """DocRole of a document in a game; the game's base document is always `base`."""
    if is_base:
        return m.DocRole.base
    return _ROLE.get(kind, m.DocRole.unknown)
