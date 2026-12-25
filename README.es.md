<img src="app/static/logo.png" alt="Logotipo de RhinoDocs" width="128">

# RhinoDocs en español

[English](README.md)

**Plataforma de documentación de TI de RhinoPCTec** para registrar, encontrar y conocer todo sobre el entorno de TI de cada cliente. Se instala en su propio servidor, en un solo contenedor de Docker y sin costo de licencias.

## Instalación rápida

En un servidor Linux con Docker y git, como root:

```bash
curl -fsSL https://raw.githubusercontent.com/rhinopctec/RhinoDocs-v1.1/main/install.sh | RHINODOCS_LANGUAGE=es bash
```

1. Abra `http://<ip-del-servidor>:8890` y cree la cuenta de administrador. Hágalo de inmediato: hasta entonces, cualquiera que llegue a la página puede crearla.
2. Guarde en su gestor de contraseñas la clave de cifrado (`RHINODOCS_SECRET_KEY`), que está en `~/docker/rhinodocs/.env`. Sin ella no se pueden recuperar las contraseñas guardadas.

Si el puerto 8890 está ocupado, agregue otro: `| RHINODOCS_LANGUAGE=es RHINODOCS_PORT=8891 bash`.

**Para actualizar,** ejecute el mismo comando. Primero hace una copia de seguridad y conserva sus datos y ajustes.

## Cambiar una instalación existente a español

Necesita la versión 1.7.0 o posterior.

- **Para todos:** **Administration → Sign-in and portal → Default language → Español**. Se usa en la página de inicio de sesión, las cartas, las listas de tareas, el manual del cliente y las alertas.
- **Solo para usted:** seleccione su nombre, arriba a la derecha, y elija el idioma en **Language**. También puede elegirlo al pie de la página de inicio de sesión.

Lo que usted escribió no se traduce, y los documentos y listas que ya existen no cambian de idioma.

## Qué incluye

- **Documentación de clientes:** equipos, contactos, redes, dominios, certificados, licencias, copias de seguridad y proveedores, con una puntuación que muestra lo que falta
- **Contraseñas cifradas,** con registro de cada consulta y recordatorios de cambio
- **Proyectos:** trabajos para cada cliente con tareas, responsables y fechas límite, y plantillas para migraciones, reemplazos y mudanzas
- **Altas y bajas de clientes:** listas de tareas con fechas y un generador de cartas, documentos de traspaso y actas con su logotipo
- **Portal de clientes** de solo lectura
- **Integraciones:** Microsoft 365, Zammad, Zabbix, Uptime Kuma, Checkmk, Wazuh, Proxmox, VMware, UniFi, Veeam, Datto, RhinoConnect, TeamViewer, AnyDesk, Snipe-IT y TacticalRMM
- **Alertas** por correo, Teams o Slack
- **Seguridad:** aplicación de autenticación, inicio de sesión único, roles y registro de auditoría

## Guías

- **[Manual de usuario](docs/MANUAL-DE-USUARIO.md)**, también en [PDF](docs/RhinoDocs-Manual-de-Usuario.pdf)
- **[Guía de instalación](docs/INSTALACION.md)**, con copias de seguridad, inicio de sesión único y solución de problemas
- **[Guía de integraciones](docs/INTEGRACIONES.md)**, con los pasos de cada servicio

Las cartas y formularios son puntos de partida generales. Pida a un abogado de su país que revise los que vaya a usar como acuerdo, y consulte las normas locales de protección de datos.

## Licencia

[MIT](LICENSE)
