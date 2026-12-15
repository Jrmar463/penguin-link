import { describe, expect, it } from 'vitest';
import { isTool, neighbour, restorePage, SETUP_PAGES, SETUP_TOOLS, setupPage } from './pages';

describe('setup pages', () => {
  it('lists the six pages in setup order', () => {
    expect(SETUP_PAGES.map((p) => p.label)).toEqual(['Ports', 'Controller', 'Sensors', 'Safety', 'Motors', 'Summary']);
  });
  it('every page says what it is for and what is coming', () => {
    for (const p of SETUP_PAGES) {
      expect(p.about.length).toBeGreaterThan(20);
      expect(p.coming.length).toBeGreaterThan(0);
      expect(p.segment).toMatch(/^S\d$/);
    }
  });
  it('steps forward and back, stopping at the ends', () => {
    expect(neighbour('ports', 1)?.id).toBe('controller');
    expect(neighbour('controller', -1)?.id).toBe('ports');
    expect(neighbour('ports', -1)).toBeNull();
    expect(neighbour('summary', 1)).toBeNull();
  });
  it('reopens the remembered page, or the first one', () => {
    expect(restorePage('motors')).toBe('motors');
    expect(restorePage('nope')).toBe('ports');
    expect(restorePage(null)).toBe('ports');
    expect(setupPage('safety').label).toBe('Safety');
  });
  it('lists the settings tools apart from the steps', () => {
    expect(SETUP_TOOLS.map((t) => t.id)).toEqual(['history', 'params']);
    expect(isTool('history')).toBe(true);
    expect(isTool('ports')).toBe(false);
    expect(restorePage('params')).toBe('params');
  });
});
