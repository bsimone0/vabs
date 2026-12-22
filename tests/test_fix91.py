"""fix91: il budget dei modelli locali si adatta al PC su cui V.A.B.S gira (RAM totale/libera, GPU NVIDIA), niente valori fissi."""
import subprocess
import tempfile
from types import SimpleNamespace

__import__("tests.stubs")  # noqa: F401
from tests import solo_linux
from vabs import local_models as lm


def test_budget_follows_the_pc():
    small = {"ram_total": 4.0, "ram_free": 3.0}
    mid = {"ram_total": 8.0, "ram_free": 6.0}
    big = {"ram_total": 32.0, "ram_free": 28.0}
    assert lm.budget(small) == 1.8 and lm.budget(mid) == 3.6 and lm.budget(big) == 14.4
    fit = lambda hw: {c["model"] for c in lm.candidates(hw) if c["fits"]}
    assert "qwen2.5:1.5b" in fit(small) and "qwen2.5:7b" not in fit(mid) and "qwen2.5:14b" in fit(big)
    assert lm.budget({"ram_total": 512.0, "ram_free": 500.0}) == lm.MAX_GB_CAP


@solo_linux("ramo NVIDIA; Apple Silicon è in test_fix218")
def test_gpu_raises_budget_and_is_detected():
    gpu = {"ram_total": 8.0, "ram_free": 4.0, "vram": 12.0}
    assert lm.budget(gpu) == 10.2                       # 85% della GPU, oltre la RAM libera
    run = lambda *a, **k: SimpleNamespace(stdout="6144\n12288\n")
    assert lm.gpu_vram(run, which=lambda n: "/usr/bin/nvidia-smi") == 12.0
    assert lm.gpu_vram(run, which=lambda n: None) == 0.0
    def boom(*a, **k): raise subprocess.TimeoutExpired("nvidia-smi", 5)
    assert lm.gpu_vram(boom, which=lambda n: "x") == 0.0


def test_env_override_and_limits_text():
    old = lm.MAX_GB_ENV
    try:
        lm.MAX_GB_ENV = "2.5"
        assert lm.budget({"ram_total": 64.0, "ram_free": 60.0}) == 2.5
    finally:
        lm.MAX_GB_ENV = old
    assert "MemoryMax=15G" in lm.systemd_limits({"ram_total": 32.0, "cores": 8.0})
    with tempfile.NamedTemporaryFile("w", delete=False) as f:
        f.write("MemTotal: 16777216 kB\nMemAvailable: 8388608 kB\n")
    hw = lm.hardware(f.name, vram_fn=lambda: 0.0)
    assert hw["ram_total"] == 16.0 and hw["vram"] == 0.0 and lm.budget(hw) == 4.8


if __name__ == "__main__":
    fns = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for fn in fns:
        fn()
    print(f"{len(fns)}/{len(fns)} OK")
