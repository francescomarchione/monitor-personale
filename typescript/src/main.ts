// Monitor TypeScript: obiettivi e check-in serale. Login Google con Firebase Auth, dati su Firestore.

// ---------- Modello dati ----------
type FieldKind = 'sn' | 'num' | 'txt';
type View = 'oggi' | 'obiettivi' | 'campi' | 'ciao';

interface Field { id: string; nome: string; tipo: FieldKind; regola: string; ordine: number; }
interface Goal { id: string; titolo: string; orizzonte: string; scadenza: string; progresso: number; nota: string; }
interface Day { data: string; valori: Record<string, string>; note: string; salvato: string; }
interface Settings { cmd?: string; nome?: string; intro?: string; }

const VIEWS: readonly View[] = ['oggi', 'obiettivi', 'campi', 'ciao'];
const KIND: Record<FieldKind, string> = { sn: 'sì/no', num: 'numero', txt: 'testo' };
const TEMPLATE: ReadonlyArray<[string, FieldKind, string]> = [
  ['Sonno', 'sn', 'sì con 7 ore o più'],
  ['Allenamento', 'sn', 'solo pesi o corsa a casa, il calcio non conta'],
  ['Programmazione', 'sn', 'il corso non conta'],
  ['Sgarro', 'sn', 'no se non dico altro'],
  ['Giocato', 'sn', 'no se non dico altro'],
  ['Lavaggio denti mattina', 'sn', ''],
  ['Lavaggio denti sera', 'sn', 'se non è ancora fatto, chiedimi conferma dopo'],
  ['Spese', 'txt', 'importo e cosa'],
  ['Entrate', 'txt', 'importo e da dove'],
];

// ---------- Utilità ----------
function $<T extends HTMLElement = HTMLElement>(sel: string): T {
  const el = document.querySelector<T>(sel);
  if (!el) throw new Error('Elemento mancante: ' + sel);
  return el;
}
const val = (sel: string): string => $<HTMLInputElement>(sel).value;
const setVal = (sel: string, v: string | number): void => { $<HTMLInputElement>(sel).value = String(v); };

const esc = (s: unknown): string =>
  String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c] as string));
const ymd = (d: Date): string =>
  d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
const today = (): string => ymd(new Date());
const addDays = (s: string, n: number): string => { const [y, m, d] = s.split('-').map(Number); return ymd(new Date(y, m - 1, d + n)); };
const uid = (): string => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);

let toastTimer: number | undefined;
function toast(t: string): void {
  const e = $('#toast');
  e.textContent = t;
  e.classList.add('on');
  clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => e.classList.remove('on'), 1800);
}

// ---------- Stato ----------
let db: Db | null = null;
let base = '';
let fields: Field[] = [];
let goals: Goal[] = [];
let settings: Settings = {};
const days: Record<string, Day> = {};
let editGoal: string | null = null;
let editField: string | null = null;
let dayVals: Record<string, string> = {};

const path = {
  campi: () => base + '/lists/campi',
  obiettivi: () => base + '/lists/obiettivi',
  giorni: () => base + '/lists/giorni',
  impostazioni: () => base + '/impostazioni',
};
function requireDb(): Db { if (!db) throw new Error('Database non pronto'); return db; }

setVal('#day', today());
$('#day').addEventListener('change', () => { if (db) void loadDay(); });

// ---------- Navigazione ----------
function show(): void {
  const v = (location.hash || '#oggi').slice(1);
  const ok: View = (VIEWS as readonly string[]).includes(v) ? (v as View) : 'oggi';
  document.querySelectorAll<HTMLElement>('.view').forEach(e => e.classList.toggle('on', e.id === 'v-' + ok && !!db));
  document.querySelectorAll<HTMLAnchorElement>('#nav a').forEach(a => a.classList.toggle('on', a.dataset.v === ok));
}
addEventListener('hashchange', show);
show();

// ---------- Rendering ----------
function renderFields(): void {
  $('#fieldList').innerHTML = fields.length
    ? fields.map((f, i) => `<div class="row"><div><b>${i + 1}. ${esc(f.nome)}</b><small>${esc(KIND[f.tipo] || '')}${f.regola ? ' · ' + esc(f.regola) : ''}</small></div>
  <div class="yn"><button class="ghost" data-up="${esc(f.id)}" ${i ? '' : 'disabled'} aria-label="Sposta su">↑</button><button data-ef="${esc(f.id)}">Modifica</button><button class="ghost" data-df="${esc(f.id)}">Elimina</button></div></div>`).join('')
    : '<p class="msg">Nessun campo ancora. Aggiungine uno qui sotto o parti da un modello.</p>';
  $('#tplBox').innerHTML = fields.length ? '' : '<button id="useTpl">Usa il modello del monitoraggio serale</button>';
  renderDay();
  renderCiao();
}

function renderGoals(): void {
  const list = [...goals].sort((a, b) => (a.scadenza || '9').localeCompare(b.scadenza || '9'));
  $('#goalList').innerHTML = list.length
    ? list.map(g => {
        const p = Math.max(0, Math.min(100, Number(g.progresso) || 0));
        return `<div class="goal"><div class="top"><b style="font-size:18px">${esc(g.titolo)}</b><span class="tag">${esc(g.orizzonte)}${g.scadenza ? ' · entro ' + esc(g.scadenza.split('-').reverse().join('/')) : ''}</span></div>
  ${g.nota ? `<small class="note">${esc(g.nota)}</small>` : ''}<div class="bar"><span style="width:${p}%"></span></div>
  <div class="yn"><small class="note" style="flex:1;align-self:center">${p}% fatto</small><button data-eg="${esc(g.id)}">Aggiorna</button><button class="ghost" data-dg="${esc(g.id)}">Elimina</button></div></div>`;
      }).join('')
    : '<p class="msg">Nessun obiettivo. Scrivi il primo qui sotto: piccolo e con una data.</p>';
  renderCiao();
}

function renderDay(): void {
  const d = val('#day') || today();
  $('#dayList').innerHTML = fields.length
    ? fields.map(f => {
        const v = dayVals[f.id] ?? '';
        const ctl = f.tipo === 'sn'
          ? `<div class="yn"><button data-sn="${esc(f.id)}" data-val="sì" class="${v === 'sì' ? 'sel' : ''}">Sì</button><button data-sn="${esc(f.id)}" data-val="no" class="${v === 'no' ? 'seln' : ''}">No</button></div>`
          : `<input data-in="${esc(f.id)}" type="${f.tipo === 'num' ? 'number' : 'text'}" value="${esc(v)}" aria-label="${esc(f.nome)}" style="width:200px">`;
        const dots = f.tipo === 'sn'
          ? '<div class="dots" title="Ultimi 7 giorni">' + [6, 5, 4, 3, 2, 1, 0].map(n => {
              const x = days[addDays(d, -n)]?.valori?.[f.id];
              return `<i class="${x === 'sì' ? 'y' : x === 'no' ? 'n' : ''}"></i>`;
            }).join('') + '</div>'
          : '';
        return `<div class="row"><div><b>${esc(f.nome)}</b>${f.regola ? `<small>${esc(f.regola)}</small>` : ''}${dots}</div>${ctl}</div>`;
      }).join('')
    : '<p class="msg">Prima imposta i tuoi campi nella scheda <a href="#campi">Campi</a>.</p>';
}

function ciaoText(): string {
  const intro = settings.intro || 'Stasera dimmi:';
  const lines = fields.map((f, i) => `${i + 1}. ${f.nome}${f.regola ? ' (' + f.regola + ')' : ''}`);
  const head = settings.nome ? settings.nome + ', ' + intro.charAt(0).toLowerCase() + intro.slice(1) : intro;
  return head + '\n' + (lines.join('\n') || '(nessun campo)');
}
function renderCiao(): void { $('#ciaoOut').textContent = ciaoText(); }

function skillText(): string {
  const cmd = (settings.cmd || 'ciao').replace(/[^a-z0-9-]/gi, '').toLowerCase() || 'ciao';
  const g = goals.length
    ? '\n\nObiettivi di riferimento:\n' + goals.map(x => '- ' + x.titolo + (x.scadenza ? ' (entro ' + x.scadenza + ')' : '')).join('\n')
    : '';
  return `---\nname: ${cmd}\ndescription: Usa quando scrivo /${cmd}: rispondi solo con l'elenco dei campi da dire nel check-in serale.\n---\n\nQuando scrivo /${cmd}, rispondi solo con questo testo, senza aggiungere altro:\n\n${ciaoText()}${g}\n`;
}

function hello(): void {
  $('#hello').textContent = settings.nome
    ? `Ciao ${settings.nome}: i tuoi obiettivi e il tuo check-in serale.`
    : 'I tuoi obiettivi e il tuo check-in serale, con il tuo account.';
}

// ---------- Azioni ----------
async function copy(t: string): Promise<void> {
  try { await navigator.clipboard.writeText(t); toast('Copiato'); }
  catch { toast('Copia non riuscita: seleziona il testo a mano'); }
}

async function loadDay(): Promise<void> {
  const d = val('#day') || today();
  const store = requireDb();
  try {
    const s = await store.doc<Day>(path.giorni() + '/' + d).get();
    const x: Partial<Day> = s.exists ? s.data() : {};
    dayVals = { ...(x.valori || {}) };
    setVal('#dayNote', x.note || '');
  } catch { dayVals = {}; }
  try {
    const q = await store.collection<Day>(path.giorni()).where('data', '>=', addDays(d, -6)).where('data', '<=', d).get();
    q.docs.forEach(s => { days[s.data().data] = s.data(); });
  } catch { /* storico non disponibile */ }
  renderDay();
}

/** Primo clic su Elimina chiede conferma, il secondo elimina. */
function confirmed(b: HTMLButtonElement): boolean {
  if (b.dataset.c === '1') return true;
  b.dataset.c = '1';
  b.textContent = 'Conferma';
  return false;
}

function resetGoal(): void {
  editGoal = null;
  ['#gT', '#gD', '#gN'].forEach(s => setVal(s, ''));
  setVal('#gP', 0);
  $('#goalFormT').textContent = 'Nuovo obiettivo';
  $('#cancelGoal').hidden = true;
}
function resetField(): void {
  editField = null;
  ['#fN', '#fR'].forEach(s => setVal(s, ''));
  setVal('#fK', 'sn');
  $('#fieldFormT').textContent = 'Nuovo campo';
  $('#cancelField').hidden = true;
}

document.addEventListener('click', async (e: MouseEvent) => {
  const b = (e.target as Element | null)?.closest<HTMLButtonElement>('button');
  if (!b) return;
  if (b.id === 'loginBtn') { void login(b); return; }
  if (!db) return;
  const store = db;
  if (b.id === 'logoutBtn') { await firebase.auth().signOut(); location.reload(); return; }
  if (b.id === 'exportBtn') { void exportJson(store); return; }
  const ds = b.dataset;

  if (ds.sn) { const id = ds.sn; dayVals[id] = dayVals[id] === ds.val ? '' : (ds.val ?? ''); renderDay(); return; }

  if (b.id === 'saveDay') {
    document.querySelectorAll<HTMLInputElement>('[data-in]').forEach(i => { if (i.dataset.in) dayVals[i.dataset.in] = i.value; });
    const d = val('#day') || today();
    const doc: Day = { data: d, valori: dayVals, note: val('#dayNote'), salvato: new Date().toISOString() };
    try { await store.doc<Day>(path.giorni() + '/' + d).set(doc); days[d] = doc; renderDay(); toast('Giornata salvata'); }
    catch { toast('Salvataggio non riuscito'); }
    return;
  }

  if (b.id === 'saveGoal') {
    const t = val('#gT').trim();
    if (!t) { toast("Scrivi l'obiettivo"); return; }
    const id = editGoal || uid();
    const g: Goal = { id, titolo: t, orizzonte: val('#gK'), scadenza: val('#gD'), progresso: Number(val('#gP')) || 0, nota: val('#gN').trim() };
    try { await store.collection<Goal>(path.obiettivi()).doc(id).set(g); resetGoal(); toast('Obiettivo salvato'); }
    catch { toast('Salvataggio non riuscito'); }
    return;
  }
  if (b.id === 'cancelGoal') { resetGoal(); return; }
  if (ds.eg) {
    const g = goals.find(x => x.id === ds.eg);
    if (!g) return;
    editGoal = g.id;
    setVal('#gT', g.titolo); setVal('#gK', g.orizzonte); setVal('#gD', g.scadenza || ''); setVal('#gP', g.progresso); setVal('#gN', g.nota || '');
    $('#goalFormT').textContent = 'Aggiorna obiettivo';
    $('#cancelGoal').hidden = false;
    $('#gP').focus();
    return;
  }
  if (ds.dg) {
    if (!confirmed(b)) return;
    try { await store.collection<Goal>(path.obiettivi()).doc(ds.dg).delete(); } catch { toast('Non eliminato'); }
    return;
  }

  if (b.id === 'saveField') {
    const n = val('#fN').trim();
    if (!n) { toast('Dai un nome al campo'); return; }
    const old = fields.find(x => x.id === editField);
    const id = editField || uid();
    const ordine = old ? old.ordine : (fields.length ? Math.max(...fields.map(x => x.ordine || 0)) + 1 : 1);
    const f: Field = { id, nome: n, tipo: val('#fK') as FieldKind, regola: val('#fR').trim(), ordine };
    try { await store.collection<Field>(path.campi()).doc(id).set(f); resetField(); toast('Campo salvato'); }
    catch { toast('Salvataggio non riuscito'); }
    return;
  }
  if (b.id === 'cancelField') { resetField(); return; }
  if (ds.ef) {
    const f = fields.find(x => x.id === ds.ef);
    if (!f) return;
    editField = f.id;
    setVal('#fN', f.nome); setVal('#fK', f.tipo); setVal('#fR', f.regola || '');
    $('#fieldFormT').textContent = 'Modifica campo';
    $('#cancelField').hidden = false;
    $('#fN').focus();
    return;
  }
  if (ds.df) {
    if (!confirmed(b)) return;
    try { await store.collection<Field>(path.campi()).doc(ds.df).delete(); } catch { toast('Non eliminato'); }
    return;
  }
  if (ds.up) {
    const i = fields.findIndex(x => x.id === ds.up);
    if (i < 1) return;
    const a = fields[i], c = fields[i - 1];
    const col = store.collection<Field>(path.campi());
    try { await col.doc(a.id).update({ ordine: c.ordine }); await col.doc(c.id).update({ ordine: a.ordine }); }
    catch { toast('Non spostato'); }
    return;
  }
  if (b.id === 'useTpl') {
    b.disabled = true;
    try {
      const col = store.collection<Field>(path.campi());
      for (let i = 0; i < TEMPLATE.length; i++) {
        const [nome, tipo, regola] = TEMPLATE[i];
        const id = uid();
        await col.doc(id).set({ id, nome, tipo, regola, ordine: i + 1 });
      }
      toast('Modello caricato');
    } catch { toast('Non riuscito'); b.disabled = false; }
    return;
  }

  if (b.id === 'saveSet') {
    const s: Settings = { cmd: val('#sCmd').trim() || 'ciao', nome: val('#sName').trim(), intro: val('#sIntro').trim() };
    try { await store.doc<Settings>(path.impostazioni()).set(s); settings = s; renderCiao(); hello(); toast('Impostazioni salvate'); }
    catch { toast('Salvataggio non riuscito'); }
    return;
  }
  if (b.id === 'copyCiao') { void copy(ciaoText()); return; }
  if (b.id === 'copySkill') { void copy(skillText()); return; }
});

// ---------- Accesso ----------
async function login(b: HTMLButtonElement): Promise<void> {
  const provider = new firebase.auth.GoogleAuthProvider();
  b.disabled = true;
  try { await firebase.auth().signInWithPopup(provider); }
  catch (err) {
    const code = (err as FirebaseAuthError)?.code;
    if (code === 'auth/popup-blocked' || code === 'auth/operation-not-supported-in-this-environment') await firebase.auth().signInWithRedirect(provider);
    else if (code !== 'auth/popup-closed-by-user' && code !== 'auth/cancelled-popup-request') toast('Accesso non riuscito');
  } finally { b.disabled = false; }
}

async function exportJson(store: Db): Promise<void> {
  try {
    const all = await store.collection<Day>(path.giorni()).get();
    const out = { impostazioni: settings, campi: fields, obiettivi: goals, giorni: all.docs.map(x => x.data()) };
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([JSON.stringify(out, null, 2)], { type: 'application/json' }));
    a.download = 'monitor-' + today() + '.json';
    a.click();
    toast('Esportato');
  } catch { toast('Esportazione non riuscita'); }
}

function setAuthState(state: 'loading' | 'out' | 'in'): void {
  document.body.dataset.auth = state;
  $('#login').hidden = state !== 'out';
  $('#status').hidden = state !== 'loading';
}

// ---------- Avvio ----------
(() => {
  const config = window.FIREBASE_CONFIG;
  if (!config || !config.apiKey) { $('#status').textContent = 'Manca la configurazione Firebase: compila firebase-config.js.'; return; }
  firebase.initializeApp(config);
  setAuthState('loading');
  firebase.auth().onAuthStateChanged(async user => {
    if (!user) { db = null; setAuthState('out'); show(); return; }
    setAuthState('in');
    base = 'data/users/' + user.uid;
    const d = firebase.firestore();
    db = d;
    $('#who').textContent = user.displayName || user.email || '';
    show();
    d.collection<Field>(path.campi()).orderBy('ordine').onSnapshot(s => { fields = s.docs.map(x => x.data()); renderFields(); }, () => toast('Errore nel leggere i campi'));
    d.collection<Goal>(path.obiettivi()).onSnapshot(s => { goals = s.docs.map(x => x.data()); renderGoals(); }, () => toast('Errore nel leggere gli obiettivi'));
    try { const s = await d.doc<Settings>(path.impostazioni()).get(); settings = s.exists ? { ...s.data() } : {}; } catch { settings = {}; }
    setVal('#sCmd', settings.cmd || ''); setVal('#sName', settings.nome || ''); setVal('#sIntro', settings.intro || '');
    hello();
    renderCiao();
    void loadDay();
  });
})();
