const nodemailer = require("nodemailer");
const dns = require("node:dns");

// Force IPv4 DNS resolution globally — prevents 30s+ delays when IPv6 fails
dns.setDefaultResultOrder("ipv4first");

function isEmailConfigured() {
  if (process.env.RESEND_API_KEY) return true;
  return Boolean(process.env.EMAIL_USER && process.env.EMAIL_PASS);
}

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function buildOtpEmailHtml(otp, name) {
  const safeName = escapeHtml(name || "there");
  return `
    <div style="font-family: Arial, sans-serif; max-width: 480px; margin: 0 auto; padding: 24px; background: #0a0a0a; color: #fff; border-radius: 12px;">
      <h2 style="color: #3b82f6; margin-top: 0;">AI Forensic Lab</h2>
      <p>Hi ${safeName},</p>
      <p>Your email verification code is:</p>
      <p style="font-size: 32px; font-weight: bold; letter-spacing: 8px; text-align: center; color: #60a5fa; margin: 24px 0;">${otp}</p>
      <p style="color: #9ca3af; font-size: 14px;">This code expires in 10 minutes. If you did not create an account, you can ignore this email.</p>
    </div>
  `;
}

function buildResetOtpEmailHtml(otp, name) {
  const safeName = escapeHtml(name || "there");
  return `
    <div style="font-family: Arial, sans-serif; max-width: 480px; margin: 0 auto; padding: 24px; background: #0a0a0a; color: #fff; border-radius: 12px;">
      <h2 style="color: #3b82f6; margin-top: 0;">AI Forensic Lab</h2>
      <p>Hi ${safeName},</p>
      <p>You requested a password reset. Your verification code is:</p>
      <p style="font-size: 32px; font-weight: bold; letter-spacing: 8px; text-align: center; color: #f59e0b; margin: 24px 0;">${otp}</p>
      <p style="color: #9ca3af; font-size: 14px;">This code expires in 10 minutes. If you did not request a password reset, you can safely ignore this email — your password will remain unchanged.</p>
    </div>
  `;
}

/**
 * Sleep helper for retry backoff.
 */
function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

const axios = require("axios");

async function sendViaResend({ email, subject, message, html }) {
  const from = process.env.EMAIL_FROM || "AI Forensic Lab <onboarding@resend.dev>";
  console.log("[EMAIL] Resend: sending to", email, "| Subject:", subject);

  try {
    const res = await axios.post(
      "https://api.resend.com/emails",
      {
        from,
        to: [email],
        subject,
        text: message,
        html: html || undefined,
      },
      {
        headers: {
          Authorization: `Bearer ${process.env.RESEND_API_KEY}`,
          "Content-Type": "application/json",
        },
        timeout: 15000,
      }
    );
    console.log("[EMAIL] Resend: sent successfully | ID:", res.data?.id);
    return res.data;
  } catch (err) {
    const errMsg = err.response?.data?.message || err.message;
    console.error("[EMAIL] Resend API error:", err.response?.status, err.response?.data || err.message);
    throw new Error(`Resend API error (${err.response?.status || 'network'}): ${errMsg}`);
  }
}

async function sendSmtp({ email, subject, message, html }) {
  console.log("[EMAIL] Gmail SMTP direct: sending to", email, "| Subject:", subject);
  const transporter = nodemailer.createTransport({
    host: "smtp.gmail.com",
    port: 465,
    secure: true,
    connectionTimeout: 45000,
    greetingTimeout: 30000,
    socketTimeout: 45000,
    auth: {
      user: process.env.EMAIL_USER,
      pass: process.env.EMAIL_PASS,
    },
    // Force IPv4 to prevent IPv6 connection failures causing 30s+ delays
    dnsOptions: { family: 4 },
  });

  const result = await transporter.sendMail({
    from: `"AI Forensic Lab" <${process.env.EMAIL_USER}>`,
    to: email,
    subject,
    text: message,
    html,
  });
  console.log("[EMAIL] Gmail SMTP: sent successfully | MessageId:", result.messageId);
  return result;
}

async function sendViaVercelProxy({ email, subject, message, html }) {
  const proxyUrl = "https://ai-forensic-lab.vercel.app/api/sendEmail";
  console.log("[EMAIL] Gmail (Vercel proxy): sending to", email, "| Subject:", subject);
  try {
    const res = await axios.post(
      proxyUrl,
      {
        to: email,
        subject,
        message,
        html,
        user: process.env.EMAIL_USER,
        pass: process.env.EMAIL_PASS,
      },
      {
        headers: { "Content-Type": "application/json" },
        timeout: 25000,
      }
    );
    console.log("[EMAIL] Gmail (Vercel proxy): sent successfully");
    return res.data;
  } catch (err) {
    const errMsg = err.response?.data?.message || err.message;
    console.error("[EMAIL] Vercel proxy error:", err.response?.status, err.response?.data || err.message);
    throw new Error(`Proxy error (${err.response?.status || 'network'}): ${errMsg}`);
  }
}

async function sendViaGmail(options) {
  if (process.env.NODE_ENV === "production") {
    // Production: try Vercel proxy first, then fall back to direct SMTP
    try {
      return await sendViaVercelProxy(options);
    } catch (proxyErr) {
      console.error("[EMAIL] Vercel proxy failed, trying direct SMTP fallback:", proxyErr.message);
      try {
        return await sendSmtp(options);
      } catch (smtpErr) {
        console.error("[EMAIL] Direct SMTP also failed:", smtpErr.message);
        throw new Error(`Email failed via proxy (${proxyErr.message}) and SMTP (${smtpErr.message})`);
      }
    }
  }

  // Local development: direct SMTP
  return sendSmtp(options);
}

/**
 * Send an email with automatic retry (up to 2 retries with exponential backoff).
 * Tries Resend first if RESEND_API_KEY is set, otherwise falls back to Gmail.
 */
const sendEmail = async (options) => {
  if (!isEmailConfigured()) {
    const errMsg = process.env.NODE_ENV === "production"
      ? "In production, set RESEND_API_KEY (Render blocks Gmail SMTP)."
      : "Email is not configured. Set EMAIL_USER + EMAIL_PASS (Gmail app password) for local dev.";
    console.error("[EMAIL] Not configured:", errMsg);
    throw new Error(errMsg);
  }

  const provider = process.env.RESEND_API_KEY ? "Resend" : "Gmail";
  const sendFn = process.env.RESEND_API_KEY ? sendViaResend : sendViaGmail;
  const maxRetries = 2;

  for (let attempt = 1; attempt <= maxRetries + 1; attempt++) {
    try {
      console.log(`[EMAIL] Attempt ${attempt}/${maxRetries + 1} via ${provider} to ${options.email}`);
      const result = await sendFn(options);
      return result;
    } catch (err) {
      console.error(`[EMAIL] Attempt ${attempt} failed:`, err.message);
      if (attempt <= maxRetries) {
        const backoff = attempt * 2000; // 2s, 4s
        console.log(`[EMAIL] Retrying in ${backoff}ms...`);
        await sleep(backoff);
      } else {
        console.error(`[EMAIL] All ${maxRetries + 1} attempts failed for ${options.email}`);
        throw err;
      }
    }
  }
};

module.exports = sendEmail;
module.exports.isEmailConfigured = isEmailConfigured;
module.exports.buildOtpEmailHtml = buildOtpEmailHtml;
module.exports.buildResetOtpEmailHtml = buildResetOtpEmailHtml;
