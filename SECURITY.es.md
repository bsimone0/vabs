# Seguridad

**Idioma:** [English](SECURITY.md) · [Italiano](SECURITY.it.md) · [中文](SECURITY.zh.md) · [हिन्दी](SECURITY.hi.md) · Español · [العربية](SECURITY.ar.md)

*Traducido por una IA y no revisado por hablantes nativos: si hay diferencias, vale la versión italiana, [SECURITY.it.md](SECURITY.it.md).*

## Informar de una vulnerabilidad

Usa los avisos privados de GitHub del repositorio («Security» → «Report a vulnerability»). No abras issues públicas
ni publiques demostraciones hasta que la corrección esté disponible. Indica la versión (commit), el sistema, los pasos para reproducirla
y el impacto. El proyecto se mantiene en el tiempo libre: sin garantía sobre los plazos de respuesta. Se aceptan avisos en inglés o
italiano.

Versiones con soporte: solo la última versión de la rama principal.

## Qué protege V.A.B.S

- **Aislamiento de los comandos** (Linux con `bubblewrap` y `passt`): cada comando que lanzan los agentes, modelos gratuitos y Claude
  Code, se ejecuta en espacios separados (montajes, procesos, IPC, usuario, red). El sistema es de solo lectura; se escribe
  solo en la carpeta de trabajo; `/tmp`, `/run` y `~/.cache` son privados y temporales; la carpeta personal está vacía salvo
  el proyecto y, en solo lectura, las herramientas de desarrollo. Sin D-Bus, pantalla ni ssh-agent. En x86_64 un filtro seccomp niega una
  lista fija de llamadas al sistema (montajes, creación de espacios, módulos del núcleo, bpf, llaveros, io_uring y similares); no
  es una lista general de llamadas permitidas. Cuando `systemd-run --user --scope` funciona, un cgroup limita la memoria (sin swap) y el
  número de procesos; la CPU tiene solo un peso relativo bajo (`CPUWeight`), no un tope. Los comandos tienen además un tiempo máximo.
  Estado: `./vabs.sh --diagnostica` (línea «isolamento», aislamiento): una protección no activa en tu PC aparece
  como aviso.
- **Red**: cerrada dentro del aislamiento; cuando un comando la necesita, pide Sí/No y solo llega a internet
  pública (las redes privadas, LAN y Tailscale están anuladas dentro del espacio de `pasta`, IPv4 e IPv6). Sin
  `passt`, los comandos de red se ejecutan fuera del aislamiento solo tras tu Sí, y la ventana lo dice; un comando aislado
  que pide la red sin `passt` (p. ej. `VABS_SANDBOX_NET=on`) se rechaza y nunca recibe la red del PC. Las búsquedas web del agente rechazan direcciones y consultas que contengan secretos y direcciones no públicas.
- **Archivos protegidos**: `.env*`, claves, `~/.ssh`, `~/.gnupg`, credenciales de nubes, Claude y GitHub, historiales del shell,
  datos de V.A.B.S y todo lo que pongas en `.agentignore` no los puede leer ninguna herramienta (con el aislamiento activo, ni siquiera
  mediante enlaces simbólicos, comodines o scripts; sin él, solo valen los controles sobre el texto y las confirmaciones Sí/No). Los hooks y la configuración de git, `.agentignore` y `.claude/` son de solo lectura.
- **Confirmaciones**: los comandos destructivos, paquetes, `sudo`, `git push`, rutas fuera de la carpeta y borrados que
  no se pueden recuperar piden Sí/No; `rm -rf /`, formatear y los push forzados están bloqueados. Los comandos que deben actuar en el
  sistema real se ejecutan fuera del aislamiento **solo tras tu Sí**, y la ventana lo dice.
- **Sin aislamiento** (Linux sin `bubblewrap`): cada comando que ejecuta código pide Sí/No con el aviso
  «gira SENZA isolamento» («se ejecuta SIN aislamiento»); los comandos de Claude Code se lanzan igualmente sin las
  credenciales de Claude/Anthropic ni otras variables cuyo nombre parezca un secreto.
- **Windows** no tiene aislamiento y, ante la duda, cierra: cada comando de shell pide Sí/No (también en modo auto), la herramienta Bash de Claude
  se rechaza, el puente de permisos entre Claude y V.A.B.S escucha solo en 127.0.0.1 con un secreto aleatorio por
  sesión, y las claves pueden estar en una caja fuerte protegida por DPAPI (tu cuenta de Windows). Probado en máquinas de GitHub y en parte en un PC real con Windows 11.
- **Claude Code** se inicia solo con los permisos activos (cada herramienta pasa por las reglas de V.A.B.S), sin leer
  los ajustes `.claude/` del proyecto y nunca con `--dangerously-skip-permissions`. V.A.B.S nunca lee, guarda ni
  pasa tokens de acceso de Claude: Claude usa tu `ANTHROPIC_API_KEY` o, donde esté permitido, el acceso que guarda el propio `claude`.
- **App web**: escucha solo en 127.0.0.1 (desde fuera, por Tailscale), sesiones en el servidor ligadas al dispositivo y
  revocables, cookies HttpOnly/SameSite=Strict, protección CSRF, Content-Security-Policy, contraseña de administrador con intentos
  limitados por dispositivo, confianza con caducidad, invitados en un chat aparte sin acceso al PC.
- **Dependencias**: instaladas con hashes SHA-256 verificados (`requirements.lock`).

## Valores seguros de serie (comprobados en cada inicio)

La app web escucha solo en `127.0.0.1`; para llegar desde fuera hace falta Tailscale (`serve`) y, para el enlace público,
Funnel por tiempo limitado (de serie 3 h, máximo 24 h), que se apaga solo. Los invitados (dispositivos sin confianza) no pueden usar
funciones de administrador (apagar, emparejar, token, dispositivos, notas) y usan solo una lista fija de modelos. `vabs/invarianti.py`
comprueba estos ajustes cuando arranca V.A.B.S; si alguno se ha relajado, V.A.B.S no arranca. Es una protección contra retrocesos, no una garantía: comprueba unos pocos valores y busca en cuatro archivos un `0.0.0.0` literal; no demuestra que la app sea segura. En el terminal (TUI/CLI) la salida de la IA lleva solo la etiqueta visible «AI»; ahí no hay una marca estructurada legible por máquinas (la app web añade la cabecera `X-AI-Generated` y un campo `ai_generated`), pero la transcripción guardada de cada chat, también del terminal, marca cada mensaje del modelo con `ai_generated: true`; es una mitigación, no una prueba de conformidad con el art. 50(2): una marca en un archivo guardado no viaja con el texto mostrado, copiado o compartido desde el terminal, y confiar en la marca que ponen los modelos de origen exige comprobar que realmente cumpla. V.A.B.S no produce contenido por sí mismo: transmite la salida de modelos de terceros elegidos por el usuario (sus proveedores tienen sus propias obligaciones de marcado); quien ofrezca V.A.B.S a terceros debe valorar su propio papel. **No expongas la app a
internet de forma permanente ni debilites estos ajustes**: la cláusula «tal cual» del autor no cubre la culpa
grave.

**App de escritorio.** En el ordenador donde está V.A.B.S, la app inicia el servidor en `127.0.0.1` y entra con un código de emparejamiento de un solo uso válido 5 minutos (nunca el token principal en la dirección). Entra sin la contraseña de administrador solo porque la lanza el mismo usuario del sistema que ya puede leer `data/web_token`: misma confianza, ningún punto de acceso web nuevo. En otro ordenador la app se conecta solo a una dirección https (sin credenciales ni IP numéricas) y cuenta como un canal aparte («app de escritorio») con su propio dispositivo principal. El código de emparejamiento nunca aparece en la línea de comandos del navegador (una página local 0600, borrada tras 25 s). La ventana nativa concede el micrófono solo al origen de V.A.B.S (esquema, host y puerto exactos) y nunca la cámara, en Linux/WebKitGTK; en macOS y Windows vale la petición de permiso del propio motor.

<a id="known-limitations"></a>
## Límites conocidos

- **Claves de pago** (Ajustes → Conexiones): apagadas hasta que permitas el gasto, nunca usadas por los invitados, con tope de 30 peticiones al día de serie,
  contadas antes de enviarlas; una clave de Claude tiene en cambio un tope de 5 $ al día, según la cifra que indica Claude Code (el trabajo en curso termina, y
  un trabajo que detienes a medias se estima por sus tokens). El tope vale también para una clave puesta a mano en `.env`, salvo que definas `VABS_BUDGET_CLAUDE_USD_DAY`.
  V.A.B.S cuenta peticiones, no dinero: una sola petición larga puede costar más que muchas cortas, así que pon también un tope en el sitio del proveedor.
  Las usan también el trabajo delegado, las traducciones y los trabajos programados. Añadir claves, permitir gasto y confirmar términos solo funciona desde el navegador del propio PC (dirección
  `127.0.0.1`, sin proxy) o desde un terminal real; quien pueda usar tu sesión del PC, o un túnel SSH hacia ella, cuenta como tú.
- El permiso de ChatGPT (`chatgpt.json`, solo si conectas tu suscripción) está protegido por los permisos del archivo, no cifrado: quien
  pueda leer los archivos de tu usuario puede usar tu plan hasta que ejecutes `./vabs.sh --chatgpt logout`. El agente y los comandos aislados no pueden leerlo.
- El aislamiento no es una máquina virtual: comparte el núcleo del PC. El filtro seccomp está escrito para x86_64: en otras
  arquitecturas (ARM/aarch64) el aislamiento funciona **sin** él (solo espacios separados y reglas del sistema de archivos), y en ARM
  las pruebas corren solo en máquinas de GitHub. Windows no tiene aislamiento completo: los comandos se ejecutan con integridad baja y cada uno pide Sí/No (ver arriba). macOS usa
  `sandbox-exec` solo si pasa una prueba real al inicio. macOS aún no se ha probado en un Mac personal (solo en máquinas de GitHub), Windows solo en parte. Los procesos dejados en segundo plano se cierran, pero en macOS uno que se separe con `setsid` puede sobrevivir. En Windows los archivos de reglas (`.agentignore`, hooks de git, `.claude/`) no son de solo lectura: un comando que apruebes puede cambiarlos.
- `view_image` envía la imagen entera a un proveedor gratuito: una imagen no se puede censurar como el texto, así que no le muestres
  capturas con claves o datos personales. `.agentignore` vale, y sin conexión se usan solo modelos locales de Ollama.
- `screen_control` (apagado de serie; se enciende desde un terminal del PC con `./vabs.sh --screen on`, o en Ajustes → Privacidad desde la app abierta en ese mismo PC, solo si es un dispositivo principal y con dos toques, nunca desde un teléfono ni desde internet: quien pueda usar tu PC desbloqueado con la app abierta puede encenderlo; lo usan los modelos gratuitos y Claude) puede hacer clic y escribir en cualquier punto de la pantalla, así que es la herramienta más arriesgada: una página web o
  una ventana puede contener texto que intente dirigir al modelo (inyección de instrucciones). Cada acción pide Sí/No (también en modo auto) y se
  niega a la voz y a los invitados, pero tu protección es el Sí/No: lee lo que se escribe. En X11 nunca escribe ni hace clic en la ventana de V.A.B.S (no puede responder a sus propias preguntas) ni en ventanas de contraseñas, aunque no estén activas. Una captura es una imagen de toda la pantalla que no se puede
  censurar y va a un modelo que ve imágenes. Mantenlo apagado cuando se vean contraseñas, bancos o chats privados. macOS/Windows/Wayland: aún sin probar.
  V.A.B.S reconoce los comandos que intentan encenderlo, no los scripts ya escritos que lo hagan: esos los para el aislamiento, porque los datos de V.A.B.S no se pueden cambiar desde dentro. Donde no hay aislamiento, cada comando pide Sí/No: lee lo que apruebas.
- **Instrucciones ocultas (inyección)**: un archivo, una página web o la salida de un comando puede contener texto que
  engañe al modelo. El aislamiento, el filtro y el Sí/No limitan el daño, no lo impiden: no uses `auto` en proyectos ajenos.
  Cuando el chat contiene un adjunto, una foto, un vídeo o una página web y no pediste cambios, en `normal` escribir un archivo o guardar una nota pide Sí/No y dice de dónde puede venir (igual que cualquier comando que no sea de solo lectura). Una dirección web que no escribiste, y que V.A.B.S no encontró letra por letra en una búsqueda o página, podría llevarse un trozo del chat: pregunta antes de abrirla (en `auto`
  con las opciones habituales). Quedan estos límites:
  - si pides «crear» o «corregir», en ese turno V.A.B.S no distingue tu petición de una orden oculta en el adjunto; lo que cuenta como orden lo decide una lista de palabras, que puede equivocarse;
  - con solo una página web (sin adjuntos), una ruta corta en un sitio ya visto se abre sin preguntar; una página puede preparar varios enlaces y dejar salir algo según cuál se abra; el texto de una búsqueda va al buscador;
  - los archivos del proyecto no se tratan como adjuntos: una instrucción en el código de otra persona puede hacerle escribir en esa carpeta (vuelve atrás con `/undo`); un comando que construye por partes, con variables, la ruta de un adjunto no se reconoce como lectura de este;
  - en `auto` las escrituras no preguntan; los trabajos programados y el equipo gratuito trabajan sin estas preguntas; se puede enviar una notificación sin preguntar;
  - la respuesta siempre puede contener frases sugeridas por el adjunto, como una recomendación o un sitio web.
- **Chat no es un segundo aislamiento**: quita herramientas, no hace fiable al modelo. Un Chat no tiene comandos ni acceso a tus proyectos (comprobado en el código, para Claude y para los modelos gratuitos), pero el modelo puede
  igualmente buscar en la web y abrir páginas sin Sí/No (en `normal` y `auto`), leer y escribir en `~/progetti/Chat`, leer las notas de memoria (de otros proyectos solo lo que le pediste recordar, no los resúmenes del trabajo; las notas se agrupan por nombre de carpeta, así que un proyecto llamado «Chat» las comparte con tus Chats) y leer tus Chats anteriores mientras Ajustes → Memoria esté activa (nunca los de Code; si contenían páginas web o adjuntos, valen los mismos controles que para una página). Quien habla sin la contraseña no obtiene búsqueda, resúmenes ni `VABS.md`, pero continúa el chat abierto y puede preguntar por lo que contiene, incluido lo que el modelo ya leyó allí; en Code los comandos que solo leen siguen viendo los archivos del proyecto, y puede pedirte confirmar un trabajo programado, una acción en pantalla o la copia de un archivo en
  Documentos (en `auto` la copia no pregunta). Una instrucción oculta en una página puede por tanto hacerle responder mal, o poner un trozo de la conversación en la dirección que abre: las claves se filtran, el texto personal no.
  Un trabajo programado creado desde un Chat se queda dentro de los límites de Chat. Siguen siendo posibles dos cosas: los comandos con «/» los escribes tú y funcionan también en un Chat (por ejemplo `/watch` y `/jobs run`), y con el control de pantalla encendido el modelo puede, tras tu Sí, escribir en cualquier ventana, incluido un terminal abierto.
- **Chat y Code tienen el mismo administrador**: quien tenga tu teléfono desbloqueado puede pasar de uno a otro y buscar en las dos listas.
- **Dentro del proyecto no hay protección frente al código**: en `normal` y `auto`, los comandos que ejecutan código de la carpeta
  (`python3 -c`, `PYTHONPATH=.`, `PATH=$PATH:./bin`) arrancan sin Sí/No, porque corren en el aislamiento. Pueden leer
  y cambiar todo el proyecto, salvo los archivos protegidos.
- **Archivos de reglas**: un comando `git` que escribe (`checkout`, `merge`, `stash`) puede reescribir `CLAUDE.md` y los archivos importados
  sin Sí/No: después de cambiar de rama en un proyecto ajeno, revísalos.
- **Windows**: la integridad baja limita la escritura, no la lectura ni la red. Un comando que apruebes puede leer tus archivos y enviarlos
  fuera: la protección real es el Sí/No. En la carpeta de trabajo queda una etiqueta «low» (un programa .NET
  que esté ahí puede no arrancar; se quita con `icacls . /setintegritylevel "(OI)(CI)M"` desde esa carpeta). Si ejecutas V.A.B.S como
  administrador, un comando también puede borrar archivos fuera de la carpeta: no lo hagas.
- **Permisos recordados** («En este chat», «Siempre»): valen para un tipo de acción o para ese comando en esa carpeta. Con
  «Ejecutar comandos» desactivado, un comando también puede escribir archivos. Los permisos de administrador, la red de los comandos y lo que sale de
  la carpeta nunca se recuerdan. «En este chat» dura hasta que eliminas ese chat o cambias de modo, aunque el servicio se reinicie (no en incógnito).
- **Incógnito**: no queda nada en el PC, pero los modelos en línea reciben el texto (salvo que en Ajustes → Privacidad elijas usar en incógnito solo los modelos de este PC), los archivos que pides crear se quedan, y el chat se ve
  en los demás dispositivos de administrador abiertos en ese momento. Si el servicio se reinicia, se pierde.
- **macOS**: la prohibición de `open` y `osascript` se puede saltar con una copia del programa.
- **Filtro de secretos**: reconoce los secretos conocidos también en `base64`, `base32`, hexadecimal, al revés, con codificación URL o partidos en varias
  líneas. No reconoce un secreto transformado dos veces, disfrazado (`rot13`, signos entre los caracteres), dividido en trozos lejanos o de menos de 8 caracteres. No tengas claves reales en el proyecto: usa `.agentignore`.
- **Autoprueba** (`--autocollaudo`): ejecuta las pruebas de V.A.B.S fuera del aislamiento. Úsala solo en una copia de confianza.
- El bloqueo de redes privadas por IPv6 se probó en una red simulada, no con un router real.
- Sin un `systemd-run --user --scope` que funcione no hay límites de memoria ni de procesos, solo el tiempo máximo.
- Probado en un único PC Linux x86_64 (Debian, núcleo 6.12) con bubblewrap, passt y systemd reales; otras distribuciones,
  políticas AppArmor/SELinux y núcleos pueden comportarse de otra forma. Esto no es una auditoría independiente.
- Si la carpeta de trabajo es la personal (`--dir ~`), la carpeta personal ES el proyecto: solo quedan cubiertos los secretos conocidos y `.agentignore`.
  Trabaja en una subcarpeta.
- Las herramientas montadas en solo lectura (p. ej. `~/.local/lib`, `~/.cargo`) se pueden leer enteras.
- **Configuración de git**: para que git funcione en el aislamiento, `~/.gitconfig` y, de `~/.config/git/`, solo `config`,
  `ignore` y `attributes` se montan en solo lectura: los comandos pueden leerlos (y la salida puede llegar al modelo). Pueden
  contener nombre, correo, alias y otros ajustes de git.
- **Credenciales de git**: el aislamiento oculta los almacenes que reconoce: `~/.git-credentials*` y
  `~/.config/git/credentials*` (con cualquier sufijo, también bajo `$XDG_CONFIG_HOME`), los archivos indicados por
  `credential.helper store --file` y `cache --socket` en la configuración global, `~/.git-credential-cache/` y el
  almacén de Git Credential Manager `~/.gcm/`, además de `~/.netrc`, `~/.config/gh/`, `~/.ssh/` y el llavero. La
  protección vale también con `--dir ~` y para rutas añadidas a mano con `VABS_SANDBOX_HOME_ALLOW`. Un enlace simbólico
  no la salta: se cubre el archivo real al que apunta, y un archivo de configuración que es un enlace simbólico no se monta.
  **Límites**: no están protegidos los secretos escritos dentro de la configuración (por ejemplo un token en una URL o en `http.extraHeader`), los programas
  distintos de `store`/`cache` que guardan en rutas propias, ni un enlace duro a las credenciales creado antes dentro de la
  carpeta de trabajo. No se cubren todas las formas posibles de guardar credenciales de git: si usas
  otro sistema, comprueba qué se puede leer.
- Ocultar los datos sensibles enviados a los modelos se basa en expresiones regulares: no reconoce secretos escritos
  en prosa.
- En modo `auto`, los comandos cuyos efectos se quedan en la carpeta y se pueden recuperar con `/undo` no piden
  confirmación.
- Los chats se guardan en texto claro en `~/.local/share/vabs/` (permisos 700/600).
- La voz en el PC requiere Python 3.11+: en 3.10 no se instala, así que `filelock` 4.1.0 (vulnerable) no entra nunca.
- Instalación: solo paquetes con hashes verificados (`--require-hashes`), sin alternativas; si el lock no funciona,
  la instalación se detiene. El propio pip está fijado con su SHA-256 (`requirements-pip.lock`, usado por `setup.sh` e
  `install.ps1`). Detalles en [docs/es/INSTALL.md](docs/es/INSTALL.md).

Ningún software es seguro al 100 %: lee lo que confirmas.

<a id="privacy"></a>
## Privacidad

- **Ninguna telemetría de V.A.B.S.** No envía datos a los autores. Las conexiones que abre por sí mismo son: los proveedores de IA
  que configures; DuckDuckGo y las páginas pedidas, cuando el agente busca o lee la web; una comprobación de conexión
  que abre y cierra una conexión TCP a 1.1.1.1, 8.8.8.8 o 9.9.9.9 sin enviar datos; descargas en la
  instalación o al primer uso (PyPI, Hugging Face para las voces y el modelo de dictado, alphacephei.com para los modelos
  Vosk, el registro de Ollama tras tu confirmación). Claude Code, Ollama y Tailscale son programas aparte con
  sus propias prácticas de datos (incluida su posible telemetría), que V.A.B.S no controla.
- **A los proveedores de IA** (Gemini, Groq, OpenRouter, …) van los mensajes del chat y los fragmentos de archivos o salidas que
  usa el agente, tras ocultar las claves y datos sensibles que reconoce. En los planes gratuitos, algunos proveedores pueden usar estos
  textos para mejorar sus servicios: lee sus términos y no envíes datos de otras personas.
- **A Claude Code** (si lo usas) va lo que V.A.B.S le pasa, con tu cuenta de Anthropic.
- **Los modelos locales** (Ollama) y **la voz** (faster-whisper, Vosk, Piper) funcionan en el PC: el audio no sale de él.
- **Notificaciones del teléfono**: pasan por el servicio push del navegador (Google, Mozilla, Apple), cifradas de extremo a extremo.
- **App web**: el tráfico va por tu red Tailscale; el enlace público (Tailscale Funnel) es opcional y
  con límite de tiempo, y los dispositivos nuevos esperan hasta que los apruebas.
- **Datos locales**: claves en `.env` (600), chats y ajustes en `~/.local/share/vabs/`, registros en `logs/`, notas en
  `~/vabs-vault`, copias privadas para «annulla» (deshacer). `.env` y `logs/` están fuera de git. `VABS.md` (memoria del
  proyecto, con los resúmenes de los chats) se crea en la carpeta de trabajo: añádelo al `.gitignore` de tu proyecto si
  no quieres compartirlo. Para borrarlo todo basta con eliminar estas carpetas y archivos.
- **RGPD y leyes similares**: V.A.B.S no afirma cumplir ninguna ley ni norma. Esta sección describe lo que
  hace el programa técnicamente; si y cómo se aplican las obligaciones de protección de datos (por ejemplo si tratas datos
  personales de otros, o dejas usar la app web a invitados) depende de tu situación y puede requerir asesoramiento profesional.
