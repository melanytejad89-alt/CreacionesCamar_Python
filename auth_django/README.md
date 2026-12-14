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

El frontend lee `VITE_AUTH_API_URL` al compilar. En desarrollo, si no se define, usa `http://localhost:8080/api/auth`. Copia `creaciones_camar/.env.example` a `.env.local` para configurarlo explícitamente.

## Recuperación de contraseña

Django administra el registro e inicio de sesión. La recuperación utiliza la misma tabla `usuarios` y el mismo hash de contraseña PBKDF2. Los enlaces son aleatorios, de un solo uso y vencen en una hora; en la base de datos solo se guarda el SHA-256 del token.

### Base de datos existente

Ejecuta una sola vez `accounts/password_reset_tokens.sql` sobre la base de datos configurada en Django. El script principal `../script_database.sql` ya crea esta tabla para una instalación nueva; no ejecutes ese script principal en una base existente porque elimina y recrea `mydb`.

### Gmail API con OAuth 2.0

El backend envía por Gmail API con el alcance mínimo `gmail.send`; ya no utiliza SMTP ni `EMAIL_HOST_PASSWORD`. El cliente OAuth y el refresh token permanecen en Django y nunca se envían al navegador.

1. En [Google Cloud Console](https://console.cloud.google.com/), crea o selecciona un proyecto y habilita **Gmail API**. Configura la pantalla de consentimiento OAuth como externa y agrega el alcance `https://www.googleapis.com/auth/gmail.send`. Mientras la aplicación esté en modo de prueba, agrega `creacionescamar@gmail.com` como usuario de prueba.
2. Crea un ID de cliente OAuth de tipo **Aplicación de escritorio**. Desde la carpeta `auth_django`, crea `.env` si todavía no existe y configura el ID y el secreto:

   ```dotenv
   GMAIL_SENDER_EMAIL=creacionescamar@gmail.com
   GMAIL_OAUTH_CLIENT_ID=tu_id_de_cliente
   GMAIL_OAUTH_CLIENT_SECRET=tu_secreto_de_cliente
   DEFAULT_FROM_EMAIL=creacionescamar@gmail.com
   FRONTEND_URL=http://localhost:5173
   ```

   Si el archivo aún no existe, créalo primero con `Copy-Item .env.example .env`. No sobrescribas un `.env` existente.

3. Instala las dependencias actualizadas y autoriza la cuenta del proyecto desde el equipo donde estás configurando Django:

   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe accounts\get_gmail_oauth_token.py
   ```

   El script abre la autorización de Google en el navegador. Inicia sesión con `creacionescamar@gmail.com`, acepta el permiso de envío y copia el refresh token que imprime a `GMAIL_OAUTH_REFRESH_TOKEN` en `.env`. No compartas ese valor ni el secreto del cliente. El `.env` está excluido de Git.
4. Reinicia Django. En producción, despliega este backend en el mismo servicio y con la misma base de datos que usa el login. Configura `VITE_AUTH_API_URL` en el entorno de compilación del frontend para que apunte al API remoto (por ejemplo, `https://api.tu-dominio.com/api/auth` o `/api/auth` si hay un proxy del mismo origen); no uses `localhost`, que apuntaría al equipo de cada visitante. Vuelve a compilar y desplegar el frontend después de cambiarlo. Usa HTTPS en `FRONTEND_URL` y limita `CORS_ALLOWED_ORIGINS` al origen desplegado. Para una aplicación externa en estado de prueba, Google puede caducar el refresh token a los siete días; para uso permanente publica y verifica la aplicación según los [requisitos de scopes sensibles de Gmail](https://developers.google.com/gmail/api/auth/scopes).

Para comprobar el envío real, inicia Django y Vite, abre `/login`, solicita recuperación para una cuenta activa y confirma que el correo llega desde `creacionescamar@gmail.com`. Abre el enlace y completa el cambio de contraseña; después inicia sesión con la nueva contraseña. Si Google revoca o caduca el refresh token, vuelve a ejecutar el script de autorización y actualiza `.env`. Las cuentas deben conservar su rol; clientes, empleados y administradores usan el mismo proceso.

Referencias: [envío con Gmail API](https://developers.google.com/gmail/api/guides/sending) y [OAuth 2.0 de Google](https://developers.google.com/identity/protocols/oauth2/web-server).
