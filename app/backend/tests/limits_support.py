"""Test helper: a copy of limits_system.yaml with the per-model request caps overridden (DECISIONS 34)."""
import yaml

from rulesapp.deps import LIMITS_SYSTEM


def limits_with_caps(tmp_path, caps: dict[str, int] | None = None, all_caps: int | None = None, name="limits.yaml",
                     roles: dict | None = None, fallbacks: dict | None = None):
    """`all_caps`: every model gets this cap (6000 = the pre-DECISIONS-34 behaviour); `caps`: per model overrides."""
    cfg = yaml.safe_load(LIMITS_SYSTEM.read_text(encoding="utf-8"))
    for prov in cfg["providers"].values():
        for mid, lim in prov["models"].items():
            if all_caps is not None:
                lim["max_request_tokens"] = all_caps
            if caps and mid in caps:
                lim["max_request_tokens"] = caps[mid]
    cfg["roles"].update(roles or {})
    cfg["fallbacks"].update(fallbacks or {})
    p = tmp_path / name
    p.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    return p
