const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api';
const TOKEN_KEY = 'auth_token';

// ============= Token di accesso =============

let authToken = readToken();
let unauthorizedHandler = null;

function readToken() {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function getToken() {
  return authToken;
}

export function setToken(token) {
  authToken = token;
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    // storage non disponibile: il token resta valido solo in memoria
  }
}

// Chiamato quando il backend risponde 401 (token scaduto o non valido)
export function onUnauthorized(handler) {
  unauthorizedHandler = handler;
}

// Errore con il messaggio restituito dal backend (campo "detail" di FastAPI)
export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

async function toApiError(response) {
  let message = `Errore del server (${response.status})`;
  try {
    const body = await response.json();
    if (typeof body.detail === 'string') message = body.detail;
  } catch {
    // risposta non JSON: teniamo il messaggio generico
  }
  return new ApiError(message, response.status);
}

async function rawRequest(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (authToken) headers.Authorization = `Bearer ${authToken}`;

  const response = await fetch(`${API_URL}${path}`, { ...options, headers });
  if (!response.ok) {
    const error = await toApiError(response);
    if (response.status === 401 && authToken && unauthorizedHandler) {
      unauthorizedHandler();
    }
    throw error;
  }
  return response;
}

async function request(path, options = {}) {
  const response = await rawRequest(path, options);
  return response.status === 204 ? null : response.json();
}

function jsonBody(method, data) {
  return {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  };
}

// ============= Autenticazione =============

export function login(email, password) {
  return request('/auth/login', jsonBody('POST', { email, password }));
}

export function register(email, password) {
  return request('/auth/register', jsonBody('POST', { email, password }));
}

export function getMe() {
  return request('/auth/me');
}

// ============= Chat =============

// Senza conversationId il backend crea una nuova conversazione
export function sendQuery(query, { conversationId = null, documentIds = [] } = {}) {
  return request('/query', jsonBody('POST', {
    query,
    conversation_id: conversationId,
    document_ids: documentIds,
  }));
}

// ============= Conversazioni =============

export function listConversations() {
  return request('/conversations');
}

export function getConversation(conversationId) {
  return request(`/conversations/${conversationId}`);
}

export function updateConversation(conversationId, data) {
  return request(`/conversations/${conversationId}`, jsonBody('PATCH', data));
}

export function deleteConversation(conversationId) {
  return request(`/conversations/${conversationId}`, { method: 'DELETE' });
}

// ============= Documenti =============

export function listDocuments() {
  return request('/documents');
}

export function uploadDocuments(files) {
  const formData = new FormData();
  files.forEach((file) => formData.append('files', file));
  return request('/documents', { method: 'POST', body: formData });
}

export function deleteDocument(documentId) {
  return request(`/documents/${documentId}`, { method: 'DELETE' });
}

// Il PDF richiede il token, quindi lo scarichiamo e lo apriamo come blob.
// La finestra va aperta subito (nel click) per non essere bloccata dal browser.
export async function openDocumentFile(documentId) {
  const win = window.open('', '_blank');
  try {
    const response = await rawRequest(`/documents/${documentId}/file`);
    const url = URL.createObjectURL(await response.blob());
    if (win) win.location.href = url;
    else window.location.href = url;
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  } catch (error) {
    win?.close();
    throw error;
  }
}

// Health check
export function getHealth() {
  return request('/health');
}
