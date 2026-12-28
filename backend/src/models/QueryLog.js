const mongoose = require('mongoose');

// One row per question asked: what was asked and what the system did.
// It feeds the improvement loop (failed and no-match questions become new
// test cases). It deliberately stores no profile details: the question and
// the outcome are enough to improve search, and less personal data stored
// means less to protect.
const QueryLogSchema = new mongoose.Schema({
  question: { type: String, required: true, maxlength: 1000 },
  outcome: { type: String, enum: ['answer', 'follow_up', 'no_match', 'none_eligible', 'fallback'] },
  schemeIds: [String],
  retriever: String,
  generatedBy: String,
  latencyMs: Number,
  loggedIn: Boolean,
}, { timestamps: true });

module.exports = mongoose.model('QueryLog', QueryLogSchema);
