const mongoose = require('mongoose');

// The profile holds exactly the facts the eligibility rules use, with real
// types (numbers, booleans, a fixed category list) so the ML service can
// apply rules without guessing what "2 acre" or "yes" means.
const ProfileSchema = new mongoose.Schema({
  district: String,
  landHa: { type: Number, min: 0 },
  category: { type: String, enum: ['general', 'obc', 'sc', 'st', 'neo_buddhist', 'vjnt', 'sbc', 'other'] },
  age: { type: Number, min: 0, max: 120 },
  gender: { type: String, enum: ['male', 'female', 'other'] },
  incomeTaxPayer: Boolean,
  govtEmployee: Boolean,
  hasWaterSource: Boolean,
  pumpHp: { type: Number, min: 0 },
}, { _id: false });

// Login is by mobile number, not by name: names repeat in a village
// (two "Ramesh Patil"s), mobile numbers do not.
const UserSchema = new mongoose.Schema({
  mobile: { type: String, required: true, unique: true, match: /^[6-9]\d{9}$/ },
  name: { type: String, required: true, trim: true },
  passwordHash: { type: String, required: true },
  profile: { type: ProfileSchema, default: {} },
}, { timestamps: true });

UserSchema.methods.toPublic = function toPublic() {
  return { id: this._id, mobile: this.mobile, name: this.name, profile: this.profile || {} };
};

module.exports = mongoose.model('User', UserSchema);
