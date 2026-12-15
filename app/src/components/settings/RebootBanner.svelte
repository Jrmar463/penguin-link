<script lang="ts">
  // Some settings only work after the flight controller restarts (ArduPilot
  // marks them RebootRequired). Mission Planner and QGroundControl show a
  // pop-up once; this stays until the drone has restarted.
  import { settings } from '../../lib/settings.svelte';
  import { core } from '../../lib/core.svelte';
  import { label } from '../../lib/settingsText';
  import { helpForError, type Help } from '../../lib/help';
  import HelpCard from '../help/HelpCard.svelte';

  let busy = $state(false);
  let error = $state('');
  const names = $derived(settings.rebootNeeded);
  const armed = $derived(!!core.s?.armed);

  async function restart() {
    busy = true;
    const r = await settings.reboot();
    busy = false;
    error = r.ok ? '' : (r.error ?? "Couldn't restart the drone");
  }

  const help = $derived.by((): Help | null => {
    if (!names.length) return null;
    const one = names.length === 1;
    return {
      id: 'reboot',
      level: 'warn',
      what: 'Restart the drone to finish',
      items: names.map((n) => label(n, settings.info[n])),
      why: `${one ? 'This setting only works' : 'These settings only work'} after the flight controller restarts, because it reads ${one ? 'it' : 'them'} when it starts up.`,
      steps: armed ? ['Land and turn the motors off first.', 'Then press Restart now.'] : ['Press Restart now. Penguin Link reconnects by itself.'],
      fix: armed ? undefined : { label: busy ? 'Restarting…' : 'Restart now', run: restart, teacherOnly: true },
      learn: 'restart',
    };
  });
</script>

{#if help}
  <HelpCard {help} />
  {#if error}<HelpCard help={helpForError(error)} compact onclose={() => (error = '')} />{/if}
{/if}
