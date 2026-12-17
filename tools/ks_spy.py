"""Logs IOCTL_KS_PROPERTY calls (UVC controls) made by the original Insta360 app."""
import sys, time, frida
sys.stdout.reconfigure(encoding='utf-8')
LOG = sys.argv[1]
JS = r'''
const IOCTL_KS_PROPERTY = 0x2F0003;
const dio = Module.getGlobalExportByName('DeviceIoControl');
function hex(p, n) { if (p.isNull() || n <= 0) return ''; const b = new Uint8Array(p.readByteArray(Math.min(n, 300))); return Array.from(b).map(x => x.toString(16).padStart(2, '0')).join(' '); }
function guid(p) { const b = new Uint8Array(p.readByteArray(16)); const h = i => b[i].toString(16).padStart(2,'0');
  return [h(3)+h(2)+h(1)+h(0), h(5)+h(4), h(7)+h(6), h(8)+h(9), h(10)+h(11)+h(12)+h(13)+h(14)+h(15)].join('-'); }
Interceptor.attach(dio, {
  onEnter(a) {
    this.go = a[1].toUInt32() === IOCTL_KS_PROPERTY;
    if (!this.go) return;
    const inb = a[2], inl = a[3].toUInt32();
    this.out = a[4]; this.outl = a[5].toUInt32(); this.ret = a[6];
    if (inl < 24) { this.go = false; return; }
    this.g = guid(inb); this.id = inb.add(16).readU32(); this.fl = inb.add(20).readU32();
    this.node = inl >= 28 ? inb.add(24).readU32() : -1;
    if ((this.fl & 2) && !(this.fl & 0x200))   // SET (not BASICSUPPORT)
      send({k: 'SET', g: this.g, id: this.id, node: this.node, fl: this.fl, d: hex(this.out, this.outl), extra: inl > 28 ? hex(inb.add(24), inl - 24) : ''});
  },
  onLeave(r) {
    if (!this.go || !(this.fl & 1)) return;
    let n = 0; try { n = this.ret.isNull() ? 0 : this.ret.readU32(); } catch (e) {}
    send({k: 'GET', g: this.g, id: this.id, node: this.node, fl: this.fl, ok: r.toInt32(), d: hex(this.out, Math.min(n || this.outl, this.outl))});
  }
});
'''
NAMES = {'faf1672d-b71b-4793-8c91-7b1c9b7f95f8': 'XU9', 'e307e649-4618-a3ff-82fc-2d8b5f216773': 'XU10',
         'a8bd5df2-1a98-474e-8dd0-d92672d194fa': 'XU11', 'c6e13370-30ac-11d0-a18c-00a0c9118956': 'CAM',
         'c6e13360-30ac-11d0-a18c-00a0c9118956': 'PROC'}
last_get = {}
f = open(LOG, 'a', encoding='utf-8')
def on(msg, data):
    if msg['type'] != 'send':
        f.write(f'{time.strftime("%H:%M:%S")} !! {msg}\n'); f.flush(); return
    p = msg['payload']; name = NAMES.get(p['g'], p['g'])
    key = (name, p['id'], p['node'])
    if p['k'] == 'GET':
        if last_get.get(key) == p['d']:
            return          # skip repeated identical polls
        last_get[key] = p['d']
    line = f"{time.strftime('%H:%M:%S')}.{int(time.time()*1000)%1000:03d} {p['k']} {name} id={p['id']} node={p['node']} fl={p['fl']:#x} {p['d']}"
    f.write(line + '\n'); f.flush()
s = frida.attach(int(sys.argv[2]) if len(sys.argv) > 2 else 'Insta360 Link Controller.exe')
sc = s.create_script(JS); sc.on('message', on); sc.load()
f.write(time.strftime('%H:%M:%S') + ' attached\n'); f.flush()
import os
while not os.path.exists(LOG + '.stop'):
    time.sleep(0.5)
