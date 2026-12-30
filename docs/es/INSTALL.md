# Instalación

**Idioma:** [English](../en/INSTALL.md) · [Italiano](../it/INSTALLAZIONE.md) · [中文](../zh/INSTALL.md) · [हिन्दी](../hi/INSTALL.md) · Español · [العربية](../ar/INSTALL.md)

*Traducido por una IA y no revisado por hablantes nativos: si hay diferencias, vale la versión italiana.*

Plataformas y límites: [PLATFORMS.md](../en/PLATFORMS.md). Los mensajes del programa están en inglés (de serie) o italiano, la app también en otros idiomas (
`/language en|it` en el chat, nombre italiano `/lingua it|en`, o `VABS_LANG=en|it`); los comandos y las opciones tienen nombre inglés e italiano (por ejemplo
`--diagnostics` = `--diagnostica`, `--checks` = `--controlli`). Traducción de los términos: [GLOSSARY.md](../GLOSSARY.md).

**La forma más sencilla: un solo archivo.** Pregunta antes de empezar, descarga V.A.B.S en la carpeta `vabs` de tu carpeta personal, instala lo que falta y se puede volver a ejecutar para actualizar.

**Windows:** guarda [vabs-install.cmd](https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.cmd) (clic derecho, «Guardar enlace como») y haz doble clic. Windows puede avisar de que el archivo es desconocido: no está firmado. Antes puedes abrirlo con el Bloc de notas y leerlo.

**Linux (Debian, Ubuntu) y macOS** (con Homebrew), en la terminal:

```bash
curl -fsSLO https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.sh
bash vabs-install.sh
```

O paso a paso:

## Linux (Debian, Ubuntu y derivadas) — recomendado

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
```

`setup.sh`:
1. instala los paquetes del sistema con `apt`: `python3`, `python3-venv`, `python3-pip`, `git`, `ripgrep`, `curl`,
   `ca-certificates`, `bubblewrap` y `passt` (aislamiento de los comandos y su red);
   además, para la ventana nativa opcional de la app de escritorio, `gir1.2-webkit2-4.1`, `gir1.2-gtk-3.0` y (para compilar PyGObject) `gcc`, `pkg-config`, `python3-dev`, `libcairo2-dev`, `libgirepository-2.0-dev`; si algo de esto falla, la app usa Chrome/Chromium en modo aplicación. La parte de Python es un paso aparte con hashes (`requirements-app.lock`); Windows necesita WebView2 (ya está en Windows 10/11), macOS nada;
2. crea `.venv`, lleva pip a la versión fijada (con su SHA-256) e instala las dependencias de
   `requirements.lock` con `pip --require-hashes` (versiones probadas, hashes SHA-256 verificados). **Sin alternativa sin
   hashes**: si el lock no se puede instalar (por ejemplo, Python fuera de 3.10–3.13) se detiene y dice qué hacer: usar
   Python 3.10–3.13 o regenerar el lock con `./aggiorna_lock.sh` (requiere `uv`);
3. crea `.env` a partir de `.env.example` con permisos 600.

Otras distribuciones: instala a mano los mismos paquetes (nombres parecidos) y luego

```bash
python3 -m venv .venv
.venv/bin/pip install --require-hashes --no-deps -r requirements.lock
cp .env.example .env && chmod 600 .env
```

Después pega al menos una clave gratuita en `.env` (mira la sección de claves gratuitas del [README](../../README.es.md)) y comprueba:

```bash
./vabs.sh --diagnostics          # claves, proveedores, aislamiento, hardware (--live: prueba también los proveedores)
./vabs.sh --checks               # las mismas comprobaciones de integridad de cada inicio
```

Los comentarios de `.env.example` están en italiano.

### Voz (opcional, totalmente sin conexión) — requiere Python 3.11 o posterior

```bash
./setup_voice.sh                 # faster-whisper + Vosk desde requirements-voice.lock, modelo descargado una sola vez
```

Instala faster-whisper + Vosk desde `requirements-voice.lock`; el modelo se descarga una sola vez.

Con Python 3.10 el programa base funciona con normalidad, pero la voz en el PC no está disponible: `setup_voice.sh` se detiene antes de
instalar nada, `/voice` y `--wake on` explican el motivo y el diagnóstico lo indica. El lock de la voz existe
solo para 3.11+ porque en 3.10 necesitaría `filelock` 4.1.0, con vulnerabilidades conocidas corregidas solo para 3.11+. Para usar
la voz, vuelve a crear `.venv` con Python 3.11+ (`rm -rf .venv && ./setup.sh`). Aquí tampoco hay alternativa sin hashes.
La voz de la app del teléfono (reconocimiento en el navegador, síntesis Piper) forma parte del programa base.

La activación por voz («agent wake up»; «agente svegliati» en italiano) usa Vosk y un modelo pequeño del idioma de la interfaz,
descargado al primer uso comprobando su huella SHA-256. Las voces habladas (Piper) también siguen el idioma de la interfaz.

### Icono de escritorio y servicios

- `./setup_desktop.sh` crea el lanzador de escritorio.
- `./vabs.sh --web-setup` instala el servicio de usuario systemd de la app web (trabaja en `~/progetti`) y configura
  Tailscale. Ningún servicio arranca con el PC si no lo pides.

## macOS (Apple Silicon, aún sin probar)

Paso a paso, con los límites de seguridad: [MACOS.md](../en/MACOS.md). En resumen, con [Homebrew](https://brew.sh) instalado:

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
open -e .env
./vabs.sh --diagnostics
./vabs.sh
```

Voz: `./setup_voice.sh` (instala ffmpeg con Homebrew). Los trabajos programados, el inicio automático, la activación por voz y la app web
usan agentes launchd en `~/Library/LaunchAgents`. Aislamiento de los comandos con `sandbox-exec`, solo si pasa una prueba real al
inicio; si no, cada comando pide Sí/No. Mac Intel: algunos paquetes fijados no tienen versión ya compilada.

## Windows 10/11 x64 (probado en parte)

Paso a paso, con límites de seguridad y solución de problemas: [WINDOWS.md](../en/WINDOWS.md). En resumen:

Requisitos: Python 3.10–3.13 x64 de python.org (no el de Microsoft Store) y, para la herramienta de shell, Git for
Windows (trae Git Bash). Sin WSL y sin permisos de administrador.

```powershell
git clone https://github.com/bsimone0/vabs.git
cd vabs
powershell -ExecutionPolicy Bypass -File .\install.ps1      # -Autostart = abre V.A.B.S al iniciar sesión (solo si quieres)
notepad .env                                                # tus claves gratuitas
.\vabs.cmd                                                  # o .\vabs.cmd --tui
```

`-ExecutionPolicy Bypass` vale solo para ese proceso de PowerShell; la política del sistema no cambia. El instalador
usa solo paquetes con hashes SHA-256 verificados, limita `.env` a tu usuario (`icacls`) y ejecuta `--diagnostics`.

Voz: añade `-Voice` a `install.ps1`. En Windows **no hay aislamiento completo**: los comandos se ejecutan con integridad baja, cada
comando de shell pide Sí/No (también en modo auto) y la herramienta Bash de Claude está desactivada.
Para no tener las claves en un archivo legible, usa una caja fuerte protegida por tu cuenta de Windows (DPAPI, sin contraseña):
`.\vabs.cmd --vault-create "$env:LOCALAPPDATA\vabs\keys.vault" --dpapi`, luego inicia con
`.\vabs.cmd --vault "$env:LOCALAPPDATA\vabs\keys.vault"` y quita las claves de `.env`. Diferencias entre los sistemas: [PLATFORMS.md](../en/PLATFORMS.md).

## Android y iPhone

Los dos usan el PC donde funciona V.A.B.S. **Android**: la app web (PWA) desde Chrome, o la app nativa que compilas tú
con `./android/build.sh` (JDK + Android SDK, sin Play Store). **iPhone**: solo la app web, desde Safari con Compartir → Añadir
a pantalla de inicio (notificaciones solo si está instalada, iOS 16.4+); no hay app nativa; el reconocimiento de voz en la app web del iPhone
no está verificado; aún sin probar. Mira «Install on every system» en [guide.html](../guide.html).

## Actualizar

```bash
./update.sh                                                   # Linux: git pull --ff-only + paquetes con hashes
```

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Update   # Windows
```

Los dos se detienen sin cambiar nada si tienes cambios locales o si la actualización no es un avance directo.

En Linux el servicio de la app se reinicia solo después, en un par de minutos, cuando no está trabajando; antes prueba el código nuevo y, si no arranca, sigue el anterior. La ventana de la app
del PC y la activación por voz (`vabs-wake`) hay que cerrarlas y abrirlas a mano.

## Ajustes útiles (en `.env`)

| Variable | Efecto |
|---|---|
| `VABS_SANDBOX_MEM` / `VABS_SANDBOX_TASKS` | memoria máxima (de serie `3G`) y procesos (`512`) por comando en el aislamiento |
| `VABS_SANDBOX_LIMITS=off` | quita los límites de recursos |
| `VABS_SANDBOX_HOME_ALLOW="a:b"` | hace visibles otras rutas de la carpeta personal, solo lectura |
| `VABS_SANDBOX_ENV_ALLOW="NOME:ALTRO"` | deja entrar otras variables de entorno (nunca las que parecen secretos por el nombre) |
| `VABS_TRUST_DAYS` | días de validez de la confianza de administrador de un dispositivo (de serie 7) |
| `VABS_LOCAL_MAX_GB` | memoria máxima para un modelo local (de serie: calculada según el hardware) |
| `VABS_BUDGET_CLAUDE_USD_DAY` | tope diario (últimas 24 horas, 5 $ si no lo cambias) sobre el coste que indica Claude Code; al alcanzarlo Claude se detiene y responden los modelos gratuitos |
| `VABS_MEMORY=off` | sin resúmenes de los chats ni búsqueda en los anteriores (como Ajustes → Memoria, pero manda este) |
| `VABS_BUDGET_FREE_TOKENS_DAY` / `VABS_BUDGET_TOKENS_DAY_GROQ` | tope diario de tokens de los modelos gratuitos, todos juntos o de un proveedor; al alcanzarlo, ninguna petición nueva |

## Desinstalar

```bash
./uninstall.sh                # Linux: servicios de usuario, inicio automático, lanzador, .venv, registros
./uninstall.sh --purge-data   # también ~/.local/share/vabs (chats, memoria, caja fuerte), tras confirmarlo
```

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1              # Windows: .venv, registros, inicio de sesión
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1 -PurgeData   # también %LOCALAPPDATA%\vabs, tras confirmarlo
```

Los desinstaladores nunca borran `.env` (tus claves), la carpeta del código ni `~/vabs-vault` (notas): bórralos tú si
ya no los necesitas.
