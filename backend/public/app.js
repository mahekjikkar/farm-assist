// Farm Assist page. Two ways in: ask a question, or check every scheme for
// the saved profile. Follow-up questions are answered right where they appear.
(function () {
  const DISTRICTS = [
    ['Ahilyanagar', 'अहिल्यानगर'], ['Akola', 'अकोला'], ['Amravati', 'अमरावती'], ['Beed', 'बीड'],
    ['Bhandara', 'भंडारा'], ['Buldhana', 'बुलढाणा'], ['Chandrapur', 'चंद्रपूर'],
    ['Chhatrapati Sambhajinagar', 'छत्रपती संभाजीनगर'], ['Dharashiv', 'धाराशिव'], ['Dhule', 'धुळे'],
    ['Gadchiroli', 'गडचिरोली'], ['Gondia', 'गोंदिया'], ['Hingoli', 'हिंगोली'], ['Jalgaon', 'जळगाव'],
    ['Jalna', 'जालना'], ['Kolhapur', 'कोल्हापूर'], ['Latur', 'लातूर'], ['Mumbai City', 'मुंबई शहर'],
    ['Mumbai Suburban', 'मुंबई उपनगर'], ['Nagpur', 'नागपूर'], ['Nanded', 'नांदेड'], ['Nandurbar', 'नंदुरबार'],
    ['Nashik', 'नाशिक'], ['Palghar', 'पालघर'], ['Parbhani', 'परभणी'], ['Pune', 'पुणे'], ['Raigad', 'रायगड'],
    ['Ratnagiri', 'रत्नागिरी'], ['Sangli', 'सांगली'], ['Satara', 'सातारा'], ['Sindhudurg', 'सिंधुदुर्ग'],
    ['Solapur', 'सोलापूर'], ['Thane', 'ठाणे'], ['Wardha', 'वर्धा'], ['Washim', 'वाशिम'], ['Yavatmal', 'यवतमाळ'],
  ];
  const CATEGORIES = [
    ['general', 'खुला'], ['obc', 'इतर मागास वर्ग (OBC)'], ['sc', 'अनुसूचित जाती (SC)'],
    ['st', 'अनुसूचित जमाती (ST)'], ['neo_buddhist', 'नवबौद्ध'], ['vjnt', 'विमुक्त / भटक्या जमाती'],
    ['sbc', 'विशेष मागास प्रवर्ग'], ['other', 'इतर'],
  ];
  const YES_NO = [['true', 'हो'], ['false', 'नाही']];
  // How each missing fact is asked: its form field and the control to show.
  const FIELDS = {
    land_ha: { name: 'land', kind: 'land', short: 'जमीन' },
    category: { name: 'category', kind: 'choice', options: CATEGORIES, short: 'प्रवर्ग' },
    age: { name: 'age', kind: 'number', unit: 'वर्षे', short: 'वय' },
    district: { name: 'district', kind: 'select', options: DISTRICTS, short: 'जिल्हा' },
    income_tax_payer: { name: 'incomeTaxPayer', kind: 'choice', options: YES_NO, short: 'आयकर' },
    govt_employee: { name: 'govtEmployee', kind: 'choice', options: YES_NO, short: 'सरकारी नोकरी' },
    has_water_source: { name: 'hasWaterSource', kind: 'choice', options: YES_NO, short: 'पाण्याचा स्रोत' },
    pump_hp: { name: 'pumpHp', kind: 'number', unit: 'HP', short: 'पंपाची क्षमता (HP)' },
  };
  const VERDICT = {
    eligible: ['पात्र दिसता', 'M5 13l4.5 4.5L19 7'],
    not_eligible: ['पात्र नाही', 'M6 6l12 12M18 6L6 18'],
    unknown: ['माहिती हवी', 'M9 9a3 3 0 1 1 4.5 2.6c-1 .6-1.5 1.2-1.5 2.4M12 18v.01'],
    unchecked: ['तपासलेले नाही', 'M6 12h12'],
  };
  const ACRES_PER_HA = 2.471;
  const STORE_KEY = 'farm-assist-profile';
  const $ = (id) => document.getElementById(id);
  const form = $('profile');
  const f = form.elements;
  const output = $('output');
  const count = (n) => n.toLocaleString('mr-IN');
  let current = { question: '', skipped: [] };
  let spoken = '';

  for (const [value, label] of DISTRICTS) f.district.add(new Option(label, value));
  for (const [value, label] of CATEGORIES) f.category.add(new Option(label, value));

  function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
      else if (v !== false && v !== null && v !== undefined) node.setAttribute(k, v === true ? '' : v);
    }
    node.append(...children.filter((c) => c !== null && c !== undefined && c !== ''));
    return node;
  }
  function icon(path) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    p.setAttribute('d', path);
    svg.append(p);
    return svg;
  }
  function safeUrl(url) {
    try { const u = new URL(url); return /^https?:$/.test(u.protocol) ? u.href : null; } catch (e) { return null; }
  }

  /* ---------- profile ---------- */
  // Browser storage can be blocked (private mode, some webviews): always guarded.
  function saveProfile() {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(Object.fromEntries(new FormData(form)))); } catch (e) { /* optional */ }
    showProfileSummary();
  }
  function restoreProfile() {
    try {
      const saved = JSON.parse(localStorage.getItem(STORE_KEY) || '{}');
      for (const [name, value] of Object.entries(saved)) if (f[name]) f[name].value = value;
    } catch (e) { /* optional */ }
    showProfileSummary();
  }
  function showProfileSummary() {
    const text = (select) => (select.value ? select.selectedOptions[0].textContent : '');
    const parts = [text(f.district), f.land.value && `${f.land.value} ${text(f.landUnit)}`, text(f.category),
      f.age.value && `वय ${f.age.value}`].filter(Boolean);
    $('profile-summary').textContent = parts.length ? parts.join(', ') : 'अजून भरलेली नाही';
  }
  function readProfile() {
    const p = {};
    if (f.district.value) p.district = f.district.value;
    if (f.land.value !== '') {
      const n = Number(f.land.value);
      const ha = { ha: n, acre: n / ACRES_PER_HA, guntha: n / 40 / ACRES_PER_HA }[f.landUnit.value];
      p.landHa = Math.round(ha * 1000) / 1000;
    }
    if (f.category.value) p.category = f.category.value;
    if (f.age.value !== '') p.age = Math.round(Number(f.age.value));
    if (f.pumpHp.value !== '') p.pumpHp = Number(f.pumpHp.value);
    for (const name of ['hasWaterSource', 'incomeTaxPayer', 'govtEmployee']) if (f[name].value) p[name] = f[name].value === 'true';
    return p;
  }

  /* ---------- results ---------- */
  function schemeRow(s, open) {
    const e = s.eligibility;
    const status = e ? e.status : 'unchecked';
    const [word, path] = VERDICT[status];
    // Nothing left to ask, only something to confirm at the office.
    const label = status === 'unknown' && !e.missing_fields.length ? 'खात्री करा' : word;
    const entry = el('div', { class: 'entry' }, el('h3', {}, s.name_mr));
    if (status === 'not_eligible') entry.append(el('p', { class: 'why' }, e.reasons_mr.join('. ')));
    else entry.append(el('p', {}, s.summary_mr));
    if (status === 'unknown') {
      const missing = e.missing_fields.map((x) => FIELDS[x] && FIELDS[x].short).filter(Boolean);
      const notes = (e.notes_mr || []).slice();
      if (missing.length) notes.unshift(`पात्रता ठरवण्यासाठी हवे: ${missing.join(', ')}`);
      if (notes.length) entry.append(el('p', { class: 'why' }, notes.join('. ')));
    }
    const more = el('details', { class: 'more', open }, el('summary', {}, 'लाभ, कागदपत्रे आणि अर्ज'),
      el('h4', {}, 'काय मिळेल'), el('p', {}, s.benefits_mr));
    if (s.eligibility_mr) more.append(el('h4', {}, 'कोण पात्र आहे'), el('p', {}, s.eligibility_mr));
    if (s.documents_mr && s.documents_mr.length) {
      more.append(el('h4', {}, 'कागदपत्रे'), el('ul', {}, ...s.documents_mr.map((d) => el('li', {}, d))));
    }
    more.append(el('h4', {}, 'अर्ज कसा करायचा'), el('p', {}, s.how_to_apply_mr));
    const apply = safeUrl(s.apply_url);
    if (apply) more.append(el('a', { class: 'go', href: apply, target: '_blank', rel: 'noopener' }, 'अधिकृत संकेतस्थळ उघडा'));
    const links = (s.sources || []).filter((x) => safeUrl(x.url));
    if (links.length) {
      more.append(el('p', { class: 'sources' }, `माहितीचा स्रोत (तपासले: ${s.verified_on}): `,
        ...links.flatMap((x, i) => [i ? ', ' : '', el('a', { href: safeUrl(x.url), target: '_blank', rel: 'noopener' }, x.title)])));
    }
    entry.append(more);
    return el('li', { class: `scheme ${status}` }, el('div', { class: 'verdict' }, icon(path), label), entry);
  }
  function register(title, schemes, openFirst) {
    if (!schemes || !schemes.length) return [];
    return [el('h2', { class: 'group' }, title),
      el('ul', { class: 'register' }, ...schemes.map((s, i) => schemeRow(s, openFirst && i === 0 && schemes.length === 1)))];
  }

  function followUp(body) {
    const field = FIELDS[body.follow_up_field];
    const answer = (values) => {
      for (const [name, value] of Object.entries(values)) f[name].value = value;
      saveProfile();
      ask();
    };
    const box = el('div', { class: 'answers' });
    if (field.kind === 'choice') {
      box.append(...field.options.map(([v, label]) => el('button', { type: 'button', onclick: () => answer({ [field.name]: v }) }, label)));
    } else {
      const input = field.kind === 'select'
        ? el('select', { 'aria-label': field.short }, ...field.options.map(([v, l]) => el('option', { value: v }, l)))
        : el('input', { type: 'number', min: 0, step: field.kind === 'land' ? '0.01' : '0.5', inputmode: 'decimal', 'aria-label': field.short });
      const unit = field.kind === 'land'
        ? el('select', { 'aria-label': 'एकक' }, ...[...f.landUnit.options].map((o) => el('option', { value: o.value, selected: o.selected }, o.textContent)))
        : null;
      const submit = () => {
        if (input.value === '') { input.focus(); return; }
        answer(unit ? { [field.name]: input.value, landUnit: unit.value } : { [field.name]: input.value });
      };
      input.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') submit(); });
      box.append(input, unit || '', el('button', { type: 'button', class: 'button', onclick: submit }, 'पुढे'));
    }
    box.append(el('button', {
      type: 'button', class: 'text-button', onclick: () => { current.skipped.push(body.follow_up_field); ask(); },
    }, 'माहीत नाही'));
    return el('div', { class: 'follow' }, el('h2', {}, body.question_mr),
      el('p', {}, 'यावरून तुम्ही पात्र आहात का ते ठरते.'), box);
  }

  function tools(logId) {
    const bar = el('div', { class: 'tools' });
    const voice = marathiVoice();
    if (voice) {
      bar.append(el('button', { type: 'button', onclick: (ev) => readAloud(ev.currentTarget, voice) }, 'उत्तर ऐका'));
    }
    if (logId) {
      const question = el('span', {}, 'हे उत्तर उपयोगी होते का?');
      const send = (helpful) => {
        fetch('/api/feedback', {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ queryLogId: logId, helpful }),
        }).then((r) => { question.textContent = r.ok ? 'धन्यवाद, नोंद झाली.' : 'नोंद झाली नाही.'; })
          .catch(() => { question.textContent = 'नोंद झाली नाही.'; });
        yes.remove(); no.remove();
      };
      const yes = el('button', { type: 'button', onclick: () => send(true) }, 'हो');
      const no = el('button', { type: 'button', onclick: () => send(false) }, 'नाही');
      bar.append(question, yes, no);
    }
    return bar.childNodes.length ? bar : null;
  }

  function show(headline, ...nodes) {
    stopReading();
    $('welcome').hidden = true;
    document.querySelector('.layout').classList.add('has-output');
    output.hidden = false;
    output.replaceChildren(...[current.question && el('p', { class: 'asked' }, `तुमचा प्रश्न: ${current.question}`),
      headline && el('h2', { class: 'headline' }, headline), ...nodes].filter(Boolean));
    $('result').focus({ preventScroll: true });
    $('result').scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  }

  function renderAnswer(body) {
    const schemes = body.schemes || [];
    const ruledOut = body.not_eligible || [];
    const by = (status) => schemes.filter((s) => s.eligibility && s.eligibility.status === status);
    spoken = [body.answer_mr || body.message_mr].join(' ');
    if (body.outcome === 'follow_up') {
      show(null, followUp(body), ...register('यासाठी तपासत आहोत', schemes), ...register('या योजनेसाठी पात्र नाही', ruledOut));
      const first = output.querySelector('.answers button, .answers input, .answers select');
      if (first) first.focus({ preventScroll: true });
    } else if (body.outcome === 'no_match') {
      show('या प्रश्नाशी जुळणारी योजना सापडली नाही', el('p', { class: 'lede' },
        'आमच्याकडे फक्त शेतीच्या सरकारी योजनांची माहिती आहे. वेगळ्या शब्दांत विचारा, किंवा किसान कॉल सेंटरला मोफत फोन करा: ',
        el('a', { href: 'tel:18001801551' }, '१८००-१८०-१५५१')), tools(body.query_log_id));
    } else if (body.outcome === 'fallback') {
      show(schemes.length ? 'मिळत्याजुळत्या योजना' : 'योजना सापडली नाही', el('p', { class: 'notice' }, body.message_mr),
        ...register('शब्दांवरून सापडलेल्या योजना', schemes));
    } else {
      const ok = by('eligible').length;
      const maybe = by('unknown').length;
      const refused = ruledOut.some((s) => s.scheme_id === body.top_scheme_id);
      const headline = refused || (!ok && !maybe) ? 'या योजनेसाठी तुम्ही पात्र दिसत नाही'
        : ok ? `${count(ok)} ${ok === 1 ? 'योजनेसाठी' : 'योजनांसाठी'} तुम्ही पात्र दिसता` : 'पात्रता निश्चित करण्यासाठी थोडी माहिती हवी';
      show(headline, ...(refused ? register('पात्र नाही', ruledOut) : []),
        body.generated_by === 'llm' && body.answer_mr ? el('p', { class: 'lede' }, body.answer_mr) : null,
        ...register(refused ? 'या योजना पाहा' : 'तुमच्यासाठी', by('eligible'), !refused),
        ...register(refused ? 'यासाठी आणखी माहिती हवी' : 'आणखी माहिती किंवा खात्री हवी', by('unknown'), !ok && !refused),
        ...(refused ? [] : register('पात्र नाही', ruledOut)), tools(body.query_log_id));
    }
  }

  function renderCheck(body) {
    current = { question: '', skipped: [] };
    const n = body.eligible.length;
    const headline = n ? `${count(n)} योजनांसाठी तुम्ही पात्र दिसता` : 'अजून एकही योजना निश्चित झाली नाही';
    spoken = `${headline}. ${body.eligible.map((s) => s.name_mr).join(', ')}`;
    show(headline, ...register('तुमच्यासाठी', body.eligible),
      ...register('थोडी माहिती किंवा खात्री हवी', body.unknown), ...register('पात्र नाही', body.not_eligible), tools(null));
  }

  /* ---------- requests ---------- */
  async function post(path, payload) {
    const response = await fetch(path, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
    });
    if (!response.ok) throw new Error(String(response.status));
    return response.json();
  }
  async function busy(button, label, work) {
    const before = button.textContent;
    button.disabled = true;
    button.textContent = label;
    try { await work(); } catch (err) {
      show('उत्तर मिळाले नाही', el('p', { class: 'lede' }, 'इंटरनेट सुरू आहे का ते पहा आणि पुन्हा प्रयत्न करा.'));
    } finally { button.disabled = false; button.textContent = before; }
  }
  function ask() {
    return busy($('submit'), 'शोधत आहे…', async () => {
      const payload = { question: current.question, profile: readProfile() };
      if (current.skipped.length) payload.skipFields = current.skipped;
      renderAnswer(await post('/api/ask', payload));
    });
  }
  function askNew(question) {
    if (question.length < 2) {
      $('ask-status').textContent = 'आधी प्रश्न लिहा किंवा बोला.';
      $('question').focus();
      return;
    }
    $('ask-status').textContent = '';
    current = { question, skipped: [] };
    ask();
  }

  $('ask').addEventListener('submit', (ev) => { ev.preventDefault(); askNew($('question').value.trim()); });
  $('question').addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter' && !ev.shiftKey && !ev.isComposing) { ev.preventDefault(); askNew(ev.target.value.trim()); }
  });
  document.querySelectorAll('.examples button').forEach((b) => b.addEventListener('click', () => {
    $('question').value = b.textContent;
    askNew(b.textContent);
  }));
  form.addEventListener('change', saveProfile);
  form.addEventListener('submit', (ev) => {
    ev.preventDefault();
    if (!form.reportValidity()) return;
    saveProfile();
    busy(form.querySelector('.button'), 'तपासत आहे…', async () => renderCheck(await post('/api/schemes/check', { profile: readProfile() })));
  });
  $('clear').addEventListener('click', () => {
    form.reset();
    try { localStorage.removeItem(STORE_KEY); } catch (e) { /* optional */ }
    showProfileSummary();
  });

  /* ---------- voice ---------- */
  // Speech recognition is the browser's own service; Chrome sends the audio to
  // Google. The page says so, and hides the button where it is not supported.
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (Recognition) {
    const mic = $('mic');
    const rec = new Recognition();
    rec.lang = 'mr-IN';
    rec.interimResults = true;
    let listening = false;
    let heard = '';
    let failed = false;
    mic.hidden = false;
    const setListening = (on) => {
      listening = on;
      mic.setAttribute('aria-pressed', String(on));
      $('mic-label').textContent = on ? 'थांबा' : 'बोला';
    };
    mic.addEventListener('click', () => {
      if (listening) { rec.stop(); return; }
      stopReading();
      heard = ''; failed = false;
      try { rec.start(); } catch (e) { return; }
      setListening(true);
      $('ask-status').textContent = 'ऐकत आहे… मराठीत बोला. (आवाज ओळखण्यासाठी तुमच्या ब्राउझरची सेवा वापरली जाते.)';
    });
    rec.addEventListener('result', (ev) => {
      heard = [...ev.results].map((r) => r[0].transcript).join('');
      $('question').value = heard;
    });
    rec.addEventListener('error', (ev) => {
      failed = true;
      $('ask-status').textContent = ev.error === 'not-allowed' || ev.error === 'service-not-allowed'
        ? 'मायक्रोफोनची परवानगी नाही. ब्राउझरमध्ये परवानगी द्या किंवा प्रश्न लिहा.'
        : 'आवाज ओळखता आला नाही. पुन्हा बोला किंवा प्रश्न लिहा.';
    });
    rec.addEventListener('end', () => {
      setListening(false);
      if (heard.trim()) askNew(heard.trim());
      else if (!failed) $('ask-status').textContent = 'काही ऐकू आले नाही. पुन्हा बोला किंवा प्रश्न लिहा.';
    });
  }
  function marathiVoice() {
    if (!('speechSynthesis' in window)) return null;
    return speechSynthesis.getVoices().find((v) => v.lang.toLowerCase().startsWith('mr')) || null;
  }
  if ('speechSynthesis' in window) speechSynthesis.getVoices(); // starts loading the voice list
  function stopReading() { if ('speechSynthesis' in window) speechSynthesis.cancel(); }
  function readAloud(button, voice) {
    if (speechSynthesis.speaking) { stopReading(); return; }
    const u = new SpeechSynthesisUtterance(spoken);
    u.voice = voice;
    u.lang = voice.lang;
    u.onend = () => { button.textContent = 'उत्तर ऐका'; };
    u.onerror = u.onend;
    button.textContent = 'थांबवा';
    speechSynthesis.speak(u);
  }

  /* ---------- start ---------- */
  restoreProfile();
  if (matchMedia('(min-width: 940px)').matches) $('profile-box').open = true;
  fetch('/api/schemes').then((r) => (r.ok ? r.json() : null)).then((d) => {
    if (!d || !d.schemes.length) return;
    $('scheme-count').textContent = `${count(d.schemes.length)} योजनांपैकी `;
    $('all-schemes').append(...d.schemes.map((s) => el('li', {}, el('button', {
      type: 'button', onclick: () => { $('question').value = s.name_mr; askNew(s.name_mr); },
    }, s.name_mr))));
  }).catch(() => { /* the count is a detail */ });
}());
