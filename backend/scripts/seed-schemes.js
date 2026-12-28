// Load ml-service/data/schemes.json into MongoDB (upsert by schemeId), and
// remove schemes that are no longer in the file. Run after every data change:
//   npm run seed
require('dotenv').config();
const fs = require('fs');
const path = require('path');
const mongoose = require('mongoose');
const Scheme = require('../src/models/Scheme');

const file = process.env.SCHEMES_PATH || path.join(__dirname, '..', '..', 'ml-service', 'data', 'schemes.json');

async function main() {
  const { schemes } = JSON.parse(fs.readFileSync(file, 'utf8'));
  await mongoose.connect(process.env.MONGO_URI);
  for (const s of schemes) {
    const { id, rules, ...rest } = s;
    await Scheme.updateOne({ schemeId: id }, { $set: { schemeId: id, ...rest } }, { upsert: true });
  }
  const removed = await Scheme.deleteMany({ schemeId: { $nin: schemes.map((s) => s.id) } });
  await Scheme.syncIndexes();
  console.log(`Seeded ${schemes.length} schemes, removed ${removed.deletedCount}`);
  await mongoose.disconnect();
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
