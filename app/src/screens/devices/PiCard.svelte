<script lang="ts">
  // The drone computer (the Penguin's Raspberry Pi) over a USB cable,
  // segment F2. With Raspberry Pi's rpi-usb-gadget, the Pi acts as a network
  // adapter: it is at 10.12.194.1, with no Wi-Fi needed. Teachers use it to
  // set up the Pi's Wi-Fi the first time.
  import HelpCard from '../../components/help/HelpCard.svelte';
  import LearnMore from '../../components/help/LearnMore.svelte';
  import { app } from '../../lib/app.svelte';
  import { connect, USB_PI } from '../../lib/connect.svelte';

  const found = $derived(connect.nearby.find((n) => n.via === 'usb') ?? null);
  const serialPi = $derived(connect.ports.find((p) => p.kind === 'pi') ?? null);
  const teacher = $derived(app.view === 'teacher');
  let copied = $state('');

  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      copied = text;
      setTimeout(() => (copied = ''), 1500);
    } catch {
      /* the text is on screen to copy by hand */
    }
  }
</script>

<div class="pi" data-search-id="devices:pi">
  <p class="muted">Plug the Penguin's Raspberry Pi into this laptop with a USB cable to set it up, even before its Wi-Fi works. <LearnMore id="usb-gadget" /></p>
  {#if found}
    <HelpCard help={{ id: 'pi:found', level: 'ok', what: `Found the drone computer over USB at ${USB_PI}.`, why: found.hello.connected === false ? 'Penguin Core is running on it, but its flight controller isn\'t answering yet.' : 'Penguin Core is running on it.', fix: { label: 'Connect to it', run: () => connect.penguin(USB_PI) } }} />
  {:else if serialPi}
    <HelpCard help={{ id: 'pi:serial', level: 'info', what: `The drone computer is plugged in (${serialPi.device}), but not as a network.`, why: 'It is using the older serial gadget. Penguin Link needs the network gadget to reach Penguin Core.', steps: ['On the Pi, install and turn on rpi-usb-gadget (steps below).'], learn: 'usb-gadget' }} />
  {:else}
    <HelpCard compact help={{ id: 'pi:none', level: 'info', what: 'No drone computer on USB right now.', why: 'The Pi only shows up over USB once gadget mode is on, and only on its data port.', steps: ['Use the Pi Zero 2 W\'s port marked USB, not PWR.', 'Use a data cable, not a charge-only one.', 'Give it 30 seconds to start.'], learn: 'usb-gadget' }} />
  {/if}
  {#if teacher}
    <details>
      <summary>Set up the Pi for USB and Wi-Fi (teachers)</summary>
      <ol>
        <li>Easiest: in Raspberry Pi Imager, turn on <b>USB gadget mode</b> when you write the card.</li>
        <li>Or on the Pi: <code>sudo apt install rpi-usb-gadget</code> then <code>sudo rpi-usb-gadget on</code> and restart it.</li>
        <li>Plug into the laptop. Then open a terminal and run <button class="code" onclick={() => copy(`ssh pi@${USB_PI}`)}>ssh pi@{USB_PI}</button>{copied ? ' (copied)' : ''}</li>
        <li>To set its Wi-Fi hotspot or join the school network: <button class="code" onclick={() => copy('sudo nmtui')}>sudo nmtui</button></li>
      </ol>
    </details>
  {/if}
</div>

<style>
  .pi { display: flex; flex-direction: column; gap: 10px; }
  p { margin: 0; }
  details { background: var(--well); border: 1px solid var(--line); border-radius: 12px; padding: 10px 14px; }
  summary { font-weight: 700; cursor: pointer; }
  ol { margin: 8px 0 0; padding-left: 20px; display: flex; flex-direction: column; gap: 6px; }
  code, .code { font: 600 13px var(--mono); }
  .code { padding: 2px 8px; border-radius: 6px; border: 1px solid var(--line2); background: var(--panel); }
</style>
