// Read and check configuration once at startup. Failing fast on a missing
// secret is better than discovering it when the first farmer tries to log in.
require('dotenv').config();

function required(name) {
  const value = process.env[name];
  if (!value) throw new Error(`Missing required environment variable ${name}`);
  return value;
}

function load() {
  return {
    mongoUri: required('MONGO_URI'),
    jwtSecret: required('JWT_SECRET'),
    jwtExpiresIn: process.env.JWT_EXPIRES_IN || '7d',
    mlServiceUrl: (process.env.ML_SERVICE_URL || 'http://localhost:8000').replace(/\/$/, ''),
    mlTimeoutMs: Number(process.env.ML_TIMEOUT_MS || 25000),
    corsOrigins: (process.env.CORS_ORIGINS || '').split(',').map((s) => s.trim()).filter(Boolean),
    port: Number(process.env.PORT || 5000),
  };
}

module.exports = { load };
