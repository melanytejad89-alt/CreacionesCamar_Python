const AUTH_API_URL = (import.meta.env.VITE_AUTH_API_URL || 'http://localhost:8080/api/auth').replace(/\/+$/, '');

export async function authRequest(path, options = {}) {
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
