# GlucoSmart · Sitio web

Web estática (HTML + CSS + JS, sin dependencias ni build) para presentar el proyecto GlucoSmart. Pensada para gestionarse con **GitHub** y publicarse con **Cloudflare Pages**.

```
index.html              Página principal
404.html                Página de error
assets/css, js, img     Estilos, scripts (gráfica de la simulación) e imágenes
assets/video            Vídeo de la simulación
docs/                   Plan técnico (PDF), log de la simulación y simulador (Python)
_headers, robots.txt    Cabeceras de seguridad/caché y rastreo
INFORMACION_PROYECTO.md Resumen completo del proyecto
```

## 1. Subir a GitHub
```bash
cd glucosmart-web
git init -b main
git add .
git commit -m "Web GlucoSmart"
git remote add origin https://github.com/TU_USUARIO/glucosmart-web.git
git push -u origin main
```
(Crea antes el repositorio vacío `glucosmart-web` en github.com.)

## 2. Enlazar con Cloudflare Pages
1. Cloudflare Dashboard → **Workers & Pages** → **Create** → **Pages** → **Connect to Git**.
2. Autoriza GitHub y elige el repositorio `glucosmart-web`.
3. Configuración de compilación: **Framework preset: None**, **Build command:** (vacío), **Build output directory:** `/` (raíz).
4. **Save and Deploy**. Obtendrás una URL `*.pages.dev`.
5. Dominio propio: proyecto → **Custom domains** → **Set up a domain** (p. ej. `glucosmart.com`).

A partir de ahí, cada `git push` a `main` publica automáticamente; las ramas generan vistas previas. (Los nombres de menú de Cloudflare pueden variar ligeramente.)

## Notas
- Las rutas son absolutas (`/assets/...`): funcionan en Cloudflare Pages y con dominio propio. En GitHub Pages de proyecto (`usuario.github.io/repo/`) habría que cambiarlas a relativas.
- El formulario de contacto abre el cliente de correo (`mailto:`). Para recibir mensajes sin cliente de correo, usa un servicio como Cloudflare Pages Functions, Formspree o similar.
- Para que `glucosmart@glucosmart.com` funcione hay que tener el dominio y configurar el correo (MX), p. ej. con Cloudflare Email Routing.
- El vídeo grande del plan (~122 MB) no está en el repositorio: GitHub rechaza archivos de más de 100 MB. Aloja ese vídeo en YouTube/Vimeo o Cloudflare Stream e incrústalo.
- Para probar en local: `python3 -m http.server 8000` y abre http://localhost:8000
