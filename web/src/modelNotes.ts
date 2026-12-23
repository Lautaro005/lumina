type Lang = "en" | "es";

/** The one-line notes of the model catalog (lumina/catalog.py) in Spanish. A note that is not here stays in English. */
const ES: Record<string, string> = {
  "768-dim multilingual embeddings for search over your files and meetings.": "Entiende muchos idiomas. Sirve para buscar en tus archivos y reuniones.",
  "Detects when someone is speaking.": "Detecta cuándo alguien está hablando.",
  "Fast on any CPU. 25 European languages; detects the language by itself.": "Rápido en cualquier CPU. 25 idiomas europeos; detecta el idioma solo.",
  "Same 25 languages, but you choose the language, so it never guesses wrong.": "Los mismos 25 idiomas, pero el idioma lo elegís vos, así nunca se equivoca.",
  "Community speech reader on top of EmbeddingGemma 2's audio tower. English only, no punctuation, about 4 % WER on read speech. Needs the ai-edge-litert package.":
    "Lector de voz de la comunidad sobre EmbeddingGemma 2. Solo inglés, sin puntuación, cerca de 4 % de palabras con error en texto leído. Necesita el paquete ai-edge-litert.",
  "99 languages. Use it for languages outside the European 25 or for very small machines (tiny).": "99 idiomas. Sirve para los que no están entre los 25 europeos o para equipos muy chicos (tiny).",
  "Runs on most laptops with 8 GB of memory.": "Anda en la mayoría de las notebooks con 8 GB de memoria.",
  "Better notes; wants 12 GB of memory or more.": "Mejores notas; pide 12 GB de memoria o más.",
  "Best quality; wants 16 GB of memory and a recent GPU or Apple Silicon.": "La mejor calidad; pide 16 GB de memoria y una GPU reciente o Apple Silicon.",
  "Runs the built-in Gemma 4 model on this computer.": "Hace andar el modelo Gemma 4 incluido en esta computadora.",
  "Natural voice to read notes and answers aloud. Optional; the system voice works without it.": "Voz natural para leer notas y respuestas en voz alta. Opcional; la voz del sistema funciona sin ella.",
};

export const modelNote = (note: string, lang: Lang) => (lang === "es" && ES[note]) || note;
