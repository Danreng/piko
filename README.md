# Piko — tu asistente tamagotchi para Windows

<p align="center"><img src="docs/piko-logo.png" alt="Piko" width="360"></p>

**Piko es una asistente inteligente estilo tamagotchi para Windows**: una
robotita rosa de voz femenina en español —configurable a otros idiomas—
que vive en una mini ventana flotante personalizable, al estilo del
clásico Clippy pero con cerebro moderno. Te escucha, te responde en voz
y en texto, y te ayuda con las tareas del PC: abrir programas y páginas,
buscar información actual, consultar el clima y acompañarte mientras
trabajas.

No es un chatbot más en una pestaña: Piko tiene **ánimo, energía y
amistad** que cambian según cómo la trates, una cara LED que reacciona
cuando escucha, piensa, habla o duerme, y un modo mini en el que se
queda flotando en una esquina hasta que la necesitas. Todo corre en tu
propia máquina: tu clave vive solo en tu archivo local y las acciones
sobre el PC funcionan con una lista blanca que tú controlas.

Su potencial está en crecer contigo: hoy conversa, escucha y actúa sobre
tu escritorio; en el roadmap vienen la palabra de activación nativa
«Piko», el arranque automático con Windows y un instalador firmado para
que cualquiera pueda probarla en minutos.

## Así se ve Piko

| Ventana principal | Escuchando «Piko» |
|---|---|
| ![Ventana de Piko](docs/piko-ventana.png) | ![Piko esperando su nombre](docs/piko-escuchando.png) |

| Modo mini flotante |
|---|
| ![Modo mini flotante](docs/piko-mini-v2.png) |

## Qué hace

- **Ventana flotante y modo mini**: doble clic para abrir el chat,
  arrastrar para moverla, Esc para salir del modo mini.
- **Voz en español**: reconocimiento de voz y respuesta hablada
  (voz Salomé por defecto, configurable).
- **Cerebro Gemini** con function calling: abre programas y webs de una
  lista blanca, busca información actual antes de responder y consulta
  el clima. Sin clave arranca en modo prueba.
- **Estado tamagotchi**: ánimo, energía y amistad persistentes en SQLite.
- **Cara LED animada**: ojos y boca cambian según escucha, piensa,
  habla o duerme.

## Arquitectura

- `desktop/` — ventana nativa Rust/Tauri (bandeja, arrastre, mini).
- `app/` — servidor Python/FastAPI en `127.0.0.1:18765`, cerebro,
  herramientas con lista blanca, memoria y voz.
- `static/` — interfaz WebView2 (HTML/CSS/JS sin framework).

## Instalación (Windows)

1. Instala Python 3.11+ y Node.js.
2. Copia `.env.example` como `.env` y pon tu clave gratuita de Gemini
   (Google AI Studio). Nunca subas tu `.env` a ningún repositorio.
3. Ejecuta `run.bat` para el servidor, o compila la ventana con
   `npm run tauri build` dentro de `desktop/`.

## Roadmap

- [ ] Wake word nativo «Piko» con Pipecat
- [ ] Arranque con Windows e instancia única
- [ ] Instalador firmado

## Seguridad

Las herramientas que tocan el PC funcionan con lista blanca
(`config.json`): Piko solo abre lo que tú autorices. Tu clave vive solo
en tu `.env` local.

## Licencia

MIT — ver [LICENSE](LICENSE).
