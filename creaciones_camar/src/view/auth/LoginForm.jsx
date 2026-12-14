import React, { useState } from 'react';
import 'bootstrap/dist/css/bootstrap.min.css';
import { Link, useNavigate } from 'react-router-dom';
import { authRequest } from '../../utils/authApi';

const getHomeRouteByRole = (rol) => {
  const role = String(rol || '').trim().toLowerCase();

  if (role === 'admin') return '/admin';
  if (role === 'empleado') return '/empleado';
  return '/cliente/catalogo';
};

export default function LoginForm({ initialRecovery = false }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [loading, setLoading] = useState(false);
  const [recoveryMode, setRecoveryMode] = useState(initialRecovery);
  const navigate = useNavigate();

  const handleRecoverySubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    setLoading(true);

    try {
      const data = await authRequest('/password-reset/request/', {
        method: 'POST',
        body: JSON.stringify({ email }),
      });
      setSuccess(data.message);
    } catch (err) {
      setError(err.message || 'No se pudo solicitar la recuperación.');
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');

    if (!email.trim() || !password) {
      const message = 'El correo y la contraseña son obligatorios.';
      setError(message);
      return;
    }

    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      setError('Correo o contraseña incorrectos.');
      return;
    }

    setLoading(true);

    try {
      const data = await authRequest('/login/', {
        method: 'POST',
        body: JSON.stringify({ email, password }),
      });

      const usuario = { ...data.user, token: data.token };
      localStorage.setItem('user', JSON.stringify(usuario));
      localStorage.setItem('usuario', JSON.stringify(usuario));
      localStorage.setItem('token', data.token);

      navigate(getHomeRouteByRole(data.user?.rol));
    } catch (err) {
      setError(err.message || 'No se pudo conectar con el servidor de autenticación.');
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="container d-flex justify-content-center align-items-center login-container">
      <div className="col-12 col-sm-8 col-md-6 col-lg-4">
        <div className="card login-card text-center">
          <h5 className="mb-4 fw-bold">
            {recoveryMode ? 'Recuperar contraseña' : 'Inicia sesión en Creaciones Camar'}
          </h5>

          {recoveryMode && (
            <p className="text-muted small mb-4">
              Ingresa el correo de tu cuenta y te enviaremos un enlace seguro para restablecerla.
            </p>
          )}

          {error && (
            <div className="app-validation-alert alert alert-danger mb-4">
              <i className="bi bi-exclamation-circle me-2"></i>
              {error}
            </div>
          )}

          {success && (
            <div className="app-validation-alert alert alert-success mb-4" role="status">
              {success}
            </div>
          )}

          {recoveryMode ? (
            <>
              <form onSubmit={handleRecoverySubmit}>
                <div className="mb-4 text-start">
                  <label className="form-label" htmlFor="login-recovery-email">Correo electrónico</label>
                  <input
                    id="login-recovery-email"
                    type="email"
                    className="form-control"
                    autoComplete="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="tu@email.com"
                  />
                </div>

                <button type="submit" className="btn btn-main w-100 mb-3" disabled={loading}>
                  {loading ? 'Enviando...' : 'Enviar enlace de recuperación'}
                </button>
              </form>

              <button
                type="button"
                className="btn btn-link text-muted small text-decoration-none"
                onClick={() => {
                  setRecoveryMode(false);
                  setError('');
                  setSuccess('');
                }}
              >
                Volver a iniciar sesión
              </button>
            </>
          ) : (
            <>
              <form onSubmit={handleSubmit}>
                <div className="mb-3 text-start">
                  <label className="form-label" htmlFor="login-email">Correo</label>
                  <input
                    id="login-email"
                    type="email"
                    className="form-control"
                    autoComplete="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="tu@email.com"
                  />
                </div>

                <div className="mb-4 text-start">
                  <label className="form-label" htmlFor="login-password">Contraseña</label>
                  <input
                    id="login-password"
                    type="password"
                    className="form-control"
                    autoComplete="current-password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Contraseña"
                  />
                </div>

                <button type="submit" className="btn btn-main w-100 mb-3" disabled={loading}>
                  {loading ? 'Iniciando sesión...' : 'Iniciar sesión'}
                </button>
              </form>

              <div className="mb-2">
                <button
                  type="button"
                  className="btn btn-link text-muted small text-decoration-none"
                  onClick={() => {
                    setRecoveryMode(true);
                    setPassword('');
                    setError('');
                    setSuccess('');
                  }}
                >
                  ¿Olvidaste tu contraseña?
                </button>
              </div>

              <div className="mt-2 text-center">
                <p className="text-muted small mb-1">
                  ¿No tienes cuenta? <Link to="/register" className="text-muted">Crear cuenta</Link>
                </p>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
