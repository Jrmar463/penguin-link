// Which shared panels are open: Ctrl K search, app Settings and "Teach this".
// Also flash(): scroll to a row and make it glow, so a search result is easy
// to spot (like Betaflight's focusSetting).

class UiState {
  search = $state(false);
  settings = $state(false);
  /** Settings section to show when it opens: units, look, language, pin. */
  settingsAt = $state('');
  teach = $state(false);
  /** A row a page should reveal (open its group, clear its filters). Pages read it. */
  reveal = $state<{ id: string; t: number } | null>(null);

  openSettings(at = '') {
    this.settingsAt = at;
    this.settings = true;
    if (at) flash(`pref:${at}`);
  }
}

export const ui = new UiState();

/**
 * Find the element with data-search-id=id once it is on screen (pages can
 * take a moment to open), scroll it into view, focus it and make it glow.
 */
export async function flash(id: string, tries = 30): Promise<boolean> {
  if (typeof document === 'undefined') return false;
  ui.reveal = { id, t: Date.now() };
  for (let i = 0; i < tries; i++) {
    await new Promise((r) => setTimeout(r, 100));
    const el = [...document.querySelectorAll<HTMLElement>('[data-search-id]')].find((e) => e.dataset.searchId === id);
    if (!el || el.offsetParent === null) continue;
    el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    if (!el.hasAttribute('tabindex')) {
      el.setAttribute('tabindex', '-1');
      el.addEventListener('blur', () => el.removeAttribute('tabindex'), { once: true });
    }
    el.focus({ preventScroll: true });
    el.classList.remove('found');
    void el.offsetWidth;
    el.classList.add('found');
    setTimeout(() => el.classList.remove('found'), 2600);
    return true;
  }
  return false;
}
