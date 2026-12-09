# Simulador local de PayPal

La opción PayPal del checkout muestra una pantalla local de demostración. No pide una cuenta de Google, contraseña ni datos de tarjeta. Al confirmar, crea el pedido como `pendiente` para que el administrador o empleado lo gestione desde el panel.

## Integración real opcional

El backend conserva las rutas REST para PayPal Sandbox. Si más adelante se desea activar el cobro real, se necesitan credenciales de PayPal; nunca deben ponerse en el frontend ni compartirse en el chat.

1. Crea una aplicación Sandbox en [PayPal Developer](https://developer.paypal.com/dashboard/applications/sandbox) y copia su Client ID y Secret.
2. Desde esta carpeta, crea el archivo local de configuración:

   ```powershell
   Copy-Item .env.example .env
   ```

3. Abre `auth_django/.env` y pega los dos valores de Sandbox en `PAYPAL_CLIENT_ID` y `PAYPAL_CLIENT_SECRET`. No cambies la URL Sandbox salvo que sepas por qué.
4. Reinicia Django. Al seleccionar PayPal, el backend crea la orden, te redirige a PayPal y captura el pago al regresar. El pedido se confirma solo si PayPal devuelve una captura completada con el importe, moneda y referencia esperados.

No uses las credenciales Live para esta integración Sandbox ni subas el archivo `.env` al repositorio.

## Iniciar la aplicación local

Deja Django y Vite ejecutándose en dos terminales separadas:

1. Backend, desde `auth_django`:

   ```powershell
   .\.venv\Scripts\python.exe manage.py runserver localhost:8080
   ```

2. Frontend, desde `creaciones_camar`:

   ```powershell
   npm run dev
   ```

Abre la dirección que muestra Vite, normalmente `http://localhost:5173`. El backend debe escuchar en el puerto `8080`, que es el puerto al que apunta el frontend.
