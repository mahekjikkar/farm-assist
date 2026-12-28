// Builds the Express app without starting it, so tests can drive it directly.
const path = require('path');
const express = require('express');
const cors = require('cors');

const authRoutes = require('./routes/auth');
const assistantRoutes = require('./routes/assistant');
const schemeRoutes = require('./routes/schemes');
const applicationRoutes = require('./routes/applications');
const feedbackRoutes = require('./routes/feedback');

function createApp(config, ml) {
  const app = express();
  app.disable('x-powered-by');
  app.use(express.json({ limit: '20kb' }));

  // Only the configured web origins may call the API from a browser. The
  // bundled UI is served from this same server, so it needs no CORS at all.
  app.use(cors({ origin: config.corsOrigins.length ? config.corsOrigins : false }));

  app.get('/api/health', (req, res) => res.json({ status: 'ok' }));
  app.use('/api/auth', authRoutes(config));
  app.use('/api/ask', assistantRoutes(config, ml));
  app.use('/api/schemes', schemeRoutes(config, ml));
  app.use('/api/applications', applicationRoutes(config));
  app.use('/api/feedback', feedbackRoutes(config));

  app.use(express.static(path.join(__dirname, '..', 'public')));

  app.use('/api', (req, res) => res.status(404).json({ message: 'Not found' }));
  // eslint-disable-next-line no-unused-vars
  app.use((err, req, res, next) => {
    console.error(err);
    res.status(500).json({ message: 'Server error' });
  });
  return app;
}

module.exports = { createApp };
