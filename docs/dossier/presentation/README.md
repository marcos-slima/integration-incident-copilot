# Executive presentation — deck sources

The **repository is the source of truth** for the executive presentation. The decks published in Claude are generated copies of these files.

| Folder | Language | Talk track |
|---|---|---|
| [`en/`](en/) | English | [`../defense/15-executive-presentation.md`](../defense/15-executive-presentation.md) |
| [`pt-BR/`](pt-BR/) | Português (Brasil) | [`../pt-BR/defense/15-apresentacao-executiva.md`](../pt-BR/defense/15-apresentacao-executiva.md) |

## Structure (per language)

| File | Content |
|---|---|
| `deck.json` | Deck index: title, slide order, sections, typefaces (Space Grotesk + IBM Plex Sans) |
| `slides/<id>.html` | One slide per file: a single `<section>` on a 1920×1080 canvas, inline styles, speaker notes in `<aside>` |

Slide order: `cover`, `problem`, `opportunity`, `solution`, `architecture`, `ai`, `integration`, `security`, `devops`, `value`, `decisions`, `limitations`, `evolution`, `closing`.

## Local reading

Open the [central HTML index](../html/index.html) and select the English or Portuguese presentation. The HTML edition follows each manifest, exposes the speaker notes and keeps both language editions connected.

The solution slide uses `docs/assets/diagnostico-idoc51.png`. The source slide uses a relative URL; the generated edition carries its own image asset. Historical benchmarks cited on slides are dated and should be refreshed for the target environment. See the [review register](../REVISAO.md).
