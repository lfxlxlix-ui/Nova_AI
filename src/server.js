import "dotenv/config";
import express from "express";
import helmet from "helmet";
import session from "express-session";
import pgSession from "connect-pg-simple";
import pg from "pg";
import { rateLimit } from "express-rate-limit";
import { timingSafeEqual, createHash } from "node:crypto";
import path from "node:path";
import { fileURLToPath } from "node:url";

const required = ["DATABASE_URL", "SESSION_SECRET", "AI_PASSWORD"];
for (const key of required) {
  if (!process.env[key]) {
    console.error(`Missing required environment variable: ${key}`);
    process.exit(1);
  }
}

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const app = express();
const pool = new pg.Pool({
  connectionString: process.env.DATABASE_URL,
  ssl: process.env.NODE_ENV === "production" ? { rejectUnauthorized: true } : undefined,
  max: 5,
  idleTimeoutMillis: 30_000,
  connectionTimeoutMillis: 5_000
});

app.disable("x-powered-by");
app.set("trust proxy", 1);
app.use(helmet({
  contentSecurityPolicy: {
    directives: {
      defaultSrc: ["'self'"],
      styleSrc: ["'self'", "'unsafe-inline'", "https://fonts.googleapis.com"],
      fontSrc: ["'self'", "https://fonts.gstatic.com"],
      scriptSrc: ["'self'", "'unsafe-inline'"],
      imgSrc: ["'self'", "data:"],
      connectSrc: ["'self'"]
    }
  }
}));
app.use(express.json({ limit: "1mb" }));

const PgStore = pgSession(session);
app.use(session({
  store: new PgStore({ pool, tableName: "user_sessions", createTableIfMissing: true }),
  name: "nova.sid",
  secret: process.env.SESSION_SECRET,
  resave: false,
  saveUninitialized: false,
  cookie: {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "strict",
    maxAge: 1000 * 60 * 60 * 24 * 7
  }
}));

app.use("/api/", rateLimit({
  windowMs: 60_000,
  limit: 60,
  standardHeaders: "draft-7",
  legacyHeaders: false
}));

const loginLimiter = rateLimit({
  windowMs: 15 * 60_000,
  limit: 8,
  standardHeaders: "draft-7",
  legacyHeaders: false,
  message: { error: "Слишком много попыток. Попробуйте позже." }
});

function passwordMatches(candidate) {
  const expected = createHash("sha256").update(process.env.AI_PASSWORD, "utf8").digest();
  const actual = createHash("sha256").update(candidate, "utf8").digest();
  return timingSafeEqual(expected, actual);
}

function requireAuth(req, res, next) {
  if (req.session?.authenticated === true) return next();
  return res.status(401).json({ error: "Требуется авторизация" });
}

app.get("/health", (_req, res) => {
  res.status(200).json({ ok: true, service: "nova-ai-api" });
});

app.get("/api/auth/me", (req, res) => {
  res.json({ authenticated: req.session?.authenticated === true });
});

app.post("/api/auth/login", loginLimiter, (req, res, next) => {
  const password = req.body?.password;
  if (typeof password !== "string" || password.length < 1 || password.length > 1024) {
    return res.status(400).json({ error: "Введите пароль" });
  }
  if (!passwordMatches(password)) {
    return res.status(401).json({ error: "Неверный пароль" });
  }
  req.session.regenerate((err) => {
    if (err) return next(err);
    req.session.authenticated = true;
    req.session.save((saveErr) => {
      if (saveErr) return next(saveErr);
      res.json({ ok: true });
    });
  });
});

app.post("/api/auth/logout", requireAuth, (req, res, next) => {
  req.session.destroy((err) => {
    if (err) return next(err);
    res.clearCookie("nova.sid", { httpOnly: true, sameSite: "strict", secure: process.env.NODE_ENV === "production" });
    res.json({ ok: true });
  });
});

app.get("/api/status", requireAuth, (_req, res) => {
  res.json({ name: "NOVA AI", status: "interface-ready", model: "not-connected" });
});

app.post("/api/training/word", requireAuth, async (req, res, next) => {
  try {
    const rawWord = req.body?.word;
    if (typeof rawWord !== "string" || !rawWord.trim() || rawWord.trim().length > 100) {
      return res.status(400).json({ error: "Введите одно слово (до 100 символов)." });
    }
    const word = rawWord.trim().toLocaleLowerCase("ru");
    await pool.query(`
      CREATE TABLE IF NOT EXISTS nova_training_words (
        word TEXT PRIMARY KEY,
        source_filename TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
      )
    `);
    const result = await pool.query(
      "INSERT INTO nova_training_words (word, source_filename) VALUES ($1, $2) ON CONFLICT (word) DO NOTHING RETURNING word",
      [word, "manual"]
    );
    if (result.rowCount === 0) return res.json({ ok: true, added: false, message: "Слово уже было в памяти." });
    return res.json({ ok: true, added: true, message: "Слово было добавлено в память." });
  } catch (error) {
    next(error);
  }
});

app.post("/api/training/words", requireAuth, async (req, res, next) => {
  try {
    const { filename, content } = req.body ?? {};
    if (typeof content !== "string" || content.length > 900_000) {
      return res.status(400).json({ error: "Файл пустой или слишком большой (максимум 1 МБ)." });
    }
    const words = [...new Set(content.split(",").map((item) => item.trim().toLocaleLowerCase("ru")).filter(Boolean))];
    if (words.length === 0) return res.status(400).json({ error: "В файле не найдено слов, разделённых запятыми." });
    if (words.length > 10_000 || words.some((word) => word.length > 100)) {
      return res.status(400).json({ error: "Слишком много элементов или отдельное слово длиннее 100 символов." });
    }
    await pool.query(`
      CREATE TABLE IF NOT EXISTS nova_training_words (
        word TEXT PRIMARY KEY,
        source_filename TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
      )
    `);
    const values = [];
    const params = [];
    words.forEach((word, index) => {
      params.push(word, typeof filename === "string" ? filename.slice(0, 180) : "upload.txt");
      values.push(`(${index * 2 + 1}, ${index * 2 + 2})`);
    });
    const inserted = await pool.query(
      `INSERT INTO nova_training_words (word, source_filename) VALUES ${values.join(", ")} ON CONFLICT (word) DO NOTHING RETURNING word`,
      params
    );
    const count = await pool.query("SELECT COUNT(*)::int AS total FROM nova_training_words");
    res.json({
      ok: true,
      received: words.length,
      inserted: inserted.rowCount,
      duplicates: words.length - inserted.rowCount,
      total: count.rows[0].total
    });
  } catch (error) {
    next(error);
  }
});

app.get("/api/system-rules", requireAuth, async (_req, res, next) => {
  try {
    await pool.query(`
      CREATE TABLE IF NOT EXISTS nova_system_rules (
        id BIGSERIAL PRIMARY KEY,
        rule_text TEXT NOT NULL UNIQUE,
        enabled BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
      )
    `);
    const result = await pool.query(
      "SELECT id, rule_text, created_at FROM nova_system_rules WHERE enabled = TRUE ORDER BY id ASC"
    );
    res.json({
      ok: true,
      rules: result.rows,
      base_policy: [
        "Do not assist with unauthorized access to accounts, websites, devices, or systems.",
        "Do not steal, expose, or distribute private or personal data.",
        "Do not facilitate serious harm to people.",
        "Protect passwords, tokens, and other secrets.",
        "Do not claim an action succeeded unless it actually succeeded."
      ]
    });
  } catch (error) {
    next(error);
  }
});

app.post("/api/chat", requireAuth, async (req, res, next) => {
  try {
    const message = req.body?.message;
    if (typeof message !== "string" || !message.trim() || message.length > 5000) {
      return res.status(400).json({ error: "Сообщение пустое или слишком длинное." });
    }
    const prefix = "¡правило¡";
    if (message.trimStart().startsWith(prefix)) {
      const rule = message.trimStart().slice(prefix.length).trim();
      if (!rule) return res.status(400).json({ error: "После ¡правило¡ напиши текст правила." });
      if (rule.length > 2000) return res.status(400).json({ error: "Правило слишком длинное (максимум 2000 символов)." });
      await pool.query(`
        CREATE TABLE IF NOT EXISTS nova_system_rules (
          id BIGSERIAL PRIMARY KEY,
          rule_text TEXT NOT NULL UNIQUE,
          enabled BOOLEAN NOT NULL DEFAULT TRUE,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
      `);
      const saved = await pool.query(
        "INSERT INTO nova_system_rules (rule_text) VALUES ($1) ON CONFLICT (rule_text) DO NOTHING RETURNING id",
        [rule]
      );
      if (saved.rowCount === 0) return res.json({ ok: true, type: "system_rule", saved: false, reply: "Такое системное правило уже сохранено." });
      return res.json({ ok: true, type: "system_rule", saved: true, reply: "Системное правило сохранено отдельно от словаря. Оно будет передаваться модели после подключения слоя системных инструкций." });
    }
    return res.status(503).json({ error: "Обычный чат пока не подключён. Правила можно сохранять сообщением, начинающимся с ¡правило¡." });
  } catch (error) {
    next(error);
  }
});

app.use(express.static(path.join(__dirname, "../public"), {
  index: false,
  etag: true,
  maxAge: process.env.NODE_ENV === "production" ? "1h" : 0
}));

app.get("/", (_req, res) => {
  res.sendFile(path.join(__dirname, "../public/index.html"));
});

app.use((err, _req, res, _next) => {
  console.error("Request failed:", err?.message ?? "unknown error");
  res.status(500).json({ error: "Internal server error" });
});

const port = Number(process.env.PORT || 3000);
const server = app.listen(port, "0.0.0.0", () => {
  console.log(`NOVA API listening on port ${port}`);
});

async function shutdown() {
  server.close(async () => {
    await pool.end();
    process.exit(0);
  });
}
process.on("SIGTERM", shutdown);
process.on("SIGINT", shutdown);
