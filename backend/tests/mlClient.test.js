const { createMlClient, toMlProfile } = require('../src/services/mlClient');

test('profile fields are renamed for the ML service and empty ones dropped', () => {
  expect(toMlProfile({ landHa: 1.5, hasWaterSource: true, district: '', category: 'sc', junk: 1 }))
    .toEqual({ land_ha: 1.5, has_water_source: true, category: 'sc' });
});

test('ask posts the question and converted profile', async () => {
  const fetchImpl = jest.fn().mockResolvedValue({ ok: true, json: async () => ({ outcome: 'answer' }) });
  const ml = createMlClient({ baseUrl: 'http://ml', timeoutMs: 1000, fetchImpl });
  await expect(ml.ask('पीक विमा', { age: 30 })).resolves.toEqual({ outcome: 'answer' });
  const [url, options] = fetchImpl.mock.calls[0];
  expect(url).toBe('http://ml/ask');
  expect(JSON.parse(options.body)).toEqual({ question: 'पीक विमा', profile: { age: 30 }, skip_fields: [] });
  expect(options.signal).toBeDefined();
});

test('a non-2xx response is an error, so the caller can fall back', async () => {
  const fetchImpl = jest.fn().mockResolvedValue({ ok: false, status: 503 });
  const ml = createMlClient({ baseUrl: 'http://ml', timeoutMs: 1000, fetchImpl });
  await expect(ml.ask('x y', {})).rejects.toThrow('503');
});
