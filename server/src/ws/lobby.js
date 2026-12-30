const crypto = require('crypto');

function generateJoinCode() {
  return crypto.randomBytes(3).toString('hex').toUpperCase();
}

function validateJoinCode(code) {
  return /^[A-F0-9]{6}$/.test(code);
}

module.exports = { generateJoinCode, validateJoinCode };
