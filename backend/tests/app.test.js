// API tests with the database models mocked, so they run without MongoDB.
jest.mock('../src/models/User');
jest.mock('../src/models/Scheme');
jest.mock('../src/models/QueryLog');
jest.mock('../src/models/Feedback');
jest.mock('../src/models/Application');

const request = require('supertest');
const bcrypt = require('bcryptjs');
const User = require('../src/models/User');
const Scheme = require('../src/models/Scheme');
const QueryLog = require('../src/models/QueryLog');
const { createApp } = require('../src/app');

const config = { jwtSecret: 'test-secret', jwtExpiresIn: '1h', corsOrigins: ['http://allowed.example'] };

function makeApp(ml) {
  return createApp(config, ml || { ask: jest.fn(), eligibility: jest.fn() });
}

beforeEach(() => {
  jest.resetAllMocks();
  QueryLog.create.mockResolvedValue({ _id: 'a'.repeat(24) });
});

describe('POST /api/ask', () => {
  test('rejects an empty question', async () => {
    const res = await request(makeApp()).post('/api/ask').send({ question: '' });
    expect(res.status).toBe(400);
  });

  test('forwards to the ML service, logs the query, returns its answer', async () => {
    const ml = { ask: jest.fn().mockResolvedValue({ outcome: 'answer', message_mr: 'उत्तर', schemes: [{ scheme_id: 'pmfby' }] }) };
    const res = await request(makeApp(ml)).post('/api/ask').send({ question: 'पीक विमा', profile: { landHa: 1 } });
    expect(res.status).toBe(200);
    expect(res.body.outcome).toBe('answer');
    expect(res.body.query_log_id).toBe('a'.repeat(24));
    expect(ml.ask).toHaveBeenCalledWith('पीक विमा', { landHa: 1 }, undefined);
    expect(QueryLog.create).toHaveBeenCalledWith(expect.objectContaining({ outcome: 'answer', schemeIds: ['pmfby'] }));
  });

  test('falls back to database text search when the ML service fails', async () => {
    const ml = { ask: jest.fn().mockRejectedValue(new Error('down')) };
    const lean = jest.fn().mockResolvedValue([{ schemeId: 'pmfby', name_mr: 'पीक विमा' }]);
    Scheme.find.mockReturnValue({ sort: () => ({ limit: () => ({ lean }) }) });
    const res = await request(makeApp(ml)).post('/api/ask').send({ question: 'पीक विमा' });
    expect(res.status).toBe(200);
    expect(res.body.outcome).toBe('fallback');
    expect(res.body.schemes[0].scheme_id).toBe('pmfby');
    expect(Scheme.find.mock.calls[0][0]).toEqual({ $text: { $search: 'पीक विमा' } });
  });

  test('unknown profile fields are rejected', async () => {
    const res = await request(makeApp()).post('/api/ask').send({ question: 'पीक विमा', profile: { salary: 5 } });
    expect(res.status).toBe(400);
  });
});

test('eligibility check works without login and reports an outage clearly', async () => {
  const ml = { eligibility: jest.fn().mockResolvedValue({ eligible: [], unknown: [], not_eligible: [] }) };
  const ok = await request(makeApp(ml)).post('/api/schemes/check').send({ profile: { landHa: 1 } });
  expect(ok.status).toBe(200);
  ml.eligibility.mockRejectedValue(new Error('down'));
  const down = await request(makeApp(ml)).post('/api/schemes/check').send({});
  expect(down.status).toBe(503);
});

describe('auth', () => {
  test('register validates the mobile number', async () => {
    const res = await request(makeApp()).post('/api/auth/register')
      .send({ mobile: '12345', name: 'राम', password: 'longenough' });
    expect(res.status).toBe(400);
  });

  test('register creates a user and returns a token', async () => {
    User.findOne.mockResolvedValue(null);
    User.create.mockImplementation(async (doc) => ({ _id: 'b'.repeat(24), ...doc, toPublic: () => ({ mobile: doc.mobile }) }));
    const res = await request(makeApp()).post('/api/auth/register')
      .send({ mobile: '9876543210', name: 'राम', password: 'longenough' });
    expect(res.status).toBe(201);
    expect(res.body.token).toEqual(expect.any(String));
    expect(User.create.mock.calls[0][0].passwordHash).not.toBe('longenough');
  });

  test('login with a wrong password is refused with a generic message', async () => {
    User.findOne.mockResolvedValue({ passwordHash: await bcrypt.hash('right-password', 4) });
    const res = await request(makeApp()).post('/api/auth/login').send({ mobile: '9876543210', password: 'wrong-password' });
    expect(res.status).toBe(401);
    expect(res.body.message).toBe('Invalid mobile number or password');
  });
});

test('applications need a login', async () => {
  const res = await request(makeApp()).get('/api/applications');
  expect(res.status).toBe(401);
});

test('CORS allows only configured origins', async () => {
  const app = makeApp();
  const allowed = await request(app).get('/api/health').set('Origin', 'http://allowed.example');
  const other = await request(app).get('/api/health').set('Origin', 'http://evil.example');
  expect(allowed.headers['access-control-allow-origin']).toBe('http://allowed.example');
  expect(other.headers['access-control-allow-origin']).toBeUndefined();
});
