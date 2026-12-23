import express from "express";
import mysql from "mysql2/promise";

const app = express();
const port = Number(process.env.PORT || 3000);

function dsnToConfig(dsn) {
  // Accept a SQLAlchemy-style DSN (e.g. mysql+pymysql://user:pass@host:3306/db)
  const u = new URL(dsn.replace(/^[a-z0-9+]+:\/\//, "mysql://"));
  return {
    host: u.hostname,
    port: Number(u.port || 3306),
    user: decodeURIComponent(u.username || ""),
    password: decodeURIComponent(u.password || ""),
    database: u.pathname.slice(1),
  };
}

app.use(express.json());

app.get("/health", (req, res) => {
  res.json({ status: "ok" });
});

app.get("/api/hello", (req, res) => {
  res.json({ message: "hello from backend" });
});

app.get("/api/items", async (req, res) => {
  const dsn = process.env.DB_DSN;
  if (!dsn) {
    return res.status(503).json({ error: "DB_DSN not set" });
  }
  try {
    const conn = await mysql.createConnection(dsnToConfig(dsn));
    const [rows] = await conn.query("SELECT 1 AS ok");
    await conn.end();
    res.json({ ok: true, rows });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.listen(port, () => {
  console.log(`backend listening on ${port}`);
});
