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
  if (token !== authToken) clearImageUrls();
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

// Evento Server-Sent Events: righe "event: nome" e "data: json"
function parseEvent(block) {
  let event = 'message';
  const data = [];
  for (const line of block.split('\n')) {
    if (line.startsWith('event:')) event = line.slice(6).trim();
    else if (line.startsWith('data:')) data.push(line.slice(5).trimStart());
  }
  return { event, data: data.length ? JSON.parse(data.join('\n')) : null };
}

// Domanda con risposta in streaming. onImages riceve le immagini che la
// risposta può inserire, onDelta il testo man mano che viene generato; la
// promise si risolve con la risposta completa (answer, sources, images,
// conversation_id, message_id, cached).
// Senza conversationId il backend crea una nuova conversazione.
// EventSource non permette POST né header, quindi leggiamo lo stream con fetch.
export async function streamQuery(
  query,
  { conversationId = null, documentIds = [], onDelta, onImages } = {},
) {
  const response = await rawRequest('/query/stream', jsonBody('POST', {
    query,
    conversation_id: conversationId,
    document_ids: documentIds,
  }));

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value.replace(/\r\n/g, '\n');

    let end;
    while ((end = buffer.indexOf('\n\n')) !== -1) {
      const { event, data } = parseEvent(buffer.slice(0, end));
      buffer = buffer.slice(end + 2);

      if (event === 'delta') onDelta?.(data.text);
      else if (event === 'images') onImages?.(data.images);
      else if (event === 'done') return data;
      else if (event === 'error') throw new ApiError(data.detail, data.status_code);
    }
  }
  throw new ApiError('La risposta si è interrotta prima di essere completata.', 502);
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

// Riassunto e argomenti del documento scritti da Claude, con le pagine che li coprono
export function getDocumentWiki(documentId) {
  return request(`/documents/${documentId}/wiki`);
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

// Le immagini dei documenti richiedono il token: ognuna viene scaricata una
// volta sola e mostrata da un URL locale
const imageUrls = new Map();

export function getImageUrl(documentId, imageId) {
  const key = `${documentId}/${imageId}`;
  if (!imageUrls.has(key)) {
    const url = rawRequest(`/documents/${documentId}/images/${imageId}`)
      .then((response) => response.blob())
      .then((blob) => URL.createObjectURL(blob));
    url.catch(() => imageUrls.delete(key)); // in caso di errore si riprova la volta dopo
    imageUrls.set(key, url);
  }
  return imageUrls.get(key);
}

function clearImageUrls() {
  for (const url of imageUrls.values()) {
    url.then((objectUrl) => URL.revokeObjectURL(objectUrl), () => {});
  }
  imageUrls.clear();
}

// Health check
export function getHealth() {
  return request('/health');
}
