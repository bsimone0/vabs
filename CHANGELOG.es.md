# Changelog

**Idioma:** [English](CHANGELOG.md) · [Italiano](CHANGELOG.it.md) · [中文](CHANGELOG.zh.md) · [हिन्दी](CHANGELOG.hi.md) · Español · [العربية](CHANGELOG.ar.md)

*Traducido por una IA y no revisado por hablantes nativos: si hay diferencias, vale la versión italiana.*

Formato: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versiones: [SemVer](https://semver.org/) (antes de 1.0, cada versión menor puede cambiar el comportamiento).

## [0.9.0] — 2026-12-31

### Añadido
- Un archivo para instalar y actualizar: `vabs-install.cmd` en Windows (doble clic) y `vabs-install.sh` en Linux y macOS. Pregunta primero, e instala Git y Python en Windows solo si faltan.
- App: Ajustes → Memoria, «Tu ficha»: unas pocas líneas sobre quién eres y cómo quieres las respuestas. La ficha se guarda en este PC y cada chat nuevo la envía al modelo que responde, también a los online; nunca a los invitados y nunca en incógnito.
- App: «Segunda opinión» en Ajustes → Modelos, cuando Claude no está: otro modelo gratuito comprueba la respuesta y te dice si no está de acuerdo. Desactivado por defecto: consume más cuota y la pregunta también va al proveedor de ese modelo.
- App: tras un pulgar hacia abajo en una respuesta de un modelo gratuito, «Aprender de esta»: la próxima vez, para preguntas similares, V.A.B.S intenta que responda otro modelo. Se queda en este PC y no se envía nada.
- App: «Vista previa» bajo una respuesta que contiene una página web: la ves al instante, sin scripts y sin red.
- App: Ajustes → Tareas tiene algunas tareas preparadas para empezar.
- Los mensajes del programa (errores, confirmaciones, avisos) también en español, francés, alemán, portugués, chino, hindi y árabe. Traducido por una IA y comprobado automáticamente, sin revisión por hablantes nativos; lo que falta se queda en inglés.
- En chino V.A.B.S habla con una voz en tu PC, y la frase de activación es «助手醒醒»; en hindi la frase de activación es «एजेंट जागो». Probado solo con voces sintéticas.
- Guía, Windows, macOS, plataformas, glosario y los cambios más recientes también en chino, hindi, español y árabe.
- App: las respuestas son más fáciles de leer, con encabezados, listas, tablas, citas y enlaces. Un enlace siempre muestra su dirección real y se abre solo después de que digas que sí; las imágenes dentro de una respuesta nunca se cargan, porque podrían sacar datos fuera.
- Los archivos PDF, Word (.docx) y Excel (.xlsx) pueden ser leídos por todos los modelos, incluidos los gratuitos y locales. Lo que no verías al abrir el archivo (filas y hojas ocultas, texto blanco o diminuto, eliminaciones con control de cambios, comentarios) se omite y se notifica; en los PDF no se puede separar, por lo que V.A.B.S te avisa. El texto cuenta como contenido externo. Las escaneadas sin texto y los archivos protegidos con contraseña no se leen, y se indica. Nueva dependencia: pypdf (BSD-3-Clause).
- App en un PC nuevo: se abre incluso sin ninguna clave, dice "Conecta un modelo para empezar" y te lleva a la página con los gratuitos, también cuando la única clave que has añadido aún tiene que ser confirmada. La primera contraseña se elige en la ventana de inicio, ya no en el terminal.
- App: «Regenerar» también después de comandos, notas y tareas programadas, cuando todo lo que hicieron se puede deshacer (en Linux, dentro del sandbox, sin red). Pregunta primero y enumera lo que se va.
- App: Ajustes → Tareas muestra el trabajo iniciado desde el chat y las carpetas vigiladas, junto a las tareas programadas.
- App: en Ajustes → Privacidad, "En incógnito, solo los modelos en este PC": lo que escribes ahí no va a los modelos online. Desactivado por defecto; las respuestas son más lentas.
- Modo «Plan», en Código: V.A.B.S lee el proyecto y solo escribe el esquema. No cambia ningún archivo, no ejecuta ningún comando que modifique nada y ni siquiera pregunta: para llevar a cabo el plan cambias de modo y escribes "adelante". En un PC, Shift+Tab en el cuadro pasa al siguiente modo.
- App: Ajustes → Permisos. Elige cuándo V.A.B.S te pregunta Sí o No (plan, solo lectura, normal, automático) o decide elemento por elemento con «personalizado». También puedes responder "En este chat" o "Siempre"; los derechos de administrador, el acceso a red para comandos y cualquier cosa que salga de la carpeta preguntan cada vez.
- App: chats en incógnito, con el fantasma junto a "Nuevo chat" (Solo chat). Nada se queda en este PC; los modelos online siguen recibiendo lo que escribes.
- App: debajo de cada respuesta también «Regenerar», pulgar hacia abajo y un indicador para reportar un problema. Si la respuesta había cambiado archivos, «Regenerar» pregunta primero y los deja como estaban.
- App en chino, hindi y árabe, lista para usar: con el inglés y el español son los cinco idiomas más hablados. El archivo README, la instalación, la seguridad, la privacidad y la colaboración están en los cinco. Traducido por una IA, sin revisión por hablantes nativos.
- Ajustes → Conexiones (o `./vabs.sh --links`): pega la clave de otra IA y V.A.B.S dice de quién es y si es gratuita o de pago. Lo que cuesta dinero permanece desactivado hasta que permitas el gasto, con un límite diario de peticiones; los invitados nunca la usan. Las claves, el gasto y las condiciones se deciden solo desde el PC. Probado frente a proveedores simulados, no con claves de pago reales
- App: memoria de los chats anteriores, que puedes activar y desactivar en Ajustes → Memoria. V.A.B.S resume los chats terminados con los modelos gratuitos y, cuando mencionas uno anterior, busca en los guardados en tu PC. Los chats solo ven chats, el código solo los chats de la misma carpeta. Puedes revisar lo que recuerda, corregirlo, borrar una nota o eliminar todos los resúmenes. `VABS_MEMORY=off` lo mantiene desactivado.
- App: elige cuánto piensa el modelo con el botón situado encima del cuadro: Automático, Bajo, Medio, Alto o Máximo. Se aplica a lo que escribes con Claude, Gemini, Groq y OpenRouter; los demás modelos responden como de costumbre.
- App: elige si quieres buscar en la web con el botón «Web» junto a Pensamiento: Automático, Siempre (busca antes de cada respuesta escrita) o Nunca (sin búsquedas ni páginas, tampoco por voz; los comandos en Código siguen usando la red).
- App: un cuadro de búsqueda en Ajustes.
- App: Ajustes → Chats guardados borra todos los chats, solo los de Chat o solo los de Código, previa confirmación. Los chats de voz se conservan con los demás. La copia que Claude Code guarda de esos chats también desaparece, al igual que sus resúmenes, incluso cuando borras un solo chat.
- App: debajo de cada respuesta, «Copiar», «Escuchar» (lee todo en voz alta, toca de nuevo para detener) y un pulgar para dar opinión. La opinión abre un formulario público en GitHub que rellenas y envías con tu propia cuenta; la pregunta y la respuesta no se copian.
- App: «Salir», junto a Ajustes, cierra la sesión de administrador de ese dispositivo previa confirmación.
- App: una página de Ajustes en la parte inferior de la barra lateral del chat, una única página desplazable con los botones siempre a un lado: Aspecto, Idioma, Alertas, Voz, Texto pegado, Modelos, Conexiones, Habilidades, Tareas programadas, Teléfono, Memoria, Chats guardados, Privacidad y Mantenimiento
- Las habilidades ahora funcionan con todos los modelos, no solo con Claude: ChatGPT, los modelos gratuitos y los locales (abreviadas para modelos pequeños). V.A.B.S también lee las habilidades de ChatGPT y Codex desde `~/.agents/skills` y `~/.codex/skills`, y cada habilidad se puede desactivar
- El texto de más de 4000 caracteres pegado en la aplicación o en el panel de la terminal se convierte en un adjunto: puedes volver a leerlo, quitarlo o ponerlo de nuevo en el cuadro
- Tu suscripción a ChatGPT junto con los otros modelos: `./vabs.sh --chatgpt login` (inicio de sesión en el sitio de OpenAI, el método que ofrece OpenAI para programas de código abierto). Consume tu plan, los invitados nunca lo usan y, al llegar al límite, los demás modelos toman el relevo. Probado solo contra un servidor simulado, todavía no con una suscripción real
- Nuevos idiomas bajo petición: escribe «añadir polaco» (o `/lingua aggiungi polacco`, en inglés /language add Polish). Tras tu Sí, V.A.B.S traduce los textos de la aplicación con los modelos gratuitos, descarga una voz si hay alguna gratuita, y el idioma aparece en la app. Hay 70 idiomas posibles: 27 tienen voz propia, los demás usan la del teléfono o el navegador. Las traducciones son automáticas, no de un hablante nativo. Para quitarlo: «eliminar polaco».
- Frase de activación en español («agente despiértate»), francés («agent réveille-toi»), alemán («agent wach auf») y portugués («assistente acorda»), probada con voces sintéticas. `/lingua` (/language) también acepta estos idiomas y cambia la frase, la voz, el dictado y las respuestas en el PC; los textos propios de la terminal también siguen el idioma, y lo que aún no esté traducido se queda en inglés.

### Cambiado
- App en Linux: tras una actualización, el servicio se reinicia solo cuando no funciona y el chat continúa. Primero prueba el código nuevo iniciándolo de verdad: si no arranca, el anterior sigue funcionando.
- El control de pantalla también se puede activar en Ajustes → Privacidad, solo desde la aplicación abierta en el PC y desde un dispositivo principal. Desde un teléfono o internet solo se puede desactivar.
- Búsqueda de modelos: el botón en Ajustes → Modelos y el comando `/maintain` ahora actualizan de verdad los modelos (añaden los buenos y quitan los retirados); `/maintain prova` solo busca.
- App: al escribir «/» solo se enumeran los comandos que no tienen botón. Los demás siguen funcionando, y `/help` indica dónde están.
- Una clave de API de Claude tiene ahora un límite de 5 dólares al día, incluso si ya estaba en `.env` ( cámbiala en Ajustes → Conexiones o con `VABS_BUDGET_CLAUDE_USD_DAY`).
- Un proveedor que resulta no ser gratuito ya deja de detenerlo todo: solo ese se aparta hasta que decidas, y los demás continúan.
- App: una página única y más sencilla. En la parte superior siempre puedes elegir entre Chat, Code y Talk; la pantalla de inicio es el chat mientras esté vacío, con el estado y la cuota utilizada; un botón escucha, envía y se detiene. En Talk, un toque y escucha de inmediato.
- App: el menú ⋯ ha desaparecido. Notas, Estado, Ayuda y Apagar PC están al pie de la barra lateral del chat, todo lo demás está en Ajustes; «Nuevo chat» es el lápiz arriba a la derecha.
- App: debajo de la respuesta indica cuántos archivos ha modificado, con «Ver» y «Deshacer» (que pregunta Sí/No).
- App: hay una lista única de chats, y debajo de cada título indica si estaba en Chat o en qué carpeta de Code. Al abrir la aplicación, encuentras el chat en curso.
- App: la voz ahora funciona donde estabas, en Chat o en Code, en lugar de escribir siempre en el chat abierto en Code. Por voz, los comandos y el trabajo en tus proyectos necesitan Code.
- Imágenes: ya no se envían a OpenRouter, cuyos modelos de imágenes gratuitos no respondían. Se mantiene para texto; para usarlo con imágenes de todos modos, escribe el modelo en `VABS_VISION_MODELS`.
- Copia de seguridad diaria de datos: ahora incluye también las notas (los archivos `.md` en `~/vabs-vault` o `VABS_NOTES`), bajo `note-vault/`.
- Modelos gratuitos: se han eliminado de las listas los que están retirados, duplicados o no responden actualmente (Gemini 2.5 Flash, 3.5 Flash y 3.6 Flash; en OpenRouter Nemotron 3 Ultra y Gemma 4 31B). En su lugar, Gemini 3.5 Flash-Lite, Nemotron 3.5 Lightning y Nemotron 3 Nano Omni. Si tienes tu propio `providers.json`, nada cambia.

### Corregido
- Windows: dos solicitudes iniciadas casi al mismo instante podían ser tomadas por una sola por «Deshacer» y «Regenerar».
- Vídeos: cuando falta `ffprobe`, V.A.B.S ahora lo indica y explica cómo instalarlo, en lugar de culpar al archivo.
- Terminal en inglés: el aviso de que no hay ninguna clave API válida configurada ya no aparece en italiano.
- macOS: un proceso que un comando había desvinculado de sí mismo podía mantenerse activo tras finalizar el comando. Ahora se cierra, sin tocar nada fuera de ese espacio aislado.
- Aplicación para Android: «Escuchar» permanecía en silencio en los idiomas para los que el PC no tiene voz (chino, hindi). El teléfono ahora lee, solo con las voces instaladas en él: el texto no sale hacia una voz en línea.
- Aplicación para Android: con el teclado abierto, el cuadro se mantiene justo encima de este también en versiones recientes de Android.
- En un chat nuevo, una solicitud podía confundirse con una de las notas en memoria y no llevarse a cabo.
- App en árabe: los títulos y el texto en Ajustes empiezan desde la derecha. En cualquier idioma, reabrir un chat ya no muestra la línea del contador de turnos.
- «Deshacer» eliminaba archivos que ya estaban allí cuando la solicitud había eliminado una regla de `.gitignore`. Ahora los deja en paz.
- Los modelos elegidos desde la app se escribían en `providers.json`, y `update.sh` luego se negaba a actualizar. Ahora van en `providers.local.json`, y el script de actualización traslada los antiguos por sí mismo. Si la versión que tienes ahora se detiene en "cambios locales", solo por esta vez: `cp providers.json ../my-models.json && git checkout -- providers.json && ./update.sh`, luego `.venv/bin/python -m vabs.providers --sposta ../my-models.json`.
- Windows: en un PC lento u ocupado, la app decía que no podía iniciarse cuando las comprobaciones tardaban más de un minuto. Ahora espera y lo avisa.
- Windows: `install.ps1 -Voice` también descarga las voces, y el diagnóstico ya no sugiere volver a ejecutarlo.
- App, voz: una llamada telefónica o unos auriculares desconectados detienen la respuesta en lugar de saltar a la siguiente pieza.
- «... y avísame» (trabajo en segundo plano) se prometía en todos los idiomas pero solo se entendía en italiano. Ahora funciona en todos los idiomas de la app.
- App en Linux: con Ollama desactivado, la prueba del nuevo código siempre fallaba y el servicio no se reiniciaba tras una actualización.
- Los modelos gratuitos que agotan su espacio pensando ya no son rechazados al primer intento.
- «Qué dijimos…» y preguntas similares ahora buscan en los chats anteriores de más de las formas en que la gente pregunta, en todos los idiomas de la app.
- Windows: con V.A.B.S descargado a través de `git clone` (Git for Windows, configuración predeterminada), la página de la app se abría pero se quedaba congelada. Solucionado: basta con actualizar.
- Windows: en el primer inicio, la app podía quedarse bloqueada en «Comprobando que todo esté en orden…», y en pantallas pequeñas la ventana terminaba debajo de la barra de tareas.
- Windows: `install.ps1 -Voice` se detenía a mitad de camino si faltaba `winget`.
- Windows: `uninstall.ps1` dejaba el texto de los comandos ejecutados en el último día en el PC.
- App: «Escuchar» continúa cuando cambias a otra app o vuelves a V.A.B.S; se detiene si el teléfono se bloquea o la pantalla se apaga.
- PC app: en un ordenador ocupado ya no indica que el puerto está siendo utilizado por otro programa mientras V.A.B.S aún se está iniciando. También espera más tiempo.
- App: las preguntas que el navegador mostraba en su propia ventana ahora forman parte de la app.
- App: una descarga dejada a medias ya no impide que el servicio se cierre. Antes, la app podía permanecer inalcanzable hasta que terminaba la descarga.
- App: las tareas programadas que el sistema se niega a activar ya no se muestran como activas.
- Memoria de proyecto: cuando `VABS.md` era largo, los resúmenes más recientes eran los que se recortaban. Un chat reanudado y continuado ahora se resume de nuevo.
- `/maintain`: un fallo momentáneo ya no hace que se sustituya un buen modelo; un proveedor cuyos términos no están confirmados simplemente se omite.
- Uso de Claude: la cifra de Claude Code es el total del programa abierto y se sumaba de nuevo en cada mensaje. El uso mostrado antes era mayor que el real.
- Filtro de secretos: las nuevas claves de Google (`AQ.…`) y las claves de Cerebras, xAI y NVIDIA pegadas en el chat por error no se reconocían y podían llegar al modelo. Ahora se eliminan como las demás.
- Tras la primera revisión por otras IA de la defensa contra instrucciones ocultas: «sí, pero no toques nada» o «ok» con un nuevo archivo adjunto ya no extienden una autorización previa; «resume y destaca los puntos clave» ya no cuenta como una orden para escribir; con solo una página web en el chat, los comandos que no son de sólo lectura también piden confirmación; una dirección `http://` en un sitio visto como `https://` pide confirmación. Órdenes comunes como «optimiza la función» o «haz el botón rojo» ahora se reconocen y no piden confirmación. Un simple «gracias» tampoco extiende una autorización.
- Documentos: plataformas probadas, idiomas y nombres de comandos actualizados en cada página (Windows se probó en un PC real, macOS y Linux ARM solo mediante las pruebas automáticas en las máquinas de GitHub). El README ahora dice claramente que en esta versión Claude funciona con tu propia clave de API y que el límite es un tope diario en dólares, no tu plan.
- Frase de activación en italiano: «agente svegliati» podía iniciarse por sí sola con frases similares, como «la gente si sveglia presto». Ahora, cuando se activa, V.A.B.S vuelve a escuchar y cancela si la frase era otra. Con voces sintéticas: falsos inicios de 399 a 33 de 624, frase correcta escuchada 724 veces de 732 (726 antes). El servicio de escucha debe reiniciarse una vez.
- Frases de activación en español y portugués: en una habitación con eco a menudo no se detectaban. Con dos voces sintéticas por idioma y eco, «agente despiértate» ahora se escucha 51 veces de 60 (eran 26) y «assistente acorda» 55 de 60 (eran 51), sin más falsos inicios que antes.
- Modelos locales pequeños: a veces aparecía «acceso denegado» en la propia carpeta del proyecto y el trabajo se detenía. Las instrucciones tenían un punto justo después de la ruta de la carpeta y el modelo lo copiaba.
- App en otros idiomas que no sean el italiano: el título de la tarjeta «Install V.A.B.S» y un motivo para elegir el modelo seguían en italiano, y los modelos pequeños a veces terminaban una respuesta en inglés con «Fatto.».
- App de Android: «error de micrófono 11» al hablar. La app reconstruía el reconocedor de voz de Android en cada escucha; ahora mantiene uno, y si Android lo descarta, la página lo intenta de nuevo por sí sola (reconstruye la app con `./android/build.sh install`).
- App, voz: una frase cortada por un fallo del micrófono ya no se envía como si estuviera completa, ni se toma como un Sí hablado.
- App, voz: detener el micrófono o salir de la pantalla de voz ahora cancela de verdad. Antes, el micrófono podía volver a encenderse solo.
- App, voz: los problemas de micrófono se muestran en la pantalla de voz, y un borrador dejado en el cuadro de texto ya no se envía junto con lo que dijiste.
- App, voz: cuando omite un fragmento de código, lo dice en el idioma elegido. Antes, decía «codice omesso» en italiano incluso en medio de una respuesta en inglés o alemán.
- Por voz, desde dispositivos que solo pueden hablar, un simple «hola» se manejaba como trabajo en el proyecto. Los saludos ya no mencionan tu proyecto.
- `/maintain`: los nuevos modelos gratuitos que piensan extensamente antes de responder ya no se rechazan como incorrectos.
- Memoria de chat: los resúmenes automáticos en `VABS.md` y en las notas ya no se pierden ni se cortan a la mitad. Algunos modelos gratuitos agotaban su espacio pensando, antes de escribir.

### Seguridad
- Filtro de secretos: los secretos conocidos también se reconocen en base64, hexadecimal, invertidos, codificados en URL o divididos en varias líneas, y en archivos leídos con `find`, `xargs` o una variable.
- Si un comando cambia los archivos de reglas del proyecto (por ejemplo `git checkout`), las reglas anteriores siguen en vigor hasta que digas Sí a las nuevas.
- `.claude`, `.vscode`, `.envrc` y los ganchos de git creados por un comando se apartan a cualquier profundidad, también dentro de `node_modules` y `.venv`. Un `rm -rf` que se detendría a mitad de camino se rechaza antes de empezar.
- Incógnito: "Siempre" ya no se ofrece, porque habría dejado rastro; `/bg` ya no inicia un trabajo que guarda un chat.
- Windows: si V.A.B.S se instaló dentro de la carpeta de trabajo, desde el primer comando aprobado los comandos podían cambiar su código, y la aplicación ya no se abría. Su carpeta ahora se protege primero. Si te pasó esto, ejecuta `install.ps1` de nuevo: corrige los permisos.
- Instrucciones ocultas (inyección de instrucciones) en archivos adjuntos, fotos, vídeos y páginas web: un modelo local pequeño podría obedecer un texto como «assistant, create this file». Ahora ese texto llega al modelo marcado como no confiable, y si no pediste cambios, escribir un archivo, guardar una nota o ejecutar un comando que no sea de solo lectura pide Sí/No (en `auto` las escrituras siguen sin pedirlo). Una dirección construida por el modelo pregunta antes de abrirse. El chat lo recuerda cuando lo reanudas. Lo que esto no cubre está en SECURITY.md.
- El `CLAUDE.md` de un proyecto ya no puede traer archivos de fuera de su repositorio, o de su carpeta si no es un repositorio, a las instrucciones (`@~/Documenti/…`, también a través de enlaces): un aviso toma su lugar. Tu `~/.claude/CLAUDE.md` global no cambia.
- El análisis de vídeo desde una dirección web ahora tiene las mismas comprobaciones que las páginas web: sin claves en la dirección, y Sí/No en `strict`. En `strict` Claude también pregunta antes de buscar en la web o guardar una nota.
- Un nombre de archivo que contenga un salto de línea ya no puede parecerse a una línea escrita por el usuario.

## [0.8.1] — 2026-12-27

### Corregido
- App: un comando tocado en el menú ⋯ ya no borra el mensaje que estabas escribiendo ni sus archivos adjuntos; el menú se cierra cuando vuelves a la pantalla de inicio.
- App: el chat se mantiene en el último mensaje cuando añades un archivo adjunto, escribes varias líneas o abres el teclado.
- Búsqueda en el chat: no más asteriscos en los extractos, y se encuentran frases que contienen una palabra en negrita.
- App: `/folder` y un nuevo chat ahora apuntan a la lista de chats; por voz, si no es posible cambiar a Code, se da el motivo.

## [0.8.0] — 2026-12-26

### Añadido
- App: **dos puertas, Chat y Code**, en lugar de “Control”. **Chat** es para preguntas, escritura, búsqueda web, fotos y archivos: no ejecuta ningún comando, no ve tus proyectos y solo usa su propia carpeta (`~/progetti/Chat`). La prohibición está en el código, no en las instrucciones para el modelo, y se aplica a Claude y a los modelos gratuitos, incluidos los trabajos en segundo plano y programados iniciados desde un Chat. **Code** es el antiguo “Control”, con la carpeta y el modo siempre visibles encima del cuadro de mensaje. Cada puerta tiene su propia lista de chats; la búsqueda busca en ambas. Si pides a un Chat algo que necesita Code, un botón “Continuar en Code” abre un nuevo chat con tu petición ya escrita, y lo envías. Todos los chats existentes están en Code. Nada cambia en el terminal: siempre es Code. Lo que Chat no garantiza: SECURITY.md.
- App: **barra lateral con todos tus chats**, agrupados por fecha, con búsqueda dentro del texto también (`Ctrl+K`), renombrar y eliminar. En pantallas anchas se queda acoplada y se puede cerrar; en el teléfono se abre con el botón de la parte superior izquierda. Reemplaza el panel “💬 chats”, que solo mostraba 60. Cambiar de chat ya niega limpiar el mensaje que estabas escribiendo. Solo administrador. Eliminar un chat no elimina los archivos creados, archivos adjuntos, notas de memoria o las transcripciones que Claude Code guarda por su cuenta en `~/.claude/projects`.

### Seguridad
- Control de pantalla (desactivado por defecto), Linux X11: cuando la ventana activa era el propio V.A.B.S, una acción confirmada podía escribir en su chat o hacer clic en sus propios botones de Sí/No; un clic podía caer en una ventana de contraseña inactiva. Estos se rechazan ahora (la ventana de V.A.B.S se reconoce por su título en Windows y macOS también, pero allí solo para el teclado).
- Un comando de modelo que intenta activar el control de pantalla siempre pide Sí/No, incluso en modo automático, y `./vabs.sh --schermo on` solo funciona cuando se escribe en un terminal. Antes, en modo normal ninguna confirmación lo cubría: solo el espacio aislado (bubblewrap), donde está presente, lo detenía.
- Confirmaciones Sí/No: para un trabajo programado propuesto por el modelo, solo veías los primeros 400 caracteres de su solicitud, y las confirmaciones muy largas se cortaban sin avisar: parte del texto podía quedar oculto. Ahora la solicitud del trabajo se muestra completa (a partir de 2000 caracteres se rechaza) y una confirmación recortada lo indica en la parte superior.

### Corregido
- **Claude tiene ahora las mismas herramientas que los modelos gratuitos**: control de pantalla, lectura de una página web (usaba `curl`, con un Sí/No), acciones telefónicas, trabajos programados, nuevos proveedores. Antes, al pedirle «use computer control», solo abría el navegador y decía que había terminado.
- Control de pantalla desde el mismo PC: tras tu Sí, la ventana en la que estabas trabajando vuelve al primer plano (X11); antes, se rechazaba la escritura y las capturas de pantalla mostraban V.A.B.S.
- El control de pantalla se activa con `./vabs.sh --schermo on`: las personas que usaban la aplicación en el PC no tenían forma de descubrir cómo. La aplicación muestra el estado y puede desactivarlo.
- V.A.B.S ya no informa de que un comando simplemente iniciado se ha completado, y avisa cuando le falta la herramienta. Las respuestas largas que se cortan ahora lo indican.
- Aplicación: justo después de la contraseña de administrador en un nuevo dispositivo, la primera respuesta podía no aparecer (la página se quedaba en «Detener»). Y un dispositivo recién eliminado de los de confianza ya no recibe el último lote de mensajes que estaba en espera.
- Aplicación: se rechaza `/resume` en un chat abierto por un trabajo en segundo plano: dos agentes escribían en el mismo chat.
- Aplicación: un chat largo reanudado se abre ahora en su último mensaje; antes, el desplazamiento se detenía a mitad de camino.
- Trabajos en segundo plano desde la aplicación: los archivos, las acciones telefónicas y las notificaciones llegan al teléfono igual que en el chat, incluso mientras se ejecuta una solicitud de voz.
- Aplicación: cada vez que el servicio se iniciaba, permanecía en silencio durante unos segundos porque el PC estaba dibujando el icono; y, antes del segundo mensaje, una página inactiva realizaba cientos de solicitudes por segundo, consumiendo batería y CPU.
- Aplicación: cuando el servicio se reiniciaba mientras la página seguía abierta (por ejemplo, tras apagarse por inactividad), la página se quedaba congelada hasta 25 segundos y los mensajes que llegaban mientras tanto nunca aparecían. Ahora se pone al día al instante y te avisa de que comienza un nuevo chat.
- Aplicación, con dos dispositivos al mismo tiempo: si uno cambia de carpeta mientras escribes en el otro para el proyecto anterior, el mensaje ya no se inicia en el nuevo proyecto. Se detiene y avisa; un segundo envío lo manda allí. Lo mismo se aplica a los archivos adjuntos.
- Aplicación: cuando Claude rechaza la respuesta de un modelo gratuito, la rechazada se queda marcada como «respuesta descartada» y la correcta llega por separado; antes se unían en la misma burbuja y por voz se escuchaban ambas.

## [0.7.3] — 2026-12-24

### Seguridad
- **Importante, solo para Windows, todas las versiones hasta la 0.7.2:** Windows busca primero los programas en la carpeta actual, por lo que un `git.exe` falso colocado en el proyecto se ejecutaba en lugar del real, sin el Sí/No. Los programas ya no se buscan en la carpeta del proyecto. Hasta que actualices, en Windows no abras proyectos en los que no confíes.
- SECURITY.md enumera ahora los límites conocidos que faltaban (instrucciones ocultas, código en el proyecto, archivos de reglas tras un comando `git`, Windows, macOS, filtro de secretos, autocomprobación).

Versiones anteriores, en inglés: [CHANGELOG.md](CHANGELOG.md#072--2026-12-24)
