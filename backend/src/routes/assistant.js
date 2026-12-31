const express = require('express');
const Scheme = require('../models/Scheme');
const QueryLog = require('../models/QueryLog');
const { validate } = require('../middleware/validate');
const { optionalAuth } = require('../middleware/auth');
const schemas = require('../schemas');

// Message shown when the ML service is down and the database search is used.
const FALLBACK_NOTE_MR = 'सध्या स्मार्ट शोध उपलब्ध नाही, म्हणून शब्दांवर आधारित साधा शोध वापरला आहे. '
  + 'पात्रता तपासलेली नाही; कृपया योजनेची अधिकृत माहिती पाहा.';

module.exports = function assistantRoutes(config, ml) {
  const router = express.Router();

  // POST /api/ask: the main endpoint. Works logged in or not.
  router.post('/', optionalAuth(config.jwtSecret), validate(schemas.ask), async (req, res, next) => {
    const started = Date.now();
    // The profile sent with the question is what the farmer entered now, so it
    // wins over the saved profile; the saved one fills the gaps.
    const saved = req.user && req.user.profile ? req.user.profile.toObject?.() || req.user.profile : {};
    const profile = { ...saved, ...(req.body.profile || {}) };
    let body;
    try {
      body = await ml.ask(req.body.question, profile, req.body.skipFields);
    } catch (err) {
      // Graceful degradation: the ML service holds large models and is the
      // part most likely to be slow or down. A weaker answer beats an error.
      try {
        const schemes = await Scheme.find({ $text: { $search: req.body.question } }, { score: { $meta: 'textScore' } })
          .sort({ score: { $meta: 'textScore' } }).limit(3).lean();
        body = {
          outcome: 'fallback',
          message_mr: FALLBACK_NOTE_MR,
          schemes: schemes.map((s) => ({
            scheme_id: s.schemeId, name_mr: s.name_mr, name_en: s.name_en, summary_mr: s.summary_mr,
            benefits_mr: s.benefits_mr, documents_mr: s.documents_mr, how_to_apply_mr: s.how_to_apply_mr,
            apply_url: s.apply_url, sources: s.sources, verified_on: s.verified_on, eligibility: null,
          })),
          not_eligible: [],
        };
      } catch (dbErr) {
        return next(dbErr);
      }
    }
    try {
      const log = await QueryLog.create({
        question: req.body.question,
        outcome: body.outcome,
        schemeIds: (body.schemes || []).map((s) => s.scheme_id),
        retriever: body.retriever,
        generatedBy: body.generated_by,
        latencyMs: Date.now() - started,
        loggedIn: Boolean(req.user),
      });
      body.query_log_id = String(log._id);
    } catch (logErr) {
      // Logging must never break the farmer's answer.
      req.log?.warn?.(logErr);
    }
    return res.json(body);
  });

  return router;
};
