/* 设计预览共用层：与正式版 app.js 保持相同接口，token 已由 mock.js 注入 */
const TOKEN_KEY = "rc_token";

function getToken() { return localStorage.getItem(TOKEN_KEY); }
function setToken(t) { localStorage.setItem(TOKEN_KEY, t); }
function clearToken() { localStorage.removeItem(TOKEN_KEY); }

async function api(path, opts) {
  const headers = {};
  const token = getToken();
  if (token) headers["Authorization"] = "Bearer " + token;
  if (opts && opts.body) headers["Content-Type"] = "application/json";
  const resp = await fetch("/api" + path, {
    method: (opts && opts.method) || "GET",
    headers,
    body: opts && opts.body ? JSON.stringify(opts.body) : opts && opts.formData,
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    const err = new Error(typeof data.detail === "string" ? data.detail : "请求失败");
    err.status = resp.status;
    throw err;
  }
  return data;
}

function escapeHtml(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function renderNav(username) {
  const nav = document.getElementById("nav");
  if (!nav) return;
  nav.innerHTML = `
    <span class="nav-brand">🩺 AI 简历门诊</span>
    <a href="resumes.html">我的简历</a>
    <span class="nav-user">👤 ${escapeHtml(username || "")}</span>
    <a href="index.html" onclick="clearToken()">退出</a>`;
}

function fmtDate(s) {
  if (!s) return "";
  const str = String(s).replace("T", " ");
  // 库中存 UTC（"YYYY-MM-DD HH:MM" 或 ISO），按 UTC 解析后转浏览器本地时区显示
  const d = new Date(str.includes(" ") ? str.replace(" ", "T") + "Z" : str);
  if (isNaN(d.getTime())) return str; // 解析不了（如 mock 的"刚刚"）原样返回
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}
