const express = require('express');
const Application = require('../models/Application');
const Scheme = require('../models/Scheme');
const { requireAuth } = require('../middleware/auth');
const { validate } = require('../middleware/validate');
const schemas = require('../schemas');

module.exports = function applicationRoutes(config) {
  const router = express.Router();
  router.use(requireAuth(config.jwtSecret));

  // Create or update the farmer's record for a scheme (idempotent: saving
  // twice updates the same record instead of creating a duplicate).
  router.put('/', validate(schemas.application), async (req, res, next) => {
    try {
      const { schemeId, status, note } = req.body;
      if (!(await Scheme.exists({ schemeId }))) return res.status(404).json({ message: 'Scheme not found' });
      const update = { ...(status && { status }), ...(note !== undefined && { note }) };
      const application = await Application.findOneAndUpdate(
        { user: req.user._id, schemeId },
        { $set: update, $setOnInsert: { user: req.user._id, schemeId } },
        { upsert: true, new: true, runValidators: true },
      );
      return res.json({ application });
    } catch (err) {
      return next(err);
    }
  });

  router.get('/', async (req, res, next) => {
    try {
      const applications = await Application.find({ user: req.user._id }).sort({ updatedAt: -1 }).lean();
      const schemes = await Scheme.find({ schemeId: { $in: applications.map((a) => a.schemeId) } },
        { schemeId: 1, name_mr: 1, apply_url: 1 }).lean();
      const byId = Object.fromEntries(schemes.map((s) => [s.schemeId, s]));
      return res.json({ applications: applications.map((a) => ({ ...a, scheme: byId[a.schemeId] || null })) });
    } catch (err) {
      return next(err);
    }
  });

  return router;
};
