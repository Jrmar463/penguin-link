# Help, views and search (segment F3)

How a page segment uses the shared pieces. Rule 3 in `CLAUDE.md`: every check has help.

## A check on your page: the help card

```svelte
<script lang="ts">
  import HelpCard from '../../../components/help/HelpCard.svelte';
  import HelpList from '../../../components/help/HelpList.svelte';
  import type { Help } from '../../../lib/help';

  const fence: Help = {
    id: 'safety:fence-height',
    level: 'warn',                       // stop, warn, info or ok
    what: 'The height limit is 30 ft, but the room is only 12 ft high.',
    why: 'The drone could climb into the ceiling lights before the limit stops it.',
    steps: ['Press Fix to set the limit to 10 ft.', 'Or change it on this page.'],
    fix: { label: 'Fix it', run: () => settings.save({ FENCE_ALT_MAX: 3 }, { label: 'Safety: height limit' }), teacherOnly: true },
    learn: 'flight-area',                // an id in lib/learn.ts, or the sentence itself
    teacher: 'Leave at least 2 ft between the limit and anything hanging from the ceiling.',
  };
</script>

<HelpCard help={fence} />
<HelpList helps={[fence, other]} />   <!-- several: one at a time for students, all for teachers -->
```

- `compact` makes a short card for narrow spaces (what + Fix, the rest one click away).
- Showing an error from Core? `helpForError(r.error)` adds the why, the steps and the Fix for Core's known refusals.
- Settings refused by Core: `components/settings/Problems.svelte` already turns the reply into a card.
- Don't use the plain `.warn` box for a check.

## Words: Learn more

Add the words your page needs to `LEARN` in `app/src/lib/learn.ts` (two or three short sentences for a
10-year-old, plus a teacher note). Then `<LearnMore id="baud-rate" />` anywhere. Ctrl K finds them too.

## Teach this

Add `teach: { what, say: [...], mistakes: [...], time, words }` to your page's entry in
`app/src/screens/setup/pages.ts`. It shows in the "Teach this" panel in Teacher view.

## Ctrl K search

Add `search: [{ id: 'ports:serial6', label: 'Receiver port', words: 'SERIAL6 rx elrs', teacherOnly: true }]`
to your page's entry in `pages.ts`, and put `data-search-id="ports:serial6"` on that row in the page. Search
opens the page, scrolls to the row and makes it glow. If the row is hidden (a closed group, a filter), read
`ui.reveal` (`lib/ui.svelte.ts`) and open it, like `setup/params/Params.svelte` does. Every drone setting is
already searchable by its ArduPilot name and notes.

## Student and Teacher view

`app.view` is `'student'` or `'teacher'`. Students can look at everything; changes and Fix buttons that write
to the drone are teacher-only (`teacherOnly: true` on a Fix shows "Ask your teacher" to students). The PIN
lives in Core (`set_pin`, see `docs/core-protocol.md`) and is set in Settings.

## Units, theme and text size

- Lengths: `app.units` with `fmt`, `toUnit`, `fromUnit` from `lib/units.ts`.
- Speed, temperature, weight: `prefs.p.speed` / `.temp` / `.weight` with `fmtSpeed`, `fmtTemp`, `fmtWeight`.
- Colours: use the CSS variables in `app.css` (`--text`, `--panel`, `--amber`...), never fixed hex, so the
  light theme works. A screen that should stay dark (a map, a camera) gets `class="keep-dark"`.
- Fixed pop-ups sized with `vh` divide by `var(--zoom, 1)` so the Text size setting doesn't push them off screen.
