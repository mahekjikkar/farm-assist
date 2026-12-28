// Farm Assist web page: profile form + question → /api/ask → result cards.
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
  const STATUS_MR = { eligible: 'तुम्ही पात्र दिसता', not_eligible: 'तुम्ही पात्र नाही', unknown: 'अजून माहिती हवी' };
  const FIELD_TO_INPUT = {
    land_ha: 'land', category: 'category', age: 'age', district: 'district',
    income_tax_payer: 'incomeTaxPayer', govt_employee: 'govtEmployee',
    has_water_source: 'hasWaterSource', pump_hp: 'pumpHp',
  };
  const ACRES_PER_HA = 2.471;
  const STORE_KEY = 'farm-assist-profile';

  const $ = (sel) => document.querySelector(sel);
  const profileForm = $('#profile');
  let lastQueryLogId = null;

  const districtSelect = $('#district');
  for (const [value, label] of DISTRICTS) districtSelect.add(new Option(label, value));

  // Browser storage can be unavailable (private mode, some webviews), so every use is guarded.
  function saveProfileForm() {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(Object.fromEntries(new FormData(profileForm)))); } catch (e) { /* ignore */ }
  }
  function restoreProfileForm() {
    try {
      const saved = JSON.parse(localStorage.getItem(STORE_KEY) || '{}');
      for (const [name, value] of Object.entries(saved)) if (profileForm.elements[name]) profileForm.elements[name].value = value;
    } catch (e) { /* ignore */ }
  }
  restoreProfileForm();
  profileForm.addEventListener('change', saveProfileForm);

  function readProfile() {
    const f = profileForm.elements;
    const profile = {};
    if (f.district.value) profile.district = f.district.value;
    if (f.land.value !== '') {
      const n = Number(f.land.value);
      const unit = f.landUnit.value;
      profile.landHa = Math.round((unit === 'ha' ? n : unit === 'acre' ? n / ACRES_PER_HA : n / 40 / ACRES_PER_HA) * 1000) / 1000;
    }
    if (f.category.value) profile.category = f.category.value;
    if (f.age.value !== '') profile.age = Math.round(Number(f.age.value));
    if (f.gender.value) profile.gender = f.gender.value;
    if (f.pumpHp.value !== '') profile.pumpHp = Number(f.pumpHp.value);
    for (const name of ['hasWaterSource', 'incomeTaxPayer', 'govtEmployee']) {
      if (f[name].value) profile[name] = f[name].value === 'true';
    }
    return profile;
  }

  function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === 'class') node.className = v; else node.setAttribute(k, v);
    }
    for (const child of children) if (child !== null && child !== undefined) node.append(child);
    return node;
  }

  function safeUrl(url) {
    try { const u = new URL(url); return u.protocol === 'https:' || u.protocol === 'http:' ? u.href : '#'; } catch (e) { return '#'; }
  }

  function schemeCard(s) {
    const status = s.eligibility ? s.eligibility.status : null;
    const card = el('article', { class: 'scheme' });
    if (status) card.append(el('span', { class: `badge ${status}` }, STATUS_MR[status]));
    card.append(el('h3', {}, s.name_mr), el('div', { class: 'en' }, s.name_en || ''));
    const dl = el('dl');
    const add = (term, value) => { if (value) dl.append(el('dt', {}, term), el('dd', {}, value)); };
    add('माहिती', s.summary_mr);
    if (status === 'not_eligible') add('कारण', s.eligibility.reasons_mr.join('; '));
    add('लाभ', s.benefits_mr);
    if (s.documents_mr && s.documents_mr.length) add('कागदपत्रे', s.documents_mr.join(', '));
    add('अर्ज कसा करावा', s.how_to_apply_mr);
    card.append(dl);
    if (s.apply_url) card.append(el('a', { class: 'apply', href: safeUrl(s.apply_url), target: '_blank', rel: 'noopener' }, 'अधिकृत संकेतस्थळ उघडा'));
    if (s.sources && s.sources.length) {
      const src = el('div', { class: 'sources' }, `स्रोत (${s.verified_on || ''} रोजी तपासले): `);
      s.sources.forEach((x, i) => {
        if (i) src.append(' · ');
        src.append(el('a', { href: safeUrl(x.url), target: '_blank', rel: 'noopener' }, x.title));
      });
      card.append(src);
    }
    return card;
  }

  function flashField(field) {
    const input = profileForm.elements[FIELD_TO_INPUT[field]];
    if (!input) return;
    input.scrollIntoView({ behavior: 'smooth', block: 'center' });
    input.classList.add('flash');
    input.focus();
    setTimeout(() => input.classList.remove('flash'), 2500);
  }

  function render(body) {
    $('#result').classList.remove('hidden');
    const message = $('#message');
    message.textContent = body.message_mr || '';
    message.classList.toggle('ask', body.outcome === 'follow_up');
    const cards = $('#cards');
    cards.replaceChildren(...(body.schemes || []).map(schemeCard));
    const ruled = $('#ruled-out');
    ruled.replaceChildren();
    if (body.not_eligible && body.not_eligible.length) {
      ruled.append(el('h3', {}, 'या योजना तपासल्या, पण तुम्ही पात्र नाही'), ...body.not_eligible.map(schemeCard));
    }
    if (body.outcome === 'follow_up' && body.follow_up_field) {
      message.append('\n\nवरच्या "तुमची माहिती" भागात ही माहिती भरा आणि पुन्हा "विचारा" दाबा.');
      flashField(body.follow_up_field);
    }
    lastQueryLogId = body.query_log_id || null;
    $('#feedback').classList.toggle('hidden', !lastQueryLogId);
    $('#feedback-thanks').classList.add('hidden');
  }

  document.querySelectorAll('.chip').forEach((chip) => chip.addEventListener('click', () => {
    $('#question').value = chip.textContent;
    $('#question-error').textContent = '';
  }));

  $('#question').setAttribute('aria-describedby', 'question-error');
  $('#question').addEventListener('input', () => { $('#question-error').textContent = ''; });

  $('#ask').addEventListener('submit', async (event) => {
    event.preventDefault();
    const question = $('#question').value.trim();
    if (question.length < 2) {
      $('#question-error').textContent = 'कृपया तुमचा प्रश्न लिहा.';
      return;
    }
    const button = $('#submit');
    button.disabled = true;
    button.textContent = 'शोधत आहे...';
    try {
      const response = await fetch('/api/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question, profile: readProfile() }),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.message || response.status);
      render(body);
    } catch (err) {
      render({ message_mr: 'माफ करा, आत्ता उत्तर मिळू शकले नाही. थोड्या वेळाने पुन्हा प्रयत्न करा.', schemes: [] });
    } finally {
      button.disabled = false;
      button.textContent = 'विचारा';
    }
  });

  $('#feedback').addEventListener('click', async (event) => {
    const value = event.target.getAttribute('data-helpful');
    if (!value || !lastQueryLogId) return;
    try {
      await fetch('/api/feedback', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ queryLogId: lastQueryLogId, helpful: value === 'true' }),
      });
    } catch (e) { /* feedback is best effort */ }
    $('#feedback-thanks').classList.remove('hidden');
  });
}());
