# Piko escritorio (estilo Clippy)

Ventana propia flotante con Tauri: transparente, siempre encima,
arrastrable, icono en bandeja y arranque con Windows. La oreja
«Piko» se resuelve aquí con micrófono nativo (sin navegador).

## Arquitectura
- Tauri (Rust) muestra la misma interfaz (static/index.html) en una
  ventana pequeña sin bordes, siempre encima.
- Al arrancar, Tauri lanza el servidor Python local (puerto 18765)
  como proceso hijo y lo cierra al salir.
- Voz nativa (fase siguiente): VAD + Whisper local en el sidecar
  Python (Pipecat), palabra de activación «Piko» sin navegador.

## Compilar en tu PC (Windows)
1. Instala Rust (rustup.rs) y Node.js LTS.
2. En esta carpeta: `npm install` y `npm run tauri build`.
3. El instalador queda en `src-tauri/target/release/bundle/`.
