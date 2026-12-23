# Design

Lumina is a notebook. The page follows the Cornell method: what you typed on the left of a red margin, what Lumina wrote
on the right with the key phrase under a yellow highlighter, and the summary at the foot. The app and the website are the
same object. Colours, type and shapes are shared with the rest of the AI WorkStudio family; each app has its own colour
and its own object.

## Three rules that carry the idea

1. **Two voices, two typefaces.** Archivo (sans) is the app and everything the user wrote. Source Serif 4 is what Lumina
   wrote: enhanced notes, summaries, answers. Never set interface text in the serif, or Lumina's text in the sans.
2. **Yellow is the highlighter.** It is always a fill behind ink text: the key phrase of a note (`**bold**` in the text the
   model returns), a search hit, a question detected live, the text cursor while Lumina writes. It is never a text colour,
   a line or a button. On the website it also fills the cover and the close.
3. **Red is the margin.** The line between the two columns, and the dot while recording. It turns dashed when paused.
   Errors and destructive actions use `--danger`, which is a darker red, always with words.

## Tokens

Defined at the top of `web/src/styles.css` and `site/assets/site.css`.

| Token | Light | Dark | Use |
|---|---|---|---|
| `--desk` | `#ececea` | `#131312` | the page behind everything |
| `--bar` | `#f7f7f5` | `#191918` | sidebar, quiet fills |
| `--card` | `#ffffff` | `#1c1c1b` | sheets, panels, fields |
| `--ink` / `--on-ink` | `#111111` / `#ffffff` | `#f2f2ef` / `#131312` | text, primary buttons, selection |
| `--ink-2`, `--muted` | `#3d3d3b`, `#5a5a58` | `#cfcfca`, `#a3a39f` | secondary text |
| `--edge` | `#111111` | `#5c5c58` | border of an object, 1.5px (2px on the website) |
| `--field` | `#8a8a88` | `#74746f` | border of inputs, tags and options |
| `--rule` | `#cfcfcc` | `#343432` | lines inside an object, never text |
| `--brand` / `--on-brand` | `#ffd21f` / `#111111` | same | the highlighter |
| `--margin` | `#e0412f` | `#ff5a47` | the margin and recording |
| `--danger` | `#c4281c` | `#ff7a6e` | errors, deleting |

- **Type:** Archivo variable, titles at 92% width, weight 800, tracking -0.03em, line height about 1. Text 14 to 16px in the
  app and 17 to 20px on the website. JetBrains Mono only for commands, paths and code. Fonts are self-hosted.
- **Shape:** corners 4px, 2px inside. Thin ink borders instead of shadows; only menus, dialogs and toasts have a shadow.
- **Size:** controls 36px in the app with a mouse, 44px with a finger (`--control`), 44px or more on the website.

## Components

- **Buttons:** one primary (ink) per area, the rest white with an ink border, ghost for tools. Destructive ones are filled
  only in the dialog that confirms.
- **Selected** is an ink fill with light text (navigation, tabs). In a set of options it is a double ink border plus the
  filled radio.
- **State** is a filled circle (running, indexed) or an empty one (stopped), always with the word.
- **Settings** shows one section at a time (`#/settings/<section>`); below 1000px the index is a select.
- **Phones:** the sidebar is a bar at the bottom and a recording sits on top of it. The margin runs down the left of the
  page and each note hangs under the user's words.

## Motion

Only to answer an action, show where something came from, or show a change of state. 120 to 260ms, `cubic-bezier(.23, 1,
.32, 1)`, only `transform` and `opacity`, nothing on shortcuts or on things done all day. With reduced motion everything
appears finished. The website has one scroll moment: the page of notes on the cover fills itself in as you go down.

## Words

Short, in the second person, in English and Spanish (rioplatense). No em dashes, no invented numbers or testimonials;
examples say they are examples.
