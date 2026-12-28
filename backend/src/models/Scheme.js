const mongoose = require('mongoose');

// A copy of ml-service/data/schemes.json, loaded by `npm run seed`. It exists
// for two reasons: listing schemes without calling the ML service, and the
// fallback search when the ML service is down. The JSON file stays the single
// source of truth; this collection is rebuilt from it, never edited by hand.
const SchemeSchema = new mongoose.Schema({
  schemeId: { type: String, required: true, unique: true },
  level: String,
  name_en: String,
  name_mr: String,
  department: String,
  keywords_mr: [String],
  summary_en: String,
  summary_mr: String,
  benefits_mr: String,
  eligibility_mr: String,
  documents_mr: [String],
  how_to_apply_mr: String,
  apply_url: String,
  sources: [{ _id: false, title: String, url: String }],
  verified_on: String,
}, { timestamps: true });

// MongoDB text index for the fallback search. Language "none" turns off
// English stemming, which would mangle Marathi words.
SchemeSchema.index(
  { name_mr: 'text', name_en: 'text', keywords_mr: 'text', summary_mr: 'text', summary_en: 'text', benefits_mr: 'text', eligibility_mr: 'text' },
  { default_language: 'none', weights: { name_mr: 5, name_en: 5, keywords_mr: 4, summary_mr: 2 } },
);

module.exports = mongoose.model('Scheme', SchemeSchema);
