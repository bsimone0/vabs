# V.A.B.S en Windows 10/11: guía paso a paso

**Idioma:** [English](../en/WINDOWS.md) · [Italiano](../it/WINDOWS.md) · [中文](../zh/WINDOWS.md) · [हिन्दी](../hi/WINDOWS.md) · Español · [العربية](../ar/WINDOWS.md)

*Traducido por una IA y no revisado por hablantes nativos: si hay diferencias, vale la versión italiana.*

> **Estado: probado parcialmente en un equipo real** (24-12-2026, Windows 11 Home, Celeron, 4 GB): instalación, diagnósticos, inicio de la aplicación web, comandos de baja integridad, tareas programadas, salida de voz, apertura de la ventana de la aplicación y desinstalación. **Aún no probado:** chat en la aplicación, el micrófono, `uninstall.ps1 -PurgeData` y las versiones posteriores a ese día (solo las pruebas automáticas, en las máquinas de GitHub).
>
> Si la voz no se carga, actualiza Visual C++: https://aka.ms/vs/17/release/vc_redist.x64.exe. No ejecutes V.A.B.S como administrador: la baja integridad no se aplica (V.A.B.S lo detecta y cada comando sigue pidiendo Sí/No).

## 1. Qué necesitas

| Elemento | ¿Requerido? | Notas |
|---|---|---|
| Windows 10 u 11, **x64** | sí | ARM64 no es compatible (no hay paquetes con hashes para ello) |
| Python **3.10–3.13, 64 bits**, desde python.org | sí | no el de la Microsoft Store; se recomienda 3.11+ |
| Git for Windows | muy recomendado | proporciona `git` (para actualizaciones) y **Git Bash** (para la herramienta de shell) |
| Al menos una clave API gratuita | sí, a menos que solo uses Ollama | Groq, OpenRouter, Gemini o NVIDIA |
| Claude Code + `ANTHROPIC_API_KEY` | opcional | Claude como cerebro; uso de pago en tu cuenta de Anthropic |
| Ollama para Windows | opcional | modelos locales, nada sale del PC para esas solicitudes |
| Derechos de administrador | **no** | todo se instala en la carpeta del proyecto y en tu perfil de usuario |

Cuando instales Python, marca **"Add python.exe to PATH"** o deja activado el lanzador `py` (el valor predeterminado).

## 2. Instalar

La forma más sencilla: guarda [vabs-install.cmd](https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.cmd) (clic derecho, "Guardar enlace como") y haz doble clic en él. Pregunta primero, luego instala Git y Python solo para tu usuario si faltan (con winget), descarga V.A.B.S en `%USERPROFILE%\vabs` y ejecuta `install.ps1`. Ejecútalo de nuevo para actualizar. El archivo no está firmado, por lo que Windows puede advertirte: ábrelo primero con el Bloc de notas si quieres leerlo.

O manualmente. Abre **PowerShell** (no como administrador) en la carpeta donde quieras V.A.B.S:

```powershell
git clone https://github.com/bsimone0/vabs.git
cd vabs
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

Lo que hace el instalador, en orden:

1. se detiene si Windows no es x64 o no se encuentra Python 3.10–3.13 de 64 bits;
2. crea `.venv` en la carpeta del proyecto;
3. instala pip y los paquetes **solo con hashes SHA-256 verificados** (`requirements-pip.lock`, `requirements.lock`);
4. crea `.env` a partir de `.env.example` y lo restringe a tu usuario de Windows con `icacls`;
5. advierte si falta Git Bash y te recuerda que Windows no tiene un entorno aislado (sandbox) de comandos completo;
6. ejecuta `--diagnostics`.

`-ExecutionPolicy Bypass` se aplica solo a ese proceso de PowerShell: la política de tu sistema no cambia. Sin git, descarga el ZIP desde GitHub, extráelo y ejecuta el mismo `install.ps1` (las actualizaciones requerirán un nuevo ZIP).

## 3. Configurar las claves

```powershell
notepad .env
```

Introduce al menos una clave, por ejemplo `GROQ_API_KEY=...`. Gemini y NVIDIA necesitan tu confirmación explícita de sus términos antes de la primera solicitud:

```powershell
.\vabs.cmd --gemini-terms
.\vabs.cmd --nvidia-terms
```

**Claves fuera del archivo de texto plano (recomendado).** Una bóveda protegida por tu cuenta de Windows (DPAPI: sin contraseña, legible solo por tu usuario en este PC):

```powershell
.\vabs.cmd --vault-create "$env:LOCALAPPDATA\vabs\keys.vault" --dpapi
.\vabs.cmd --vault-check "$env:LOCALAPPDATA\vabs\keys.vault"
```

Luego elimina las claves de `.env` e inicia siempre con `--vault "$env:LOCALAPPDATA\vabs\keys.vault"`. Sin `--dpapi`, la bóveda pide una contraseña en su lugar. DPAPI protege contra otros usuarios y contra la copia del archivo a otro PC; no protege contra programas que se ejecutan como tú.

**Claude como cerebro (opcional).** Instala Claude Code siguiendo las instrucciones oficiales de Anthropic, comprueba que `claude --version` funciona en un nuevo PowerShell, luego pon tu `ANTHROPIC_API_KEY` en `.env` o en la bóveda. El uso se factura a través de Anthropic; establece un límite diario como `VABS_BUDGET_CLAUDE_USD_DAY=2`. La versión pública no utiliza un inicio de sesión de suscripción de Claude.

## 4. Iniciar y usar

```powershell
.\vabs.cmd                 # chat in the terminal
.\vabs.cmd --tui           # interface with tabs
.\vabs.cmd --diagnostics   # health check without models
```

Dentro del chat: `/quota` muestra las solicitudes y tokens por proveedor (desde la API o estimados), `/brain` el estado de Claude, `/undo` revierte los últimos cambios en los archivos, `/language` cambia entre inglés/italiano.

**Comandos de shell.** La herramienta de shell usa solo Git Bash (`C:\Program Files\Git\bin\bash.exe` u otro `bash.exe` que no sea WSL). Sin Git Bash, permanece desactivada y V.A.B.S lo indica.

## 5. Seguridad en Windows: qué es diferente respecto a Linux

- **Sin sandbox completo.** En Linux los comandos se ejecutan aislados (bubblewrap). En Windows **cada** comando de shell pide Sí/No, también en modo `auto`. Los comandos se ejecutan con **baja integridad** (no pueden escribir en tus archivos fuera de la carpeta del proyecto) si una autoevaluación real al inicio es exitosa; aún pueden leer tus archivos y usar la red. Lee cada comando antes de decir Sí.
- La herramienta Bash propia de Claude está **desactivada** en Windows; Claude lee y edita archivos y delega en los modelos gratuitos.
- Las escrituras de archivos dentro del proyecto son automáticas en modo `normal`, con `/undo`; el modo `strict` también las solicita.
- El enlace entre Claude y V.A.B.S para los permisos utiliza `127.0.0.1` con un secreto aleatorio para cada sesión.
- `.env` está limitado a tu usuario por el instalador; los permisos de archivo como `600` no existen en Windows.

## 6. Mismas funciones que Linux, diferente infraestructura

- Trabajos programados (`--job-add`, `--jobs`): Programador de tareas, carpeta `VABS`, para tu usuario, sin administrador. Una hora perdida se ejecuta cuando el PC vuelve a estar encendido. Los trabajos `boot` van a la carpeta de Inicio. Las programaciones `cal:<…>` solo existen en Linux.
- `--autostart on`, `--desktop`, `--wake on`, `--web-setup`: un archivo `vabs-*.cmd` en la carpeta de Inicio (al iniciar sesión). La aplicación web permanece encendida al iniciar sesión con bajo uso (en Linux es un puerto inactivo que inicia V.A.B.S solo cuando te conectas).
- Voz: `install.ps1 -Voice` (mismos paquetes con hash que en Linux, ffmpeg desde winget). Otro micrófono: `VABS_MIC_DEVICE`.
- Apagado desde el teléfono: `shutdown /s`; notificaciones: un globo en el área de notificación.
- `--ollama-permission` es solo para Linux: explica por qué no es necesario.
- `uninstall.ps1` elimina los archivos de Inicio y las tareas `VABS`.

- Aplicación de escritorio: `install.ps1` pone «V.A.B.S» en el menú Inicio; la ventana es Edge/Chrome en modo aplicación (pywebview nativo + ventana WebView2 como alternativa opcional, con hashes). Comprueba la integridad y el diagnóstico al iniciar y los muestra en la ventana. **En un PC real con Windows solo se probó su apertura.**

## 7. Dónde están las cosas

| Qué | Dónde |
|---|---|
| Código, `.venv`, `.env`, `logs\` | la carpeta que clonaste |
| Chats, memoria, configuración, bóveda (si la pusiste allí) | `%LOCALAPPDATA%\vabs` |
| Notas (bóveda de Obsidian) | `%USERPROFILE%\vabs-vault` |
| Iniciar al iniciar sesión (solo con `-Autostart`) | `V.A.B.S.cmd` en tu carpeta de Inicio |

## 8. Actualización

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Update
```

Se detiene sin cambiar nada si tienes cambios locales o si la actualización no es un avance rápido (fast-forward).

## 9. Desinstalación

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1 -PurgeData
```

El primero elimina `.venv`, `logs` y el inicio al arrancar; el segundo también `%LOCALAPPDATA%\vabs` tras una confirmación. Cierra V.A.B.S primero. `.env`, la carpeta de código y `%USERPROFILE%\vabs-vault` nunca se eliminan: elimínalos tú mismo.

## 10. Problemas

Los mensajes del propio instalador están en italiano; V.A.B.S sigue el idioma de tu interfaz.

| Mensaje | Qué hacer |
|---|---|
| `serve Python 3.10-3.13 x64` | instala Python 3.10–3.13 de 64 bits desde python.org, abre un nuevo PowerShell |
| errores de hash o "requirements.lock" de pip | probablemente estás en Python 3.14 o Python de 32 bits: usa 3.10–3.13 de 64 bits |
| `Git Bash non trovato` | instala Git para Windows; el `bash.exe` de WSL nunca se usa |
| `not needed on Windows` | `--ollama-permission` solo existe en Linux (sección 6) |
| la desinstalación no puede eliminar `.venv` | V.A.B.S sigue abierto: ciérralo y ejecuta el desinstalador de nuevo |
| PowerShell se niega a ejecutar el script | usa el comando `powershell -ExecutionPolicy Bypass -File ...` exacto que se muestra arriba |

## 11. Datos que salen de tu PC

Cada solicitud a Groq, Gemini, OpenRouter, NVIDIA o Anthropic envía la conversación (y los extractos de archivos necesarios para ella) a esa empresa, bajo sus términos; consulta [THIRD-PARTY-LICENSES.md](../en/THIRD-PARTY-LICENSES.md), sección "AI provider terms". Las claves y los valores `.env` se eliminan de lo que se envía. Solo los modelos de Ollama responden sin enviar nada.
