import yaml

from ragrules import runmeta


def test_structure():
    m = runmeta.run_metadata(seed=3, extra_packages=["pyyaml"])
    for k in ["git", "packages", "hardware", "python", "platform", "seed", "created_at"]:
        assert k in m
    assert m["seed"] == 3
    assert "pymupdf" in m["packages"] and "mineru" in m["packages"] and "pyyaml" in m["packages"]
    assert {"cpu", "cores_logical", "ram_gb", "gpu", "cuda_available"} <= set(m["hardware"])
    if m["git"]:
        assert {"commit", "branch", "dirty", "dirty_files"} <= set(m["git"])
        assert len(m["git"]["dirty_files"]) <= 20


def test_without_git(monkeypatch):
    monkeypatch.setattr(runmeta, "_run", lambda *a, **k: None)
    m = runmeta.run_metadata()
    assert m["git"] is None and m["hardware"]["gpu"] is None


def test_write_config_keeps_retries(tmp_path):
    (tmp_path / "config.yaml").write_text(yaml.safe_dump({"retries": [{"docs": ["a"]}], "x": 1}))
    runmeta.write_config(tmp_path, {"args": {"p": 1}}, seed=0)
    c = yaml.safe_load((tmp_path / "config.yaml").read_text())
    assert c["retries"] == [{"docs": ["a"]}] and c["args"] == {"p": 1}
    assert "meta" in c
    old_meta = c["meta"]
    runmeta.write_config(tmp_path, {}, keep_meta=True)
    assert yaml.safe_load((tmp_path / "config.yaml").read_text())["meta"] == old_meta
