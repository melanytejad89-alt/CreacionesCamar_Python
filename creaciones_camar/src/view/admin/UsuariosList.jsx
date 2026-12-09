import React, { useState, useEffect } from 'react';
import 'bootstrap/dist/css/bootstrap.min.css';
import HomeNavbar from '../shared/HomeNavbar';
import { descargarReporteUsuarios } from '../../utils/pdfReports';
import { apiFetch } from '../../utils/api';

export default function UsuariosList() {
  const [usuarios, setUsuarios] = useState([]);
  const [filtroRol, setFiltroRol] = useState('');
  const [usuarioAEliminar, setUsuarioAEliminar] = useState(null);
  const [error, setError] = useState('');
  const [archivoExcel, setArchivoExcel] = useState(null);
  const [importando, setImportando] = useState(false);
  const [resultadoImportacion, setResultadoImportacion] = useState(null);

  useEffect(() => {
    const fetchUsuarios = async () => {
      try {
        const url = filtroRol
          ? `http://localhost:8080/api/usuarios/rol/${filtroRol}`
          : 'http://localhost:8080/api/usuarios/activos';
        const response = await fetch(url);
        const data = await response.json();
        setUsuarios(data);
      } catch (error) {
        console.error('Error al cargar usuarios:', error);
      }
    };

    fetchUsuarios();
  }, [filtroRol]);

  useEffect(() => {
    if (
      !resultadoImportacion
      || resultadoImportacion.omitidos.length > 0
      || resultadoImportacion.errores.length > 0
    ) {
      return undefined;
    }

    const timeoutId = window.setTimeout(() => setResultadoImportacion(null), 5000);
    return () => window.clearTimeout(timeoutId);
  }, [resultadoImportacion]);

  const handleImportarUsuarios = async (event) => {
    event.preventDefault();
    if (!archivoExcel) {
      setError('Selecciona un archivo de Excel .xlsx.');
      return;
    }

    setError('');
    setResultadoImportacion(null);
    setImportando(true);
    const formData = new FormData();
    formData.append('archivo', archivoExcel);
    try {
      const resultado = await apiFetch('/api/usuarios/importar', {
        method: 'POST',
        body: formData,
      });
      setResultadoImportacion(resultado);
      setArchivoExcel(null);
      event.target.reset();
      if (resultado.creados > 0) {
        const url = filtroRol
          ? `http://localhost:8080/api/usuarios/rol/${filtroRol}`
          : 'http://localhost:8080/api/usuarios/activos';
        const response = await fetch(url);
        if (response.ok) setUsuarios(await response.json());
      }
    } catch (importError) {
      setError(importError.message || 'No se pudo importar el archivo.');
    } finally {
      setImportando(false);
    }
  };

  const handleEliminar = async () => {
    if (!usuarioAEliminar) return;

    try {
      const response = await fetch(`http://localhost:8080/api/usuarios/${usuarioAEliminar.id}`, { method: 'DELETE' });
      if (!response.ok) {
        throw new Error('No se pudo eliminar el usuario.');
      }
      setUsuarios(usuarios.filter(u => u.id !== usuarioAEliminar.id));
      setUsuarioAEliminar(null);
    } catch (errorEliminar) {
      console.error('Error al eliminar usuario:', errorEliminar);
      setError(errorEliminar.message || 'No se pudo eliminar el usuario.');
    }
  };

  const importacionConNovedades = resultadoImportacion
    && (resultadoImportacion.omitidos.length > 0 || resultadoImportacion.errores.length > 0);

  return (
    <>
      <HomeNavbar role="admin" />
      <div className="dashboard-shell admin-list-shell">
      <div className="dashboard-header admin-list-header">
        <div>
          <p className="dashboard-kicker">Panel administrativo</p>
          <h1>Usuarios</h1>
          <p className="text-muted small mb-0">Gestiona todos los usuarios del sistema</p>
        </div>
        <div className="admin-header-actions">
          <button
            type="button"
            className="admin-report-button"
            onClick={() => descargarReporteUsuarios(usuarios)}
            disabled={!usuarios.length}
          >
            <i className="bi bi-file-earmark-pdf me-1"></i> Reporte PDF
          </button>
          <a href="/admin/usuarios/inactivos" className="admin-secondary-button">
            <i className="bi bi-person-slash me-1"></i> Usuarios inactivos
          </a>
          <a href="/admin/usuarios/crear" className="admin-primary-button">
            <i className="bi bi-plus-circle me-1"></i> Nuevo usuario
          </a>
        </div>
      </div>

      <section className="user-bulk-upload mb-4" aria-labelledby="user-bulk-upload-title">
        <div className="user-bulk-upload__header">
          <div className="user-bulk-upload__identity">
            <span className="user-bulk-upload__icon"><i className="bi bi-people-fill"></i></span>
            <div>
              <span className="user-bulk-upload__eyebrow">Herramientas de usuarios</span>
              <h2 id="user-bulk-upload-title">Carga masiva</h2>
              <p>Agrega nuevos usuarios desde una hoja de Excel.</p>
            </div>
          </div>
          <a
            href="/plantilla_usuarios.xlsx"
            download="plantilla_usuarios.xlsx"
            className="user-bulk-upload__template"
          >
            <i className="bi bi-download"></i>
            <span>Descargar plantilla</span>
          </a>
        </div>

        <form className="user-bulk-upload__form" onSubmit={handleImportarUsuarios}>
          <label htmlFor="archivo-usuarios" className="user-bulk-upload__label">Archivo de usuarios</label>
          <div className="user-bulk-upload__controls">
            <label className="user-bulk-upload__picker" htmlFor="archivo-usuarios">
              <span className="user-bulk-upload__file-icon"><i className="bi bi-file-earmark-spreadsheet"></i></span>
              <span className="user-bulk-upload__file-copy">
                <strong>{archivoExcel ? archivoExcel.name : 'Selecciona tu archivo Excel'}</strong>
                <small>{archivoExcel ? 'Archivo seleccionado' : 'Formato .xlsx · Máximo 5 MB'}</small>
              </span>
              <span className="user-bulk-upload__browse">Examinar</span>
              <input
                id="archivo-usuarios"
                type="file"
                className="user-bulk-upload__input"
                aria-label="Seleccionar archivo Excel de usuarios"
                accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                onChange={(event) => setArchivoExcel(event.target.files?.[0] || null)}
              />
            </label>
            <button
              type="submit"
              className="admin-primary-button user-bulk-upload__submit"
              disabled={importando || !archivoExcel}
            >
              <i className={`bi ${importando ? 'bi-arrow-repeat' : 'bi-cloud-arrow-up'}`}></i>
              {importando ? 'Importando...' : 'Cargar usuarios'}
            </button>
          </div>
          <p className="user-bulk-upload__note">
            <i className="bi bi-shield-check"></i>
            <span>Solo se agregan usuarios nuevos. Los correos o NUIP existentes se omiten; no se modifica ni elimina ningún registro.</span>
          </p>
        </form>
        {error && <div className="app-validation-alert alert alert-danger mt-3 mb-0" role="alert">{error}</div>}
        {resultadoImportacion && (
          <div
            className={`user-import-result mt-3${importacionConNovedades ? ' user-import-result--review' : ' user-import-result--success'}`}
            role={importacionConNovedades ? 'alert' : 'status'}
            aria-live="polite"
          >
            <div className="user-import-result__heading">
              <span className="user-import-result__icon">
                <i className={`bi ${importacionConNovedades ? 'bi-exclamation-circle-fill' : 'bi-check-circle-fill'}`}></i>
              </span>
              <div>
                <h3>{importacionConNovedades ? 'Revisa algunas filas' : '¡Carga completada!'}</h3>
                <p>
                  {importacionConNovedades
                    ? 'Se procesó el archivo. Revisa los detalles antes de volver a cargar las filas pendientes.'
                    : 'Los usuarios nuevos ya están registrados.'}
                </p>
              </div>
              <button
                type="button"
                className="user-import-result__close"
                aria-label="Cerrar resultado de importación"
                onClick={() => setResultadoImportacion(null)}
              >
                <i className="bi bi-x-lg"></i>
              </button>
            </div>
            <div className="user-import-result__summary">
              <div>
                <strong>{resultadoImportacion.creados}</strong>
                <span>{resultadoImportacion.creados === 1 ? 'usuario creado' : 'usuarios creados'}</span>
              </div>
              <div>
                <strong>{resultadoImportacion.omitidos.length}</strong>
                <span>{resultadoImportacion.omitidos.length === 1 ? 'duplicado omitido' : 'duplicados omitidos'}</span>
              </div>
              <div>
                <strong>{resultadoImportacion.errores.length}</strong>
                <span>{resultadoImportacion.errores.length === 1 ? 'fila por corregir' : 'filas por corregir'}</span>
              </div>
            </div>
            {resultadoImportacion.omitidos.length > 0 && (
              <section className="user-import-result__details user-import-result__details--skipped">
                <h4><i className="bi bi-person-check me-2"></i>Usuarios que ya existían</h4>
                <ul>
                  {resultadoImportacion.omitidos.map((item) => (
                    <li key={`omitido-${item.fila}`}>Fila {item.fila}: {item.motivo}</li>
                  ))}
                </ul>
              </section>
            )}
            {resultadoImportacion.errores.length > 0 && (
              <section className="user-import-result__details user-import-result__details--errors">
                <h4><i className="bi bi-pencil-square me-2"></i>Filas que necesitan corrección</h4>
                <ul>
                  {resultadoImportacion.errores.map((item) => (
                    <li key={`error-${item.fila}`}><strong>Fila {item.fila}:</strong> {item.mensaje}</li>
                  ))}
                </ul>
                <p className="user-import-result__hint">
                  Corrige las filas indicadas en el Excel, guarda el archivo y vuelve a cargarlo. Los usuarios que sí se crearon se conservarán.
                </p>
              </section>
            )}
          </div>
        )}
      </section>

      <div className="card card-custom admin-filter-card p-3 mb-4">
        <div className="row g-2 align-items-center">
          <div className="col-12 col-md">
            <select
              className="form-select"
              value={filtroRol}
              onChange={(e) => setFiltroRol(e.target.value)}
            >
              <option value="">Todos los roles</option>
              <option value="cliente">Cliente</option>
              <option value="admin">Administrador</option>
              <option value="empleado">Empleado</option>
            </select>
          </div>
        </div>
      </div>

      <div className="card card-custom admin-table-card p-3">
        <div className="table-responsive">
          <table className="table table-hover align-middle mb-0 admin-users-table">
            <thead className="table-light">
              <tr>
                <th>Nombre</th>
                <th>Email</th>
                <th>Teléfono</th>
                <th className="admin-users-table__role-column">Rol</th>
                <th className="admin-users-table__status-column">Estado</th>
                <th>Acciones</th>
              </tr>
            </thead>
            <tbody>
              {usuarios.map((usuario) => (
                <tr key={usuario.id}>
                  <td>
                    <strong>{usuario.nombres} {usuario.apellidos}</strong>
                  </td>
                  <td>{usuario.email}</td>
                  <td>{usuario.telefono}</td>
                  <td className="admin-users-table__role-column">
                    <span className={`user-role-badge user-role-badge--${usuario.rol || 'cliente'}`}>
                      <i className="bi bi-person-fill"></i>
                      {usuario.rol === 'admin' ? 'Administrador' : usuario.rol === 'empleado' ? 'Empleado' : 'Cliente'}
                    </span>
                  </td>
                  <td className="admin-users-table__status-column">
                    <span className={`user-status-badge user-status-badge--${usuario.activo ? 'active' : 'inactive'}`}>
                      <span className="user-status-badge__dot"></span>
                      {usuario.activo ? 'Activo' : 'Inactivo'}
                    </span>
                  </td>
                  <td>
                    <a href={`/admin/usuarios/${usuario.id}/editar`} className="btn btn-sm btn-outline-secondary me-1">
                      <i className="bi bi-pencil"></i>
                    </a>
                    <button
                      className="btn btn-sm btn-outline-danger"
                      onClick={() => {
                        setError('');
                        setUsuarioAEliminar(usuario);
                      }}
                    >
                      <i className="bi bi-trash"></i>
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {usuarios.length === 0 && (
          <div className="text-center text-muted py-5">
            <i className="bi bi-people fs-2 d-block mb-2"></i>
            No hay usuarios registrados.
          </div>
        )}
      </div>
      </div>

      {usuarioAEliminar && (
        <div className="admin-delete-overlay" role="presentation">
          <div className="admin-delete-dialog" role="alertdialog" aria-modal="true" aria-labelledby="delete-user-title">
            <div className="admin-delete-dialog__icon"><i className="bi bi-trash3-fill"></i></div>
            <h2 id="delete-user-title">¿Eliminar usuario?</h2>
            <p>
              Esta acción desactivará a <strong>{usuarioAEliminar.nombres} {usuarioAEliminar.apellidos}</strong> del sistema.
            </p>
            {error && <div className="app-validation-alert alert alert-danger" role="alert">{error}</div>}
            <div className="admin-delete-dialog__actions">
              <button type="button" onClick={() => setUsuarioAEliminar(null)}>Cancelar</button>
              <button type="button" className="confirm" onClick={handleEliminar}>Eliminar usuario</button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
