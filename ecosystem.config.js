// Producción en el servidor 51 (desde el 29/12/2026): JustiOrienta corre en PM2 como "justiorienta".
//   pm2 start ecosystem.config.js && pm2 save      (primera vez)
//   pm2 restart justiorienta                       (tras actualizar el código; antes: alembic upgrade head)
// La configuración (base, clave, ENTORNO=produccion, LSP_MODO_DEMO) se lee del .env de esta carpeta.
module.exports = {
  apps: [{
    name: "justiorienta",
    cwd: __dirname,
    script: require("path").join(__dirname, ".venv", "Scripts", "python.exe"),
    args: "-m uvicorn app.main:app --host 0.0.0.0 --port 8743 --workers 1 --proxy-headers",
    interpreter: "none",
    autorestart: true,
    max_restarts: 10,
    restart_delay: 5000,
    windowsHide: true,
  }],
};
