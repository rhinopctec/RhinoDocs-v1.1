# Guía de instalación de RhinoDocs

[English](INSTALL.md)

Todo lo que aparece `<entre corchetes angulares>` es un valor que usted reemplaza por el suyo.

## Antes de empezar

| Qué necesita | Cómo comprobarlo |
|---|---|
| Un servidor Linux con Docker (se recomienda Ubuntu o Debian, 2 GB de RAM y 5 GB libres en disco) | `docker compose version` muestra v2 o posterior |
| git | `git --version` muestra una versión |
| Acceso root, o un usuario del grupo `docker` | `docker info` se ejecuta sin errores |
| El puerto 8890 libre | `ss -tlnp \| grep 8890` no muestra nada |

Para instalar lo que falte: `curl -fsSL https://get.docker.com | sh` para Docker, y `apt update && apt install -y git` para git.

## Paso 1: Instalar

```bash
curl -fsSL https://raw.githubusercontent.com/rhinopctec/RhinoDocs-v1.1/main/install.sh | RHINODOCS_LANGUAGE=es bash
```

Si el puerto 8890 está ocupado, termine el comando con `| RHINODOCS_LANGUAGE=es RHINODOCS_PORT=8891 bash` y use ese puerto en los pasos siguientes.

RhinoDocs se instala en `~/docker/rhinodocs`. Para root, es `/root/docker/rhinodocs`. Ejecute desde esa carpeta todos los comandos que siguen. Los mensajes del instalador están en inglés.

## Paso 2: Guardar la clave de cifrado

La clave de cifrado protege todas las contraseñas guardadas en RhinoDocs. **Si la pierde, esas contraseñas no se pueden recuperar.**

```bash
grep SECRET_KEY .env
```

Guárdela en su gestor de contraseñas y conserve una segunda copia sin conexión.

## Paso 3: Crear la cuenta de administrador

Hágalo de inmediato. Hasta entonces, cualquiera que llegue a la página puede crearla.

1. Abra `http://<ip-del-servidor>:8890`.
2. Introduzca su nombre, su correo y una contraseña de al menos 10 caracteres.
3. Cree su propia empresa como organización de tipo **Interna**, y luego cada cliente con el tipo **Cliente**.

Agregue a los demás técnicos en **Administración → Usuarios**. Los editores pueden ver contraseñas; los lectores, no. El rol **Cliente (solo portal)** da a un cliente acceso de solo lectura a su propia organización.

Para pedir también un código de su teléfono al iniciar sesión, vaya a **Cuenta → Aplicación de autenticación** y seleccione **Configurar autenticación**. Guarde los códigos de recuperación que recibe.

Para iniciar sesión con Microsoft Entra ID o Keycloak, consulte [Inicio de sesión único](#inicio-de-sesión-único-opcional).

## Paso 4: Publicar con Cloudflare Zero Trust (opcional)

1. En el panel de Zero Trust, agregue a su túnel un nombre de host público: tipo `HTTP`, URL `<ip-del-servidor>:8890`.
2. Agregue una aplicación de Access autoalojada (self-hosted) para ese nombre de host y permita solo los correos de su equipo, más los clientes que usen el portal. No omita este paso.
3. Ponga `RHINODOCS_COOKIE_SECURE=true` en `.env` y ejecute `docker compose up -d`.

A partir de entonces, inicie sesión con la dirección HTTPS. La dirección `http://` ya no mantiene la sesión abierta.

## Paso 5: Copias de seguridad cada noche

Pruebe una copia y cree una carpeta para guardarlas:

```bash
docker compose exec rhinodocs python -m app.backup
mkdir -p /root/rhinodocs-backups
```

Ejecute `crontab -e` y agregue esto en una sola línea:

```cron
15 2 * * * cd /root/docker/rhinodocs && docker compose exec -T rhinodocs python -m app.backup && docker cp rhinodocs:/data/backups/. /root/rhinodocs-backups/
```

Incluya `/root/rhinodocs-backups` en su copia de seguridad externa. Estas copias no contienen la clave de cifrado de `.env`, así que para restaurar también necesita la que guardó en el paso 2.

## Paso 6: Snipe-IT y TacticalRMM (opcional)

1. Cree una clave de API en cada sistema. Para TacticalRMM, use la dirección de la **API**, no la dirección web.
2. Complete `SNIPEIT_URL`, `SNIPEIT_TOKEN`, `TRMM_URL` y `TRMM_API_KEY` en `.env`.
3. Ejecute `docker compose up -d`.
4. Vaya a **Administración → Integraciones** y seleccione **Sincronizar ahora**.

Para Microsoft 365, Proxmox, UniFi, Wazuh y los demás servicios, consulte la [guía de integraciones](INTEGRACIONES.md).

## Inicio de sesión único (opcional)

Se configura en **Administración → Acceso, portal e idioma**. Las contraseñas siguen funcionando, así que no puede quedarse sin acceso.

1. Copie la **dirección de redirección** que aparece ahí. Debe usar la misma dirección con la que se abre RhinoDocs.
2. Cree una aplicación en su proveedor y pegue en ella la dirección de redirección:
   - **Microsoft Entra ID:** Registros de aplicaciones → Nuevo registro, plataforma **Web**, un solo inquilino. Cree un secreto de cliente en Certificados y secretos, y copie su **valor**. La dirección del emisor es `https://login.microsoftonline.com/<id-de-inquilino>/v2.0`.
   - **Keycloak:** cree un cliente OpenID Connect con **Client authentication** activado. La dirección del emisor es `https://<keycloak>/realms/<realm>`. Los usuarios necesitan un correo verificado.
3. Introduzca la dirección del emisor, el ID de cliente y el secreto de cliente, marque **Permitir inicio de sesión único** y seleccione **Guardar inicio de sesión único**.

Conviene saber:

- **Quién puede entrar:** quienes ya tienen aquí una cuenta con el mismo correo. En Entra ID, es el nombre de inicio de sesión (UPN). También puede dejar que RhinoDocs cree las cuentas, pero los nuevos lectores y editores ven todas las organizaciones. Antes, limite la aplicación en el proveedor a las personas correctas.
- **Autenticación multifactor:** el inicio de sesión único no pide el código de autenticación de RhinoDocs. Exija la autenticación multifactor en el proveedor.
- **Personas que se van:** desactivar a alguien en el proveedor no desactiva su contraseña de RhinoDocs ni cierra una sesión abierta. Desactívelo también aquí.

## Comandos de uso diario

| Tarea | Comando |
|---|---|
| Comprobar que está en marcha | `docker compose ps` |
| Leer el registro | `docker compose logs --tail 50` |
| Aplicar los cambios de `.env` | `docker compose up -d` |
| Detener (conserva los datos) | `docker compose down` |
| Actualizar | Ejecute de nuevo el comando del paso 1. Si instaló desde un archivo zip, vea [más abajo](#actualizar-una-instalación-hecha-desde-el-archivo-zip). |

`docker compose down -v` **borra todos los datos de forma permanente**, incluidas todas las contraseñas guardadas.

## Actualizar una instalación hecha desde el archivo zip

El comando de instalación solo actualiza copias hechas con git. Convierta una instalación desde zip una sola vez, desde su carpeta (normalmente `/root/docker/rhinodocs`):

```bash
docker compose exec rhinodocs python -m app.backup
git init -b main
git remote add origin https://github.com/rhinopctec/RhinoDocs-v1.1.git
git fetch origin
git reset --hard origin/main
git branch -u origin/main
docker compose up -d --build
```

Sus datos y `.env` se conservan, pero se reemplazan los cambios que haya hecho en `docker-compose.yml`. El puerto pasa a ser 8890. Para usar otro, ponga `RHINODOCS_PORT` en `.env` antes del último comando. Si usa un túnel de Cloudflare, actualice también su puerto.

A partir de entonces, use el comando de instalación del paso 1.

## Restablecer una contraseña de administrador olvidada

Otro administrador puede poner una nueva en **Administración → Usuarios**. Si usted es el único, ejecute esto con su correo. Le pide en inglés la contraseña nueva (`New password`), que debe tener al menos 10 caracteres, y no la muestra mientras escribe:

```bash
docker compose exec rhinodocs python -c "import sys, getpass; from app.core import SessionLocal, User, hash_pw; db = SessionLocal(); u = db.query(User).filter_by(email=sys.argv[1].lower()).first() or sys.exit('No user with that email'); p = getpass.getpass('New password: '); len(p) >= 10 or sys.exit('Use at least 10 characters'); u.pw_hash = hash_pw(p); db.commit(); print('Password changed')" <su-correo>
```

## Solución de problemas

| Problema | Solución |
|---|---|
| El contenedor se reinicia una y otra vez | Revise el registro. Suele ser un error de escritura en `.env`, como espacios alrededor de `=`. |
| La página no se abre desde otro equipo | Permita el puerto en el firewall del servidor, p. ej., `ufw allow 8890/tcp`. |
| Al iniciar sesión vuelve a la página de inicio de sesión | `RHINODOCS_COOKIE_SECURE=true` necesita HTTPS. Use la dirección HTTPS o cámbielo a `false`. |
| "permission denied" en `docker.sock` | Ejecute `sudo -i`, vuelva a la carpeta de RhinoDocs e inténtelo de nuevo. |
| La compilación se detiene con un error de pip o de descarga | El servidor no tiene acceso a internet. Pruebe con `ping -c 3 pypi.org` y corrija el DNS o el proxy. |
| "Demasiados intentos fallidos" | Espere 15 minutos. |
| Siempre rechaza los códigos de autenticación | Probablemente la hora del servidor está mal. Compruébela con `timedatectl`. |
| Perdió el teléfono y los códigos de recuperación | Pida a un administrador que seleccione **Restablecer autenticación** en Administración → Usuarios. Si usted es el único, ejecute `docker compose exec rhinodocs python -m app.reset_authenticator <su-correo>`. |
| Las contraseñas muestran "cannot decrypt" | La clave de cifrado cambió. Vuelva a poner la original en `.env` y ejecute `docker compose up -d`. |
| La sincronización indica HTTP 401 o 403 | La clave de API es incorrecta o le faltan permisos. Cree una nueva. |
| La sincronización indica un error de certificado | Si el certificado es autofirmado, ponga `SNIPEIT_VERIFY_TLS=false` o `TRMM_VERIFY_TLS=false`. |
