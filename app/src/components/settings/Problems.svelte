<script lang="ts">
  // What Core said about a settings change it didn't make, as a help card:
  // one line per setting, why it matters, and a "do it anyway" choice when
  // every problem is only a warning.
  import type { SettingsReply } from '../../lib/core.svelte';
  import { problemLines } from '../../lib/settings.svelte';
  import { SETTING_WHY, helpForError, type Help } from '../../lib/help';
  import HelpCard from '../help/HelpCard.svelte';

  let { reply, action = 'Save anyway', onOverride, onClose }: {
    reply: SettingsReply;
    action?: string;
    onOverride?: () => void;
    onClose?: () => void;
  } = $props();

  const help = $derived.by((): Help => {
    const lines = problemLines(reply);
    const kinds = [...new Set(lines.map((l) => l.kind))];
    const one = lines.length === 1;
    // A problem with one setting (out of range, read-only...) is explained by its kind;
    // anything else (no PIN, motors on) is one of Core's refusals.
    const base: Help = !one
      ? { level: 'warn', what: reply.error ?? 'Not saved yet' }
      : SETTING_WHY[lines[0].kind]
        ? { level: 'warn', what: lines[0].text }
        : helpForError(lines[0].text);
    const why = kinds.map((k) => SETTING_WHY[k]).filter(Boolean);
    const warnOnly = !!(reply.can_override && onOverride);
    return {
      ...base,
      level: warnOnly ? 'warn' : 'stop',
      items: one ? undefined : lines.map((l) => l.text),
      why: why.length ? why.join(' ') : base.why,
      steps: warnOnly
        ? ['Check the number is the one you meant.', `If it is, press ${action}. If not, change it.`]
        : base.steps,
      fix: warnOnly ? { label: action, run: onOverride, teacherOnly: true } : base.fix,
      alt: onClose ? { label: warnOnly ? 'Change it' : 'OK', run: onClose } : undefined,
      learn: base.learn ?? (kinds.includes('moved') ? 'undo' : 'setting'),
    };
  });
</script>

<HelpCard {help} />
