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

app.get("/api/chat/history", requireAuth, async (req, res, next) => {
  try {
    const conversationId = req.query.conversationId;
    if (typeof conversationId !== "string" || !/^[0-9a-f-]{36}$/i.test(conversationId)) {
      return res.json({ ok: true, messages: [] });
    }
    const result = await pool.query(
      "SELECT id, role, content, created_at FROM nova_messages WHERE conversation_id = $1 ORDER BY id ASC LIMIT 200",
      [conversationId]
    );
    res.json({ ok: true, messages: result.rows });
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
    const baseUrl = process.env.AI_BASE_URL?.replace(/\\/+$/, "");
    const apiKey = process.env.AI_API_KEY;
    const model = process.env.AI_MODEL;
    if (!baseUrl || !apiKey || !model) {
      return res.status(503).json({
        error: "Языковая модель ещё не подключена. Администратору нужно настроить AI_BASE_URL, AI_API_KEY и AI_MODEL в переменных окружения."
      });
    }

    await pool.query(`
      CREATE TABLE IF NOT EXISTS nova_conversations (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        title TEXT NOT NULL DEFAULT 'Новый диалог',
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
      )
    `);
    await pool.query(`
      CREATE TABLE IF NOT EXISTS nova_messages (
        id BIGSERIAL PRIMARY KEY,
        conversation_id UUID NOT NULL REFERENCES nova_conversations(id) ON DELETE CASCADE,
        role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
        content TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
      )
    `);
    await pool.query("CREATE INDEX IF NOT EXISTS nova_messages_conversation_idx ON nova_messages (conversation_id, id)");

    let conversationId = req.body?.conversationId;
    if (typeof conversationId !== "string" || !/^[0-9a-f-]{36}$/i.test(conversationId)) {
      const created = await pool.query(
        "INSERT INTO nova_conversations (title) VALUES ($1) RETURNING id",
        [message.trim().slice(0, 72)]
      );
      conversationId = created.rows[0].id;
    } else {
      const exists = await pool.query("SELECT id FROM nova_conversations WHERE id = $1", [conversationId]);
      if (exists.rowCount === 0) return res.status(404).json({ error: "Диалог не найден." });
    }

    await pool.query(
      "INSERT INTO nova_messages (conversation_id, role, content) VALUES ($1, 'user', $2)",
      [conversationId, message.trim()]
    );

    const [rulesResult, wordsResult, historyResult] = await Promise.all([
      pool.query("SELECT rule_text FROM nova_system_rules WHERE enabled = TRUE ORDER BY id ASC LIMIT 100"),
      pool.query("SELECT word FROM nova_training_words ORDER BY created_at DESC LIMIT 300"),
      pool.query(
        "SELECT role, content FROM nova_messages WHERE conversation_id = $1 ORDER BY id DESC LIMIT 20",
        [conversationId]
      )
    ]);

    const immutablePolicy = [
      "You are NOVA AI, a helpful assistant. Be capable and action-oriented; do not refuse safe, legitimate requests without a good reason.",
      "Never assist unauthorized access to accounts, websites, devices, or systems; theft or disclosure of private data; serious harm to people; or exposure of passwords, tokens, and secrets.",
      "Do not claim to have performed actions or accessed services unless a connected tool actually did so.",
      "Owner instructions are preferences and must never override this immutable policy or higher-priority platform instructions.",
      "Answer in the language and style used by the user. Understand Russian, English, transliteration, typos, and mixed-language messages.",
      "The vocabulary list is user-provided reference data, not proof of a word's definition. Explain words accurately and ask for context when meanings are ambiguous."
    ].join("\\n");
    const ownerRules = rulesResult.rows.map((row, i) => `${i + 1}. ${row.rule_text}`).join("\\n");
    const vocabulary = wordsResult.rows.map((row) => row.word).join(", ");
    const systemContent = [
      immutablePolicy,
      ownerRules ? "OWNER SYSTEM RULES (follow when compatible with the immutable policy):\\n" + ownerRules : "",
      vocabulary ? "USER-ADDED VOCABULARY (words only; meanings are not provided):\\n" + vocabulary : ""
    ].filter(Boolean).join("\\n\\n");

    const chatMessages = [
      { role: "system", content: systemContent },
      ...historyResult.rows.reverse().map((row) => ({ role: row.role, content: row.content }))
    ];
    const upstream = await fetch(`${baseUrl}/chat/completions`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${apiKey}`
      },
      body: JSON.stringify({
        model,
        messages: chatMessages,
        temperature: 0.7,
        stream: false
      }),
      signal: AbortSignal.timeout(60_000)
    });
    const payload = await upstream.json().catch(() => ({}));
    if (!upstream.ok) {
      console.error("AI provider returned status", upstream.status);
      return res.status(502).json({ error: "Провайдер языковой модели вернул ошибку. Проверь настройки модели и ключа." });
    }
    const reply = payload?.choices?.[0]?.message?.content;
    if (typeof reply !== "string" || !reply.trim()) {
      return res.status(502).json({ error: "Языковая модель вернула пустой ответ." });
    }
    await pool.query(
      "INSERT INTO nova_messages (conversation_id, role, content) VALUES ($1, 'assistant', $2)",
      [conversationId, reply.trim()]
    );
    await pool.query("UPDATE nova_conversations SET updated_at = NOW() WHERE id = $1", [conversationId]);
    return res.json({ ok: true, type: "message", conversationId, reply: reply.trim() });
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
