Company Brain frontend
The frontend is a shared application for the web browser and Windows desktop.
Technologies
- React: builds the user interface.
- TypeScript: defines data types and helps prevent coding errors.
- Tailwind CSS: handles styling and responsive layouts.
- Vite: runs the development server and builds the frontend.
- Electron: runs the React application as a desktop app.
Project structure
Path (inside client/)	Purpose
src/App.tsx	Controls navigation and stores the latest Ask answer.
src/pages/	Devices, Customers, Support Guides and Ask views.
src/components/	Sidebar, layout, shared record details, Markdown and source drawers.
src/api/	API requests, data types, validation and citation targets.
electron/main.cjs	Creates the desktop window and handles API requests.
electron/preload.cjs	Connects React to the Electron main process through IPC.
src/vite-env.d.ts	Defines the types used by the Electron bridge.
vite.config.ts	Configures Vite and the local API proxy.
package.json	Dependencies, build commands and Windows installer settings.


Features
- Devices: Search laptops by device ID, serial number or model. View device details, linked tickets and the owning customer. This is the default view.
- Customers: Search by customer ID or organisation name. View laptops, support tickets and agreements. Agreement PDFs open in the browser.
- Support Guides: Search published guides by keyword or ID. Guides are displayed as formatted Markdown with headings, lists and links.
- Ask Company Brain: Send a question to the backend and display the answer with numbered sources. Clicking a citation or Open source opens a details drawer without leaving Ask. The latest answer stays in memory when switching views.
API communication
All views use the same API client (src/api/client.ts). Search requests use GET and Ask uses POST. The backend returns JSON, which the client validates before displaying it.

In the browser, requests use fetch. Vite forwards /api requests to FastAPI during development. In production, Nginx handles this forwarding.

In the built Electron app, React calls named methods exposed by preload. IPC (inter-process communication) sends these calls to the main process, which validates the sender and arguments and makes the HTTP request. Node integration is disabled in the renderer.

The API client handles errors and cancellation. Normal requests time out after 10 seconds and Ask after 60 seconds. Old responses are ignored when a request is replaced. Cancelling a request does not necessarily stop work on the backend.

Markdown is rendered with react-markdown and remark-gfm. Raw HTML is skipped. Ask citation numbers are linked only to validated source targets. Extractive answers use separate paragraphs for readability.
Local development
Follow the [README quickstart](../README.md#quickstart-windows-powershell) to start PostgreSQL and FastAPI and install frontend dependencies.

From client/, run:
npm.cmd run dev
Open http://localhost:5173.
Electron
With the local backend running, use PowerShell in client/:
Remove-Item Env:ELECTRON_START_URL -ErrorAction SilentlyContinue
$env:COMPANYBRAIN_API_BASE_URL = "http://127.0.0.1:8000/api"
npm.cmd run build:desktop
To use live reload instead, keep Vite running in another terminal:
$env:ELECTRON_START_URL = "http://localhost:5173"
npm.cmd run desktop:dev
Live reload uses the browser request path. The built desktop version uses IPC.
Environment variables
Variable	Purpose
VITE_API_BASE_URL	Browser API address. Defaults to /api.
COMPANYBRAIN_API_BASE_URL	API address used by the built Electron app.
ELECTRON_START_URL	Optional local Vite address for Electron development.


Database settings and LLM credentials belong in the backend, not the frontend.
Windows installation
From client/, run:
npm.cmd run package:win
The installer is created at client/release/Company Brain Setup 0.1.0.exe (filename follows the package version).

Run the installer. To use the course server, set the Windows user environment variable in PowerShell:
[Environment]::SetEnvironmentVariable("COMPANYBRAIN_API_BASE_URL", "http://vamk.net:33019/api", "User")
Open Company Brain from the Start menu or desktop shortcut. Sign out and back in if the new environment variable is not picked up.
## Production web build
From client/, run:
$env:VITE_API_BASE_URL = "/api"
npm.cmd run build:web
The output is in client/dist/. Nginx on LXC 1 serves these files and forwards API requests to FastAPI on LXC 2. See [DEPLOYMENT.md](DEPLOYMENT.md).
Testing
Run these checks from client/:
.\node_modules\.bin\tsc.cmd --noEmit
node --check electron/main.cjs
node --check electron/preload.cjs
npm.cmd run build:web
Run git diff --check from the repository root.

Reported final checks passed: TypeScript, Electron syntax, production build, Windows packaging and installation. Browser and Electron tests covered searches, record details, PDF opening, guides, Ask responses and source navigation. Grounded Ask responses were tested against the local extractive backend. The user also manually obtained a sourced answer for the LT-1042 Friday evening scenario in Electron.
Limitations
- The course API uses unencrypted HTTP. Packaged Electron otherwise requires trusted HTTPS. Local HTTP is allowed in unpackaged Electron for development.
- The Windows installer is unsigned and may trigger a Windows security warning.
- Ask requires a working backend and data. Extractive mode needs no API key; other providers require their configured model service or credentials.
- The live LLM provider, trusted HTTPS and the latest deployed web build have not been independently verified.
- A direct customer citation was tested using a test-only citation, because the retriever currently provides customer information through other source types.
See [API.md](API.md) and [ARCHITECTURE.md](ARCHITECTURE.md) for more technical details.