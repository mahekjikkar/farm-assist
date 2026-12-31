const express = require('express');
const Scheme = require('../models/Scheme');
const { requireAuth } = require('../middleware/auth');
const { validate } = require('../middleware/validate');
const schemas = require('../schemas');

module.exports = function schemeRoutes(config, ml) {
  const router = express.Router();

  router.get('/', async (req, res, next) => {
    try {
      const schemes = await Scheme.find({}, { _id: 0, __v: 0 }).sort({ level: 1, name_en: 1 }).lean();
      res.json({ schemes });
    } catch (err) {
      next(err);
    }
  });

  // "Which schemes can I get?" for the profile sent with the request. No login
  // and nothing stored, so any farmer can check.
  router.post('/check', validate(schemas.eligibility), async (req, res) => {
    try {
      res.json(await ml.eligibility(req.body.profile || {}));
    } catch (err) {
      res.status(503).json({ message: 'Eligibility check is unavailable right now' });
    }
  });

  // Every scheme checked against the logged-in farmer's saved profile.
  router.get('/eligible', requireAuth(config.jwtSecret), async (req, res, next) => {
    try {
      const profile = req.user.profile?.toObject?.() || req.user.profile || {};
      res.json(await ml.eligibility(profile));
    } catch (err) {
      res.status(503).json({ message: 'Eligibility check is unavailable right now' });
    }
  });

  router.get('/:schemeId', async (req, res, next) => {
    try {
      const scheme = await Scheme.findOne({ schemeId: req.params.schemeId }, { _id: 0, __v: 0 }).lean();
      if (!scheme) return res.status(404).json({ message: 'Scheme not found' });
      return res.json({ scheme });
    } catch (err) {
      return next(err);
    }
  });

  return router;
};
