const jwt = require('jsonwebtoken');
const User = require('../models/User');

// requireAuth: reject without a valid token. optionalAuth: attach the user if
// a valid token is present (so a logged-in farmer's saved profile is used),
// but let anonymous farmers ask questions too.
function makeAuth(secret, { optional }) {
  return async function auth(req, res, next) {
    const header = req.headers.authorization || '';
    const token = header.startsWith('Bearer ') ? header.slice(7) : null;
    if (!token) {
      if (optional) return next();
      return res.status(401).json({ message: 'Login required' });
    }
    try {
      const payload = jwt.verify(token, secret);
      const user = await User.findById(payload.sub);
      if (!user) throw new Error('user not found');
      req.user = user;
      return next();
    } catch (err) {
      return res.status(401).json({ message: 'Invalid or expired token' });
    }
  };
}

module.exports = {
  requireAuth: (secret) => makeAuth(secret, { optional: false }),
  optionalAuth: (secret) => makeAuth(secret, { optional: true }),
};
