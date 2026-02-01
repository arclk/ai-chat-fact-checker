const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api';

// Gestione Session ID
let sessionId = localStorage.getItem('chat_session_id');

// Genera nuovo session ID se non esiste
if (!sessionId) {
  sessionId = generateSessionId();
  localStorage.setItem('chat_session_id', sessionId);
}

function generateSessionId() {
  return 'session_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
}

// Funzione per ottenere/creare session ID
export function getSessionId() {
  return sessionId;
}

// Funzione per resettare la sessione
export function resetSession() {
  sessionId = generateSessionId();
  localStorage.setItem('chat_session_id', sessionId);
  return sessionId;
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

async function request(path, options = {}) {
  const response = await fetch(`${API_URL}${path}`, options);
  if (!response.ok) {
    throw await toApiError(response);
  }
  return response.status === 204 ? null : response.json();
}

// Funzione principale per inviare query
export async function sendQuery(query, documentIds = []) {
  const data = await request('/query', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      query,
      session_id: getSessionId(),
      document_ids: documentIds,
    }),
  });

  // Aggiorna session_id se il server ne manda uno nuovo
  if (data.session_id && data.session_id !== sessionId) {
    sessionId = data.session_id;
    localStorage.setItem('chat_session_id', sessionId);
  }

  return data;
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

export function documentFileUrl(documentId) {
  return `${API_URL}/documents/${documentId}/file`;
}

// Health check
export function getHealth() {
  return request('/health');
}

// Funzione per pulire la sessione
export async function clearSession() {
  try {
    await request(`/session/${getSessionId()}/clear`, { method: 'POST' });
    resetSession(); // Crea nuova sessione locale
    return true;
  } catch (error) {
    console.error('Error clearing session:', error);
    return false;
  }
}
