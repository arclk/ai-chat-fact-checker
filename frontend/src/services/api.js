const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api';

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

function jsonBody(method, data) {
  return {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  };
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

export function documentFileUrl(documentId) {
  return `${API_URL}/documents/${documentId}/file`;
}

// Health check
export function getHealth() {
  return request('/health');
}
