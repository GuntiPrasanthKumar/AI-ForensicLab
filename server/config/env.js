const path = require("path");
require("dotenv").config({ path: path.resolve(__dirname, "../.env") });

const NODE_ENV = process.env.NODE_ENV || "development";
const JWT_SECRET = process.env.JWT_SECRET;

if (NODE_ENV === "production" && !JWT_SECRET) {
  throw new Error("FATAL: JWT_SECRET environment variable must be set in production.");
}

module.exports = {
  PORT: process.env.PORT || 5000,
  NODE_ENV,
  MONGO_URI: process.env.MONGO_URI,
  JWT_SECRET: JWT_SECRET || "dev_only_ai_detector_secret",
  AI_SERVICE_URL: process.env.AI_SERVICE_URL || (NODE_ENV === "production" ? "https://ai-forensiclab-ai.onrender.com" : "http://localhost:8000"),
  BREVO_API_KEY: process.env.BREVO_API_KEY,
  SENDER_EMAIL: process.env.SENDER_EMAIL || "support@aiforensiclab.com"
};
