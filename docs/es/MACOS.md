# V.A.B.S en macOS: guía paso a paso

**Idioma:** [English](../en/MACOS.md) · [Italiano](../it/MACOS.md) · [中文](../zh/MACOS.md) · [हिन्दी](../hi/MACOS.md) · Español · [العربية](../ar/MACOS.md)

*Traducido por una IA y no revisado por hablantes nativos: si hay diferencias, vale la versión italiana.*

> **Estado: nunca probado manualmente en un Mac real.** Las pruebas automáticas se ejecutan en los Mac de GitHub.

## 1. Qué necesitas

| Elemento | ¿Requerido? | Notas |
|---|---|---|
| macOS 14 o posterior en **Apple Silicon** (M1 o más reciente) | sí | en Mac Intel algunos paquetes fijados no tienen una compilación lista para usar |
| [Homebrew](https://brew.sh) | sí | `setup.sh` lo usa para instalar Python 3.13, git y ripgrep |
| Al menos una clave API gratuita | sí, a menos que solo uses Ollama | Groq, OpenRouter, Gemini o NVIDIA |
| Claude Code | opcional | Claude como cerebro |
| Ollama para macOS | opcional | modelos locales |
| Derechos de administrador | **no** | todo se instala en la carpeta del proyecto y en tu carpeta personal |

## 2. Instalar

La forma más sencilla, en **Terminal**: un archivo que pregunta primero, descarga V.A.B.S en la carpeta `vabs` de tu directorio personal y ejecuta `setup.sh`. Vuelve a ejecutarlo para actualizar.

```bash
curl -fsSLO https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.sh
bash vabs-install.sh
```

O manualmente. Abre **Terminal** en la carpeta donde quieras V.A.B.S:

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
```

`setup.sh` en macOS:
1. instala `python@3.13`, `git` y `ripgrep` con Homebrew (`--no-apt` omite este paso);
2. crea `.venv` e instala las dependencias desde `requirements.lock` **solo con hashes SHA-256 verificados**;
3. crea `.env` a partir de `.env.example` con permisos 600.

## 3. Configurar las claves y comprobar

Pega al menos una clave gratuita en `.env` (README, sección "Free API keys"), luego:

```bash
./vabs.sh --diagnostica
./vabs.sh --checks
./vabs.sh
```

## 4. Seguridad en macOS: qué es diferente respecto a Linux

- **Sandbox de comandos con `sandbox-exec`** (integrado en macOS): tu carpeta personal está oculta excepto el proyecto y las herramientas de desarrollo, escribe solo en la carpeta del proyecto y carpetas temporales, `.git` escribible solo por `git`, archivos listados en `.agentignore` cubiertos, sin red a menos que confirmes el comando.
- Se activa **solo si una autocomprobación real al inicio es exitosa** (debe poder escribir en el proyecto y NO debe leer un archivo de prueba en tu carpeta personal ni escribir fuera). Si la prueba falla, no hay sandbox y **cada** comando de shell pide Sí/No. `./vabs.sh --diagnostica` te indica en qué caso te encuentras.
- Ausente en comparación con Linux: límites de RAM/procesos, y cuando un comando confirmado tiene red, también puede acceder a tu red local (no solo a internet).

## 5. Mismas funciones que en Linux, con launchd

Las tareas programadas, el servicio de aplicación web y el inicio automático son agentes de launchd en `~/Library/LaunchAgents` (`com.vabs.*`, sin sudo); el lanzador de escritorio es `~/Desktop/V.A.B.S.command`. Una tarea perdida mientras el Mac está en reposo se ejecuta al despertar. Voz: `./setup_voice.sh` (instala ffmpeg con Homebrew; macOS pide acceso al micrófono la primera vez). La frase de activación por voz (`./vabs.sh --wake on`, después de `./setup_voice.sh`) utiliza Vosk 0.3.44, la última versión con un paquete para macOS, y ffmpeg para el micrófono: aún no probado en un Mac real. Si no funciona, usa el botón TALK en la aplicación o el gesto/tecla del sistema. La aplicación web permanece activa al iniciar sesión con baja prioridad (en Linux es un puerto inactivo). `cal:<…>` programaciones y `--ollama-permission` son solo para Linux. **Aún no probado.**

Aplicación de escritorio: `python main.py --app-installa` crea `~/Applications/V.A.B.S.app` localmente (no se descarga nada, por lo que no hay advertencia de Gatekeeper); la ventana es, por defecto, una ventana nativa pywebview/WKWebView (instalación opcional con hashes, `requirements-app.lock`); sin ella, Chrome/Chromium/Edge en modo aplicación; luego el navegador predeterminado (`VABS_APP_ENGINE` fuerza uno). **Aún no probado en un Mac real.**

## 6. Actualización

```bash
git pull --ff-only
.venv/bin/pip install --require-hashes --no-deps -r requirements.lock
```

Para desinstalar, elimina la carpeta del proyecto y la carpeta de datos `~/.local/share/vabs`.
