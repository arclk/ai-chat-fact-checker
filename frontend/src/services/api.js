const API_URL = 'http://localhost:8000/api';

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

// Funzione principale per inviare query
export async function sendQuery(query, files = []) {
  const formData = new FormData();
  formData.append('query', query);
  formData.append('session_id', getSessionId()); // Aggiungi session_id
  
  files.forEach(file => {
    formData.append('files', file);
  });

  const response = await fetch(`${API_URL}/query`, {
    method: 'POST',
    body: formData,
    // Aggiungi header per identificare il client
    headers: {
      'X-Client-Id': getClientId(),
      'X-Session-Id': getSessionId()
    }
  });

  if (!response.ok) {
    throw await toApiError(response);
  }

  const data = await response.json();
  
  // Aggiorna session_id se il server ne manda uno nuovo
  if (data.session_id && data.session_id !== sessionId) {
    sessionId = data.session_id;
    localStorage.setItem('chat_session_id', sessionId);
  }
  
  return data;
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

function getClientId() {
  let clientId = localStorage.getItem('client_id');
  if (!clientId) {
    clientId = 'client_' + Math.random().toString(36).substr(2, 9);
    localStorage.setItem('client_id', clientId);
  }
  return clientId;
}

// Health check
export async function getHealth() {
  const response = await fetch(`${API_URL}/health`);
  return response.json();
}

// Funzione per pulire la sessione
export async function clearSession() {
  try {
    const response = await fetch(`${API_URL}/session/${getSessionId()}/clear`, {
      method: 'POST',
      headers: {
        'X-Session-Id': getSessionId()
      }
    });
    
    if (response.ok) {
      resetSession(); // Crea nuova sessione locale
    }
    
    return response.ok;
  } catch (error) {
    console.error('Error clearing session:', error);
    return false;
  }
}