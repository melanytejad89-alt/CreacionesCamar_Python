const configuredAuthApiUrl = (import.meta.env.VITE_AUTH_API_URL || '').trim();
const AUTH_API_URL = (
  configuredAuthApiUrl || (import.meta.env.DEV ? 'http://localhost:8080/api/auth' : '')
).replace(/\/+$/, '');

export async function authRequest(path, options = {}) {
  if (!AUTH_API_URL) {
    throw new Error('Configura VITE_AUTH_API_URL para conectar con el servicio de autenticación.');
  }

  const response = await fetch(`${AUTH_API_URL}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
  });

  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error('El servicio de autenticación devolvió una respuesta no válida.');
  }

  if (!response.ok) {
    throw new Error(data.message || 'No se pudo completar la solicitud de autenticación.');
  }

  return data;
}
