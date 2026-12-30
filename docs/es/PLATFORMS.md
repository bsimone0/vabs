# Plataformas: requisitos y límites

**Idioma:** [English](../en/PLATFORMS.md) · [Italiano](../it/PIATTAFORME.md) · [中文](../zh/PLATFORMS.md) · [हिन्दी](../hi/PLATFORMS.md) · Español · [العربية](../ar/PLATFORMS.md)

*Traducido por una IA y no revisado por hablantes nativos: si hay diferencias, vale la versión italiana.*

| | Linux x86_64 | Linux ARM (aarch64) | macOS | Windows 10/11 x64 | Android | iPhone |
|---|---|---|---|---|---|---|
| Instalación | `setup.sh` · `update.sh` · `uninstall.sh` | igual | `setup.sh` con Homebrew (Apple Silicon; en Intel algunos paquetes bloqueados no tienen wheels) | `install.ps1` · `-Update` · `uninstall.ps1` (Windows ARM64 es rechazado por `install.ps1`) | aplicación web en Chrome (PWA), o la aplicación nativa que **tú compilas** en un PC con `./android/build.sh` (JDK + SDK, sin Play Store) | solo aplicación web (PWA): Safari → Compartir → Añadir a pantalla de inicio. **Sin aplicación nativa** |
| Probado en un dispositivo real | **sí** (Debian 13, Python 3.13) | solo las pruebas automáticas, en las máquinas de GitHub | solo las pruebas automáticas, en los Macs de GitHub | parcialmente (un PC, Windows 11 Home) | aplicación nativa probada en el teléfono Samsung del autor; PWA probada también | aún no probado |
| Agente y sandbox de comandos | bubblewrap + passt + seccomp | bubblewrap, pero seccomp está escrito para x86_64 (límite declarado); aún no probado | `sandbox-exec`, activado solo si una autocomprobación real al inicio es exitosa, de lo contrario Sí/No para cada comando; aún no probado | sin sandbox completo: comandos de baja integridad si una autocomprobación es exitosa, y Sí/No para cada comando, también en modo automático; probado en un PC real | se ejecuta en el PC (el teléfono es solo la ventana), bajo el sandbox del PC | igual que Android |
| Entrada de voz | `./setup_voice.sh` (faster-whisper, Vosk, Piper; Python 3.11+) | aún no probado | `./setup_voice.sh` (ffmpeg de Homebrew); aún no probado | `install.ps1 -Voice` (ffmpeg de winget); micrófono aún no probado, salida de voz probada | reconocedor de voz del sistema dentro de la aplicación (puede usar un servicio remoto del sistema); inicio de escucha probado en un teléfono real | reconocimiento de voz del navegador dentro de la PWA: **no verificado** |
| Frase de activación (`--wake`) | sí (Vosk) | aún no probado | Vosk 0.3.44 se instala con `./setup_voice.sh`; servicio launchd; aún no probado (micrófono y frase nunca probados en un Mac real) | Carpeta de inicio; aún no probado | sin frase de activación propia: gesto/botón del asistente del sistema, o "Ok Google, open V.A.B.S" | no |
| Ventana de la aplicación de escritorio | ventana nativa (pywebview), modo aplicación de Chromium como alternativa | aún no probado | nativa (WKWebView) con modo aplicación de Chromium como alternativa; aún no probado | nativa (WebView2) con modo aplicación de Chromium/Edge como alternativa; apertura probada, chat en ella aún no | no aplicable | no aplicable |
| Servicios, tareas programadas, inicio automático | systemd (temporizadores, servicios de usuario) | aún no probado | agentes launchd; aún no probado | Programador de tareas (sin administrador) y carpeta de inicio; tareas programadas probadas | ejecutado en el PC | ejecutado en el PC |
| Apagar el PC | desde la aplicación (`/shutdown`, temporizador systemd) | aún no probado | System Events; aún no probado | `shutdown /s`; aún no probado | comando enviado al PC | comando enviado al PC |
| Control de pantalla (`/screen`, desactivado por defecto) | X11 probado; Wayland (grim + ydotool) aún no probado | aún no probado | `screencapture` + `cliclick`; aún no probado | PowerShell; aún no probado | no aplicable | no aplicable |
| Notificaciones | notificaciones de escritorio | aún no probado | Centro de notificaciones; aún no probado | globo; aún no probado | Web Push solo desde la PWA (la WebView de la aplicación nativa no tiene Web Push); probado | Web Push solo con la PWA instalada en la pantalla de inicio (iOS 16.4+): **no verificado** |
| Archivos adjuntos y descargas | aplicación web + terminal `/attach` | aún no probado | aún no probado | aún no probado | selector de archivos y cámara, descarga a Descargas en la aplicación nativa (descarga probada en un teléfono real) | selector de archivos PWA: **no verificado** |

Otros detalles: lanzador `./vabs.sh` (Linux, macOS) o `.\vabs.cmd` (Windows); comandos ejecutados en bash (en Windows Git Bash desde Git for Windows, nunca el WSL `bash.exe`); carpeta de datos `~/.local/share/vabs` (Linux, macOS) o `%LOCALAPPDATA%\vabs` (Windows); claves en `.env` con permisos 600 (Windows: restringido con `icacls`), o una bóveda cifrada con contraseña (Windows también **DPAPI**: `--vault-create FILE --dpapi`); inicio al iniciar sesión solo si lo pides (`--autostart on`, o `--web-setup` para la aplicación web); solo en Linux, `cal:<…>` programaciones y `--ollama-permission`.

«Not yet tested» significa que nadie lo ha probado manualmente en un dispositivo real. En macOS, Windows y Linux ARM, las pruebas automáticas también se ejecutan en las máquinas de GitHub (ver [Cómo se verificó](#how-it-was-verified)). iPhone: nunca probado.

Windows paso a paso: [WINDOWS.md](WINDOWS.md).

**macOS (aún no probado en un Mac real), paso a paso: [MACOS.md](MACOS.md).** `./setup.sh` se instala con Homebrew (Apple Silicon; en Macs Intel algunos paquetes bloqueados no tienen wheels). Sandbox de comandos con el `sandbox-exec` integrado (home privada, escribe solo en el proyecto, sin red a menos que se confirme), activado **solo si una autoevaluación real al inicio pasa**, de lo contrario cada comando pregunta Sí/No. Sin límites de RAM/proceso. Los servicios, tareas e inicio automático usan launchd; la frase de activación por voz se instala también en macOS (Vosk 0.3.44) pero aún no se ha probado en un Mac real. Android y iPhone: ver la tabla (el PC hace el trabajo; el teléfono es la ventana).

**Python:** 3.10, 3.11, 3.12, 3.13 para el programa base; se recomienda **3.11 o posterior**. **Voz en el PC** (faster-whisper, Vosk) requiere **Python 3.11+**. Python 3.14 y posteriores aún no están en el lock: los instaladores se detienen con una explicación (sin alternativa sin hashes). En Windows usa Python de python.org, no el de Microsoft Store.

**Language:** the interface is in English or Italian on every platform; the app also in Chinese, Hindi, Arabic, Spanish, French, German, Portuguese and the languages you add (English by default, `/language` or `/lingua`,
`VABS_LANG`). La documentación está en inglés e italiano, y las páginas principales también en chino, hindi, español y árabe.

## Por qué Windows no tiene sandbox, y qué hace V.A.B.S al respecto

El aislamiento de los comandos de shell se basa en los espacios de nombres de Linux (bubblewrap), que Windows no tiene. V.A.B.S no finge: en Windows **falla cerrado**.

- Cada comando de la herramienta shell pregunta Sí/No, incluso en modo `auto`, con la advertencia de que se ejecuta sin aislamiento.
- La propia herramienta Bash de Claude es rechazada; Claude sigue trabajando con Read/Edit/Write y el equipo gratuito (MCP `delega`).
- El puente de permisos entre Claude (servidor MCP) y V.A.B.S usa TCP solo en 127.0.0.1, con un secreto aleatorio para cada sesión (en Linux: un socket Unix en una carpeta 0700).
- Los servicios, las tareas programadas, la palabra de activación, el inicio automático y el lanzador de escritorio utilizan el Programador de tareas y la carpeta de Inicio en lugar de systemd. Solo `cal:<…>` y `--ollama-permission` (no necesarios en otros lugares) son exclusivos de Linux.

<a id="how-it-was-verified"></a>

## Cómo se verificó

- GitHub CI: en cada cambio, toda la suite de pruebas se ejecuta en Linux x86_64, Linux ARM, Windows y macOS en Intel; en macOS con Apple Silicon una vez a la semana, cuando GitHub tiene una máquina libre (última ejecución completa: 2026-12-23). Las pruebas hechas para otro sistema se omiten, muchas de ellas en Windows. Utilizan modelos falsos en máquinas virtuales: esto no es una prueba en una computadora real.
- Linux x86_64: suite de pruebas automática completa (2026-12-28); instalación real desde el lock con hashes en Python 3.10, 3.12 y 3.13 (2026-12-10).
- Windows: una computadora real (2026-12-24, Windows 11 Home, 4 GB): instalación, diagnósticos, comandos con baja integridad, tareas programadas, salida de voz, apertura de la ventana de la aplicación, desinstalación. **Aún no probado** allí: chatear en la aplicación, el micrófono, `uninstall.ps1 -PurgeData` y las versiones posteriores a ese día.
- macOS: **nunca probado manualmente** en un Mac real.
- `lockcheck.py`: resolución con pip, hashes incluidos, de `requirements.lock` para Linux x86_64, Linux aarch64 y Windows x64 × Python 3.10–3.13.

## Diferencias por plataforma

- **Python 3.10**: numpy (2.2.6), onnxruntime (1.23.2), jiter y platformdirs más antiguos. **Sin voz en la PC**: el bloqueo de voz para 3.10 necesitaría `filelock` 4.1.0, con avisos conocidos corregidos solo para Python 3.11+.
- **Windows**: `colorama` adicional; los permisos de archivo son ACL de Windows (600/700 no tienen efecto allí: el instalador restringe `.env` con `icacls`); los árboles de procesos se detienen con `taskkill /T`.
- **Sistemas de archivos que no distinguen entre mayúsculas y minúsculas** (Windows, discos FAT/exFAT/NTFS): las líneas `.agentignore` se aplican sin distinguir entre mayúsculas y minúsculas.
