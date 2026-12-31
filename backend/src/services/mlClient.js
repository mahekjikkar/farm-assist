// Calls the Python ML service. Uses Node's built-in fetch with a timeout, so
// a slow or hung ML service cannot hold a farmer's request forever.

// The ML service uses snake_case field names; the web app uses camelCase.
function toMlProfile(profile = {}) {
  const map = {
    district: 'district', landHa: 'land_ha', category: 'category', age: 'age', gender: 'gender',
    incomeTaxPayer: 'income_tax_payer', govtEmployee: 'govt_employee',
    hasWaterSource: 'has_water_source', pumpHp: 'pump_hp',
  };
  const out = {};
  for (const [key, value] of Object.entries(profile || {})) {
    if (map[key] && value !== undefined && value !== null && value !== '') out[map[key]] = value;
  }
  return out;
}

function createMlClient({ baseUrl, timeoutMs, fetchImpl = fetch }) {
  async function post(path, body) {
    const response = await fetchImpl(`${baseUrl}${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(timeoutMs),
    });
    if (!response.ok) throw new Error(`ML service responded ${response.status}`);
    return response.json();
  }

  return {
    ask: (question, profile, skipFields = []) => post('/ask', {
      question, profile: toMlProfile(profile), skip_fields: skipFields,
    }),
    eligibility: (profile) => post('/eligibility', { profile: toMlProfile(profile) }),
  };
}

module.exports = { createMlClient, toMlProfile };
