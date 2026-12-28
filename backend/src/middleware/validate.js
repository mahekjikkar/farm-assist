// Validate request bodies with a zod schema before any handler runs, so
// handlers only ever see clean, typed input.
function validate(schema) {
  return (req, res, next) => {
    const parsed = schema.safeParse(req.body);
    if (!parsed.success) {
      return res.status(400).json({ message: 'Invalid input', issues: parsed.error.issues });
    }
    req.body = parsed.data;
    return next();
  };
}

module.exports = { validate };
