# Obsidian MCP for Home Assistant

[English](#english) · [Español](#español) · [Releases](https://github.com/sergey08/obsidian-mcp-integration/releases)

## English

Read, search and edit Markdown notes in your Obsidian vault from ChatGPT or another compatible MCP client. The integration runs in Home Assistant Core. The current stable release is **v0.3.2**; **v0.3.3-beta.1** is a prerelease for testing.

[Release notes for v0.3.3-beta.1](docs/releases/v0.3.3-beta.1.md): a plain-language setup wizard for new installations. [Release notes for v0.3.2](docs/releases/v0.3.2.md): simplified configuration, unified diagnostics and secure credential renewal and viewing. All nine MCP tools retain their behavior annotations.

### Choose how Home Assistant sees your vault

| Your setup | Storage mode | Where you enter the path | Who synchronizes the files |
| --- | --- | --- | --- |
| You want to start without a sync server, or your Markdown files already exist under Home Assistant's `/share`. | `local` | The setup wizard creates `/share/obsidian-vault` for you; no path is asked. An existing folder can be selected later in **Reconfigure → Local vault**. | Your existing process, if any. LiveSync is disabled automatically in local mode. |
| Obsidian already uses **Self-hosted LiveSync** and you want Home Assistant to mirror the same CouchDB database. | `livesync` | Leave the shared path blank for the integration-managed vault at `/config/obsidian_mcp/vault`. For an existing shared Markdown vault under `/share`, enter it in **Shared LiveSync vault** and enable LiveSync. | The integration runs LiveSync CLI. CouchDB and the Obsidian plugin run separately. |

A folder on your phone or PC is only usable in local mode if Home Assistant can see the Markdown files under its own `/share`; the wizard's folder lives there, so you can reach it over a network share or a file editor. Install **Self-hosted LiveSync** in the Obsidian clients if you want CouchDB replication. You can add ChatGPT access to either storage mode independently.

### Install and set up

1. Open **Marketplace**, search for **Obsidian MCP**, and download the integration from the catalog. Restart Home Assistant if prompted. Requires Home Assistant **2026.9.0 or later**.

   **Alternative (custom repository):** If the integration does not appear in the catalog yet, open **Marketplace → Custom repositories**, add [this repository](https://github.com/sergey08/obsidian-mcp-integration) as **Integration**, then search for **Obsidian MCP** and download it.
2. Open **Settings → Devices & services → Add integration → Obsidian MCP**. The wizard speaks the Home Assistant system language (English, Spanish, German, French, Italian, Dutch or Portuguese; English otherwise) and asks two plain questions: where your notes live, and who will connect to them.
3. **Keep the notes in this Home Assistant** needs nothing else: the notes folder is created automatically and no path is asked. **Sync with Obsidian using LiveSync** asks for the LiveSync settings JSON; leave it blank to finish installing and add it later, with synchronization off until then. Then choose **ChatGPT**, **Another MCP client** or **Nobody for now**; only the fields for that choice appear.
4. **Reconfigure** is the advanced mode: select storage and services, then enter only the relevant paths and access settings. Credential files can be provisioned or explicitly renewed in the second step. Leave credential fields blank to retain existing values. Reconfigure displays whether credentials are stored. Select **Load saved credentials** in the first step to populate the existing tunnel key and Bearer token in masked password fields; use the eye icon and ordinary text selection to view or copy them. Only do this in a trusted, secure administrative session; do not share screenshots or API responses containing secrets. Without that explicit choice, existing secrets are not returned in the form. Open **Configure** to run diagnostics.

### Set up a synchronized vault

1. Set up CouchDB and verify that Self-hosted LiveSync works in Obsidian. On Home Assistant OS you can use a separate app such as [Obsidian Sync Server SSL](https://github.com/alexbelgium/hassio-addons/tree/master/obsidian_syncserver_ssl). Use a certificate trusted by Home Assistant Core and a CouchDB account with enough rights to replicate the target database.
2. Obtain a **LiveSync CLI settings JSON** for that database. Reuse a working CLI configuration or follow the [upstream CLI setup guide](https://github.com/vrtmrz/obsidian-livesync/tree/1.0.39/src/apps/cli) to prepare one from the setup information of your Obsidian client. In **Reconfigure → Storage and access settings → New LiveSync settings JSON**, paste the JSON. The form accepts CLI JSON and stores it privately at `/config/obsidian_mcp/settings/livesync-operativo.json`. To renew existing CouchDB credentials, paste the complete JSON and confirm replacement; only username and password changes for the same database are accepted. Connectivity is checked before replacement. Changes to the database, encryption or other replication parameters require a separate migration. Keep the JSON and any setup URI private, especially when the vault uses encryption or path obfuscation.
3. Download `livesync-ha-amd64.tar.gz` (x86-64) or `livesync-ha-arm64.tar.gz` (AArch64) and the matching `.sha256` from the [release](https://github.com/sergey08/obsidian-mcp-integration/releases/tag/v0.3.2). These bundles target Alpine-based Home Assistant Core. The integration expects `/config/obsidian_mcp/bin/livesync-cli`. On a different platform, provision a compatible LiveSync CLI wrapper with the same path, arguments and `LIVESYNC_DB_PATH` environment variable.
4. From a shell with write access to the Home Assistant configuration directory, verify and extract the downloaded archive. For AMD64, from the folder holding the two downloads:

   ```sh
   sha256sum -c livesync-ha-amd64.tar.gz.sha256 &&
     tar -xzf livesync-ha-amd64.tar.gz -C /config/obsidian_mcp
   ```

   Substitute `arm64` in both filenames for ARM64, or replace `/config` if your installation uses a different configuration directory. Fresh installs create the destination when the integration first loads. For upgrades, stop the LiveSync process before replacing its runtime.
5. In **Configure → Obsidian MCP diagnostics**, submit the check to verify CouchDB access. In **Reconfigure**, select `livesync`, enable LiveSync, and use the default **60-second** interval unless you need another value. Leave the shared path empty for the managed vault. Only use **Shared LiveSync vault** for an existing, populated Markdown folder under `/share`, with any previous writer stopped. Start with a test vault and confirm a new disposable note reaches another Obsidian client.

### Connect ChatGPT or another MCP client

- **ChatGPT.** Create or reuse a [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) in your OpenAI Platform organization and obtain its tunnel ID and a runtime API key authorized for it. Select a verified, platform-compatible executable from the [official tunnel-client releases](https://github.com/openai/tunnel-client/releases). Place it at `/config/obsidian_mcp/tunnel/bin/tunnel-client` and make it executable. Use **Reconfigure → Storage and access settings → Tunnel runtime key** to store or renew the key. Leave it blank to keep the current key. In **Reconfigure**, enter the ID and enable **Private OpenAI tunnel**. Select that tunnel in your ChatGPT workspace's custom MCP app setup, where available. Test by listing notes. The tunnel uses outbound connectivity and a private local MCP listener.
- **Other Streamable HTTP clients.** In **Reconfigure**, enable **Authenticated remote MCP** and provide a unique, random Bearer token of at least 32 characters. Connect the client to `https://<your-ha-host>/api/obsidian_mcp/mcp` over trusted HTTPS with `Authorization: Bearer <token>`. Leave this option off if you only use the OpenAI tunnel. With remote MCP enabled, leaving the token field blank in **Reconfigure** retains the current token.
- **Meta Muse via Tailscale (maintainer-reported working setup, v0.3.2).** Use a Tailscale-connected client with access to Home Assistant, enable authenticated remote MCP in Reconfigure, and add the Streamable HTTP endpoint `https://<your-ha-tailscale-host>/api/obsidian_mcp/mcp` (include the HTTPS port if needed). Supply the configured Bearer token as `Authorization: Bearer <token>` using the client's authentication settings. The URL must be reachable from the process that actually makes MCP requests, and its HTTPS certificate must be trusted. Verify with a list or read of a disposable note. This setup uses Tailscale for private reachability and Bearer for MCP authentication; neither replaces the other. No public port forwarding or Tailscale Funnel is required for a private tailnet connection. Restrict tailnet access to authorized devices/users. Do not publish your real endpoint or token. This is a reported working configuration, not an official Meta partnership or a guarantee for every Muse deployment.
- The nine tools cover listing, searching, reading, reading with revision, obtaining a revision, writing, appending, renaming and deleting. Deleted notes go to recoverable private trash under `/config/obsidian_mcp/mcp-trash`.

### Diagnostics, troubleshooting and recovery

**Configure** opens a single read-only diagnostic. Submit it to check the active vault, local MCP listener, CouchDB metadata access, LiveSync and OpenAI tunnel processes, and remote MCP configuration. A running process is not proof of replication or end-to-end remote access. Use a disposable test note and a real MCP request to verify those separately. Use **Reconfigure** for settings and initial provisioning.

If a note fails to sync, confirm the active vault path and LiveSync status, check CouchDB, and inspect Home Assistant and Obsidian LiveSync logs for TLS, configuration or replication errors. If ChatGPT cannot list notes, check the executable and its permissions, the runtime key's permissions, and the tunnel ID and workspace association. Only share redacted diagnostics.

### Migrate from the Home Assistant app

1. Record the active vault path and tunnel ID. Back up the vault, CouchDB, app settings, recoverable trash and LiveSync state. On the new integration, first test with the default isolated vault and optional services off.
2. While the app still runs, provision the CLI runtime, copy the private LiveSync settings, and copy the verified tunnel client and runtime key to the corresponding integration paths. Run **Configure → Obsidian MCP diagnostics** before the cutover.
3. Stop the old app before enabling the integration's LiveSync or reusing its tunnel ID. For a shared vault, use the same path in **Shared LiveSync vault**. For an app-managed vault, copy the Markdown files to the integration-managed vault after stopping the app. On an existing installation with compatible CLI/database formats, the local LiveSync database can be copied while the old CLI is stopped to preserve replication state. Retain the original data for recovery.
4. Enable LiveSync and the private tunnel in **Reconfigure**. Verify a read and a test write from ChatGPT, then open the new note in an Obsidian client. Keep the old app stopped with manual startup during the transition.
5. To roll back, disable the integration first, then restart the app. If you switched to a copy of the vault, reconcile edits made since switching to the integration before returning to the original folder.

## Español

Lee, busca y edita notas Markdown de tu bóveda de Obsidian desde ChatGPT u otro cliente MCP compatible. La integración se ejecuta dentro de Home Assistant Core. La versión estable actual es **v0.3.2**; **v0.3.3-beta.1** es una versión preliminar para pruebas.

[Notas de v0.3.3-beta.1](docs/releases/v0.3.3-beta.1.md): un asistente de configuración en lenguaje sencillo para instalaciones nuevas. [Notas de v0.3.2](docs/releases/v0.3.2.md): configuración simplificada, diagnóstico unificado y renovación y consulta segura de credenciales. Las nueve herramientas MCP conservan sus anotaciones de comportamiento.

### Elige cómo accede Home Assistant a tu bóveda

| Tu situación | Modo de almacenamiento | Dónde se indica la ruta | Quién sincroniza los archivos |
| --- | --- | --- | --- |
| Quieres empezar sin servidor de sincronización, o tus archivos Markdown ya están en `/share` de Home Assistant. | `local` | El asistente crea `/share/obsidian-vault` por ti; no se pregunta ninguna ruta. Una carpeta existente se puede elegir después en **Reconfigurar → Bóveda local**. | El proceso que ya uses, si lo hay. LiveSync se desactiva automáticamente en modo local. |
| Obsidian ya usa **Self-hosted LiveSync** y quieres que Home Assistant mantenga una copia sincronizada con el mismo CouchDB. | `livesync` | Deja la ruta compartida vacía para usar `/config/obsidian_mcp/vault`. Si ya tienes una bóveda Markdown compartida en `/share`, escríbela en **Bóveda compartida de LiveSync** y activa LiveSync. | La integración ejecuta LiveSync CLI. CouchDB y el complemento de Obsidian funcionan por separado. |

Una carpeta del móvil o del PC solo sirve en modo local si Home Assistant puede acceder a sus archivos Markdown dentro de su propio `/share`; la carpeta del asistente vive ahí, así que puedes llegar a ella por una carpeta de red o un editor de archivos. Si quieres replicar por CouchDB, instala **Self-hosted LiveSync** en tus clientes de Obsidian. Puedes conectar ChatGPT con cualquiera de los dos modos.

### Instala y configura la integración

1. Abre **Marketplace**, busca **Obsidian MCP** y descarga la integración desde el catálogo. Reinicia Home Assistant si te lo pide. Requiere Home Assistant **2026.9.0 o posterior**.

   **Alternativa (repositorio personalizado):** Si la integración aún no aparece en el catálogo, abre **Marketplace → Repositorios personalizados**, añade [este repositorio](https://github.com/sergey08/obsidian-mcp-integration) como **Integración**, busca **Obsidian MCP** y descárgala.
2. Ve a **Ajustes → Dispositivos y servicios → Añadir integración → Obsidian MCP**. El asistente habla el idioma del sistema de Home Assistant (inglés, español, alemán, francés, italiano, neerlandés o portugués; inglés en los demás casos) y hace dos preguntas sencillas: dónde viven tus notas y quién se va a conectar a ellas.
3. **Guardar las notas en este Home Assistant** no necesita nada más: la carpeta de notas se crea sola y no se pregunta ninguna ruta. **Sincronizar con Obsidian mediante LiveSync** pide el JSON de ajustes de LiveSync; déjalo vacío para terminar la instalación y añadirlo después, con la sincronización desactivada hasta entonces. Después elige **ChatGPT**, **Otro cliente MCP** o **De momento nadie**; solo aparecen los campos de esa elección.
4. **Reconfigurar** es el modo avanzado: elige almacenamiento y servicios y, en el segundo paso, indica solo las rutas y ajustes correspondientes. Puedes cargar o renovar explícitamente las credenciales en el segundo paso. Deja los campos de credenciales vacíos para conservar las existentes. Reconfigurar indica si hay credenciales guardadas. Marca **Cargar las credenciales guardadas** en el primer paso para rellenar la clave del túnel y el token Bearer existentes en campos de contraseña enmascarados; usa el ojo y la selección de texto habitual para verlos o copiarlos. Hazlo únicamente desde una sesión administrativa de confianza y mediante una conexión segura; no compartas capturas ni respuestas de API que contengan secretos. Sin esa elección explícita, el formulario no devuelve los secretos existentes. Usa **Configurar** para ejecutar el diagnóstico.

### Prepara una bóveda sincronizada

1. Configura CouchDB y comprueba que Self-hosted LiveSync funciona en Obsidian. En Home Assistant OS puedes usar una aplicación aparte como [Obsidian Sync Server SSL](https://github.com/alexbelgium/hassio-addons/tree/master/obsidian_syncserver_ssl). Usa un certificado que Home Assistant Core pueda validar y una cuenta de CouchDB con permisos para replicar la base de datos.
2. Consigue el **JSON de configuración de LiveSync CLI** para esa base de datos. Reutiliza una configuración funcional o sigue la [guía del CLI oficial](https://github.com/vrtmrz/obsidian-livesync/tree/1.0.39/src/apps/cli) para prepararla a partir de la configuración de tu cliente Obsidian. Pega el JSON en **Reconfigurar → Ajustes de almacenamiento y acceso → Nuevos ajustes JSON de LiveSync**. El formulario guarda el JSON del CLI de forma privada en `/config/obsidian_mcp/settings/livesync-operativo.json`. Para renovar las credenciales de CouchDB, pega el JSON completo y confirma la sustitución; solo se permiten cambios de usuario y contraseña de la misma base de datos. Se comprueba la conexión antes de sustituirlo. Cambiar la base de datos, el cifrado u otros parámetros de replicación requiere una migración independiente. Mantén en privado el JSON y cualquier URI de configuración, especialmente si la bóveda usa cifrado u ofuscación de rutas.
3. Descarga `livesync-ha-amd64.tar.gz` (x86-64) o `livesync-ha-arm64.tar.gz` (AArch64) y su `.sha256` de la [release](https://github.com/sergey08/obsidian-mcp-integration/releases/tag/v0.3.2). Los paquetes son para Home Assistant Core sobre Alpine. La integración busca `/config/obsidian_mcp/bin/livesync-cli`. En otra plataforma, prepara un lanzador LiveSync CLI compatible con esa misma ruta, los argumentos y la variable `LIVESYNC_DB_PATH`.
4. Desde un terminal con acceso de escritura al directorio de configuración, verifica el hash y extrae el paquete. En AMD64, desde la carpeta donde guardaste las dos descargas:

   ```sh
   sha256sum -c livesync-ha-amd64.tar.gz.sha256 &&
     tar -xzf livesync-ha-amd64.tar.gz -C /config/obsidian_mcp
   ```

   Cambia `amd64` por `arm64` en ambos nombres si corresponde, o sustituye `/config` si tu instalación usa otra ruta de configuración. En una instalación nueva, la integración crea el directorio de destino en la primera carga. Para actualizar el runtime, detén antes el proceso de LiveSync.
5. En **Configurar → Diagnóstico de Obsidian MCP**, envía la comprobación para verificar el acceso a CouchDB. En **Reconfigurar**, selecciona `livesync`, activa LiveSync y usa el intervalo de **60 segundos** salvo que necesites otro. Deja la ruta compartida vacía para la bóveda que gestiona la integración. Usa **Bóveda compartida de LiveSync** solo con una carpeta Markdown existente y con notas en `/share`, tras detener cualquier otro proceso de escritura o sincronización de esa carpeta. Empieza con una bóveda de prueba y comprueba que una nota desechable llega a otro cliente Obsidian.

### Conecta ChatGPT u otro cliente MCP

- **ChatGPT.** Crea o reutiliza un [túnel privado de OpenAI](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) en tu organización de OpenAI Platform y consigue su ID y una clave de ejecución autorizada para ese túnel. Descarga un ejecutable verificado y compatible con tu plataforma de las [releases oficiales de tunnel-client](https://github.com/openai/tunnel-client/releases). Colócalo en `/config/obsidian_mcp/tunnel/bin/tunnel-client` y dale permiso de ejecución. Guarda o renueva la clave en **Reconfigurar → Ajustes de almacenamiento y acceso → Clave de ejecución del túnel**. Si la dejas vacía se conserva la existente. En **Reconfigurar**, indica el ID y activa el túnel. Selecciona ese túnel al configurar la app MCP personalizada de tu espacio de ChatGPT, si esta opción está disponible. Prueba a listar las notas. El túnel usa una conexión saliente y un servidor MCP local privado.
- **Otros clientes Streamable HTTP.** En **Reconfigurar**, activa **MCP remoto autenticado** y proporciona un token Bearer aleatorio y exclusivo de al menos 32 caracteres. Configura el cliente con `https://<tu-host-ha>/api/obsidian_mcp/mcp` sobre HTTPS de confianza y la cabecera `Authorization: Bearer <token>`. Deja esta opción desactivada si solo usas el túnel de OpenAI. Con MCP remoto activo, dejar en blanco el token en **Reconfigurar** conserva el valor guardado.
- **Meta Muse mediante Tailscale (configuración funcional comunicada por el mantenedor, v0.3.2).** Utiliza un cliente conectado a Tailscale con acceso a Home Assistant, activa MCP remoto autenticado en Reconfigurar y añade el endpoint Streamable HTTP `https://<tu-host-ha-tailscale>/api/obsidian_mcp/mcp` (incluye el puerto HTTPS si es necesario). Introduce el token Bearer configurado como `Authorization: Bearer <token>` mediante los ajustes de autenticación del cliente. La URL debe ser accesible desde el proceso que realiza realmente las peticiones MCP y su certificado HTTPS debe ser de confianza. Comprueba el acceso listando notas o leyendo una nota de prueba. Tailscale proporciona conectividad privada y Bearer autentica el MCP; ninguno sustituye al otro. Una conexión privada a la tailnet no requiere redirección pública de puertos ni Tailscale Funnel. Restringe el acceso a la tailnet a dispositivos y usuarios autorizados. No publiques tu endpoint real ni tu token. Es una configuración funcional comunicada por el mantenedor, no una colaboración oficial con Meta ni una garantía para todas las instalaciones de Muse.
- Las nueve herramientas permiten listar, buscar, leer, leer con revisión, obtener una revisión, escribir, añadir texto, renombrar y borrar. Las notas borradas se conservan en la papelera privada recuperable de `/config/obsidian_mcp/mcp-trash`.

### Menús, diagnóstico y recuperación

**Configurar** abre un diagnóstico único de solo lectura. Envíalo para comprobar la bóveda activa, el servidor MCP local, el acceso a los metadatos de CouchDB, los procesos LiveSync y del túnel y la configuración del MCP remoto. Un proceso iniciado no demuestra que la replicación ni el acceso remoto funcionen de extremo a extremo. Compruébalos por separado con una nota desechable y una petición MCP real. Usa **Reconfigurar** para los ajustes y la carga inicial de credenciales.

Si una nota no se sincroniza, comprueba la ruta activa, el estado de LiveSync y la conexión a CouchDB. Revisa en Home Assistant y Obsidian los errores de certificados, configuración o replicación. Si ChatGPT no puede listar notas, comprueba el ejecutable y sus permisos, los permisos de la clave, el ID del túnel y su asociación con el espacio de ChatGPT. Oculta los datos privados antes de compartir registros.

### Migra desde la aplicación de Home Assistant

1. Identifica la bóveda en uso y el ID del túnel. Haz una copia de la bóveda, CouchDB, los ajustes de la aplicación, la papelera recuperable y el estado de LiveSync. Prueba la integración primero con la bóveda aislada y los servicios opcionales desactivados.
2. Con la aplicación todavía iniciada, instala el runtime del CLI y copia de forma privada los ajustes de LiveSync, el cliente verificado del túnel y la clave de ejecución a las rutas correspondientes de la integración. Ejecuta **Configurar → Diagnóstico de Obsidian MCP** antes del cambio.
3. Detén la aplicación anterior antes de activar LiveSync en la integración o reutilizar el mismo ID de túnel. Si usabas una bóveda compartida, pon la misma ruta en **Bóveda compartida de LiveSync**. Si usabas una bóveda interna de la aplicación, copia sus archivos Markdown a la bóveda gestionada por la integración con la aplicación detenida. Si los formatos del CLI y la base local son compatibles, puedes copiar la base de LiveSync con el CLI anterior detenido para conservar el estado de replicación. Conserva los datos originales para poder volver atrás.
4. Activa LiveSync y el túnel privado en **Reconfigurar**. Comprueba una lectura y una escritura de prueba desde ChatGPT y abre la nota nueva en un cliente de Obsidian. Mantén la aplicación anterior detenida y con arranque manual durante la transición.
5. Si necesitas volver atrás, desactiva primero la integración y después arranca la aplicación. Si migraste a una copia de la bóveda, reconcilia los cambios hechos desde el corte antes de volver a la carpeta original.
