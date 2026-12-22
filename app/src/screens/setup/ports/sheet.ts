// The printed wiring diagram: a page with a picture for each part, a table of every
// wire, and boxes to tick while soldering. It's a whole web page of its own,
// so it prints the same from the app, or saved and opened later.
import { bpsText, portName, wires, type PortRow } from './model';

const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]!);
const COLOR = { talk: '#00799a', listen: '#c2600a', power: '#c8202a', ground: '#5f7189' };

export function wiringSheet(rows: PortRow[], o: { board: string; drone: string; date: string; /** One SVG for each used port. */ pictures: string[] }): string {
  const used = rows.filter((r) => !r.usb && r.device.id !== 'none');
  const table = used
    .map((r) => {
      const ws = wires(r);
      const pin = (pad: string) => ((pad === 'TX' ? r.tx : pad === 'RX' ? r.rx : '') ? ` <small>${esc(pad === 'TX' ? r.tx : r.rx)}</small>` : '');
      return ws
        .map(
          (w, i) =>
            `<tr${i ? '' : ' class="first"'}>${i ? '' : `<td rowspan="${ws.length}"><b>${esc(portName(r))}</b><br><small>${esc(r.uart)}</small></td><td rowspan="${ws.length}"><b>${esc(r.device.short)}</b><br><small>${r.device.autoSpeed ? 'speed is automatic' : `speed ${bpsText(r.bps)}`}</small></td>`}` +
            `<td><i style="background:${COLOR[w.kind]}"></i>${esc(w.board)}${pin(w.board)}</td><td>${esc(w.device)}</td><td class="box">☐</td></tr>`,
        )
        .join('');
    })
    .join('');
  const notes = [...new Set(used.map((r) => r.device.powerNote).filter((x): x is string => !!x))];
  return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Wiring: ${esc(o.board)}</title><style>
:root{--bg:#fff;--well:#f1f5fa;--panel:#fff;--line2:#8296ad;--text:#0c1a2c;--dim:#3f5269;--faint:#5f7189;--cyan:#00799a;--orange:#c2600a;--red:#c8202a;--amber:#8a5300;--green:#17803a;--link:#1a5fc0;--ws:#8296ad}
*{box-sizing:border-box;print-color-adjust:exact;-webkit-print-color-adjust:exact}
body{font:13px/1.4 Inter,system-ui,sans-serif;color:var(--text);margin:24px auto;max-width:900px;padding:0 16px;background:#fff}
h1{font-size:22px;margin:0}p{margin:4px 0}.pics{display:grid;grid-template-columns:1fr 1fr;gap:12px 20px;margin:12px 0}svg{width:100%;height:auto;display:block}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:4px 8px;vertical-align:top}th{border-bottom:2px solid var(--text)}
tr.first td{border-top:1px solid var(--line2)}tr{break-inside:avoid}small{color:var(--dim)}td i{display:inline-block;width:18px;height:4px;border-radius:2px;margin-right:6px;vertical-align:middle}
.box{font-size:18px;line-height:1}li{margin:2px 0}@page{margin:12mm}@media print{body{margin:0;max-width:none;padding:0;font-size:11px}h1{font-size:18px}.pics{gap:6px 14px;margin:6px 0}svg{max-height:27mm}th,td{padding:2px 6px}.box{font-size:14px}}
</style></head><body>
<h1>Wiring for ${esc(o.board)}</h1><p>${esc(o.drone)} · ${esc(o.date)} · Penguin Link</p>
${o.pictures.length ? `<div class="pics">${o.pictures.join('')}</div>` : ''}
${used.length ? `<table><thead><tr><th>Port</th><th>Part</th><th>Pad on the board</th><th>Pad on the part</th><th>Done</th></tr></thead><tbody>${table}</tbody></table>` : '<p>No parts are set up on the ports yet.</p>'}
<ul><li><b>Unplug the battery and USB before touching a wire.</b></li><li>TX always goes to RX. TX means "talk" and RX means "listen".</li><li>The pictures show which pad to use, not where it is. Look for the port's name on the board or in its manual.</li><li>Check each part's manual for its voltage before connecting 5V.</li>${notes.map((n) => `<li>${esc(n)}</li>`).join('')}</ul>
</body></html>`;
}

/** Print a whole page from a hidden frame. False if this window can't print. */
export async function printPage(html: string): Promise<boolean> {
  const f = document.createElement('iframe');
  f.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0';
  f.srcdoc = html;
  const ready = new Promise((r) => (f.onload = r));
  document.body.append(f);
  await ready;
  try {
    // Some windows (the web preview) ignore print() without an error, so
    // trust only the browser's own sign that printing began.
    let began = false;
    f.contentWindow!.addEventListener('beforeprint', () => (began = true));
    f.contentWindow!.focus();
    f.contentWindow!.print();
    await new Promise((r) => setTimeout(r, 300));
    return began;
  } catch {
    return false;
  } finally {
    setTimeout(() => f.remove(), 60000);
  }
}
