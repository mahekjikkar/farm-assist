const mongoose = require('mongoose');
const { load } = require('./config');
const { createApp } = require('./app');
const { createMlClient } = require('./services/mlClient');

async function main() {
  const config = load();
  await mongoose.connect(config.mongoUri);
  console.log('MongoDB connected');
  const ml = createMlClient({ baseUrl: config.mlServiceUrl, timeoutMs: config.mlTimeoutMs });
  createApp(config, ml).listen(config.port, () => console.log(`Farm Assist listening on :${config.port}`));
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
