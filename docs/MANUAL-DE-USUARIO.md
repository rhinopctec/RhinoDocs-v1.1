<img src="../app/static/letterhead.png" alt="RhinoPCTec: soporte de TI, reparación de equipos y seguridad" width="360">

# Manual de usuario de RhinoDocs

Cómo usar RhinoDocs en el día a día: documentar clientes, guardar contraseñas, llevar proyectos, gestionar altas y bajas, y compartir información con los clientes. Escrito para la versión 1.8.

**[Descargar este manual en PDF](RhinoDocs-Manual-de-Usuario.pdf)** · [English](USER-MANUAL.md)

Para instalar o actualizar RhinoDocs, consulte la [guía de instalación](INSTALACION.md). Para conectar otros servicios, consulte la [guía de integraciones](INTEGRACIONES.md).

## Contenido

1. [Primeros pasos](#1-primeros-pasos)
2. [Iniciar sesión y moverse por la aplicación](#2-iniciar-sesión-y-moverse-por-la-aplicación)
3. [Organizaciones](#3-organizaciones)
4. [Activos](#4-activos)
5. [Contraseñas](#5-contraseñas)
6. [Documentos y base de conocimientos](#6-documentos-y-base-de-conocimientos)
7. [Archivos, enlaces y diagrama de red](#7-archivos-enlaces-y-diagrama-de-red)
8. [Dar de alta a un cliente](#8-dar-de-alta-a-un-cliente)
9. [Dar de baja a un cliente](#9-dar-de-baja-a-un-cliente)
10. [Cartas, formularios e imagen de marca](#10-cartas-formularios-e-imagen-de-marca)
11. [Proyectos](#11-proyectos)
12. [El portal de clientes](#12-el-portal-de-clientes)
13. [Su cuenta y su idioma](#13-su-cuenta-y-su-idioma)
14. [Administración](#14-administración)
15. [Revisiones periódicas](#15-revisiones-periódicas)
16. [Solución de problemas](#16-solución-de-problemas)

## 1. Primeros pasos

Haga esto una sola vez, en este orden, como administrador.

1. **Cree su propia empresa.** Seleccione **Organizaciones → Nueva organización**, escriba el nombre de su empresa y elija el tipo **Interna**.
2. **Agregue los datos de su empresa.** Vaya a **Altas y bajas → Plantillas de documentos** y complete **Datos de su empresa**. Sus cartas los utilizan.
3. **Revise su logotipo.** En la misma página, vea la muestra en **Imagen de marca** y cambie el logotipo o el color si hace falta.
4. **Agregue a su equipo.** Vaya a **Administración → Usuarios → Agregar usuario**.
5. **Proteja su cuenta.** Seleccione su nombre, arriba a la derecha, y luego **Configurar autenticación**.
6. **Agregue su primer cliente.** Seleccione **Altas y bajas → Iniciar alta**. Se crean el cliente y una lista de tareas que lo guía en el resto.

## 2. Iniciar sesión y moverse por la aplicación

Abra la dirección que le dio su administrador e introduzca su correo y contraseña. Si usa una aplicación de autenticación, introduzca después el código de 6 dígitos. Si su empresa configuró el inicio de sesión único, puede usar ese botón.

Después de 8 intentos fallidos, espere 15 minutos antes de volver a intentarlo. La sesión se cierra a las 12 horas, salvo que su administrador lo haya cambiado.

**Para cambiar de idioma antes de entrar:** seleccione **English** o **Español** al pie de la página de inicio de sesión.

![El panel](manual/es/dashboard.png)

**El menú de la izquierda**

| Opción | Para qué sirve |
|---|---|
| **Panel** | Lo que requiere atención en todos los clientes |
| **Organizaciones** | Todos los clientes y su propia empresa |
| **Base de conocimientos** | Procedimientos de su equipo, sin relación con un cliente |
| **Contraseñas** | Contraseñas guardadas de todas las organizaciones |
| **Proyectos** | Trabajos para clientes, sus propias tareas y plantillas de proyecto |
| **Altas y bajas** | Listas de tareas y cartas para clientes que llegan o se van |
| **Tipos de activos** | Un mismo tipo de elemento de todos los clientes, como los dominios |
| **Administración** | Usuarios, integraciones, alertas y ajustes (solo administradores) |

**Buscar:** pulse **Ctrl+K** en cualquier pantalla y escriba un nombre, dirección IP, número de serie, usuario u otro texto. Use las flechas y **Intro** para abrir un resultado.

**Tema oscuro:** seleccione la luna o el sol, arriba a la derecha.

### Qué puede hacer cada rol

| | Administrador | Editor | Lector | Cliente |
|---|---|---|---|---|
| Ver todas las organizaciones | Sí | Sí | Sí | Solo la suya, en el portal |
| Agregar y cambiar información | Sí | Sí | No | No |
| Ver contraseñas guardadas | Sí | Sí | No | No |
| Gestionar proyectos, altas y bajas | Sí | Sí | Solo ver | No |
| Eliminar un proyecto | Sí | No | No | No |
| Eliminar una organización | Sí | No | No | No |
| Cambiar plantillas e imagen de marca | Sí | No | No | No |
| Usar Administración | Sí | No | No | No |

Si un botón de este manual no aparece en su pantalla, probablemente su rol no lo incluye.

## 3. Organizaciones

Una organización es un cliente, su propia empresa, un proveedor o un socio. Todo lo demás pertenece a una.

**Para agregar una:** seleccione **Organizaciones → Nueva organización**, escriba el nombre y elija el tipo y el estado. Si es un cliente nuevo y necesita una lista de tareas, inicie un alta: la organización se crea sola.

Las **notas rápidas** aparecen en la parte superior de la página del cliente. Úselas para lo primero que necesita un técnico: el teléfono fuera de horario, los usuarios VIP y las particularidades conocidas.

![Resumen de una organización](manual/es/organization.png)

### Las pestañas

- **Resumen:** la puntuación, lo que falta por corregir, las renovaciones y los tickets abiertos
- **Altas y bajas:** las listas de tareas de este cliente
- **Proyectos:** los proyectos de este cliente
- **Configuraciones, Contactos, Ubicaciones, etc.:** los activos de este cliente
- **Contraseñas, Documentos, Archivos:** todo lo guardado para este cliente
- **Diagrama de red:** se dibuja con los enlaces entre elementos

### La puntuación

Va de 0 a 100 y muestra qué tan completa está la documentación de un cliente. Se compone de:

| Parte | Puntos |
|---|---|
| Los campos obligatorios están completos | 30 |
| Las áreas básicas están cubiertas: contactos, ubicaciones, redes, configuraciones, copias de seguridad e internet | 25 |
| Los documentos están revisados | 15 |
| No hay contraseñas con el cambio atrasado | 15 |
| No hay nada vencido | 15 |

Atienda la lista **Acción pendiente** que está debajo. Seleccione un elemento para ir directamente a él.

### Exportar el manual del cliente

**Exportar manual** descarga la documentación del cliente en un solo archivo Markdown. Incluye nombres de cuentas, pero nunca contraseñas.

> **Revíselo antes de compartirlo.** Incluye las notas rápidas, todas las demás notas y las instrucciones de acceso y alarma.

## 4. Activos

Los activos son todo lo que usted administra. Estos tipos vienen incluidos:

| Tipo | Úselo para |
|---|---|
| **Configuraciones** | Servidores, computadores, firewalls, switches, impresoras y otros equipos |
| **Contactos** | Personas del cliente |
| **Ubicaciones** | Oficinas y sedes |
| **Redes** | Subredes y VLAN |
| **Internet / WAN** | Conexiones a internet |
| **Dominios** | Nombres de dominio |
| **Certificados SSL** | Certificados y dónde están instalados |
| **Aplicaciones y licencias** | Software, licencias y renovaciones |
| **Copias de seguridad** | Qué se respalda, dónde y con qué frecuencia |
| **Proveedores** | Proveedores y sus datos de soporte |

**Para agregar un activo:** abra el cliente, elija la pestaña del tipo y seleccione **Agregar**. Los campos *obligatorios* cuentan para la puntuación.

![La página de un equipo](manual/es/asset.png)

**Buenas prácticas**

- **Agregue primero ubicaciones y contactos.** Así podrá elegirlos en los equipos.
- **Marque Contacto principal** en la persona principal del cliente. Las cartas se dirigen a ella.
- **Complete las fechas de vencimiento** de garantías, dominios, certificados, licencias y contratos. Aparecen en el panel y en las alertas.
- **Archive en lugar de eliminar.** Seleccione **Editar** y marque **Archivado**. El elemento sale de las listas y de la puntuación, pero conserva su historial. **Ver archivados** muestra esa lista.

**Para encontrar un activo en una lista larga:** escriba en el cuadro **Filtrar**, encima de la lista.

## 5. Contraseñas

Las contraseñas se guardan cifradas. Cada vez que alguien ve o copia una, queda en el registro de auditoría. Los lectores y los clientes no pueden verlas.

**Para guardar una:** abra el cliente, elija **Contraseñas** y seleccione **Agregar contraseña**. El botón de los dados genera una contraseña segura.

![Las contraseñas de un cliente](manual/es/passwords.png)

**Para usar una:**

- **Botón de copiar:** copia la contraseña sin mostrarla.
- **Botón del ojo:** la muestra durante 20 segundos.

**Para recordar cambiarla:** escriba el número de días en **Cambiar cada**. Cuando llegue la fecha, aparecerá en el panel y en las alertas. Al guardar una contraseña nueva, la cuenta empieza de nuevo. RhinoDocs no cambia la contraseña en el equipo o servicio.

> **Guarde las contraseñas solo aquí.** No las escriba en notas rápidas, documentos, tareas ni notas de activos, donde más personas pueden leerlas.

## 6. Documentos y base de conocimientos

- **Los documentos de un cliente** están en la pestaña **Documentos** de su página.
- **La base de conocimientos** es para su equipo: normas, guías y procedimientos que sirven para todos los clientes. Los clientes no la ven.

**Para escribir uno:** seleccione **Nuevo documento**. Empiece con una plantilla si le sirve, como **Descripción de la red**, **Copia y restauración** o **Guía del servidor**. La vista previa aparece junto al texto mientras escribe.

Los documentos usan Markdown, una forma sencilla de dar formato:

| Escriba | Para obtener |
|---|---|
| `## Título` | Un título |
| `**negrita**` | **negrita** |
| `- elemento` | Una lista con viñetas |
| `1. elemento` | Una lista numerada |
| `- [ ] tarea` | Una casilla |
| `[texto](https://example.com)` | Un enlace |

**En la página de un documento puede:**

- **Editar.** Cada cambio se conserva, y **Historial** muestra las versiones anteriores.
- **Marcar como revisado** para confirmar que sigue siendo correcto. Los documentos se revisan cada 180 días, salvo que usted o su administrador elijan otro número.
- **Compartir con el cliente** para mostrarlo en el portal de clientes.
- **Agregar membrete** para poner su logotipo y sus datos arriba.
- **Imprimir o guardar como PDF.** En la ventana de impresión, elija **Guardar como PDF**.

## 7. Archivos, enlaces y diagrama de red

**Archivos:** seleccione **Agregar archivos** en un activo, un documento o la pestaña **Archivos** del cliente. Sirve para diagramas, contratos y fotos de los racks. Cada archivo puede pesar hasta 25 MB, salvo que su administrador lo haya cambiado. Los clientes ven un archivo solo si usted selecciona el ojo que tiene al lado.

**Enlaces entre elementos:** en un activo, contraseña o documento, busque **Elementos relacionados** y seleccione **Enlazar**. Por ejemplo, enlace un servidor con su contraseña de administrador, su copia de seguridad y su guía. El enlace aparece en ambos elementos.

**Diagrama de red:** esta pestaña de la página del cliente se dibuja sola con esos enlaces. Para agregar una conexión, seleccione **Conectar elementos**, elija los dos y agregue una etiqueta, como "puerto 24". El punto de cada equipo muestra su estado de monitoreo, si conectó un servicio de ese tipo.

## 8. Dar de alta a un cliente

1. Vaya a **Altas y bajas** y seleccione **Iniciar alta**.
2. Elija el cliente, o deje **Cliente nuevo…** y escriba el nombre.
3. Introduzca la **fecha de inicio**, el día en que usted asume el soporte. Las fechas de las tareas se calculan a partir de ella.
4. Elija a la persona responsable y seleccione **Iniciar alta**.

El estado del cliente pasa a ser **Alta**.

![Lista de tareas de un alta](manual/es/checklist.png)

**Avance con la lista**

- **Marque la casilla** cuando termine una tarea. RhinoDocs registra quién la hizo y cuándo.
- **Seleccione el lápiz** para cambiar la fecha, asignar la tarea, agregar notas o marcarla como **No aplica**.
- **Seleccione Agregar tarea** para lo que sea propio de este cliente.
- **Si cambia la fecha de inicio,** seleccione **Editar** arriba. Las fechas de las tareas pendientes se mueven con ella.

**Documentación hasta ahora**, a la derecha, muestra lo que aún falta de este cliente.

**Generar** crea una carta de bienvenida, un plan o un formulario para este cliente. Consulte [Cartas, formularios e imagen de marca](#10-cartas-formularios-e-imagen-de-marca).

**Cuando todas las tareas estén terminadas o marcadas como No aplica,** seleccione **Finalizar alta**. El estado del cliente pasa a ser **Activo**.

## 9. Dar de baja a un cliente

1. Vaya a **Altas y bajas** y seleccione **Iniciar baja**.
2. Elija el cliente y el **último día de servicio**.
3. Avance con la lista de tareas igual que en un alta.
4. Genere la carta de confirmación, el documento de traspaso y el acta.
5. Seleccione **Finalizar baja**. El estado del cliente pasa a ser **Dado de baja**.

**Aún activo en RhinoDocs**, a la derecha, muestra los usuarios del portal, integraciones, documentos compartidos y contraseñas que quedan.

> **Al finalizar, esto no se quita solo.** Antes, desactive los usuarios del portal del cliente, quite sus integraciones y deje de compartir sus documentos. Elimine las contraseñas cuando ya no necesite conservarlas.

Si finalizó demasiado pronto, abra la lista en **Finalizado** y seleccione **Reabrir**.

## 10. Cartas, formularios e imagen de marca

### Crear un documento

1. Abra el alta o la baja del cliente.
2. En el cuadro **Documentos**, seleccione **Generar**.
3. Elija un documento y seleccione **Generar**.

| Alta | Baja |
|---|---|
| Carta de bienvenida | Carta de confirmación de baja |
| Plan de alta | Documento de traspaso |
| Formulario de solicitud de información | Constancia de retiro de accesos |
| Carta de autorización al proveedor anterior | Recibo y acta de traspaso |
| Acta de conformidad del alta | |

![Una carta de bienvenida generada](manual/es/letter.png)

El documento se completa con los datos del cliente y se guarda en sus documentos. **Antes de enviarlo:**

- **Busque los [corchetes].** Indican datos que faltan. Agréguelos en la página del cliente y genere el documento de nuevo, o seleccione **Editar** y escríbalos.
- **Léalo completo.** Los documentos incluidos son puntos de partida generales. Pida a un abogado de su país que revise los que vaya a usar como acuerdo.
- **Desactive Encabezados y pies de página** en la ventana de impresión al guardar el PDF. Si no, el navegador agrega su propia fecha y dirección web.

Las contraseñas nunca se incluyen en un documento. Entréguelas aparte, por un medio seguro.

### Configurar su imagen de marca (administradores)

Vaya a **Altas y bajas → Plantillas de documentos**.

1. **Datos de su empresa:** escriba el nombre, dirección, teléfono, correo y sitio web, y seleccione **Guardar datos**.
2. **Imagen de marca:** elija un logotipo y un color, y seleccione **Guardar imagen de marca**. Se ve mejor un logotipo ancho con fondo blanco o transparente. Puede pesar hasta 1 MB.

![Datos de la empresa e imagen de marca](manual/es/branding.png)

Los documentos generados llevan el membrete automáticamente, excepto la carta de autorización, que es del cliente. Para agregarlo a otro documento, ábralo y seleccione **Agregar membrete**.

> **Los cambios de imagen también se aplican a los documentos que ya tiene.** Guarde en PDF lo que necesite conservar tal como lo envió.

### Cambiar los textos y las tareas (administradores)

- **Plantillas de documentos:** seleccione **Editar** junto a un documento. Las palabras entre llaves dobles, como `{{client}}`, se completan solas. **Marcadores que puede usar** las muestra todas. Están en inglés en ambos idiomas.
- **Listas de tareas:** cada línea es `días | tarea | detalles`. Los días se cuentan desde la fecha de inicio o el último día, así que `-7` es una semana antes. Las líneas que empiezan con `#` son títulos de sección.

Los cambios se aplican a las listas y documentos que cree a partir de ese momento. Siempre puede volver a la versión incluida.

## 11. Proyectos

Use un proyecto para cualquier trabajo con varios pasos, como una migración, un reemplazo de servidor o una mudanza de oficina. Para su trabajo interno, elija su propia empresa como cliente.

### Crear un proyecto

1. Vaya a **Proyectos** y seleccione **Nuevo proyecto**. También puede hacerlo desde la pestaña **Proyectos** en la página de un cliente.
2. Elija el cliente y una plantilla, o deje **Proyecto vacío** para agregar sus propias tareas.
3. Introduzca la **fecha de inicio**. Las fechas límite de la plantilla se cuentan desde ella.
4. Deje vacía la **fecha límite** para usar la de la última tarea, o introduzca la que acordó con el cliente.
5. Elija al responsable y seleccione **Crear proyecto**.

Plantillas incluidas: migración a Microsoft 365, reemplazo de servidor, renovación de firewall o red, renovación de computadores y mudanza de oficina. Compare las fechas y tareas con lo que acordó con el cliente.

![Un proyecto](manual/es/project.png)

### Trabajar en el proyecto

- **Marque la casilla** cuando una tarea esté hecha. **Seleccione el lápiz** para cambiar su fecha, asignarla, agregar notas o marcarla como **No aplica**.
- **Si cambia la fecha de inicio,** seleccione **Editar**. Las fechas de las tareas pendientes se mueven con ella. La fecha límite del proyecto no se mueve, así que cámbiela ahí también si hace falta.

**Cambie el estado** a la derecha:

| Estado | Cuándo usarlo |
|---|---|
| **Planificado** | Está acordado, pero no ha empezado |
| **En curso** | Está trabajando en él. También aparece en el panel |
| **En pausa** | Está esperando algo. No se muestran ni se envían avisos de atraso |
| **Completado** | Todas las tareas están hechas o marcadas como No aplica |
| **Cancelado** | No se va a terminar, pero quiere conservar un registro |

Los proyectos completados y cancelados pasan a **Cerrados** y no se pueden cambiar. Abra uno y seleccione **Reabrir** para continuar.

**Mis tareas** muestra todas las tareas pendientes que tiene asignadas, de proyectos, altas y bajas. Una tarea sin asignar corresponde al responsable del proyecto. No incluye los proyectos en pausa.

Los clientes no ven los proyectos en el portal.

### Plantillas de proyecto (administradores)

- **Cambiar o agregar una:** vaya a **Proyectos → Plantillas**. Cada línea es `días | tarea | detalles`. Los días se cuentan desde la fecha de inicio, así que `7` es una semana después.
- **Reutilizar un proyecto:** ábralo y seleccione **Guardar como plantilla**. No incluye las notas ni los responsables. Antes, revise que las tareas no mencionen al cliente.

## 12. El portal de clientes

El portal da a un cliente acceso de solo lectura a su propia organización. No puede ver a otros clientes ni cambiar nada.

**Para dar acceso a alguien (administradores):**

1. Vaya a **Administración → Usuarios → Agregar usuario**.
2. Elija el rol **Cliente (solo portal)** y su organización.
3. Envíe la dirección y la contraseña por separado. Pida que cambie la contraseña en **Cuenta**.

**Qué puede ver**

| Puede ver | Nunca ve |
|---|---|
| Los tipos de activos que usted permita | Contraseñas, tickets y la base de conocimientos |
| Los documentos y archivos compartidos | Notas, notas rápidas y etiquetas |
| El diagrama de red de esos activos | El estado de monitoreo y los ID de acceso remoto |

**Para comprobarlo antes de invitar:** abra el cliente y seleccione **Ver portal**.

**Para elegir qué tipos de activos ven los clientes (administradores):** vaya a **Administración → Acceso, portal e idioma**.

## 13. Su cuenta y su idioma

Seleccione su nombre, arriba a la derecha.

- **Cambiar contraseña:** al menos 10 caracteres.
- **Idioma:** elija español o inglés para sus pantallas en ese dispositivo. No afecta a los demás.
- **Aplicación de autenticación:** seleccione **Configurar autenticación**, escanee el código con su teléfono e introduzca los 6 dígitos. **Guarde los códigos de recuperación** en su gestor de contraseñas. Cada uno sirve una vez si pierde el teléfono.
- **Claves de API:** para scripts y automatización. Copie la clave nueva de inmediato, porque se muestra una sola vez.

## 14. Administración

Solo los administradores ven este menú.

| Pestaña | Qué se hace ahí |
|---|---|
| **Usuarios** | Agregar personas, cambiar roles, desactivar cuentas, restablecer la autenticación |
| **Tipos de activos** | Agregar tipos propios, como cámaras o centrales telefónicas |
| **Integraciones** | Conectar servicios como Microsoft 365, monitoreo y copias de seguridad |
| **Alertas** | Configurar un mensaje diario por correo, Teams o Slack |
| **Acceso, portal e idioma** | Inicio de sesión único, qué ven los clientes e idioma predeterminado |
| **Claves de API** | Ver y revocar las claves de todos |
| **Registro de auditoría** | Ver quién entró, vio una contraseña o cambió algo |
| **Copia de seguridad** | Descargar una exportación y ver cómo programar copias |

**Para cambiar el idioma predeterminado:** vaya a **Acceso, portal e idioma → Idioma predeterminado**. Se usa en la página de inicio de sesión, las cartas, las listas de tareas, el manual del cliente y las alertas. Lo que ya existe no cambia de idioma.

**Cuando alguien deja su equipo:**

1. Vaya a **Usuarios**, seleccione **Editar** junto a su nombre y desmarque **Cuenta activa**. Esto también cierra su sesión y detiene sus claves de API.
2. Revise en el **Registro de auditoría** qué contraseñas vio, y cámbielas.

**Para configurar las alertas:** elija qué enviar y cuándo, introduzca su servidor de correo o webhook y seleccione **Guardar alertas**. Luego seleccione **Enviar mensaje de prueba** para comprobar que llega.

**Las integraciones** solo leen de otros servicios y nunca los modifican. Una sincronización nunca reemplaza lo que usted escribió. Los pasos de cada servicio están en la [guía de integraciones](INTEGRACIONES.md).

**Copias de seguridad:** prográmelas en el servidor como se explica en la [guía de instalación](INSTALACION.md). Guarde la clave de cifrado en otro lugar. Sin ella no se pueden leer las contraseñas de una copia.

## 15. Revisiones periódicas

| Frecuencia | Qué hacer |
|---|---|
| **Cada día** | Revisar **Proyectos → Mis tareas**, y en el panel las tareas atrasadas y las renovaciones |
| **Cada semana** | Avanzar con los proyectos, altas y bajas en curso |
| **Cada mes** | Mejorar los clientes con menor puntuación y cambiar las contraseñas atrasadas |
| **Cada trimestre** | Revisar documentos, probar una restauración y comprobar quién tiene acceso en **Usuarios** |

## 16. Solución de problemas

| Problema | Qué hacer |
|---|---|
| **Falta una función nueva después de actualizar** | Pulse **Ctrl+F5**. Compruebe la versión al pie del menú |
| **Falta un botón** | Puede que su rol no lo permita. Consulte a un administrador |
| **Mi cuenta se bloqueó por muchos intentos** | Espere 15 minutos e inténtelo de nuevo |
| **Olvidé mi contraseña** | Pida a un administrador que ponga una nueva en **Administración → Usuarios** |
| **Perdí mi teléfono** | Entre con un código de recuperación, o pida a un administrador que seleccione **Restablecer autenticación** |
| **No acepta mi código de autenticación** | Compruebe que la hora de su teléfono sea automática. Un administrador puede revisar la hora del servidor |
| **No puedo finalizar una lista** | Quedan tareas pendientes. Termínelas o márquelas como **No aplica** |
| **Una carta tiene [corchetes]** | Faltan datos. Agréguelos en el cliente o en los datos de su empresa y genérela de nuevo |
| **Una carta sale en inglés** | Cambie el **Idioma predeterminado** en Administración y genérela de nuevo. Las plantillas que usted modificó conservan su texto |
| **Una carta tiene otro logotipo** | Un administrador puede cambiarlo en **Altas y bajas → Plantillas de documentos → Imagen de marca** |
| **El cliente no ve un documento** | Ábralo y seleccione **Compartir con el cliente**. Compruébelo con **Ver portal** |
| **Una integración muestra Error** | Lea el mensaje que aparece al lado y consulte la [guía de integraciones](INTEGRACIONES.md) |

---

RhinoDocs, de RhinoPCTec
