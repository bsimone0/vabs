# Privacidad

**Idioma:** [English](PRIVACY.md) · [Italiano](PRIVACY.it.md) · [中文](PRIVACY.zh.md) · [हिन्दी](PRIVACY.hi.md) · Español · [العربية](PRIVACY.ar.md)

*Traducido por una IA y no revisado por hablantes nativos: si hay diferencias, vale la versión italiana.*

V.A.B.S es un programa que instalas y ejecutas **tú** en **tu** ordenador. Los autores no tienen ningún servidor y no reciben datos:
sin telemetría, sin cuentas, sin estadísticas. Esta página explica quién decide sobre los datos y adónde van. Es
información, no asesoramiento legal; V.A.B.S no afirma cumplir el RGPD ni ninguna otra ley.

## Quién decide sobre los datos

- **Tú, dueño del PC**, decides qué proveedores usar, qué carpetas puede leer el agente y quién puede usar la app
  web. De los datos que tratas con V.A.B.S, eres tú quien debe tener un motivo para tratarlos (por ejemplo según
  el RGPD, si son datos personales de otras personas).
- **Los proveedores de IA** que conectas (OpenRouter, Groq, Gemini, NVIDIA y, solo si añades su clave, Cerebras, Mistral, OpenAI, xAI, DeepSeek o Anthropic) tratan lo que V.A.B.S les envía según sus
  propios términos y políticas de privacidad, con **tu** clave API. Léelos antes de enviar datos personales o confidenciales.
- **Los autores de V.A.B.S** nunca ven tus datos.

## Qué sale del PC

| Datos | Adónde van | Cuándo |
|---|---|---|
| Los mensajes del chat y los fragmentos de archivos que lee el agente | al proveedor de IA elegido para esa petición | en cada petición a un modelo en la nube |
| Los mismos mensajes y fragmentos, si conectaste tu suscripción de ChatGPT | a OpenAI, según los términos y ajustes de datos de tu cuenta de ChatGPT | en las peticiones que V.A.B.S da a ChatGPT |
| Las imágenes que le pides mirar (`view_image`) | a un proveedor gratuito que ve imágenes | solo cuando lo pides |
| Las búsquedas web y las páginas públicas que lee el agente | a DuckDuckGo (o al SearXNG que configures) y a los sitios abiertos; ven la dirección IP del PC y el texto de la búsqueda, que puede contener partes de tu mensaje | solo para búsquedas y lectura de páginas (también de los invitados); en la app, el botón «Web» las desactiva para ti («Nunca») o busca con las palabras de cada mensaje que escribes («Siempre») |
| Los textos de los botones de la app, para traducirlos (ningún dato tuyo) | a un proveedor de texto gratuito | solo cuando añades un idioma |
| Tu ficha (Ajustes → Memoria), si la escribes | el modelo que te responde | en cada chat nuevo; nunca invitados ni incógnito |
| Pregunta y respuesta, para la segunda opinión | otro proveedor de texto gratuito | solo si la activas (Ajustes → Modelos), cuando Claude está apagado |
| Todo | a ninguna parte | con modelos locales de Ollama (sin conexión) |

Las claves y los datos sensibles que V.A.B.S reconoce se ocultan antes de enviar; las imágenes no se pueden ocultar. `.agentignore`
deja archivos fuera de su alcance. Groq, Gemini y NVIDIA se usan solo después de que confirmes sus términos (`./vabs.sh --groq-terms`,
`--gemini-terms`, `--nvidia-terms`); la confirmación es tuya y se puede retirar.

## Qué se queda en el PC

- Claves: `.env` (permisos 600) o la caja fuerte cifrada. Cuando añades una clave, V.A.B.S la prueba solo con el proveedor al que pertenece; si no está seguro, antes te pregunta. Lo que elegiste (gratis o de pago, activa o no, tope) está en `collegamenti.json`, en la carpeta de datos, sin claves. El permiso de ChatGPT, si lo conectaste: `chatgpt.json` en la carpeta de datos de V.A.B.S (permisos 600, sin cifrar, excluido de las copias diarias); `./vabs.sh --chatgpt logout` lo revoca y lo borra.
- Chats, ajustes y dispositivos de la app web: `~/.local/share/vabs/` (Windows: `%LOCALAPPDATA%\vabs`).
- Registros: `logs/` en la carpeta del proyecto. Notas: `~/vabs-vault`. Memoria del proyecto: `VABS.md` en la carpeta de trabajo.
- Memoria de los chats (activa de serie, Ajustes → Memoria): los modelos gratuitos reciben el texto de un chat terminado para resumirlo, y el modelo que te responde puede recibir esos resúmenes y fragmentos de chats anteriores del mismo tipo y carpeta. Antes se quitan las claves y contraseñas reconocidas. Desactivada = nada de esto. Al eliminar un chat se elimina también su resumen, no las notas que pediste; los resúmenes de chats eliminados antes de esta versión siguen hasta que los borres en Ajustes → Memoria. Las últimas 7 copias diarias de la carpeta de datos aún contienen chats y resúmenes.

Para borrarlo todo, elimina estas carpetas y archivos.

## Invitados de la app web

Si dejas que otras personas usen la app web desde su teléfono, eres tú quien les ofrece el servicio:

- diles que sus mensajes van a los proveedores de IA que elegiste y que los chats de los invitados quedan solo en la memoria del programa (se pierden al reiniciar o cerrar: no se guardan en disco), mientras que en disco solo se guardan los datos del dispositivo (nombre, tipo, user-agent, fechas del primer y último acceso en `devices.json`);
- los invitados nunca usan Gemini, NVIDIA, Gemma ni los modelos locales de Ollama (por los términos de los proveedores y las licencias de los modelos), nunca ven los archivos del PC y están en un chat aparte;
- la app les dice que hablan con un asistente de IA (no con una persona) y muestra un breve aviso de privacidad al entrar;
- OpenRouter y Groq son para adultos y exigen a quien integra las API que los usuarios cumplan los términos del servicio y de cada modelo: antes de escribir, el invitado debe declarar que tiene al menos 18 años y aceptar los términos (casilla obligatoria, comprobada por el servidor, guardada solo como fecha; sin fecha de nacimiento ni control de documentos: es una declaración propia) y puede leer `/privacy.html`;
- los invitados usan SOLO modelos de una lista de ID exactos (de serie: `openai/gpt-oss-120b` y `openai/gpt-oss-20b` en Groq). OpenRouter no tiene modelos de serie para invitados: para activarlo pon `VABS_GUEST_MODELS=id1,id2` en `.env` con modelos cuyos términos hayas comprobado;
- para borrar los datos de un invitado, quita el dispositivo desde la app: detiene lo que esté haciendo, borra al momento su chat y sus eventos de la memoria y elimina su carpeta vacía.

## Responsabilidad

Ofrecer la app web a otras personas es una decisión de quien maneja el PC. El aviso que ven los invitados es la página `/privacy.html` de la app, lista para usar como base genérica. Si ofreces la app a terceros, copia `vabs/web_static/privacy.html` en `~/.local/share/vabs/privacy.html` (Windows: `%LOCALAPPDATA%\vabs`) y complétala con los datos del responsable, la base legal, la conservación y las transferencias: ese archivo tiene prioridad y nunca acaba en el repositorio. V.A.B.S se ofrece «tal cual» (GPL-3.0, §15-16) y este texto no es asesoramiento legal ni garantía de cumplir el RGPD o el Reglamento de IA: si no quieres esta responsabilidad, no compartas el enlace de la app. Los invitados deben volver a aceptar cuando cambian el texto del aviso o la lista de modelos permitidos (se detecta solo); un cambio en los términos de los proveedores NO se detecta: aumenta a mano `GUEST_TERMS_VERSION` en `vabs/devices.py`.

## Preguntas

Abre una issue en GitHub (nunca con datos personales ni claves) o mira [SECURITY.md](SECURITY.es.md).
