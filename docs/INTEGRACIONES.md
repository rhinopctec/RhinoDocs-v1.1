# Guía de integraciones de RhinoDocs

[English](INTEGRATIONS.md)

Cómo conectar cada servicio, paso a paso. RhinoDocs solo lee de estos servicios y nunca los modifica.

Los nombres de los menús de cada servicio aparecen en inglés, como en la documentación del fabricante. Pueden variar un poco según la versión y el idioma en que lo use.

| Nube y tickets | Monitoreo y seguridad | Servidores y red | Copias de seguridad | Acceso remoto | Importación única |
|---|---|---|---|---|---|
| [Microsoft 365](#microsoft-365) | [Zabbix](#zabbix) | [Proxmox VE](#proxmox-ve) | [Veeam](#veeam) | [RhinoConnect](#rhinoconnect) | [IT Glue](#it-glue) |
| [Zammad](#zammad) | [Uptime Kuma](#uptime-kuma) | [VMware vCenter](#vmware-vcenter) | [Datto BCDR](#datto-bcdr) | [TeamViewer](#teamviewer) | [Hudu](#hudu) |
| | [Checkmk](#checkmk) | [UniFi](#unifi) | | [AnyDesk](#anydesk) | [Vaultwarden o Bitwarden](#vaultwarden-o-bitwarden) |
| | [Wazuh](#wazuh) | | | [AnyViewer](#anyviewer) | |

También aquí: [Snipe-IT y TacticalRMM](#snipe-it-y-tacticalrmm), [Alertas](#alertas) y [Solución de problemas](#solución-de-problemas).

## Conectar cualquier servicio

1. Cree la clave o la cuenta en el servicio, siguiendo su sección más abajo. Cree una solo para RhinoDocs, así podrá revocarla sin afectar nada más.
2. En RhinoDocs, inicie sesión como administrador y vaya a **Administración → Integraciones → Agregar integración**.
3. Elija el servicio y complete el formulario:

   | Campo | Qué elegir |
   |---|---|
   | Nombre | El que quiera. Incluya el nombre del cliente si va a agregar el servicio más de una vez. |
   | Organización | El cliente al que pertenece todo. Si el servicio cubre varios clientes, déjelo en **Identificar por nombre**. |
   | Sincronizar | Cada cuánto comprobar. El valor sugerido sirve en la mayoría de los casos. |
   | Agregar los elementos que aún no están en RhinoDocs | Activado: crea los registros que faltan. Desactivado: solo agrega el estado a los registros que ya tiene. |
   | Crear las organizaciones que aún no existen | Activado: crea un cliente por cada nombre desconocido. Déjelo desactivado en la primera sincronización. |
   | Comprobar el certificado del servidor | Déjelo activado. Desactívelo solo si el certificado es autofirmado y la red es de confianza. |

4. Seleccione **Conectar**. La primera sincronización empieza de inmediato.
5. Revise **Última sincronización**:
   - **OK** muestra cuántos elementos se agregaron, se actualizaron, quedaron sin cambios o se omitieron. *Omitido* significa que aquí no había un equipo u organización que coincidiera, o que usted eliminó ese registro.
   - **Error** muestra el motivo. Consulte [Solución de problemas](#solución-de-problemas).

Los equipos se identifican por número de serie y luego por nombre. Si **Agregar los elementos** está desactivado, también pueden identificarse por dirección IP. El estado aparece en la página del equipo, en **Servicios conectados**.

El servidor de RhinoDocs debe poder llegar a los servicios instalados en su red; no basta con que llegue su PC. Los servicios en la nube necesitan salida por HTTPS.

## Microsoft 365

**Qué trae:** usuarios con licencia, cantidad de licencias y equipos de Intune. Agréguelo una vez por cada inquilino (tenant) de cliente.

**Qué necesita:** un Administrador global o un Administrador de roles con privilegios en el inquilino del cliente, para conceder el consentimiento.

Los menús de esta sección están en español, con el nombre en inglés entre paréntesis.

1. Inicie sesión en [entra.microsoft.com](https://entra.microsoft.com) en el inquilino del cliente.
2. Abra **Registros de aplicaciones → Nuevo registro** (App registrations → New registration). Escriba un nombre, elija **un solo inquilino** (single tenant), deje vacía la dirección de redirección y registre la aplicación.
3. En la página de información general, copie el **Id. de aplicación (cliente)** (Application ID) y el **Id. de directorio (inquilino)** (Directory ID).
4. Abra **Permisos de API → Agregar un permiso → Microsoft Graph → Permisos de aplicación** (API permissions → Add a permission → Microsoft Graph → Application permissions) y agregue:

   | Permiso | Para |
   |---|---|
   | `User.Read.All` | Usuarios |
   | `Organization.Read.All` | Licencias |
   | `DeviceManagementManagedDevices.Read.All` | Equipos de Intune. Omítalo si el cliente no usa Intune. |

5. Seleccione **Conceder consentimiento de administrador** (Grant admin consent). Todos los permisos deben aparecer como concedidos.
6. Abra **Certificados y secretos → Nuevo secreto de cliente** (Certificates & secrets → New client secret). Copie el **Valor** (Value), no el Id. de secreto. Se muestra una sola vez.
7. En RhinoDocs, elija el cliente en **Organización** e introduzca el ID de inquilino, el ID de cliente y el secreto de cliente.

**Compruebe:** los usuarios aparecen en Contactos, las licencias en Aplicaciones y licencias, y los equipos en Configuraciones.

**Conviene saber:**
- Elija permisos de *aplicación*. Los *delegados* no funcionan aquí.
- Los secretos de cliente caducan. Anote la fecha y use **Editar** para introducir el nuevo.
- Si el resultado dice que se omitieron usuarios, licencias o equipos de Intune, falta ese permiso o su consentimiento. Lo demás se sincroniza igual.

## Zammad

**Qué trae:** los tickets abiertos, en la página de cada organización.

**Qué necesita:** una cuenta de agente que pueda leer los grupos cuyos tickets quiere ver.

1. Inicie sesión en Zammad con esa cuenta y abra **Profile → Token Access** (Acceso por token).
2. Cree un token con el permiso **ticket.agent** (aparece como *Agent tickets*) y cópielo. Se muestra una sola vez.
3. En RhinoDocs, introduzca la dirección, como `https://zammad.example.com`, y el token.

**Compruebe:** abra una organización que tenga un ticket en Zammad.

**Conviene saber:**
- El nombre de la organización debe ser el mismo en Zammad y en RhinoDocs. Los tickets sin coincidencia se omiten.
- Si no aparece **Token Access**, un administrador debe activar el acceso a la API por token en los ajustes del sistema de Zammad, y el rol necesita el permiso de token de acceso.

## Zabbix

**Qué trae:** los problemas actuales, en cada equipo que coincida.

**Qué necesita:** un usuario de Zabbix que pueda leer los grupos de hosts. Versión 5.4 o posterior, por los tokens de API.

1. Cree un grupo de usuarios con permiso **Read** (lectura) en los grupos de hosts que quiera, y un usuario en ese grupo. El rol del usuario debe permitir el acceso a la API.
2. Abra **Users → API tokens → Create API token** (en Administration en versiones anteriores). Elija ese usuario y copie el token. Se muestra una sola vez.
3. En RhinoDocs, introduzca el token y la dirección con la que abre Zabbix. Incluya la carpeta si la hay, como en `https://server.example.com/zabbix`.

**Compruebe:** abra un equipo que Zabbix supervise.

**Conviene saber:** si la sincronización dice OK pero no encuentra nada, lo habitual es que el usuario no pueda leer ningún grupo de hosts.

## Uptime Kuma

**Qué trae:** si cada equipo o sitio está activo.

**Qué necesita:** Uptime Kuma 1.21 o posterior.

> Al agregar la primera clave de API se desactiva de forma permanente el acceso con usuario y contraseña a la página `/metrics` de Uptime Kuma. Si Prometheus u otra herramienta lee esa página, dele también una clave de API.

1. En Uptime Kuma, abra **Settings → API Keys** y agregue una clave.
2. Elija una fecha de caducidad o ninguna, y copie la clave. Se muestra una sola vez.
3. En RhinoDocs, introduzca la dirección y la clave.

**Compruebe:** abra un equipo cuyo nombre, nombre de host o dirección IP coincida con un monitor.

## Checkmk

**Qué trae:** si cada host está activo y su número de problemas.

**Qué necesita:** una cuenta de administrador de Checkmk, para crear el usuario de automatización.

1. En Checkmk, abra **Setup → Users → Add user**.
2. En la autenticación, elija **automation secret** y copie el secreto antes de guardar.
3. Asigne al usuario un rol de solo lectura que pueda ver todos los hosts, como **Guest user**, y active los cambios.
4. En RhinoDocs, introduzca el usuario, el secreto y la dirección **con el nombre del sitio incluido**, como `https://checkmk.example.com/mysite`.

**Compruebe:** abra un equipo que Checkmk supervise.

**Conviene saber:** no incluya `/check_mk` en la dirección. Un error HTTP 404 casi siempre significa que el nombre del sitio falta o es incorrecto.

## Wazuh

**Qué trae:** el estado, el sistema operativo y la versión de cada agente.

**Qué necesita:** acceso de administrador a la API del servidor Wazuh, normalmente en el puerto 55000. RhinoDocs debe poder llegar a ese puerto.

Tiene que ser un **usuario de la API del servidor**. Un usuario creado para entrar al panel de Wazuh no funciona. Ejecute esto en el servidor Wazuh, con su propio usuario administrador en lugar de `wazuh`:

1. Inicie sesión. Se le pide la contraseña de ese usuario:

   ```bash
   TOKEN=$(curl -sk -u wazuh -X POST "https://localhost:55000/security/user/authenticate?raw=true")
   ```

2. Elija una contraseña de 8 caracteres o más, con mayúsculas, minúsculas, un número y un símbolo. Evite `"` y `\`, porque hacen fallar el siguiente comando. No se muestra mientras escribe:

   ```bash
   read -rsp "Contraseña nueva: " PW; echo
   ```

3. Cree el usuario:

   ```bash
   curl -sk -X POST "https://localhost:55000/security/users" -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d "{\"username\":\"rhinodocs\",\"password\":\"$PW\"}"
   ```

   Anote el `id` de la respuesta.

4. Busque el `id` del rol:

   ```bash
   curl -sk "https://localhost:55000/security/roles?search=agents_readonly" -H "Authorization: Bearer $TOKEN"
   ```

5. Asigne ese rol al usuario:

   ```bash
   curl -sk -X POST "https://localhost:55000/security/users/<id-de-usuario>/roles?role_ids=<id-de-rol>" -H "Authorization: Bearer $TOKEN"
   ```

6. En RhinoDocs, introduzca `https://wazuh.example.com:55000`, el usuario `rhinodocs` y su contraseña. El certificado propio de Wazuh es autofirmado, así que normalmente hay que desactivar la comprobación del certificado.

**Compruebe:** abra un equipo que tenga un agente de Wazuh.

**Conviene saber:** el primer grupo de agentes distinto de `default` se puede asociar a una organización, así que dé a los grupos el nombre de los clientes.

## Proxmox VE

**Qué trae:** servidores, máquinas virtuales y contenedores.

**Qué necesita:** acceso root o de administrador a Proxmox.

Ejecute esto en una consola de Proxmox. El último comando muestra el secreto del token una sola vez:

```bash
pveum user add docs@pve
pveum acl modify / --users docs@pve --roles PVEAuditor
pveum user token add docs@pve readonly --privsep 0
```

Con `--privsep 0`, el token tiene los mismos permisos de solo lectura que su usuario. Si crea el token en la interfaz web con **Privilege Separation** activado, asigne PVEAuditor en `/` tanto al usuario como al token.

En RhinoDocs, elija la organización e introduzca:

- **Dirección:** `https://proxmox.example.com:8006`
- **ID del token:** `docs@pve!readonly`
- **Secreto del token:** el valor que mostró el comando

**Compruebe:** los servidores y las máquinas virtuales aparecen en Configuraciones.

**Conviene saber:**
- Una sola dirección cubre todo un clúster.
- Si el resultado está vacío o dice que el token "no puede ver los detalles de los servidores", falta asignar PVEAuditor en `/`.

## VMware vCenter

**Qué trae:** servidores ESXi y máquinas virtuales.

**Qué necesita:** vCenter 7.0 Update 2 o posterior. Los servidores ESXi independientes no ofrecen esta API.

1. En vSphere Client, abra **Administration → Single Sign On → Users and Groups** y agregue un usuario, como `docs`, en el dominio `vsphere.local`.
2. En el inventario, seleccione el servidor vCenter en la parte superior y abra **Permissions → Add**.
3. Elija el usuario y el rol **Read-only**, y active **Propagate to children**.
4. En RhinoDocs, elija la organización e introduzca la dirección de vCenter, `docs@vsphere.local` y la contraseña.

**Compruebe:** los servidores y las máquinas virtuales aparecen en Configuraciones.

**Conviene saber:**
- Para ver las direcciones IP y los sistemas operativos, VMware Tools debe estar en ejecución en la máquina virtual.
- Si la sincronización dice OK pero no encuentra nada, lo habitual es que **Propagate to children** esté desactivado.

## UniFi

**Qué trae:** puertas de enlace, switches y puntos de acceso de todas las consolas de UniFi Site Manager.

**Qué necesita:** la cuenta de Ubiquiti que puede ver las consolas, con el acceso remoto activado en cada una.

1. Inicie sesión en [unifi.ui.com](https://unifi.ui.com).
2. Abra **Settings → API Keys**. En algunas versiones es **API**, en el menú izquierdo.
3. Cree una clave y cópiela. Se muestra una sola vez.
4. En RhinoDocs, introduzca la clave. Para separar por cliente, deje **Organización** en **Identificar por nombre** y dé a cada consola el nombre del cliente.

**Compruebe:** los equipos aparecen en Configuraciones.

**Conviene saber:** use una clave de Site Manager. Una clave creada en una consola local no funciona aquí.

## Veeam

**Qué trae:** los trabajos de copia y su último resultado.

**Qué necesita:** Veeam Backup & Replication 12 o posterior. RhinoDocs debe poder llegar al puerto 9419 del servidor de copias.

1. En el servidor de copias, cree una cuenta de Windows para RhinoDocs.
2. En la consola de Veeam, abra el menú principal y luego **Users and Roles**. Agregue la cuenta con el rol **Veeam Backup Viewer**.
3. Si Veeam exige autenticación multifactor, desactívela solo para esta cuenta, marcándola como cuenta de servicio. La API no puede responder a una solicitud multifactor.
4. En RhinoDocs, elija la organización e introduzca la dirección con el puerto, como `https://veeam.example.com:9419`, el usuario como `SERVIDOR\usuario` o `DOMINIO\usuario`, y la contraseña. El certificado propio de Veeam es autofirmado, así que normalmente hay que desactivar la comprobación del certificado.

**Compruebe:** los trabajos aparecen en Copias de seguridad con su último resultado.

**Conviene saber:** si el inicio de sesión funciona pero RhinoDocs indica HTTP 403, su versión no permite que este rol lea los trabajos mediante la API. Consulte la documentación de roles de Veeam para su versión antes de dar más permisos a la cuenta.

## Datto BCDR

**Qué trae:** los equipos de copias de seguridad y la última copia de cada sistema protegido. Es el producto de copias de seguridad, no Datto RMM.

**Qué necesita:** acceso de administrador al portal de socios de Datto (Partner Portal), con al menos un equipo registrado.

1. En el portal de socios, abra **Admin → Integrations → API Keys**.
2. Seleccione **Create API Key**, póngale un nombre y créela.
3. Abra el menú de tres puntos de la clave y elija **View keys**.
4. En RhinoDocs, introduzca la clave pública en **Clave pública** y la clave privada en **Clave secreta**.

**Compruebe:** los equipos de copias aparecen en Configuraciones y los sistemas protegidos en Copias de seguridad.

**Conviene saber:** los equipos se separan por el nombre del cliente en el portal de socios, que debe coincidir con el nombre de la organización aquí.

## RhinoConnect

**Qué trae:** el estado en línea y un botón **Conectar** que abre el equipo en RhinoConnect.

**Qué necesita:** una cuenta de administrador de la organización en RhinoConnect.

1. En RhinoConnect, abra **API Keys**.
2. Escriba un nombre, como `RhinoDocs`, y seleccione **Create**.
3. Copie el **Key Secret** de la parte superior, que se muestra una sola vez, y el **ID** de la lista.
4. En RhinoDocs, introduzca la dirección de RhinoConnect, el ID de la clave y el secreto.

**Compruebe:** abra un equipo que tenga el agente de RhinoConnect.

**Conviene saber:** RhinoConnect no tiene claves de solo lectura. Esta clave permite más de lo que usa RhinoDocs, así que no la comparta y elimínela si quita la integración.

## TeamViewer

**Qué trae:** los ID de los equipos, el estado en línea y un botón **Conectar**.

**Qué necesita:** una licencia de TeamViewer que permita a los tokens de API leer Computers & Contacts (equipos y contactos).

1. Inicie sesión en [TeamViewer Management Console](https://login.teamviewer.com) con una cuenta que pueda ver los equipos.
2. Abra el menú de su perfil y luego **Edit profile → Apps → Create script token**. En algunas versiones está en **Admin settings**.
3. Permita solo consultar: **Computers & Contacts → View entries**, y **Group management → View groups** si aparece.
4. Cree el token y cópielo.
5. En RhinoDocs, introduzca el token. Los grupos con el nombre de un cliente se asocian a su organización.

**Compruebe:** abra un equipo. La tarjeta **Acceso remoto** muestra el ID de TeamViewer.

**Conviene saber:**
- Cada equipo se identifica por su alias de TeamViewer, así que use el mismo nombre que en RhinoDocs.
- Si TeamViewer dice que su licencia no permite el acceso a equipos y contactos, esta integración no puede funcionar con esa licencia. Aun así, puede escribir el ID en la configuración del equipo.
- Si **Conectar** no abre TeamViewer, use el botón de copiar que está junto al ID.

## AnyDesk

**Qué trae:** los ID de los equipos, el estado en línea y un botón **Conectar**.

**Qué necesita:** una licencia de AnyDesk que incluya la API REST. El servidor de RhinoDocs necesita salida hacia `v1.api.anydesk.com` por el puerto 8081.

1. Contacte al soporte de AnyDesk con su número de cliente y pida las credenciales de la API REST.
2. En RhinoDocs, introduzca el **ID de licencia** y la **Contraseña de API** que le den.

**Compruebe:** abra un equipo. La tarjeta **Acceso remoto** muestra el ID de AnyDesk.

**Conviene saber:**
- Cada equipo se identifica por su comentario o alias de AnyDesk.
- El botón **Conectar** necesita que AnyDesk esté instalado en el PC que está usando.

## AnyViewer

AnyViewer no tiene una API pública, así que no hay nada que conectar. Edite la configuración de un equipo y escriba su ID de AnyViewer. El ID aparece entonces en la página del equipo con un botón de copiar.

## IT Glue

**Qué importa:** organizaciones, configuraciones, contactos, ubicaciones, dominios, activos flexibles y contraseñas. Los documentos no se incluyen, así que expórtelos usted desde IT Glue.

**Qué necesita:** un administrador de IT Glue y un plan que incluya acceso a la API.

1. En IT Glue, abra **Admin → Settings → API Keys** (en **Account** en versiones anteriores).
2. Cree una clave de API personalizada y cópiela. Se muestra una sola vez.
3. Active el **acceso a contraseñas** (password access) de la clave si quiere importarlas.
4. Antes, haga una copia de seguridad de RhinoDocs: `docker compose exec rhinodocs python -m app.backup`
5. En RhinoDocs, introduzca la clave, elija su región (EE. UU., UE o Australia), deje activado **Crear las organizaciones que aún no existen** y seleccione **Guardar e importar**.

**Compruebe:** compare el número de organizaciones y abra algunos registros y contraseñas.

**Al terminar:** revoque la clave en IT Glue, porque puede leer todas las contraseñas. Después, seleccione **Quitar** en la integración. Todo lo que importó se conserva.

Si repite la importación antes de quitarla, solo se agrega lo nuevo.

## Hudu

**Qué importa:** empresas, activos, artículos y contraseñas.

**Qué necesita:** un administrador de Hudu.

1. En Hudu, abra **Admin → API Keys → New API Key**.
2. Active el **acceso a contraseñas** (password access) si quiere importarlas. Si la clave tiene una lista de IP permitidas, agregue el servidor de RhinoDocs.
3. Antes, haga una copia de seguridad de RhinoDocs: `docker compose exec rhinodocs python -m app.backup`
4. En RhinoDocs, introduzca la dirección de Hudu y la clave, deje activado **Crear las organizaciones que aún no existen** y seleccione **Guardar e importar**.

**Compruebe:** compare el número de organizaciones y abra algunos registros y contraseñas.

**Al terminar:** elimine la clave en Hudu y luego seleccione **Quitar** en la integración. Todo lo que importó se conserva. Las imágenes de los artículos se siguen cargando desde Hudu, así que guarde las que necesite antes de apagarlo.

## Vaultwarden o Bitwarden

**Qué importa:** inicios de sesión y notas seguras desde un archivo exportado. Las tarjetas y las identidades se omiten.

> El archivo exportado contiene todas las contraseñas en texto legible. No lo envíe por correo ni lo guarde en una carpeta sincronizada.

1. Primero, cree en RhinoDocs una organización para cada cliente.
2. En la caja fuerte web de Vaultwarden, abra **Tools → Export vault** (Herramientas → Exportar caja fuerte) y elija el formato **.json** sin cifrar. Para exportar una caja fuerte compartida, elija esa organización.
3. En RhinoDocs, vaya a **Administración → Integraciones → Importar de Vaultwarden**.
4. Elija el archivo y la organización para todo lo que no coincida.
5. Elimine el archivo exportado y vacíe la papelera de reciclaje.

Las colecciones o carpetas con el nombre de una organización se importan en ella. Los administradores y editores pueden ver las contraseñas importadas.

## Snipe-IT y TacticalRMM

Estos dos se configuran en `.env`, en el servidor, no en el formulario.

1. Cree una clave:
   - **Snipe-IT:** su perfil → **Manage API Keys** → cree un token.
   - **TacticalRMM:** **Settings → Global Settings → API Keys**.
2. En la carpeta de RhinoDocs en el servidor, agregue a `.env` los que use:

   ```ini
   SNIPEIT_URL=https://snipeit.example.com
   SNIPEIT_TOKEN=<token>
   TRMM_URL=https://api.example.com
   TRMM_API_KEY=<clave>
   ```

   Para TacticalRMM, use la dirección de la **API**, no la dirección web.
3. Ejecute `docker compose up -d`.
4. Vaya a **Administración → Integraciones**, seleccione **Sincronizar ahora** y elija un horario.

Si el certificado es autofirmado, agregue `SNIPEIT_VERIFY_TLS=false` o `TRMM_VERIFY_TLS=false`.

## Alertas

Vaya a **Administración → Alertas**. Configure uno o más canales, active **Enviar alertas**, seleccione **Guardar alertas** y luego **Enviar mensaje de prueba**.

- **Correo:** introduzca su servidor de correo, el puerto, el tipo de seguridad, el usuario y la contraseña.
- **Teams:** abra **Más opciones (...) → Flujos de trabajo** (More options → Workflows) del canal, elija **Send webhook alerts to a channel**, guárdelo y pegue el enlace que recibe. El flujo pertenece a quien lo creó, así que use una cuenta que vaya a permanecer.
- **Slack:** cree un webhook entrante (incoming webhook) para el canal y pegue su dirección.

Recibe como máximo un mensaje al día, y solo cuando algo nuevo requiere atención.

## Solución de problemas

| Mensaje | Qué hacer |
|---|---|
| Rechazó la clave o contraseña (HTTP 401) | Copie la clave de nuevo. Compruebe que no haya caducado y que usó el secreto, no su ID. |
| No tiene permiso para leer esto (HTTP 403) | La clave funciona, pero le falta un permiso. Revise la sección del servicio y la lista de IP permitidas, si la hay. |
| No tiene esa página (HTTP 404) | La dirección es incorrecta. Compruebe el puerto y el nombre del sitio o la carpeta. |
| Respondió con una página web en lugar de datos | La dirección lleva a una página de inicio de sesión o a un proxy como Cloudflare Access. Use la dirección directa del servicio. |
| Envió una redirección | Use `https://` y la dirección final. |
| El certificado no es de confianza | Instale un certificado de confianza o desactive la comprobación del certificado en esa integración. |
| No se pudo conectar | Pruebe desde el servidor: `curl -vk <dirección>`. Revise el firewall, el puerto y el DNS. |
| Está limitando las solicitudes (HTTP 429) | Sincronice con menos frecuencia. |
| La dirección cambió, así que introduzca de nuevo la clave | Es una medida de seguridad, para que una clave guardada nunca se envíe a otro servidor. |
| La clave de cifrado cambió | Vuelva a poner la clave de cifrado original en `.env`, o edite la integración e introduzca la clave de nuevo. |
| OK, pero se omitió todo | Los nombres no coinciden o **Agregar los elementos** está desactivado. Compare cómo están escritos o elija una organización para la conexión. |

Para más detalles, ejecute `docker compose logs --tail 50` en el servidor.
