const { z } = require('zod');

const profile = z.object({
  district: z.string().max(60).optional(),
  landHa: z.number().min(0).max(1000).optional(),
  category: z.enum(['general', 'obc', 'sc', 'st', 'neo_buddhist', 'vjnt', 'sbc', 'other']).optional(),
  age: z.number().int().min(0).max(120).optional(),
  gender: z.enum(['male', 'female', 'other']).optional(),
  incomeTaxPayer: z.boolean().optional(),
  govtEmployee: z.boolean().optional(),
  hasWaterSource: z.boolean().optional(),
  pumpHp: z.number().min(0).max(100).optional(),
}).strict();

const register = z.object({
  mobile: z.string().regex(/^[6-9]\d{9}$/, '10-digit Indian mobile number'),
  name: z.string().trim().min(1).max(80),
  password: z.string().min(8).max(100),
  profile: profile.optional(),
}).strict();

const login = z.object({
  mobile: z.string().regex(/^[6-9]\d{9}$/),
  password: z.string().min(1).max(100),
}).strict();

const ask = z.object({
  question: z.string().trim().min(2).max(1000),
  profile: profile.optional(),
  // Facts the farmer answered "I don't know" to, so they are not asked again.
  skipFields: z.array(z.enum(['land_ha', 'category', 'age', 'district', 'income_tax_payer',
    'govt_employee', 'has_water_source', 'pump_hp'])).max(8).optional(),
}).strict();

const eligibility = z.object({ profile: profile.optional() }).strict();

const application = z.object({
  schemeId: z.string().min(1).max(80),
  status: z.enum(['interested', 'applied', 'approved', 'rejected']).optional(),
  note: z.string().max(500).optional(),
}).strict();

const feedback = z.object({
  queryLogId: z.string().regex(/^[a-f\d]{24}$/i).optional(),
  schemeId: z.string().max(80).optional(),
  helpful: z.boolean().optional(),
  rating: z.number().int().min(1).max(5).optional(),
  comment: z.string().max(1000).optional(),
}).strict().refine((v) => v.helpful !== undefined || v.rating !== undefined, {
  message: 'helpful or rating is required',
});

module.exports = { profile, register, login, ask, eligibility, application, feedback };
