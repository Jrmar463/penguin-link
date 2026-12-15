// Which Setup page is open. Remembered between visits and app restarts.
import { restorePage, type SetupPageId } from './pages';

const KEY = 'penguin-link.setup.page';

function load(): string | null {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

class SetupState {
  page = $state<SetupPageId>(restorePage(load()));

  open(id: SetupPageId) {
    this.page = id;
    try {
      localStorage.setItem(KEY, id);
    } catch {
      /* private mode: just don't remember */
    }
  }
}

export const setup = new SetupState();
