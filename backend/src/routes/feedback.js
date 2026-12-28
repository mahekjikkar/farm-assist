const express = require('express');
const Feedback = require('../models/Feedback');
const { optionalAuth } = require('../middleware/auth');
const { validate } = require('../middleware/validate');
const schemas = require('../schemas');

module.exports = function feedbackRoutes(config) {
  const router = express.Router();

  // "Was this answer helpful?" Anonymous farmers can answer too: their
  // feedback is as useful for finding bad answers.
  router.post('/', optionalAuth(config.jwtSecret), validate(schemas.feedback), async (req, res, next) => {
    try {
      const { queryLogId, ...rest } = req.body;
      const feedback = await Feedback.create({ ...rest, queryLog: queryLogId, user: req.user?._id });
      res.status(201).json({ feedback: { id: feedback._id } });
    } catch (err) {
      next(err);
    }
  });

  return router;
};
