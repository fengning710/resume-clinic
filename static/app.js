/* 公共 API 封装：自动带 token，401 时踢回登录页 */
const TOKEN_KEY = 'rc_token';

function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

function setToken(token) {
  localStorage.setItem(TOKEN_KEY, token);
}

function clearToken() {
  localStorage.removeItem(TOKEN_KEY);
}

async function api(path, { method = 'GET', body, formData } = {}) {
  const headers = {};
  const token = getToken();
  if (token) headers['Authorization'] = 'Bearer ' + token;
  if (body) headers['Content-Type'] = 'application/json';
  const resp = await fetch('/api' + path, {
    method,
    headers,
    body: body ? JSON.stringify(body) : formData,
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    if (resp.status === 401 && !location.pathname.endsWith('index.html')) {
      clearToken();
      location.href = '/static/index.html';
    }
    const err = new Error(typeof data.detail === 'string' ? data.detail : '请求失败');
    err.status = resp.status;
    throw err;
  }
  return data;
}

/* 顶部导航（登录后页面共用） */
function renderNav(username) {
  const nav = document.getElementById('nav');
  if (!nav) return;
  nav.innerHTML = `
    <span class="nav-brand">AI 简历门诊</span>
    <span class="nav-user">👤 ${username || ''}</span>
    <a href="/static/resumes.html">我的简历</a>
    <a href="#" id="logout">退出</a>`;
  document.getElementById('logout').addEventListener('click', (e) => {
    e.preventDefault();
    clearToken();
    location.href = '/static/index.html';
  });
}
