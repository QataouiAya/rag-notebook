const API = "http://localhost:8000/api";

export async function api(path, { method = "GET", body, form } = {}) {
  const headers = {};
  const token = sessionStorage.getItem("token");
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body) headers["Content-Type"] = "application/json";
  let res;
  try {
    res = await fetch(API + path, { method, headers, body: form || (body && JSON.stringify(body)) });
  } catch {
    throw new Error("Serveur injoignable. Vérifiez que le backend est démarré.");
  }
  if (res.status === 401 && token) {
    sessionStorage.removeItem("token");
    location.reload();
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Vérifiez les champs saisis.");
  return data;
}
