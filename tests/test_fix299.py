"""fix299: «... and notify me» promesso dall'app in inglese, capito solo in italiano. Avvio: python -m tests.test_fix299"""
from __future__ import annotations

import sys
import traceback

from vabs import background, i18n_en

SI = {"Leggi i log e avvisami": "Leggi i log", "check the logs and notify me": "check the logs", "Check the logs and let me know when you're done.": "Check the logs",
      "check the logs, notify me when it is ready": "check the logs", "revisa los registros y avísame cuando termines": "revisa los registros",
      "lis les journaux et préviens-moi quand tu as fini": "lis les journaux", "prüfe die Logs und sag mir Bescheid, wenn du fertig bist": "prüfe die Logs",
      "prüfe die Logs und benachrichtige mich": "prüfe die Logs", "verifica os registos e avisa-me quando terminares": "verifica os registos", "verifique os logs e me avise": "verifique os logs",
      "检查日志，完成后通知我": "检查日志", "लॉग जाँचो और पूरा होने पर मुझे सूचित करो": "लॉग जाँचो", "افحص السجلات وأخبرني عند الانتهاء": "افحص السجلات"}
NO = ["check the logs and let me know", "how do I write 'notify me' in a form?", "let me know what you think", "explain the notify method", "tell me when Rome was founded",
      "avísame qué opinas de esto", "dis-moi quand Rome a été fondée", "sag mir, wie das geht", "解释通知的功能", "मुझे बताओ यह क्या है", "أخبرني عن روما", "notify me"]


def test_in_ogni_lingua_dell_app():
    for t, atteso in SI.items(): assert background.strip_request(t) == atteso, (t, background.strip_request(t))


def test_le_frasi_normali_restano_nella_chat():
    for t in NO: assert background.strip_request(t) is None, (t, background.strip_request(t))


def test_cio_che_l_app_promette_funziona():
    righe = [v for v in i18n_en.EN.values() if "notify me" in v]; assert len(righe) >= 2
    assert background.strip_request("read the log ... and notify me") == "read the log"


if __name__ == "__main__":
    ok, tests = 0, [(k, f) for k, f in sorted(globals().items()) if k.startswith("test_") and callable(f)]
    for k, f in tests:
        try: f(); ok += 1; print("  PASS ", k)
        except Exception as e: traceback.print_exc(); print("  FAIL ", k, type(e).__name__, str(e)[:300])  # noqa: BLE001
    print(f"test_fix299: {ok}/{len(tests)} OK"); sys.exit(ok != len(tests))
