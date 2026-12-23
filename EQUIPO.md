# Rediseño de Lumina: bitácora

Branch `redesign-test`. `main` no se toca. Esta nota se borra antes de integrar.

## Cómo abrirlo

Necesita [uv](https://docs.astral.sh/uv/) y Python 3 (los mismos que instala Lumina). En una carpeta aparte de la app instalada:

```
git clone -b redesign-test https://github.com/Lautaro005/lumina lumina-redesign
cd lumina-redesign
uv run python scripts/demo.py --lang es     # la app: http://127.0.0.1:8799
python3 -m http.server 8790 -d site         # la landing, en otra terminal: http://127.0.0.1:8790
```

- La app abre con reuniones, fuentes y un chat de ejemplo en `~/.lumina-demo-es` (`~/.lumina-demo` sin `--lang es`). No lee ni escribe `~/.lumina`.
- `--reset` vuelve a los datos de ejemplo y `--setup` muestra el primer uso.
- La carpeta de ejemplo no trae modelos: grabar, buscar y chatear funcionan después de descargarlos en Ajustes.
- «Guardar en brain» y «Guardar en OpenBlocks» usan las apps reales.

## Etapa 0: qué hay que conservar

**App**

- *Barra lateral:* reunión nueva, Reuniones, Fuentes, Preguntar, estado (grabando, indexando, actualización), línea de privacidad, selector de apps de la familia, Ajustes.
- *Reuniones:* buscar, filtrar por etiqueta y fecha, importar grabación, renombrar, borrar, estado en vivo o transcribiendo, vacío y sin resultados.
- *Reunión:* título, etiquetas, grabar, pausar, seguir, terminar; niveles de «Vos» y «Los demás»; tres vistas (lado a lado, filas Cornell, una por vez); notas ampliadas alineadas y puntos que agrega Lumina; resumen con pedido propio y cinco atajos; copiar; leer en voz alta; exportar md, txt, srt y json; transcripción en vivo y completa con búsqueda; asistencia en vivo con su interruptor; chat sobre la reunión; guardar en brain y OpenBlocks; enviar a un agente de OpenCue y su respuesta; borrar; avisos de permisos y de modelos.
- *Grabación importada:* reproductor, transcribir de nuevo, resumen, transcripción con búsqueda.
- *Fuentes:* carpeta, archivos, arrastrar, ruta o página web (texto o resumen), nota, vigilar cambios, etiquetas, reindexar, mostrar en disco, quitar, archivos de una carpeta, progreso, reuniones indexadas, probar una búsqueda.
- *Preguntar:* historial, renombrar, borrar, adjuntos y guardarlos en Fuentes, web, brain, OpenBlocks, citas, detener, regenerar, editar, copiar, leer, guardar la respuesta, tarjetas de acciones con deshacer.
- *Ajustes:* once secciones más Permisos en macOS. *Primer uso:* cuatro pasos y permisos en macOS. *Actualización:* novedades y progreso.
- Español e inglés, claro, oscuro y sistema, teclado, movimiento reducido. La ventana de grabación del notch (`apps/desktop/ui`).

**Landing**

- Páginas `/`, `docs/`, `changelog/`, `privacy/`, `security/` y 404; anclas `#features #languages #privacy #models #agents #compare #faq #install`.
- Título, descripción, canonical, Open Graph, JSON-LD, `llms.txt`, `sitemap.xml`, `robots.txt`, `security.txt`. No hay analítica.
- Comando de instalación por sistema con copiar, demo, tabla de modelos, comparación, preguntas, tema claro y oscuro.
- `scripts/check_version.py` lee la versión en el sitio, y `tests/` y el CI leen `lumina/ui`: mantener esas marcas.

## Qué conviene mejorar

1. **La idea Cornell casi no se ve.** La vista por defecto es la de dos paneles; el margen rojo y las filas alineadas, que son lo propio de Lumina, quedan en una opción de Ajustes.
2. **La landing repite la misma tarjeta blanca ocho veces**, no muestra la app real y el comando de instalación del cierre sale cortado.
3. **En el celular** la barra lateral ocupa 64 de 390 px, no hay historial de chats ni índice de Ajustes, y las notas ampliadas quedan muy abajo.
4. **Ajustes es una sola página muy larga** de once secciones; el índice desaparece por debajo de 1100 px.
5. **La barra de transcripción tapa el final de las notas** y en el celular corta casi todo el texto.
6. **El CSS creció por versiones** (bloques 0.1.5 a 0.2.3 que se pisan). Conviene rehacerlo con tokens y un bloque por componente.
7. **Contraste y tamaños:** el celeste de los interruptores no llega a 3:1 sobre blanco, y varios botones miden 26 a 30 px.
8. `CONTRIBUTING.md` nombraba un `DESIGN.md` que no existía: ahora está en la raíz.

## Hecho sin esperar la dirección visual

- Botón «…» en cada reunión y cada chat: renombrar y borrar estaban solo en el clic derecho.
- Quitar una fuente o borrar una nota ahora pregunta antes.
- Los diálogos retienen el foco del teclado; los menús se recorren con flechas y devuelven el foco.
- Viñetas dobles en las notas ampliadas, «1 passages», y rótulos pegados en la landing («Cursorstdio»).
- La demo de la landing arranca completa en lugar de vacía.
- `scripts/demo.py`, para probar la app con datos de ejemplo.

## Las cinco etapas

Las cinco herramientas se usaron instaladas, fuera del repo. La dirección común de la familia la aprobó Lautaro el
2026-12-23. El sistema visual completo está en `DESIGN.md`.

**1. Taste, dirección de arte**
- *Decidió:* Lumina es un cuaderno Cornell. A la izquierda del margen rojo, lo que anotaste; a la derecha, lo que escribió
  Lumina, con la frase clave resaltada en amarillo.
- *Cambió:* tipografías (Archivo para la app y tus palabras, Source Serif 4 para lo que escribe Lumina), paleta, logo con
  el color nuevo y la misma forma, landing entera, íconos y banner.
- *No tocar:* el amarillo es siempre relleno de resaltador; el rojo es el margen y la grabación.
- *Dejó:* la vista de filas Cornell como vista por defecto.

**2. Impeccable, diseño de producto**
- *Decidió:* un solo sistema de tokens para app y landing, y una sección de Ajustes por vez.
- *Cambió:* CSS de la app rehecho; barra inferior e historial de chats en el celular; estados vacíos, de error y de carga;
  notas del catálogo de modelos en español; contraste y áreas táctiles de 44 px.
- *No tocar:* los nombres para lectores de pantalla y el orden del foco.
- *Dejó:* sin animar todo lo que se repite muchas veces por día.

**3. Emil Kowalski, interacción**
- *Decidió:* mover solo lo que responde, orienta o muestra un cambio de estado.
- *Cambió:* menús que salen de su botón, avisos y paneles que se interrumpen, y el resaltador que se pinta cuando llega una
  nota nueva.
- *No tocar:* 120 a 260 ms, solo `transform` y `opacity`, y la versión con movimiento reducido.

**4. Scroll Craft, recorrido**
- *Decidió:* nivel completo en la landing, con un solo momento: la hoja de la portada se completa al bajar. En la app, nivel
  funcional.
- *Cambió:* las páginas abren arriba y las listas de reuniones y fuentes vuelven a donde estaban.
- *No tocar:* sin JavaScript o con movimiento reducido la hoja aparece completa.

**5. Playwright, control de calidad**
- App y landing en escritorio, tablet y celular, claro y oscuro, español e inglés. Capturas miradas una por una.
- Recorridos con teclado y con el dedo: menús, diálogos, renombrar, borrar, vistas, Ajustes, idioma e instalación. Sin
  errores de consola. Sitio sin scroll horizontal de 320 a 1280 px.
- axe: sin problemas de contraste; lo que encontró se corrigió.
- `pytest` (164), `ruff`, `check_version.py`, `tsc` y build en verde.

## Pendiente

- Probar en Mac y Windows, en un celular real, con modelos reales y la app de escritorio compilada.
- Docs, changelog, privacidad y seguridad siguen solo en inglés, como en `main`.
- Versión y entrada en `CHANGELOG.md`: cuando se dé el OK para integrar.
