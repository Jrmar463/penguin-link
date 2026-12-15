<script lang="ts">
  // App settings (segment F3): units, theme, text size, language and the
  // teacher PIN. Like QGroundControl's Units and General settings, with
  // one-click unit sets so nobody has to understand four menus.
  import { app } from '../../lib/app.svelte';
  import { core } from '../../lib/core.svelte';
  import { helpForError, type Help } from '../../lib/help';
  import { LANGUAGES, TEXT_SIZES, prefs, type Theme } from '../../lib/prefs.svelte';
  import { ui } from '../../lib/ui.svelte';
  import { SPEED_UNITS, UNIT_SETS, fmt, fmtSpeed, fmtTemp, fmtWeight, unitSetOf } from '../../lib/units';
  import HelpCard from './HelpCard.svelte';
  import LearnMore from './LearnMore.svelte';

  const p = $derived(prefs.p);
  const set = $derived(unitSetOf(p));
  let custom = $state(false);
  $effect(() => {
    if (set === 'mixed') custom = true;
  });

  const THEMES: { v: Theme; label: string }[] = [
    { v: 'dark', label: 'Dark' },
    { v: 'light', label: 'Light' },
    { v: 'system', label: 'Match my computer' },
  ];

  // ---------------------------------------------------------- teacher PIN
  const pinOn = $derived(!!(core.s?.pin_required ?? core.hello?.pin_required));
  const teacher = $derived(app.view === 'teacher');
  let pin1 = $state('');
  let pin2 = $state('');
  let pinHelp = $state<Help | null>(null);
  let busy = $state(false);

  async function setPin(pin: string | null) {
    pinHelp = null;
    if (pin !== null && pin !== pin2) {
      pinHelp = { level: 'warn', what: "The two PINs don't match", why: 'Typing it twice catches a slip of the finger.', steps: ['Type the same PIN in both boxes.'], learn: 'teacher-pin' };
      return;
    }
    busy = true;
    const r = await core.command('set_pin', { pin });
    busy = false;
    if (!r.ok) {
      pinHelp = helpForError(r.error ?? "Couldn't change the PIN");
      return;
    }
    if (pin) {
      await core.join('teacher', pin);
      app.view = 'teacher';
    }
    pinHelp = {
      level: 'ok',
      what: pin ? 'PIN saved. Teacher view now needs it.' : 'PIN removed. Anyone can switch to Teacher view now.',
      why: pin ? 'Switching to Student view locks flying and settings again until the PIN is typed.' : undefined,
    };
    pin1 = pin2 = '';
  }

  function close() {
    ui.settings = false;
    pinHelp = null;
  }
</script>

{#if ui.settings}
  <div class="scrim" role="presentation" onclick={close}>
    <!-- svelte-ignore a11y_click_events_have_key_events -->
    <div class="hud box" role="dialog" aria-modal="true" aria-labelledby="settings-title" tabindex="-1" onclick={(e) => e.stopPropagation()} onkeydown={(e) => e.key === 'Escape' && close()}>
      <header>
        <h2 id="settings-title">Settings</h2>
        <span class="small muted">For this laptop. They don't change the drone.</span>
        <span class="grow"></span>
        <button class="btn ghost" onclick={close} aria-label="Close settings">✕</button>
      </header>

      <div class="scroll">
        <section data-search-id="pref:units" aria-labelledby="s-units">
          <h3 id="s-units">Units</h3>
          <div class="pick" role="radiogroup" aria-label="Units">
            <button role="radio" aria-checked={set === 'us'} onclick={() => { prefs.set(UNIT_SETS.us); custom = false; }}>
              <b>Feet</b><span class="small muted">ft, ft/s, °F, oz</span>
            </button>
            <button role="radio" aria-checked={set === 'metric'} onclick={() => { prefs.set(UNIT_SETS.metric); custom = false; }}>
              <b>Metres</b><span class="small muted">m, m/s, °C, g</span>
            </button>
            <button role="radio" aria-checked={set === 'mixed'} onclick={() => (custom = true)}>
              <b>Pick each one</b><span class="small muted">Mix and match</span>
            </button>
          </div>
          {#if custom}
            <div class="grid">
              <label>Distance and height
                <select value={p.length} onchange={(e) => prefs.set({ length: e.currentTarget.value as 'ft' | 'm' })}>
                  <option value="ft">Feet (ft)</option><option value="m">Metres (m)</option>
                </select>
              </label>
              <label>Speed
                <select value={p.speed} onchange={(e) => prefs.set({ speed: e.currentTarget.value as typeof p.speed })}>
                  {#each SPEED_UNITS as s}<option value={s}>{s}</option>{/each}
                </select>
              </label>
              <label>Temperature
                <select value={p.temp} onchange={(e) => prefs.set({ temp: e.currentTarget.value as 'F' | 'C' })}>
                  <option value="F">Fahrenheit (°F)</option><option value="C">Celsius (°C)</option>
                </select>
              </label>
              <label>Weight
                <select value={p.weight} onchange={(e) => prefs.set({ weight: e.currentTarget.value as 'oz' | 'g' })}>
                  <option value="oz">Ounces (oz)</option><option value="g">Grams (g)</option>
                </select>
              </label>
            </div>
          {/if}
          <p class="small muted">
            Example: the practice room is {fmt(3.6576, p.length)} wide and {fmt(12.192, p.length)} long. Top speed {fmtSpeed(1, p.speed)}.
            A warm motor is {fmtTemp(45, p.temp)}, and the Penguin weighs about {fmtWeight(250, p.weight)}.
          </p>
        </section>

        <section data-search-id="pref:look" aria-labelledby="s-look">
          <h3 id="s-look">Look</h3>
          <div class="line">
            <span class="lbl">Theme</span>
            <div class="seg" role="group" aria-label="Theme">
              {#each THEMES as t}<button aria-pressed={p.theme === t.v} onclick={() => prefs.set({ theme: t.v })}>{t.label}</button>{/each}
            </div>
          </div>
          <p class="small muted">Light is easier to read in a bright classroom or on a projector.</p>
          <div class="line" data-search-id="pref:text">
            <span class="lbl">Text size</span>
            <div class="seg" role="group" aria-label="Text size">
              {#each TEXT_SIZES as t}<button aria-pressed={p.textSize === t.v} onclick={() => prefs.set({ textSize: t.v })}>{t.label}</button>{/each}
            </div>
          </div>
        </section>

        <section data-search-id="pref:language" aria-labelledby="s-lang">
          <h3 id="s-lang">Language</h3>
          <div class="line">
            <select aria-label="Language" value={p.language} onchange={(e) => prefs.set({ language: e.currentTarget.value })}>
              {#each LANGUAGES as l}<option value={l.v}>{l.label}</option>{/each}
            </select>
            <span class="small muted">More languages come once the screens are finished, so translations don't go out of date.</span>
          </div>
        </section>

        <section data-search-id="pref:pin" aria-labelledby="s-pin">
          <h3 id="s-pin">Teacher PIN</h3>
          {#if !core.connected}
            <p class="muted">The PIN belongs to the drone's Penguin Core. Connect to a drone (or the practice drone) to set it.</p>
          {:else if !pinOn}
            <p>This drone has no teacher PIN, so anyone can switch to Teacher view and change settings.</p>
            <form class="pinrow" onsubmit={(e) => { e.preventDefault(); setPin(pin1); }}>
              <input type="password" inputmode="numeric" autocomplete="new-password" placeholder="New PIN" bind:value={pin1} aria-label="New PIN" maxlength="8" />
              <input type="password" inputmode="numeric" autocomplete="new-password" placeholder="Same PIN again" bind:value={pin2} aria-label="New PIN again" maxlength="8" />
              <button class="btn primary" disabled={busy || pin1.length < 4}>Set PIN</button>
            </form>
          {:else if !teacher}
            <p>This drone has a teacher PIN. Switch to Teacher view to change it.</p>
          {:else}
            <p>This drone has a teacher PIN. Switching to Student view locks flying and settings until it is typed again.</p>
            <form class="pinrow" onsubmit={(e) => { e.preventDefault(); setPin(pin1); }}>
              <input type="password" inputmode="numeric" autocomplete="new-password" placeholder="New PIN" bind:value={pin1} aria-label="New PIN" maxlength="8" />
              <input type="password" inputmode="numeric" autocomplete="new-password" placeholder="Same PIN again" bind:value={pin2} aria-label="New PIN again" maxlength="8" />
              <button class="btn" disabled={busy || pin1.length < 4}>Change PIN</button>
              <button type="button" class="btn ghost" disabled={busy} onclick={() => setPin(null)}>Remove PIN</button>
            </form>
          {/if}
          {#if pinHelp}<HelpCard help={pinHelp} onclose={() => (pinHelp = null)} />{/if}
          <LearnMore id="teacher-pin" />
        </section>
      </div>

      <footer>
        <button class="btn ghost" onclick={() => prefs.reset()}>Put units and look back to normal</button>
        <span class="grow"></span>
        <button class="btn primary" onclick={close}>Done</button>
      </footer>
    </div>
  </div>
{/if}

<style>
  .scrim { position: fixed; inset: 0; background: rgba(3, 8, 16, 0.6); display: grid; place-items: center; z-index: 65; }
  .box { width: min(680px, 94vw); max-height: calc(88vh / var(--zoom, 1)); display: flex; flex-direction: column; }
  header, footer { display: flex; align-items: center; gap: 10px; padding: 14px 18px; }
  header { border-bottom: 1px solid var(--line); }
  footer { border-top: 1px solid var(--line); }
  h2 { font-size: 22px; }
  .grow { flex: 1; }
  .scroll { overflow: auto; padding: 6px 18px 16px; display: flex; flex-direction: column; }
  section { display: flex; flex-direction: column; gap: 10px; padding: 14px 4px; border-bottom: 1px solid var(--line); }
  section:last-child { border-bottom: 0; }
  h3 { font-size: 17px; }
  p { margin: 0; }
  .pick { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
  .pick button { display: flex; flex-direction: column; align-items: flex-start; gap: 2px; padding: 10px 12px; border-radius: 12px; border: 1px solid var(--line2); background: var(--well); text-align: left; }
  .pick button[aria-checked='true'] { border-color: var(--cyan); box-shadow: inset 0 0 0 1px var(--cyan); }
  .pick b { font-size: 15px; }
  .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px 12px; }
  .grid label { display: flex; flex-direction: column; gap: 4px; font-weight: 600; font-size: 13px; color: var(--dim); }
  .line { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
  .lbl { width: 90px; font-weight: 700; }
  .line .seg { flex: 1; max-width: 440px; }
  .pinrow { display: flex; gap: 8px; flex-wrap: wrap; }
  .pinrow input { width: 150px; }
</style>
