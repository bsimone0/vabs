# Contribuir a V.A.B.S

**Idioma:** [English](CONTRIBUTING.md) · [Italiano](CONTRIBUTING.it.md) · [中文](CONTRIBUTING.zh.md) · [हिन्दी](CONTRIBUTING.hi.md) · Español · [العربية](CONTRIBUTING.ar.md)

*Traducido por una IA y no revisado por hablantes nativos: si hay diferencias, vale la versión italiana.*

¡Gracias! Cada contribución se distribuye con la licencia del proyecto (GPL-3.0-or-later): al enviar un cambio aceptas
que se publique con esa licencia.

## Reglas del proyecto

1. **Debe funcionar siempre gratis.** Ninguna API, biblioteca o servicio de pago puede ser obligatorio. Un proveedor en `vabs/providers.py` debe tener un
   plan gratuito documentado (`free_evidence`); `vabs/freeguard.py` aparta los demás. Las claves y suscripciones de pago se usan solo si el usuario las conecta y
   permite el gasto (`vabs/collegamenti.py`, `vabs/chatgpt.py`): apagadas de serie, con un tope, nunca usadas por los invitados y nunca decididas por un modelo.
2. **Primero la seguridad.** Ningún secreto enviado a los modelos (se pasa siempre por el filtro), ningún comando nuevo que esquive
   `vabs/safety.py` o el aislamiento de `vabs/sandbox.py`, claves solo en `.env`. Si un cambio toca estos archivos, explica
   en la petición qué cambia para la seguridad.
3. **Código completo.** Sin TODO ni funciones a medias.
4. **Cada cambio tiene una prueba** en `tests/` (`tests/test_<nome>.py`, se ejecuta con `python -m tests.test_<nome>`; `<nome>` = nombre).
   Las pruebas no usan la red: `tests/stubs.py` simula openai/httpx. Una prueba debe fallar sin tu cambio.
5. **Idiomas**: un mensaje nuevo se escribe en italiano en el código, con textos cortos y claros, y su inglés va en `vabs/i18n_en.py` (mismos marcadores `{0}`; `vabs/i18n.py`
   lo traduce donde se muestra; `tests/test_fix124.py` comprueba el catálogo). Los textos de la app también van en `vabs/i18n_web.py` y `vabs/i18n_world.py`. La documentación completa está en
   inglés e italiano: un cambio en un documento se hace también en el otro idioma (glosario en
   [docs/GLOSSARY.md](docs/GLOSSARY.md)). Las issues y pull requests pueden escribirse en inglés o italiano.
6. **Dónde hablar**: preguntas e ideas en [Discussions](https://github.com/bsimone0/vabs/discussions); errores y
   peticiones con los formularios de issues.

## Entorno de desarrollo

```bash
./setup.sh
source .venv/bin/activate
for t in tests/test_*.py; do python -m tests.$(basename "$t" .py) < /dev/null | tail -1; done
./vabs.sh --checks      # comprobaciones de integridad (las mismas de cada inicio)
./vabs.sh --diagnostica    # estado general, sin modelos
```

`--checks` ejecuta las comprobaciones de integridad (las mismas de cada inicio); `--diagnostica` revisa el estado general,
sin modelos.

En un PC con poca memoria, limita cada prueba: `(ulimit -v 2000000; timeout -s KILL 120 python -m tests.test_x)`.

## Dependencias

- Añade el paquete con un rango de versiones en `requirements.txt` (o `requirements-voice.txt`), con límite superior y un
  comentario de por qué hace falta. Comprueba que la licencia sea compatible con GPL-3.0
  ([docs/en/THIRD-PARTY-LICENSES.md](docs/en/THIRD-PARTY-LICENSES.md)).
- Regenera los lock con `./aggiorna_lock.sh` (requiere [uv](https://github.com/astral-sh/uv), solo para este paso):
  las versiones ya presentes no cambian si no hace falta. Para actualizar una: `./aggiorna_lock.sh --upgrade-package NOME`.
- Comprueba: `python lockcheck.py` (Linux x86_64/aarch64 y Windows x64, Python 3.10–3.13) y
  `pip-audit -r requirements-voice.lock --no-deps --disable-pip`.

## Pull requests

- Un cambio por petición, con una descripción de qué cambia y cómo lo probaste (comandos y resultado).
- Actualiza `CHANGELOG.md` y `CHANGELOG.it.md` (sección «Unreleased» / «Non rilasciato») y la documentación en inglés e
  italiano si cambia el uso.
- Nunca incluyas archivos `.env`, registros, chats, sesiones, bases de datos, tokens ni datos personales. Antes de enviar:
  `git diff --check` y una búsqueda de secretos, por ejemplo `gitleaks git`.

## Informar de un problema de seguridad

No abras una issue pública: sigue [SECURITY.md](SECURITY.es.md).
