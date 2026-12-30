# V.A.B.S — agente de IA para tu PC, desde una app, el teléfono, la voz o el terminal: ahorra tu uso de Claude, privado por diseño, modelos gratuitos o los que conectes

![V.A.B.S: el agente de IA para tu PC, desde una app, el teléfono o la voz](docs/banner-en.png)

**Idioma:** [English](README.md) · [中文](README.zh.md) · [हिन्दी](README.hi.md) · Español · [العربية](README.ar.md) · [Italiano](README.it.md)

*Traducido por una IA, sin revisión de un hablante nativo. Si algo no coincide, vale la versión italiana. Instalación, seguridad, privacidad y contribuciones también están en español; los demás documentos, en inglés e italiano.*

V.A.B.S es un asistente para programar y gestionar tu PC, en Linux, macOS y Windows. Se usa desde una **app con
Chat, Code y Hablar** (una ventana en el PC, o tu teléfono), con la **voz** o en el **terminal**. Envía el trabajo diario a **modelos de IA
con plan gratuito** (Gemini, Groq, OpenRouter, o modelos locales con Ollama) y, si usas **Claude Code**, puede pasarle las
tareas de programación más difíciles (con tu propia clave API de Anthropic, [ver abajo](#claude-code-with-far-fewer-tokens)), así Claude se gasta donde importa. Lee y modifica archivos y ejecuta comandos con tu
permiso (aislados en una jaula en Linux).

![V.A.B.S corrige un error desde la app con un modelo local y luego muestra las líneas cambiadas](docs/demo-en.gif)

*Una ejecución real en la app, en Code: un modelo local pequeño (`qwen3:4b-instruct` con Ollama), sin nube, Claude Code apagado;
las pausas de más de 1,5 s están acortadas. [La misma ejecución en vídeo](docs/demo-en.mp4), con pausa y pantalla completa. El mismo trabajo se puede hacer en el terminal.*

![Chat responde a una pregunta, Code corrige y ejecuta un archivo, Hablar escucha](docs/app-en.png)

*Chat, Code y Hablar en una ventana del tamaño de un teléfono (capturas de la app real en Chrome, mismo modelo local).*

> **Plataforma:** probado a fondo en hardware real solo en **Linux x86_64** (Debian 13, Python 3.13). **Windows 10/11 x64** funciona
> de forma nativa (sin WSL) y **macOS** (Apple Silicon) también; Windows está **probado en parte**, macOS **nunca a mano** (solo las pruebas automáticas, en los Mac de GitHub): mismas funciones que en Linux (tabla
> más abajo), pero sin jaula completa en Windows (cada comando pregunta Sí/No). Detalles:
> [docs/es/PLATFORMS.md](docs/es/PLATFORMS.md).

## Por qué V.A.B.S

- **Ahorra tu uso de Claude**: medido frente a una configuración real de Claude Code, V.A.B.S costó un 58 % menos a la misma velocidad
  (tabla [más abajo](#claude-code-with-far-fewer-tokens)).
- **Linux, macOS y Windows**: una instalación por sistema y las mismas funciones en todos, salvo la jaula completa para los comandos, que solo existe en Linux (macOS nunca probado
  a mano, Windows solo en parte: ver la nota de arriba).
- **Privado por diseño**: las claves API y los secretos se filtran antes de que nada llegue a un modelo, `.agentignore` le oculta
  archivos, y chats, notas y ajustes se quedan en tu PC.
- **Tus modelos, los gratuitos bastan**: conecta los modelos que quieras (proveedores con plan gratuito, modelos locales con Ollama,
  Claude Code o tu propia clave de Anthropic); también funciona muy bien solo con modelos gratuitos.

- **Primero los modelos gratuitos, con muchos proveedores**: alterna entre varios proveedores y modelos y pasa al siguiente
  cuando se acaba una cuota. Una guardia solo acepta proveedores con un plan gratuito documentado y modelos que cumplen la
  regla gratuita de cada uno (por ejemplo `:free` en OpenRouter), te pide confirmar que cada cuenta no tiene facturación y
  aparta a un proveedor que responde «pago requerido» hasta que decidas en Ajustes → Conexiones. No puede controlar cómo factura un proveedor: usa cuentas
  sin método de pago.
- **Claude Code solo cuando hace falta (opcional)**: preguntas, búsquedas y lectura de archivos van a los modelos gratuitos; Claude recibe
  lo que de verdad lo necesita, con el modelo adecuado más pequeño (detalles abajo).
- **Comandos comprobados y luego aislados**: los comandos arriesgados preguntan Sí/No, las claves nunca se envían a los modelos, cada cambio se puede
  deshacer y en Linux cada comando se ejecuta en una jaula `bubblewrap`. Límites y detalles: [SECURITY.md](SECURITY.es.md).
- **App, voz, terminal**: la app tiene Chat y Code separados, y Hablar escucha con un toque; funciona en una ventana en el
  PC (`./setup_desktop.sh` en Linux) y en tu teléfono u otros PC (con Tailscale).
- **Local y sin conexión**: modelos locales opcionales (Ollama; V.A.B.S solo propone los que caben en tu RAM/GPU), comandos de voz sin conexión, tareas programadas, memoria del proyecto y notas.

## Para quién es

- Desarrolladores que quieren un agente de programación con IA en el terminal, en una app o en el teléfono.
- Usuarios de Claude Code que prefieren enviar el trabajo sencillo a modelos gratuitos.
- Personas interesadas en los modelos locales y en automatizar su PC.

Tiene una app, pero **no** está pensado para principiantes: se instala desde el terminal, las claves API se ponen en un archivo (o en Ajustes → Conexiones) y hay que leer
las confirmaciones que pide.

> **Idioma de la interfaz:** inglés de serie, o italiano: `/language it` (para volver, `/language en`; nombre italiano
> `/lingua it`) en el chat, o `VABS_LANG=it`. El cambio afecta a los textos, la voz, la frase de activación, el dictado y las respuestas de
> Claude. Los comandos y opciones tienen nombres en inglés (`/undo`, `/key`, `--diagnostics`…); los italianos siguen funcionando.
> La app y las respuestas funcionan también en chino, hindi, español, árabe, francés, alemán y portugués, y V.A.B.S puede añadir otros
> idiomas: pide «añade el polaco».

<a id="claude-code-with-far-fewer-tokens"></a>
## Claude Code con muchos menos tokens

Si usas **Claude Code**, V.A.B.S lo convierte en el «cerebro» que planifica el trabajo, reparte partes a los modelos gratuitos y
comprueba sus respuestas, haciéndole consumir **mucho menos**:

- **Reparto automático**: preguntas, búsquedas, lectura y resumen de archivos van a los modelos gratuitos; Claude solo recibe lo que
  de verdad lo necesita, con el modelo adecuado más pequeño (Haiku → Sonnet → Opus).
- **Delegación**: Claude no lee archivos enteros ni registros largos; se lo pide al «equipo» gratuito y solo recibe el resumen.
- **Coste bajo control**: fija un tope diario en dólares (`VABS_BUDGET_CLAUDE_USD_DAY`, 5 $ si no lo cambias); al alcanzarlo, V.A.B.S sigue solo con los modelos gratuitos.

Medido en 8 tareas de programación (pruebas ocultas, mismas instrucciones y mismo modelo en cada configuración; Claude Code «real» = `claude -p`
con los plugins, skills, MCP y CLAUDE.md del autor; los costes se estiman con precios de API, no son la factura de un plan):

| Configuración | Pruebas ocultas | Tiempo (8 tareas) | Coste estimado |
|---|---|---|---|
| Claude Code, básico (sin plugins) | 8/8 tareas | 200 s | 0,79 $ |
| **V.A.B.S** | 8/8 tareas | 296 s | **0,91 $** |
| Claude Code, configuración real | 8/8 tareas | 287 s | 2,17 $ |

Frente al Claude Code real, V.A.B.S costó un **58 % menos** (2,4 veces más barato) en más o menos el mismo tiempo: su sesión aislada
no arrastra unos 45 000 tokens de plugins, MCP y skills en cada petición. Frente a un Claude Code básico, V.A.B.S costó un 15 %
más y fue más lento en trabajo solo de código. Límites: 8 tareas, una sola repetición para la configuración real, sin reproducción
independiente; el ahorro real depende de tus tareas y tu configuración. Sin Claude Code, V.A.B.S funciona igual, solo con los modelos
gratuitos.

V.A.B.S inicia siempre el programa `claude` **oficial y sin modificar** y nunca lee, guarda ni copia credenciales de
Claude. Cómo obtiene acceso Claude:

- **Tu clave API de Anthropic** (`ANTHROPIC_API_KEY` en `.env`, o Ajustes → Conexiones): disponible en esta versión. El uso lo **paga** el
  dueño de la clave según las condiciones comerciales de Anthropic.
- **Tu suscripción a Claude** (el inicio de sesión que haces dentro de `claude`): **desactivada en esta versión pública**. La página
  [Legal and compliance](https://code.claude.com/docs/en/legal-and-compliance) de Anthropic (leída el 2026-12-14) pone
  condiciones para usar Claude Code dentro de productos de terceros que aún no se han resuelto; volver a activarla es una
  decisión del responsable del proyecto (`vabs/claude_access.py`), no un ajuste. Los tokens de `claude setup-token` ya no
  se usan: si una bóveda antigua contiene uno, `./vabs.sh --vault-forget-token FILE` lo borra.

Sin Claude, V.A.B.S lo dice en el chat y responden los modelos gratuitos. Los invitados de la app web solo usan modelos gratuitos.
Detalles: [condiciones de los proveedores de IA](docs/en/THIRD-PARTY-LICENSES.md#ai-provider-terms).

## Inicio rápido

Elige tu sistema. En todos necesitas **Python 3.10–3.13** (mejor 3.11 o superior; la voz en el PC requiere 3.11+),
`git` y **al menos una clave API gratuita** (OpenRouter; Groq y Gemini tras confirmar sus condiciones, ver abajo).
Bastan 4 GB de RAM sin modelos locales. No hacen falta permisos de administrador, salvo `sudo` para `apt` en Linux.

**La forma más sencilla: un solo archivo.** Pregunta antes de empezar, descarga V.A.B.S en la carpeta `vabs` de tu carpeta personal, instala lo que falta y se puede volver a ejecutar para actualizar.

**Windows:** guarda [vabs-install.cmd](https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.cmd) (clic derecho, «Guardar enlace como») y haz doble clic. Windows puede avisar de que el archivo es desconocido: no está firmado. Antes puedes abrirlo con el Bloc de notas y leerlo.

**Linux (Debian, Ubuntu) y macOS** (con Homebrew), en la terminal:

```bash
curl -fsSLO https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.sh
bash vabs-install.sh
```

O paso a paso:

### Linux (Debian, Ubuntu y derivados)

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
nano .env
./vabs.sh --diagnostics
./vabs.sh
```

Línea por línea: `setup.sh` instala los paquetes del sistema con `apt` (incluidos `bubblewrap` y `passt` para la jaula),
crea `.venv` e instala las dependencias de `requirements.lock` con hashes SHA-256 verificados (se detiene antes que
instalar algo sin verificar); en `.env` (creado por `setup.sh`, permisos 600) pega **tus** claves API gratuitas, que
solo se envían a su propio proveedor; `--diagnostics` comprueba claves, proveedores, jaula y hardware y
te dice qué falta; la última línea abre la ventana de la app (o el chat en el terminal, si no hay pantalla). Cada comando y opción funciona también
con su nombre italiano (`--diagnostica`).

### macOS (Apple Silicon, aún sin probar)

Necesita [Homebrew](https://brew.sh). En **Terminal**:

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
open -e .env
./vabs.sh --diagnostics
./vabs.sh
```

`setup.sh` instala Python 3.13, git y ripgrep con Homebrew, y luego los mismos paquetes verificados que en Linux.
Paso a paso: [docs/es/MACOS.md](docs/es/MACOS.md).

### Windows 10/11 x64 (probado en parte en un PC real (Windows 11 Home, 4 GB))

Necesita Python de python.org (no el de Microsoft Store) y Git para Windows (incluye Git Bash para la herramienta
de shell). En **PowerShell**, no como administrador:

```powershell
git clone https://github.com/bsimone0/vabs.git
cd vabs
powershell -ExecutionPolicy Bypass -File .\install.ps1
notepad .env
.\vabs.cmd --diagnostics
.\vabs.cmd
```

`-ExecutionPolicy Bypass` vale solo para ese proceso de PowerShell. Añade `-Voice` para instalar también la voz.
Paso a paso: [docs/es/WINDOWS.md](docs/es/WINDOWS.md).

Qué cambia entre los tres sistemas: sección [Linux, macOS y Windows](#linux-macos-and-windows).
Guía completa, voz, actualizaciones, desinstalación y ajustes: **[docs/es/INSTALL.md](docs/es/INSTALL.md)**.

## Claves API gratuitas

| Proveedor | Dónde conseguirla | Variable en `.env` |
|---|---|---|
| Google Gemini (tras `./vabs.sh --gemini-terms`) | https://aistudio.google.com/apikey | `GEMINI_API_KEY` |
| Groq (tras `./vabs.sh --groq-terms`) | https://console.groq.com/keys | `GROQ_API_KEY` |
| OpenRouter (modelos `:free`) | https://openrouter.ai/settings/keys | `OPENROUTER_API_KEY` |
| NVIDIA (opcional, tras `./vabs.sh --nvidia-terms`) | https://build.nvidia.com/ | `NVIDIA_API_KEY` |

También puedes añadir claves desde el chat con `/key`, o en Ajustes → Conexiones. Los planes gratuitos tienen límites por minuto y por día, y cada proveedor tiene
sus condiciones (edad, uso de los datos). **Gemini** solo se usa después de ejecutar `./vabs.sh --gemini-terms`: las condiciones de Google dicen que la
API es para desarrolladores con fines profesionales o empresariales, no para uso de consumo, y en el EEE, Suiza y el Reino Unido
las apps ofrecidas a otros usuarios deben usar servicios de pago, así que los invitados de la app web nunca usan Gemini. Tu confirmación se guarda en
el PC y se puede revocar (`--gemini-terms revoke`); es una declaración tuya, no una prueba de cumplimiento. **NVIDIA** funciona
igual con `./vabs.sh --nvidia-terms`: sus condiciones solo permiten el uso de prueba, no en producción, y prohíben poner la API
a disposición de otros, así que los invitados tampoco usan NVIDIA. **Groq** solo se usa tras `./vabs.sh --groq-terms`:
el Groq Services Agreement dice que sus servicios de nube y modelos no son para consumidores (son para desarrolladores y
empresas) y exige tener 18 años. Sin estas confirmaciones V.A.B.S funciona con los modelos `:free` de OpenRouter o con
modelos locales de Ollama. Qué sale de tu PC y quién decide sobre los datos: [PRIVACY.md](PRIVACY.es.md).

## Tu suscripción a ChatGPT (opcional)

Si tu plan de ChatGPT cumple los requisitos (lo decide OpenAI), V.A.B.S puede usarlo junto con los demás modelos, por la
[vía que ofrece OpenAI](https://developers.openai.com/siwc/token-sharing-open-source) para programas de código abierto que se ejecutan en
el PC del propio usuario (una versión preliminar: puede cambiar):

```bash
./vabs.sh --chatgpt login
./vabs.sh --chatgpt status
./vabs.sh --chatgpt logout
```

Inicias sesión en el sitio de OpenAI y V.A.B.S nunca ve la contraseña. ChatGPT va primero en el trabajo difícil y último en
todo lo demás; al llegar a su límite siguen los otros modelos disponibles. **No es gratis**: consume los límites de tu plan, y también los créditos si
los activaste. El tope para esta app se fija en la [página de uso](https://chatgpt.com/settings/usage). Los invitados de la app web
nunca lo usan. **Probado hasta ahora solo con un servidor de OpenAI simulado, no con una suscripción real.**

## Tus claves: gratis o de pago

En **Ajustes → Conexiones** (abre la app en el PC) o con `./vabs.sh --links add` pegas una clave. V.A.B.S reconoce
de quién es, la prueba y dice **Gratis**, **De pago** o **No se sabe** (entonces lo dices tú). Conoce Gemini, Groq, OpenRouter, NVIDIA,
Cerebras, Mistral, OpenAI, xAI, DeepSeek y Claude.

- Las claves gratuitas se activan enseguida. Gemini, Groq y NVIDIA piden además confirmar sus condiciones.
- Lo que cuesta dinero **queda apagado hasta que permitas el gasto**. Después se usa solo cuando los gratuitos en línea no pueden responder,
  o primero en el trabajo difícil si lo indicas, hasta 30 peticiones al día (se puede cambiar). El chat te avisa cuando empieza a responder un modelo de pago.
- V.A.B.S cuenta peticiones, **no dinero**: fija el tope de dinero en el sitio del proveedor. Para una clave de Claude el tope es en dólares
  (5 $ al día, se puede cambiar), con la cifra que da Claude Code: el trabajo en curso termina y puede superarla.
- Las claves solo se añaden desde el PC. Desde el teléfono ves las conexiones y las enciendes o apagas. Los invitados nunca usan una clave de pago.

**Probado solo con proveedores simulados, no con claves de pago reales.** Sin claves de pago V.A.B.S funciona como antes, gratis.

## Otras suscripciones

Suscripciones que V.A.B.S **no admite** hoy (páginas oficiales leídas el 2026-12-28):

- **Google**: AI Pro no se puede usar en otros programas; AI Ultra solo en
  [las apps que enumera](https://aistudio.google.com/docs/google-ai-plan-in-other-apps) (prueba piloto hasta el 2027-01-09), y V.A.B.S
  no está entre ellas. La clave API de arriba es otra cosa, con sus propias condiciones.
- **Mistral**: los planes de pago [incluyen algo de uso de la API](https://docs.mistral.ai/admin/billing-usage/subscriptions), también desde
  otros programas: puedes añadir su clave como arriba.
- **GitHub Copilot**: posible con [su SDK](https://github.com/github/copilot-sdk), no hecho.
- **Grok**: algunos programas ofrecen el inicio de sesión, pero no encontramos una regla oficial abierta a cualquier programa.
- **Claude**: ver [arriba](#claude-code-with-far-fewer-tokens).

## Uso

```bash
./vabs.sh
./vabs.sh --tui
./vabs.sh --mode strict
./vabs.sh -p "explain main.py"
./vabs.sh --resume
./vabs.sh --checks
```

En orden: la ventana de la app (o el chat en el terminal, si no hay pantalla o navegador; `VABS_UI=cli` elige siempre el terminal); interfaz de paneles en el terminal; preguntar antes de cada acción que no sea leer; una sola
pregunta y salir; retomar el último chat; las comprobaciones de integridad que se hacen en cada inicio.

En el chat: `/help` muestra los comandos, `/undo` deshace el último cambio, `/clear` abre un chat nuevo,
`/folder` seguido de una ruta pasa a otra carpeta de proyecto sin reiniciar. Para enseñarle una captura o una foto, da el
nombre del archivo: lo lee un modelo gratuito que ve imágenes (`VABS_VISION_MODELS` elige cuáles).

**Ajustes** (al final de la barra de chats) sustituye casi todos los comandos por botones: modelos, conexiones, skills, tareas programadas, memoria, chats guardados,
privacidad y mantenimiento. `/help` dice dónde está cada comando.

### Modelos locales (opcional)

1. Instala Ollama: https://ollama.com/download
2. Pide en el chat «trova un modello locale adatto a questo PC» («busca un modelo local adecuado para este PC»): V.A.B.S
   muestra RAM, GPU y modelos compatibles, los prueba y pide confirmación.
3. `VABS_LOCAL_MAX_GB=6` en `.env` fija a mano la memoria máxima de un modelo.
4. El modelo local por defecto es `qwen2.5:1.5b` (Apache-2.0): V.A.B.S no lo descarga solo, así que antes de usarlo
   sin internet descárgalo con `ollama pull qwen2.5:1.5b`. Los modelos Qwen 3B se pueden elegir, pero su licencia
   es solo para investigación o evaluación ([licencias de terceros](docs/en/THIRD-PARTY-LICENSES.md)).
5. Cómo inicia V.A.B.S Ollama: en cada arranque, si nada responde en la dirección del proveedor `ollama`
   (`http://127.0.0.1:11434`), V.A.B.S mira tu almacén de modelos (`~/.ollama/models`, u `OLLAMA_MODELS` si es una
   ruta). Si contiene modelos, inicia su propio `ollama serve` con tu usuario y `OLLAMA_MODELS` apuntando a ese
   almacén (registro: `~/.local/share/vabs/ollama-utente.log`) y lo detiene al cerrarse. Si está vacío,
   inicia el servicio del sistema `ollama.service` (sin contraseña solo tras `./vabs.sh --ollama-permission`).
   Si ya hay un servidor Ollama en marcha, V.A.B.S lo usa y nunca lo detiene. Requisitos: el comando `ollama`
   en `PATH` y el modelo ya descargado; no se cambia nada en la instalación de Ollama ni en su servicio.
   `VABS_OLLAMA_AVVIO=utente|sistema` fuerza una de las dos vías, `VABS_OLLAMA_AUTOSTART=off` desactiva el arranque.
6. Diagnóstico: `./vabs.sh --checks` muestra la línea `locali`. «attivo ma senza il modello qwen2.5:1.5b» con el
   modelo en `~/.ollama/models` significa que el servidor activo es el servicio del sistema (que usa `/usr/share/ollama`):
   detenlo (`sudo systemctl stop ollama`) y vuelve a abrir V.A.B.S. «porta 11434 è occupata» significa que otro programa ocupa
   el puerto (`ss -ltnp | grep 11434`). Prueba sin conexión: `VABS_OFFLINE=1 ./vabs.sh -p "..."` responde con
   `ollama/qwen2.5:1.5b`. Probado solo en Linux con Ollama 0.40.21.

### Control desde el teléfono u otro PC (opcional)

```bash
./vabs.sh --web-setup          # servicio web + Tailscale (solo tus dispositivos), código QR de un solo uso
./vabs.sh --admin-password     # contraseña para los comandos de administrador
./vabs.sh --devices            # lista de dispositivos, confianza, bloqueos
```

Abre el enlace en el teléfono (con Tailscale instalado y la misma cuenta). Cada dispositivo nuevo entra como invitado hasta que
lo apruebes desde el dispositivo principal o desde el PC.

**Chat y Code.** Arriba eliges siempre entre Chat, Code y Hablar. **Chat** es para preguntas, textos, búsquedas web, fotos y archivos: no ejecuta comandos, no ve tus proyectos
y solo usa su carpeta (`~/progetti/Chat`). **Code** trabaja en la carpeta que elijas, como en el terminal. Hay una única lista de chats, que indica dónde hablaste; cuando
un Chat necesita más, «Continuar en Code» abre Code con tu petición ya escrita. **Hablar** escucha con un toque y trabaja donde estabas, en Chat o en Code.

**Pensamiento.** El botón sobre la casilla elige cuánto piensa el modelo antes de responder: Automático, Bajo, Medio, Alto o Máximo. Pensar más es más lento y gasta más cuota. Vale para lo que
escribes, no para la voz, y para Claude, Gemini, Groq y OpenRouter; los demás modelos responden como siempre.

**Web.** El botón de al lado elige si buscar en la web: Automático busca cuando hace falta; Siempre busca antes de cada
respuesta escrita; Nunca no busca ni abre páginas, tampoco con la voz. En Code, comandos como `git` y `npm` siguen usando la red.

**Memoria.** V.A.B.S resume los chats terminados con los modelos gratuitos y, cuando mencionas un chat anterior, busca en los guardados en tu PC. Los Chat solo ven Chat; Code solo ve los chats de la misma
carpeta. En Ajustes → Memoria puedes apagarla, ver qué recuerda o borrar los resúmenes. Ajustes → Chats guardados elimina todos los chats, solo los de Chat o solo los de Code. Un chat eliminado se lleva su resumen.

**Claves de otras IA.** En Ajustes → Conexiones pegas una clave y V.A.B.S dice de quién es y si es gratis o de pago. Lo que cuesta dinero queda apagado hasta que permitas el gasto, con un tope diario.

**Android y iPhone.** El trabajo lo hace el PC; el teléfono es la ventana, a través de Tailscale.
- **Android**: abre el enlace en Chrome e instala la app web (PWA, el único sitio con notificaciones Web Push), o
  usa la app nativa, que **compilas tú** en el PC con `./android/build.sh` (necesita un JDK y el SDK de Android; sin
  Play Store, sin descargar nada). La app nativa se probó en el teléfono Samsung del autor; voz, cámara y descargas
  de archivos funcionan con los selectores y el reconocimiento del propio teléfono.
- **iPhone**: solo la app web: Safari → Compartir → **Añadir a pantalla de inicio**. Las notificaciones solo funcionan con la app instalada
  en la pantalla de inicio (iOS 16.4 o posterior). **No hay app nativa**, y el reconocimiento de voz dentro de la app web del iPhone
  **no está verificado**. iPhone: aún sin probar.

### Tareas programadas

```bash
./vabs.sh --job-add spazio --schedule "daily 09:00" --job-prompt "controlla lo spazio su disco e avvisami se è sotto il 10%"
./vabs.sh --jobs
```

La petición se puede escribir también en tu idioma («comprueba el espacio en disco y avísame si baja del 10 %»); `--jobs` muestra las tareas.

### Vídeos e imágenes (herramientas opcionales)

Pregunta «¿qué error se ve en demo.mp4?» o da un enlace: V.A.B.S convierte un **archivo de vídeo** de tu carpeta en texto (duración,
voz a partir de los subtítulos o de una transcripción local, y algunos fotogramas descritos con su minuto) con un modelo gratuito que
ve imágenes. De un **enlace web** solo lee el título y los subtítulos y no descarga el vídeo (muchos sitios lo prohíben
en sus condiciones). Necesita `ffmpeg` (`sudo apt install ffmpeg` / `brew install ffmpeg` / `winget install Gyan.FFmpeg`)
y, para los enlaces, `yt-dlp`; V.A.B.S los sugiere y nunca los instala. Los fotogramas se envían al proveedor gratuito que
configuraste, como cualquier imagen. La idea viene de [claude-video](https://github.com/bradautomates/claude-video) (MIT).

### Análisis de binarios (herramientas opcionales)

Pide «analiza el binario prog.exe»: V.A.B.S lo lee sin ejecutarlo ni modificarlo (formato, SHA-256, cadenas, símbolos,
secciones, desensamblado) y solo para estudio lícito o interoperabilidad; cracks, keygens y elusión de licencias o DRM se
rechazan. Funciona con Python puro y es más completo con estos programas gratuitos, que V.A.B.S sugiere pero nunca
instala:

| Programa | Añade | Linux (Debian/Ubuntu) | macOS | Windows |
|---|---|---|---|---|
| binutils | símbolos, secciones, desensamblado | `sudo apt install binutils` | `brew install binutils` | MSYS2, luego `pacman -S mingw-w64-ucrt-x86_64-binutils` |
| rizin | funciones e importaciones de PE y Mach-O | `sudo apt install rizin` | `brew install rizin` | instalador de github.com/rizinorg/rizin/releases |
| jadx | clases Java en APK, JAR, DEX | zip de github.com/skylot/jadx/releases | `brew install jadx` | zip de github.com/skylot/jadx/releases |
| binwalk | archivos incrustados (solo análisis) | `sudo apt install binwalk` | `brew install binwalk` | `cargo install binwalk` |
| Ghidra | descompilador a pseudo-C, lo usas tú | zip de ghidra-sre.org + OpenJDK 21 | `brew install --cask ghidra` | zip de ghidra-sre.org + OpenJDK 21 |

## Dónde están los datos

Tu configuración, claves, chats, registros y notas se guardan en tu PC: las claves en `.env`, los chats y ajustes en
`~/.local/share/vabs/`, los registros en `logs/`, las notas en `~/vabs-vault`, la memoria del proyecto en `VABS.md` en la carpeta de trabajo
(exclúyelo de tu git si no quieres compartirlo). Lo que una petición necesita (tus mensajes y los trozos de archivos
o de salida de comandos que usa el agente, tras ocultar los secretos que V.A.B.S reconoce) **se envía al proveedor de IA que
uses**, y a Claude Code si lo activas; las búsquedas web van a DuckDuckGo. Solo los modelos locales (Ollama) lo mantienen todo en
el PC. Detalles: [SECURITY.md](SECURITY.es.md#privacy).

## Configuración

Las claves van en `.env` (sección de arriba, `/key` en el chat, o Ajustes → Conexiones). Otros ajustes (límites de la jaula, confianza de los dispositivos, memoria de los modelos
locales): tabla «Useful settings» en [docs/es/INSTALL.md](docs/es/INSTALL.md). Las reglas que das a Claude en `CLAUDE.md`
(globales y por proyecto) valen también para V.A.B.S.

<a id="linux-macos-and-windows"></a>
## Linux, macOS y Windows

Las mismas funciones en los tres sistemas; solo cambia lo de debajo. Linux está probado en un ordenador real (Debian 13);
macOS: **nunca probado a mano**, solo las pruebas automáticas en los Mac de GitHub. Windows: **probado en parte** (ver la guía de Windows).

| Qué puedes hacer | Linux | macOS | Windows |
|---|---|---|---|
| Agente, chat, interfaz de ventanas, app del teléfono | sí | sí | sí |
| Jaula para los comandos | bubblewrap + passt + seccomp | `sandbox-exec`, solo si pasa la autocomprobación inicial | integridad baja + Sí/No en cada comando |
| Tareas programadas (`--job-add`) | temporizadores systemd | agentes launchd | Programador de tareas, sin administrador |
| Arranque al iniciar sesión, icono de escritorio | sí | sí (Terminal) | sí (carpeta Inicio) |
| Ventana de la app de escritorio | ventana nativa pywebview (modo app de Chromium como alternativa) | nativa (WKWebView), aún sin probar | nativa (WebView2); solo se probó a abrirla |
| Voz y activación por voz (`--wake`) | `./setup_voice.sh` | `./setup_voice.sh` (ffmpeg de Homebrew); frase de activación con Vosk 0.3.44, sin probar en un Mac real | `install.ps1 -Voice` (ffmpeg de winget) |
| Servicio de la app web (`--web-setup`) | puerto en reposo, 0 % de CPU hasta que te conectas | activo al iniciar sesión, prioridad baja | activo al iniciar sesión |
| Enlace público por unas horas, apagado desde el teléfono, notificaciones | sí | sí | sí |
| Modelos gratuitos que ven imágenes, `/folder` para cambiar de carpeta | sí | sí | sí |
| Ayudas para analizar binarios (sugeridas, nunca instaladas) | `apt` | `brew` | MSYS2, versiones de GitHub, `cargo` |

Solo en Linux: horarios `cal:<…>`, `--ollama-permission` (en los demás no hacen falta).

## Límites conocidos

- Probado a fondo en un ordenador real solo en **Linux x86_64** (Debian 13, Python 3.13). Windows: en parte, en un solo PC.
  macOS y Linux ARM: solo las pruebas automáticas, en las máquinas de GitHub ([docs/es/PLATFORMS.md](docs/es/PLATFORMS.md)).
- **La voz sigue el idioma de la interfaz**: en inglés, las voces Piper `en_US-ljspeech-medium` y
  `en_US-norman-medium` (dominio público), el modelo inglés de Vosk y la frase de activación «agent wake up»; con `/language it`
  las italianas (Paola, Riccardo, «agente svegliati»). Voces y modelos se descargan la primera vez, comprobando sus huellas
  SHA-256. Las frases de activación de los demás idiomas se probaron solo con voces sintéticas; el árabe usa la inglesa. En hindi, y en chino cuando un texto contiene palabras en letras latinas, lee la voz del navegador (en la app de Android, la voz instalada en el teléfono). Los idiomas añadidos
  los traducen los modelos gratuitos, no un hablante nativo. A Claude y a los modelos gratuitos se les pide responder en el idioma de la interfaz: es una
  instrucción que un modelo a veces puede ignorar.
- Jaula completa para los comandos solo en Linux (ver la tabla de arriba); la voz en el PC requiere Python 3.11+.
- Límites de seguridad y privacidad: [SECURITY.md](SECURITY.es.md#known-limitations).

## Documentación

| Documento | Español | Italiano |
|---|---|---|
| Resumen | [README.es.md](README.es.md) | [README.it.md](README.it.md) |
| Guía completa (página HTML) | [docs/guide.es.html](docs/guide.es.html) | [docs/guida.html](docs/guida.html) |
| Instalación (Linux, Windows), ajustes | [docs/es/INSTALL.md](docs/es/INSTALL.md) | [docs/it/INSTALLAZIONE.md](docs/it/INSTALLAZIONE.md) |
| Plataformas y límites | [docs/es/PLATFORMS.md](docs/es/PLATFORMS.md) | [docs/it/PIATTAFORME.md](docs/it/PIATTAFORME.md) |
| Windows paso a paso (probado en parte en un PC real (Windows 11 Home, 4 GB)) | [docs/es/WINDOWS.md](docs/es/WINDOWS.md) | [docs/it/WINDOWS.md](docs/it/WINDOWS.md) |
| macOS paso a paso (aún sin probar en un Mac real) | [docs/es/MACOS.md](docs/es/MACOS.md) | [docs/it/MACOS.md](docs/it/MACOS.md) |
| Seguridad y privacidad | [SECURITY.es.md](SECURITY.es.md) | [SECURITY.it.md](SECURITY.it.md) |
| Contribuir | [CONTRIBUTING.es.md](CONTRIBUTING.es.md) | [CONTRIBUTING.it.md](CONTRIBUTING.it.md) |
| Cambios | [CHANGELOG.es.md](CHANGELOG.es.md) | [CHANGELOG.it.md](CHANGELOG.it.md) |
| Licencias de terceros | [docs/en/THIRD-PARTY-LICENSES.md](docs/en/THIRD-PARTY-LICENSES.md) | [docs/it/LICENZE-TERZE-PARTI.md](docs/it/LICENZE-TERZE-PARTI.md) |
| Glosario IT/EN | [docs/es/GLOSSARY.md](docs/es/GLOSSARY.md) | [docs/GLOSSARY.md](docs/GLOSSARY.md) |

Los documentos se escriben en italiano y se traducen: si dos versiones difieren, prevalece la italiana.
La licencia es el texto oficial en inglés de la GNU GPL en [LICENSE](LICENSE), que no se traduce.

## Contribuir y pruebas

Ver [CONTRIBUTING.md](CONTRIBUTING.es.md). Pruebas (sin red):

```bash
source .venv/bin/activate
for t in tests/test_*.py; do python -m tests.$(basename "$t" .py) < /dev/null | tail -1; done
```

Qué cambió en cada versión: [CHANGELOG.es.md](CHANGELOG.es.md).
## Descargo de responsabilidad

V.A.B.S es software experimental que se ofrece **«tal cual», sin ninguna garantía** (secciones 15-16 de la [LICENSE](LICENSE)).
Es un agente que **lee, escribe y borra archivos y ejecuta comandos** en el ordenador donde lo instalas: quien
lo descarga, instala o usa lo hace **por su cuenta y riesgo y bajo su única responsabilidad**, también por lo que
los modelos de IA decidan hacer. En la medida que permita la ley, los autores no responden de daños, pérdida de datos, costes, incumplimientos de las condiciones de los proveedores
ni de usos ilícitos. Úsalo solo en ordenadores y cuentas tuyos o para los que tengas permiso, revisa siempre
las peticiones de confirmación y guarda copias de seguridad de tus datos. El proyecto no está afiliado a Google, Groq,
OpenRouter, Anthropic, OpenAI, NVIDIA, Mistral, Cerebras, xAI, DeepSeek, Ollama ni Tailscale, ni cuenta con su respaldo; sus servicios tienen sus propias condiciones y límites gratuitos. Nada de esto limita la responsabilidad que la ley no
permite excluir (por ejemplo, por dolo o culpa grave) ni los derechos de los consumidores.

Al usar V.A.B.S aceptas las condiciones de uso de cada proveedor que configures (incluidas la edad mínima y los usos permitidos).
En los planes gratuitos, algunos proveedores pueden usar los textos que envías para mejorar sus servicios: **no envíes datos personales
de otras personas** ni información confidencial. Los planes gratuitos tienen límites por minuto y por día: no son ilimitados. Límites de edad,
uso de los datos y reglas regionales de cada proveedor, leídos el 2026-12-14:
[condiciones de los proveedores de IA](docs/en/THIRD-PARTY-LICENSES.md#ai-provider-terms).

## Gratuito y no comercial

V.A.B.S es y seguirá siendo un proyecto personal gratuito y no comercial: sin versión de pago, sin servicio de pago, sin patrocinios ni
donaciones. Se publica con la GPL-3.0 «tal cual» (artículos 15-16). Los avisos de seguridad son bienvenidos por
el canal privado de GitHub (ver `SECURITY.md`) y se atienden lo antes posible.

## Licencia

Copyright © 2026 bsimone0 (autor original) y los colaboradores de V.A.B.S.

Distribuido con la [GNU GPL v3.0 o posterior](LICENSE): puedes usarlo, modificarlo y redistribuirlo gratis, pero toda
versión modificada que compartas debe seguir siendo **código abierto con la misma licencia**, **conservar este aviso de copyright** e indicar
que se ha modificado. El programa se ofrece «tal cual», sin ninguna garantía (secciones 15-16 de la GPL-3.0). Quien
lo usa es responsable de cumplir las condiciones de los servicios de IA a los que se conecta y las licencias de
los modelos que descarga. Este resumen es solo orientativo: las
condiciones vinculantes son las de [LICENSE](LICENSE).
Las skills de `vabs/claude_plugin/` están adaptadas del proyecto caveman (Apache-2.0, © 2026 Julius Brussee, ver
`vabs/claude_plugin/NOTICE-caveman` y `vabs/claude_plugin/LICENSE-caveman-Apache-2.0`). Licencias de las dependencias:
[docs/en/THIRD-PARTY-LICENSES.md](docs/en/THIRD-PARTY-LICENSES.md).
Google, Gemini, Groq, OpenRouter, Anthropic, Claude, OpenAI, ChatGPT, NVIDIA, Mistral, Cerebras, xAI, DeepSeek, Ollama y Tailscale son marcas de sus respectivos dueños y
se mencionan solo para indicar con qué servicios funciona V.A.B.S.
