// The flight area as the Fly screen and the HUD show it, kept in step with
// Core (which enforces it) and the profile (which remembers it).
import { app } from './app.svelte';
import { CORE_DEFAULT, HARD_MAX, sameBox, within } from './area';
import { core, type Box } from './core.svelte';

class Field {
  get teacher() {
    return app.view === 'teacher';
  }
  get classBox(): Box {
    return core.s?.class_box ?? app.profile?.classBox ?? CORE_DEFAULT;
  }
  get ownBox(): Box | null {
    return core.connected ? (core.s?.student_box ?? null) : (app.profile?.studentBox ?? null);
  }
  /** The box being shown and edited. */
  get area(): Box {
    if (this.teacher) return this.classBox;
    return this.ownBox ? within(this.ownBox, this.classBox) : this.classBox;
  }
  /** Drawn as the orange "limit" box. */
  get limit(): Box | null {
    return this.teacher ? null : this.classBox;
  }
  get max(): Box {
    return this.teacher ? (core.hello?.hard_max_box ?? HARD_MAX) : this.classBox;
  }
  get locked() {
    return !!core.s?.armed;
  }
  /** The profile's class area differs from what the drone uses now. */
  get classPending() {
    return core.connected && !!app.profile?.classBox && !sameBox(app.profile.classBox, core.s?.class_box);
  }

  async apply(b: Box) {
    const box = within(b, this.max);
    if (this.teacher) app.updateProfile({ classBox: box });
    else app.updateProfile({ studentBox: box });
    if (core.connected) await core.command('set_box', { scope: this.teacher ? 'class' : 'student', box });
  }
  async clearOwn() {
    app.updateProfile({ studentBox: null });
    if (core.connected) await core.command('set_box', { scope: 'student', box: null });
  }
  async pushClass() {
    const b = app.profile?.classBox;
    if (b) await core.command('set_box', { scope: 'class', box: b });
  }

  /** Right after connecting, on the ground: bring the drone in line with the profile. */
  async sync() {
    const s = core.s;
    if (!s || s.armed) return;
    if (this.classPending && !core.hello?.pin_required) await this.pushClass();
    const own = app.profile?.studentBox;
    if (own && !sameBox(own, s.student_box)) await core.command('set_box', { scope: 'student', box: own });
  }
}

export const field = new Field();
