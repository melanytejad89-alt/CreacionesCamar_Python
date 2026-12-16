import React, { useEffect, useState } from 'react';
import 'bootstrap/dist/css/bootstrap.min.css';
import { Link, useNavigate } from 'react-router-dom';
import { validarCampoRegistro, validarRegistroCompleto } from '../../utils/validacionesRegistro';
import { authRequest } from '../../utils/authApi';

export default function RegisterForm() {
  const [formData, setFormData] = useState({
    nombres: '',
    apellidos: '',
    nuip: '',
    tipoDocumento: '',
    email: '',
    telefono: '',
    password: '',
    confirmPassword: '',
  });
  const [error, setError] = useState('');
  const [fieldErrors, setFieldErrors] = useState({});
  const [loading, setLoading] = useState(false);
  const [tiposDocumento, setTiposDocumento] = useState([]);
  const navigate = useNavigate();

  useEffect(() => {
    fetch('http://localhost:8080/api/tipo-documentos')
      .then((response) => {
        if (!response.ok) throw new Error('No se pudieron cargar los tipos de documento.');
        return response.json();
      })
      .then(setTiposDocumento)
      .catch((loadError) => {
        setError(loadError.message || 'No se pudieron cargar los tipos de documento.');
      });
  }, []);

  const handleChange = (e) => {
    const { name, value } = e.target;
    let nextValue = value;
    let tipoDocumentoNombre = formData.tipoDocumentoNombre;
    if (name === 'tipoDocumento') {
      tipoDocumentoNombre = tiposDocumento.find((tipo) => String(tipo.idTipo) === String(value))?.tipo || '';
      nextValue = value;
    }
    const nextFormData = { ...formData, [name]: nextValue, tipoDocumentoNombre };
    setFormData((prev) => ({
      ...prev,
      [name]: nextValue,
      ...(name === 'tipoDocumento' ? { tipoDocumentoNombre } : {}),
    }));
    setFieldErrors((prev) => ({
      ...prev,
      [name]: validarCampoRegistro(name, value, nextFormData),
    }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    const errores = validarRegistroCompleto(formData);
    if (!formData.tipoDocumento) {
      errores.tipoDocumento = 'Selecciona un tipo de documento.';
    }
    setFieldErrors(errores);

    if (Object.keys(errores).length > 0) {
      const mensaje = Object.values(errores)[0];
      setError(mensaje);
      setLoading(false);
      return;
    }

    try {
      await authRequest('/register/', {
        method: 'POST',
        body: JSON.stringify({
          nombres: formData.nombres,
          apellidos: formData.apellidos,
          nuip: formData.nuip,
          tipoDocumento: { idTipo: Number(formData.tipoDocumento) },
          email: formData.email,
          telefono: formData.telefono || '',
          password: formData.password,
        }),
      });

      navigate('/', {
        replace: true,
        state: { openLogin: true, registrationSuccess: true },
      });
    } catch (err) {
      setError(err.message || 'No se pudo conectar con el servidor de autenticación.');
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="container d-flex justify-content-center align-items-center login-container">
      <div className="col-12 col-sm-8 col-md-6 col-lg-5">
        <div className="card login-card text-center">
          <h5 className="mb-4 fw-bold">Crear cuenta</h5>

          {error && (
            <div className="app-validation-alert alert alert-danger mb-4">
              <i className="bi bi-exclamation-circle me-2"></i>
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit}>
            <div className="row g-3 mb-3 text-start">
              <div className="col-6">
                <label className="form-label">Nombres</label>
                <input
                  type="text"
                  name="nombres"
                  className="form-control"
                  value={formData.nombres}
                  onChange={handleChange}
                />
                {fieldErrors.nombres && <small className="register-field-error">{fieldErrors.nombres}</small>}
              </div>
              <div className="col-6">
                <label className="form-label">Apellidos</label>
                <input
                  type="text"
                  name="apellidos"
                  className="form-control"
                  value={formData.apellidos}
                  onChange={handleChange}
                />
                {fieldErrors.apellidos && <small className="register-field-error">{fieldErrors.apellidos}</small>}
              </div>
            </div>

            <div className="mb-3 text-start">
              <label className="form-label">Tipo de documento</label>
              <select
                name="tipoDocumento"
                className="form-select"
                value={formData.tipoDocumento}
                onChange={handleChange}
              >
                <option value="">Selecciona tipo de documento</option>
                {tiposDocumento.map((tipo) => (
                  <option key={tipo.idTipo} value={tipo.idTipo}>{tipo.tipo}</option>
                ))}
              </select>
              {fieldErrors.tipoDocumento && <small className="register-field-error">{fieldErrors.tipoDocumento}</small>}
            </div>

            <div className="mb-3 text-start">
              <label className="form-label">Número de documento</label>
              <input
                type="text"
                name="nuip"
                className="form-control"
                value={formData.nuip}
                onChange={handleChange}
                maxLength="15"
                inputMode={/pasaporte|extranj/i.test(formData.tipoDocumentoNombre || '') ? 'text' : 'numeric'}
                placeholder={/pasaporte|extranj/i.test(formData.tipoDocumentoNombre || '') ? 'Letras y números' : 'Solo números'}
              />
              {fieldErrors.nuip && <small className="register-field-error">{fieldErrors.nuip}</small>}
            </div>

            <div className="mb-3 text-start">
              <label className="form-label">Email</label>
              <input
                type="text"
                name="email"
                className="form-control"
                value={formData.email}
                onChange={handleChange}
              />
              {fieldErrors.email && <small className="register-field-error">{fieldErrors.email}</small>}
            </div>

            <div className="mb-3 text-start">
              <label className="form-label">Teléfono</label>
              <input
                type="tel"
                name="telefono"
                className="form-control"
                value={formData.telefono}
                onChange={handleChange}
              />
              {fieldErrors.telefono && <small className="register-field-error">{fieldErrors.telefono}</small>}
            </div>

            <div className="mb-3 text-start">
              <label className="form-label">Contraseña</label>
              <input
                type="password"
                name="password"
                className="form-control"
                value={formData.password}
                onChange={handleChange}
              />
              {fieldErrors.password && <small className="register-field-error">{fieldErrors.password}</small>}
            </div>

            <div className="mb-4 text-start">
              <label className="form-label">Confirmar contraseña</label>
              <input
                type="password"
                name="confirmPassword"
                className="form-control"
                value={formData.confirmPassword}
                onChange={handleChange}
              />
              {fieldErrors.confirmPassword && <small className="register-field-error">{fieldErrors.confirmPassword}</small>}
            </div>

            <button type="submit" className="btn btn-main w-100 mb-3" disabled={loading}>
              {loading ? 'Creando cuenta...' : 'Crear cuenta'}
            </button>
          </form>

          <div className="text-center mt-2">
            <p className="text-muted mb-2">¿Ya tienes cuenta?</p>
            <Link to="/login" className="d-block text-muted small">Iniciar sesión</Link>
          </div>
        </div>
      </div>
    </div>
  );
}
