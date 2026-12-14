import { useState } from 'react';
import { authRequest } from '../../utils/authApi';

const PASSWORD_PATTERN = /^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).{8,}$/;

export default function RestablecerContrasena({ token, onSuccess, onBackToLogin }) {
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError('');
    setSuccess('');

    if (!PASSWORD_PATTERN.test(password)) {
      setError('La contraseña debe tener mínimo 8 caracteres e incluir mayúscula, minúscula y número.');
      return;
    }
    if (password !== confirmPassword) {
      setError('Las contraseñas no coinciden.');
      return;
    }

    setLoading(true);
    try {
      const response = await authRequest('/password-reset/confirm/', {
        method: 'POST',
        body: JSON.stringify({ token, password, confirmPassword }),
      });
      setSuccess(response.message);
      setPassword('');
      setConfirmPassword('');
      onSuccess();
    } catch (requestError) {
      setError(requestError.message || 'No se pudo cambiar la contraseña.');
    } finally {
      setLoading(false);
    }
  };

  if (success) {
    return (
      <>
        <div className="login-modal__success" role="status">{success}</div>
        <button type="button" className="login-modal__submit" onClick={onBackToLogin}>
          Ir a iniciar sesión
        </button>
      </>
    );
  }

  if (!token) {
    return (
      <>
        <div className="login-modal__error" role="alert">
          El enlace no es válido o ha expirado. Vuelve a solicitar uno desde «¿Olvidaste tu contraseña?».
        </div>
        <button type="button" className="login-modal__switch" onClick={onBackToLogin}>
          Volver al inicio
        </button>
      </>
    );
  }

  return (
    <>
      {error && <div className="login-modal__error" role="alert">{error}</div>}

      <form onSubmit={handleSubmit}>
        <label htmlFor="reset-new-password">Nueva contraseña</label>
        <input
          id="reset-new-password"
          type="password"
          autoComplete="new-password"
          minLength="8"
          required
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          placeholder="Mínimo 8 caracteres"
        />

        <label htmlFor="reset-confirm-password">Confirmar contraseña</label>
        <input
          id="reset-confirm-password"
          type="password"
          autoComplete="new-password"
          minLength="8"
          required
          value={confirmPassword}
          onChange={(event) => setConfirmPassword(event.target.value)}
          placeholder="Repite tu contraseña"
        />

        <button type="submit" className="login-modal__submit" disabled={loading}>
          {loading ? 'Actualizando...' : 'Guardar nueva contraseña'}
        </button>
      </form>

      <button type="button" className="login-modal__switch" onClick={onBackToLogin}>
        Volver a iniciar sesión
      </button>
    </>
  );
}
