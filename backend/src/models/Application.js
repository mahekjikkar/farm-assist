const mongoose = require('mongoose');

// Tracks that a farmer intends to apply / has applied. The real application
// happens on the official portal (MahaDBT, PM-KISAN...); this is the farmer's
// own checklist, so the status values describe their progress.
const ApplicationSchema = new mongoose.Schema({
  user: { type: mongoose.Schema.Types.ObjectId, ref: 'User', required: true },
  schemeId: { type: String, required: true },
  status: { type: String, enum: ['interested', 'applied', 'approved', 'rejected'], default: 'interested' },
  note: { type: String, maxlength: 500 },
}, { timestamps: true });

// One record per farmer per scheme, enforced by the database, not only by code.
ApplicationSchema.index({ user: 1, schemeId: 1 }, { unique: true });

module.exports = mongoose.model('Application', ApplicationSchema);
