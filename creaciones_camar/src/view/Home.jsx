import { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import './Home.css';
import { validarCampoRegistro, validarRegistroCompleto } from '../utils/validacionesRegistro';
import { authRequest } from '../utils/authApi';
import RestablecerContrasena from './auth/RestablecerContrasena';

const productos = [
  {
    categoria: 'Deportiva',
    nombre: 'Chaqueta deportiva',
    precio: '$120.000',
    imagen: 'https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcSxVcuU1LPIx39RyZbavET77zpepMW8kpWuWHv2m7gNOnto_cIUlmyJCLw&s=10',
  },
  {
    categoria: 'Cuero',
    nombre: 'Chaqueta de cuero',
    precio: '$200.000',
    imagen: 'https://genomacol.com/cdn/shop/files/IMG_9168.jpg?v=1743399397',
  },
  {
    categoria: 'Denim',
    nombre: 'Chaqueta denim',
    precio: '$145.000',
    imagen: 'https://americaneagle.vtexassets.com/arquivos/ids/8541809-800-auto?v=638914021549400000&width=800&height=auto&aspect=true',
  },
];

const valores = [
  { icono: '✓', titulo: 'Calidad garantizada' },
  { icono: '★', titulo: 'Atención personalizada' },
  { icono: '◈', titulo: 'Diseños exclusivos' },
  { icono: '⌁', titulo: 'Compromiso y confianza' },
];

const getHomeRouteByRole = (rol) => {
  const role = String(rol || '').trim().toLowerCase();

  if (role === 'admin') return '/admin';
  if (role === 'empleado') return '/empleado';
  return '/cliente/catalogo';
};

export default function Home() {
  const location = useLocation();
  const navigate = useNavigate();
  const isResetRoute = location.pathname === '/restablecer-contrasena';
  const resetToken = new URLSearchParams(location.search).get('token') || '';
  const [loginOpen, setLoginOpen] = useState(Boolean(location.state?.openLogin));
  const isAuthModalOpen = loginOpen || isResetRoute;

  useEffect(() => {
    if (sessionStorage.getItem('salida-confirmada') !== 'true') return undefined;

    window.history.pushState(null, '', window.location.href);
    const impedirRegresoAlLogin = () => window.history.pushState(null, '', window.location.href);
    window.addEventListener('popstate', impedirRegresoAlLogin);

    return () => window.removeEventListener('popstate', impedirRegresoAlLogin);
  }, []);

  const closeLogin = () => {
    setLoginOpen(false);
    if (isResetRoute) navigate('/', { replace: true });
  };

  const returnToLogin = () => {
    setLoginOpen(true);
    if (isResetRoute) navigate('/', { replace: true, state: { openLogin: true } });
  };

  return (
    <main className="home-page">
      <header className="home-header">
        <a className="home-logo" href="#inicio" aria-label="Creaciones Camar, inicio">
          Creaciones Camar
        </a>

        <nav className="home-nav" aria-label="Navegación principal">
          <a href="#inicio">Inicio</a>
          <a href="#productos">Productos</a>
          <a href="#nosotros">Nosotros</a>
          <a href="#contacto">Contacto</a>
        </nav>

        <button type="button" className="home-login" onClick={() => setLoginOpen(true)}>Iniciar sesión</button>
      </header>

      <section className="home-hero" id="inicio">
        <div className="home-hero__content">
          <p className="home-eyebrow">Nueva colección 2026</p>
          <h1>Colección de <em>chaquetas</em></h1>
          <p className="home-hero__copy">
            Diseños exclusivos, materiales premium y la mejor calidad para cualquier ocasión.
          </p>
          <div className="home-actions">
            <a href="#productos" className="home-button home-button--solid">Ver catálogo</a>
            <button type="button" className="home-button home-button--light" onClick={() => setLoginOpen(true)}>Comprar ahora</button>
          </div>
        </div>
        <a className="home-scroll" href="#productos" aria-label="Explorar productos">
          <span>Explorar</span><span aria-hidden="true">↓</span>
        </a>
      </section>

      <section className="home-values" aria-label="Nuestros valores">
        {valores.map((valor) => (
          <div className="home-value" key={valor.titulo}>
            <span className="home-value__icon" aria-hidden="true">{valor.icono}</span>
            <span>{valor.titulo}</span>
          </div>
        ))}
      </section>

      <section className="home-products" id="productos">
        <div className="home-section-heading">
          <p className="home-eyebrow home-eyebrow--dark">Selección de temporada</p>
          <h2>Productos destacados</h2>
          <p>Prendas pensadas para acompañarte con estilo, comodidad y carácter.</p>
        </div>

        <div className="home-product-grid">
          {productos.map((producto) => (
            <article className="home-product-card" key={producto.nombre}>
              <div className="home-product-card__image-wrap">
                <img src={producto.imagen} alt={producto.nombre} />
                <span>{producto.categoria}</span>
              </div>
              <div className="home-product-card__body">
                <h3>{producto.nombre}</h3>
                <p>{producto.precio}</p>
                <button type="button" className="home-card-link" onClick={() => setLoginOpen(true)}>Ver más <span aria-hidden="true">↗</span></button>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="home-about" id="nosotros">
        <div className="home-about__label">Desde 2024</div>
        <div>
          <p className="home-eyebrow home-eyebrow--dark">Nuestra esencia</p>
          <h2>Hecho para expresar quién eres.</h2>
          <p>
            En Creaciones Camar diseñamos y fabricamos chaquetas con materiales de alta calidad,
            combinando elegancia, comodidad y durabilidad para crear prendas únicas.
          </p>
        </div>
      </section>

      <footer className="home-footer" id="contacto">
        <div>
          <p className="home-logo">Creaciones Camar</p>
          <p>Moda, calidad y estilo.</p>
        </div>
        
        <a href="mailto:creacionescamarsena@gmail.com">creacionescamarsena@gmail.com</a>
      </footer>

      {isAuthModalOpen && (
        <AuthModal
          key={isResetRoute ? 'reset' : 'home'}
          onClose={closeLogin}
          onBackToLogin={returnToLogin}
          registrationSuccess={location.state?.registrationSuccess}
          initialMode={isResetRoute ? 'reset' : 'login'}
          resetToken={resetToken}
        />
      )}
    </main>
  );
}

function AuthModal({ onClose, onBackToLogin, registrationSuccess = false, initialMode = 'login', resetToken = '' }) {
  const [mode, setMode] = useState(initialMode);
  const [resetCompleted, setResetCompleted] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [formData, setFormData] = useState({ nombres: '', apellidos: '', nuip: '', tipoDocumento: { idTipo: '' }, telefono: '', confirmPassword: '' });
  const [tiposDocumento, setTiposDocumento] = useState([]);
  const [fieldErrors, setFieldErrors] = useState({});
  const [error, setError] = useState('');
  const [success, setSuccess] = useState(
    registrationSuccess
      ? 'Tu cuenta fue creada. Escribe tu correo y contraseña para iniciar sesión.'
      : '',
  );
  const [loading, setLoading] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';

    const handleKeyDown = (event) => {
      if (event.key === 'Escape') onClose();
    };

    document.addEventListener('keydown', handleKeyDown);

    if (initialMode !== 'reset') {
      fetch('http://localhost:8080/api/tipo-documentos')
        .then((response) => response.json())
        .then((data) => setTiposDocumento(data))
        .catch((error) => console.error('Error al cargar tipos de documento:', error));
    }

    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [initialMode, onClose]);

  const changeMode = (nextMode) => {
    setMode(nextMode);
    setError('');
    setFieldErrors({});
    setSuccess('');
    setResetCompleted(false);
  };

  const handleRegisterChange = (event) => {
    const { name, value } = event.target;
    const nextFormData = { ...formData, [name]: value };
    setFormData(nextFormData);
    setFieldErrors((previous) => ({ ...previous, [name]: validarCampoRegistro(name, value, { ...nextFormData, password }) }));
  };

  const handleEmailChange = (event) => {
    const { value } = event.target;
    setEmail(value);
    setSuccess('');
    setFieldErrors((previous) => ({ ...previous, email: validarCampoRegistro('email', value) }));
  };

  const handlePasswordChange = (event) => {
    const { value } = event.target;
    setPassword(value);
    setSuccess('');
    setFieldErrors((previous) => ({
      ...previous,
      password: validarCampoRegistro('password', value),
      confirmPassword: formData.confirmPassword
        ? validarCampoRegistro('confirmPassword', formData.confirmPassword, { password: value })
        : '',
    }));
  };

  const handleLogin = async () => {
    if (!email.trim()) {
      throw new Error('El correo es obligatorio.');
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      throw new Error('Correo o contraseña incorrectos.');
    }
    if (!password) {
      throw new Error('La contraseña es obligatoria.');
    }

    const data = await authRequest('/login/', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });

    const usuario = { ...data.user, token: data.token };
    localStorage.setItem('user', JSON.stringify(usuario));
    localStorage.setItem('usuario', JSON.stringify(usuario));
    localStorage.setItem('token', data.token);
    sessionStorage.removeItem('salida-confirmada');
    navigate(getHomeRouteByRole(data.user?.rol));
  };

  const handleRecovery = async () => {
    if (!email.trim()) {
      throw new Error('El correo es obligatorio.');
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      throw new Error('Ingresa un correo válido.');
    }

    const data = await authRequest('/password-reset/request/', {
      method: 'POST',
      body: JSON.stringify({ email }),
    });
    setSuccess(data.message);
  };

  const handleRegister = async () => {
    const errores = validarRegistroCompleto({ ...formData, email, password });
    if (!formData.tipoDocumento?.idTipo) {
      errores.tipoDocumento = 'Selecciona un tipo de documento.';
    }
    if (Object.keys(errores).length) throw new Error(Object.values(errores)[0]);

    await authRequest('/register/', {
      method: 'POST',
      body: JSON.stringify({
        nombres: formData.nombres,
        apellidos: formData.apellidos,
        nuip: formData.nuip,
        tipoDocumento: formData.tipoDocumento,
        email,
        telefono: formData.telefono || '',
        password,
      }),
    });

    setFormData({
      nombres: '',
      apellidos: '',
      nuip: '',
      tipoDocumento: { idTipo: '' },
      telefono: '',
      confirmPassword: '',
    });
    setEmail('');
    setPassword('');
    setFieldErrors({});
    setMode('login');
    setSuccess('Tu cuenta fue creada. Escribe tu correo y contraseña para iniciar sesión.');
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError('');
    setSuccess('');
    setLoading(true);

    try {
      if (mode === 'login') await handleLogin();
      else if (mode === 'register') await handleRegister();
      else await handleRecovery();
    } catch (authError) {
      setError(authError.message || 'No se pudo conectar con el servidor');
      console.error(authError);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-modal" role="presentation" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <section className="login-modal__dialog" role="dialog" aria-modal="true" aria-labelledby="login-modal-title">
        <button
          type="button"
          className="login-modal__close"
          onClick={onClose}
          aria-label={mode === 'reset' ? 'Cerrar recuperación de contraseña' : 'Cerrar inicio de sesión'}
        >
          ×
        </button>
        <p className="home-eyebrow home-eyebrow--dark">
          {mode === 'login'
            ? 'Bienvenido de nuevo'
            : mode === 'recover'
              ? 'Recupera el acceso'
              : mode === 'reset'
                ? resetCompleted
                  ? 'Acceso actualizado'
                  : resetToken ? 'Seguridad de tu cuenta' : 'Enlace no válido'
                : 'Únete a nosotros'}
        </p>
        <h2 id="login-modal-title">
          {mode === 'login'
            ? 'Inicia sesión'
            : mode === 'recover'
              ? 'Recuperar contraseña'
              : mode === 'reset'
                ? resetCompleted
                  ? 'Contraseña actualizada'
                  : resetToken ? 'Crear nueva contraseña' : 'Enlace no válido'
                : 'Crear cuenta'}
        </h2>
        <p className="login-modal__intro">
          {mode === 'login'
            ? 'Accede a tu cuenta para continuar con tu compra.'
            : mode === 'recover'
              ? 'Escribe el correo de tu cuenta y te enviaremos un enlace seguro.'
              : mode === 'reset'
                ? resetCompleted
                  ? 'Ya puedes iniciar sesión con tu nueva contraseña.'
                  : resetToken
                    ? 'Elige una contraseña segura para volver a tu cuenta.'
                    : 'Solicita un nuevo enlace desde la opción de recuperación de contraseña.'
                : 'Regístrate para descubrir nuestras colecciones.'}
        </p>

        {mode === 'reset' ? (
          <RestablecerContrasena
            token={resetToken}
            onSuccess={() => {
              setResetCompleted(true);
              navigate(location.pathname, { replace: true });
            }}
            onBackToLogin={onBackToLogin}
          />
        ) : (
          <>
            {error && <div className="login-modal__error" role="alert">{error}</div>}
            {success && <div className="login-modal__success" role="status">{success}</div>}

            <form onSubmit={handleSubmit}>
              {mode === 'register' && (
                <div className="login-modal__names">
                  <div>
                    <label htmlFor="modal-nombres">Nombres</label>
                    <input id="modal-nombres" name="nombres" type="text" value={formData.nombres} onChange={handleRegisterChange} />
                    {fieldErrors.nombres && <small className="register-field-error">{fieldErrors.nombres}</small>}
                  </div>
                  <div>
                    <label htmlFor="modal-apellidos">Apellidos</label>
                    <input id="modal-apellidos" name="apellidos" type="text" value={formData.apellidos} onChange={handleRegisterChange} />
                    {fieldErrors.apellidos && <small className="register-field-error">{fieldErrors.apellidos}</small>}
                  </div>
                </div>
              )}

              {mode === 'register' && (
                <>
                  <label htmlFor="modal-nuip">Número de documento</label>
                  <input
                    id="modal-nuip"
                    name="nuip"
                    type="text"
                    value={formData.nuip}
                    onChange={handleRegisterChange}
                    maxLength="15"
                    inputMode="numeric"
                    placeholder="Solo números"
                  />
                  {fieldErrors.nuip && <small className="register-field-error">{fieldErrors.nuip}</small>}

                  <label htmlFor="modal-tipo-documento">Tipo de documento</label>
                  <select
                    id="modal-tipo-documento"
                    name="tipoDocumento"
                    value={formData.tipoDocumento?.idTipo || ''}
                    onChange={(event) => {
                      const selectedId = event.target.value ? Number(event.target.value) : '';
                      const selectedType = tiposDocumento.find((tipo) => tipo.idTipo === selectedId);
                      setFormData((previous) => ({
                        ...previous,
                        tipoDocumento: {
                          idTipo: selectedId,
                          tipo: selectedType?.tipo || '',
                        },
                      }));
                      setFieldErrors((previous) => ({ ...previous, tipoDocumento: '' }));
                    }}
                  >
                    <option value="">Selecciona tipo de documento</option>
                    {tiposDocumento.map((tipo) => (
                      <option key={tipo.idTipo} value={tipo.idTipo}>{tipo.tipo}</option>
                    ))}
                  </select>
                  {fieldErrors.tipoDocumento && <small className="register-field-error">{fieldErrors.tipoDocumento}</small>}
                </>
              )}

              <label htmlFor="modal-email">Correo electrónico</label>
              <input
                id="modal-email"
                name="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={handleEmailChange}
                placeholder="tu@email.com"
              />
              {mode === 'register' && fieldErrors.email && <small className="register-field-error">{fieldErrors.email}</small>}

              {mode !== 'recover' && (
                <>
                  {mode === 'register' && (
                    <>
                      <label htmlFor="modal-telefono">Teléfono</label>
                      <input id="modal-telefono" name="telefono" type="tel" value={formData.telefono} onChange={handleRegisterChange} />
                      {fieldErrors.telefono && <small className="register-field-error">{fieldErrors.telefono}</small>}
                    </>
                  )}

                  <label htmlFor="modal-password">Contraseña</label>
                  <input id="modal-password" name="password" type="password" required value={password} onChange={handlePasswordChange} placeholder="Mínimo 8 caracteres" />
                  {mode === 'register' && fieldErrors.password && <small className="register-field-error">{fieldErrors.password}</small>}

                  {mode === 'register' && (
                    <>
                      <label htmlFor="modal-confirm-password">Confirmar contraseña</label>
                      <input id="modal-confirm-password" name="confirmPassword" type="password" value={formData.confirmPassword} onChange={handleRegisterChange} placeholder="Repite tu contraseña" />
                      {fieldErrors.confirmPassword && <small className="register-field-error">{fieldErrors.confirmPassword}</small>}
                    </>
                  )}
                </>
              )}

              <button type="submit" className="login-modal__submit" disabled={loading}>
                {loading
                  ? mode === 'login' ? 'Iniciando sesión...' : mode === 'recover' ? 'Enviando...' : 'Creando cuenta...'
                  : mode === 'login' ? 'Iniciar sesión' : mode === 'recover' ? 'Enviar enlace de recuperación' : 'Crear cuenta'}
              </button>
            </form>

            {mode === 'recover' ? (
              <button
                type="button"
                className="login-modal__switch"
                onClick={() => changeMode('login')}
              >
                Volver a iniciar sesión
              </button>
            ) : (
              <button type="button" className="login-modal__switch" onClick={() => changeMode(mode === 'login' ? 'register' : 'login')}>
                {mode === 'login' ? '¿No tienes una cuenta? Crear cuenta' : '¿Ya tienes una cuenta? Iniciar sesión'}
              </button>
            )}
            {mode === 'login' && (
              <button type="button" className="login-modal__switch" onClick={() => changeMode('recover')}>
                ¿Olvidaste tu contraseña?
              </button>
            )}
          </>
        )}
      </section>
    </div>
  );
}