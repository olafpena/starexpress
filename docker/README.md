# Entorno local (Docker)

ERPNext v16.37.0 con la app `taller` de este repo y la app `cfdi_mx` (facturación
CFDI 4.0, repo aparte clonado junto a este: `../cfdi_mx`, o la ruta en `CFDI_APP_PATH`
de `docker/.env`). Sitio `frontend` en
http://localhost:8080 (usuario `Administrator`, contraseña `admin`).

## Levantar

```bash
cd docker
docker compose up -d --build
docker compose logs -f create-site   # espera a que termine con código 0
```

`create-site` crea el sitio `frontend` con ERPNext, `taller` y `cfdi_mx` si no existe;
si ya existe, instala las apps que falten y corre `bench migrate`.

El código de la app se monta desde la raíz del repo en `apps/taller` de todos los
servicios de Frappe (y `cfdi_mx` en `apps/cfdi_mx`). Con `developer_mode`, lo que se
edita en el Desk (DocTypes, workspaces) queda en el repo de cada app: haz commit y push ahí.

| Cambio | Qué correr |
|---|---|
| Código Python | `docker compose restart backend pdf-local queue-short queue-long scheduler` |
| DocTypes o patches | `docker compose exec backend bench --site frontend migrate` |
| JS o CSS de `taller/public` | `docker compose exec backend bench build --app taller` |
| Dependencias, `Containerfile` o versión de ERPNext | `docker compose up -d --build` |

## Datos

La base de datos y los archivos del sitio están en los volúmenes
`taller_db-data` y `taller_sites`.
`docker compose down` los conserva; **no uses `docker compose down -v`**, que los
borra. Respaldo:

```bash
docker compose exec backend bench --site frontend backup --with-files
```

## Pruebas

```bash
docker compose exec backend bench --site frontend execute taller.tests.regresion.correr
```

## Actualizar ERPNext

Cambia `BASE_IMAGE` en `Containerfile` y la etiqueta `taller-local:v16.xx.x` en
`compose.yml`, luego `docker compose up -d --build`.

## PDF

Los PDF los genera wkhtmltopdf dentro de `backend`, que pide el CSS y las imágenes a la dirección
del sitio (`http://localhost:8080`; `create-site` deja `http_port` 8080 en el `site_config`). Dentro del
contenedor esa dirección no existe: el servicio `pdf-local` (un nginx en la red de `backend`) la atiende,
y también el puerto 80 para el encabezado y pie (`pdf-local.conf`). Si reinicias `backend`, reinicia
también `pdf-local`; si no, los PDF de ERPNext fallan con *ConnectionRefusedError*.

