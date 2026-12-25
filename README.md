# Piko — tu asistente tamagotchi para Windows

![Piko](docs/piko.png)

Piko es un mini asistente de escritorio con personalidad de tamagotchi:
una robotita rosa que vive en una ventanita flotante estilo Clippy, te
escucha, te responde con voz y puede abrir programas, buscar en la web
y ayudarte con tareas del PC. Tiene ánimo, energía y amistad que cambian
según cómo la trates.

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
