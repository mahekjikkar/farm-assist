const mongoose = require('mongoose');

// Feedback on an answer (was it helpful?), linked to the query log, so bad
// answers can be found and turned into new test questions.
const FeedbackSchema = new mongoose.Schema({
  user: { type: mongoose.Schema.Types.ObjectId, ref: 'User' },
  queryLog: { type: mongoose.Schema.Types.ObjectId, ref: 'QueryLog' },
  schemeId: String,
  helpful: Boolean,
  rating: { type: Number, min: 1, max: 5 },
  comment: { type: String, maxlength: 1000 },
}, { timestamps: true });

module.exports = mongoose.model('Feedback', FeedbackSchema);
