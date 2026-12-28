const express = require('express');
const bcrypt = require('bcryptjs');
const jwt = require('jsonwebtoken');
const rateLimit = require('express-rate-limit');
const User = require('../models/User');
const { validate } = require('../middleware/validate');
const { requireAuth } = require('../middleware/auth');
const schemas = require('../schemas');

module.exports = function authRoutes(config) {
  const router = express.Router();
  // Slow down password guessing: 20 attempts per 15 minutes per IP.
  const limiter = rateLimit({ windowMs: 15 * 60 * 1000, limit: 20, standardHeaders: true, legacyHeaders: false });

  const sign = (user) => jwt.sign({ sub: String(user._id) }, config.jwtSecret, { expiresIn: config.jwtExpiresIn });

  router.post('/register', limiter, validate(schemas.register), async (req, res, next) => {
    try {
      const { mobile, name, password, profile } = req.body;
      if (await User.findOne({ mobile })) return res.status(409).json({ message: 'Mobile number already registered' });
      const passwordHash = await bcrypt.hash(password, 10);
      const user = await User.create({ mobile, name, passwordHash, profile: profile || {} });
      return res.status(201).json({ token: sign(user), user: user.toPublic() });
    } catch (err) {
      return next(err);
    }
  });

  router.post('/login', limiter, validate(schemas.login), async (req, res, next) => {
    try {
      const user = await User.findOne({ mobile: req.body.mobile });
      // Same message for "no such user" and "wrong password": do not reveal which numbers are registered.
      const ok = user && (await bcrypt.compare(req.body.password, user.passwordHash));
      if (!ok) return res.status(401).json({ message: 'Invalid mobile number or password' });
      return res.json({ token: sign(user), user: user.toPublic() });
    } catch (err) {
      return next(err);
    }
  });

  router.get('/me', requireAuth(config.jwtSecret), (req, res) => res.json({ user: req.user.toPublic() }));

  router.put('/me/profile', requireAuth(config.jwtSecret), validate(schemas.profile), async (req, res, next) => {
    try {
      req.user.profile = req.body;
      await req.user.save();
      return res.json({ user: req.user.toPublic() });
    } catch (err) {
      return next(err);
    }
  });

  return router;
};
