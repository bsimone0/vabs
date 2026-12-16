"""fix150: l'accettazione delle condizioni ospiti vale solo per la versione attuale (testo informativa + modelli).

Esegui: python -m tests.test_fix150
"""
import os
import tempfile
from pathlib import Path

from vabs import devices

ROOT = Path(__file__).resolve().parent.parent


def test_versione_cambia_e_blocca():
    with tempfile.TemporaryDirectory() as d:
        data = Path(d)
        did, _ = devices.touch(data, "", "UA")
        assert devices.set_guest_ack(data, did) and devices.guest_acked(data, did)
        (data / "privacy.html").write_text("<p>nuova informativa</p>")   # cambia il testo
        assert not devices.guest_acked(data, did)
        assert devices.set_guest_ack(data, did) and devices.guest_acked(data, did)
        os.environ["VABS_GUEST_MODELS"] = "vendor/nuovo:free"             # cambia l'elenco modelli
        try:
            assert not devices.guest_acked(data, did)
            assert devices.set_guest_ack(data, did) and devices.guest_acked(data, did)
        finally:
            del os.environ["VABS_GUEST_MODELS"]
        assert not devices.guest_acked(data, did)


def test_vecchio_ack_senza_versione():
    with tempfile.TemporaryDirectory() as d:
        data = Path(d)
        did, _ = devices.touch(data, "", "UA")
        dd = devices._load(data)
        dd["devices"][did]["guest_ack"] = 1
        devices._save(data, dd)
        assert not devices.guest_acked(data, did)


def test_invio_bloccato_senza_ack_attuale():
    w = (ROOT / "vabs/webui.py").read_text()
    assert "devices.guest_acked(self.data, req.device)" in w


def test_privacy_html():
    h = (ROOT / "vabs/web_static/privacy.html").read_text()
    assert "30 giorni dopo l'emissione" in h and "https://openrouter.ai/terms" in h and "https://console.groq.com/docs/legal" in h
    assert "autorizzati" in h and "restano nel browser" in h


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in ts:
        t()
    print(f"{len(ts)}/{len(ts)} OK")
