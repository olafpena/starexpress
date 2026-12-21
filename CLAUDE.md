# CLAUDE.md

Guidance for Claude Code working in this repo.

## What this is

`taller` is a Frappe/ERPNext **v16** app for a Mexican auto repair shop (StarExpress):
mechanical work (*mecánica*) and body & paint (*hojalatería y pintura*). It models the
shop order workflow and hands accounting to standard ERPNext documents. Code, DocTypes,
labels, commit-facing text and test names are in **Spanish**; keep it that way.

- Repo: `github.com/olafpena/starexpress`, branch `main`. The app package is `taller/`
  (module `Taller`, `modules.txt`).
- Depends on ERPNext (`required_apps`), `ultravin` (offline VIN decoder) and, in the Docker
  env, the sibling app `cfdi_mx` (CFDI 4.0 invoicing, separate repo at `../cfdi_mx`).
- `README.md` (Spanish) is the functional spec: read the section for the area you touch.
  It still says "v14/v15"; `pyproject.toml` pins `frappe >=16,<17`, which is the truth.

## Glossary

| Term | Meaning |
|---|---|
| Orden Taller (O.S.) | The shop order; core DocType, driven by the workflow |
| Tipo de orden | `Hojalatería y Pintura` (default), `Mecánica`, or `Ambos` (mechanical then body & paint) |
| Tipo de flujo | Who pays: `Particular` (private), `Agencia` (dealer is the customer), `Aseguradora` (insurer + customer deductible) |
| Paso / Estado | Workflow step; each step is `En Proceso` → `Completado` or `Anulado` (skipped) |
| Inventario | Vehicle intake checklist at Recolección/Recepción: vehicle, accessories, body damage zones, photos, signatures, agency order |
| Valuación | Damage estimate (Valuacion Taller), parsed from an Audatex PDF or typed by hand; must be approved to finish Recepción |
| Conceptos | Order lines (Concepto Orden Taller); approved valuation rows are linked and locked |
| Regla Transicion Taller | Desk-editable Python condition that blocks or warns on a transition |
| Estatus | Catalog `Estatus Orden Taller` (Activo/Inactivo/Cancelado/Terminado), separate from workflow state |
| Cobranza / C X C | Collections / accounts receivable (`estado_cobro`: Sin venta, C X C, Cobrado) |
| Estéticas | Agency invoices with no order (item `ESTETICA`), income but not collections |
| Depósito Bancario | Moves card/cash receipts to the bank via a Journal Entry (net, commission, IVA acreditable) |
| Conciliación | Bank reconciliation; Bank Transaction clearance date flows to `fecha_deposito` |
| Estado de Cuenta Bancario | Uploaded bank statement PDF -> one Bank Transaction per line -> auto-matched to Payment Entry / Deposito Bancario JE; unmatched credits can become an order's Payment Entry |
| Costeo | Per-order profitability: one Project per order, timesheets per step, stock consumption |
| Deducible | Insurance deductible, captured with IVA, billed to the customer as item `DEDUCIBLE` |

## Layout

```
taller/
  hooks.py                 doc_events on ERPNext doctypes, doctype_js, extend_doctype_class, after_install
  patches.txt              [pre_model_sync] / [post_model_sync] patch list
  patches/v0_N/            one folder per release (currently up to v0_16)
  flujo/configuracion.py   SINGLE source of truth for the workflow: steps, sequences (FLUJOS,
                           FLUJOS_POR_ORDEN), states, roles, permissions, sample rules; instalar()
  flujo/pasos.py           steps child table + real hours;  flujo/reglas.py  rule engine
  flujo/estatus.py         syncs Estatus with workflow transitions
  erp/documentos.py        Quotation / Sales Order / Sales Invoice / Payment Entry from an order,
                           multi-order invoices (FacturaTaller), order amounts, CUSTOM FIELDS on ERPNext doctypes
  erp/configuracion_empresa.py  idempotent company setup: accounts, modes of payment, items, cost center, warehouse
  erp/costeo.py            Project, Timesheets, Stock Entry costing
  erp/conciliacion.py      Deposito Bancario, Bank Transaction hook, statement matching (candidatos,
                           conciliar_automaticamente, crear_cobro_de_movimiento)
  erp/estado_cuenta_bbva.py  BBVA PDF statement reader (pdfplumber), validated against its own totals
  erp/limpieza.py          delete all test data
  valuacion/audatex.py     Audatex PDF parser;  vehiculo/vin.py  VIN check digit + prefill
  fotos.py                 forces shop photos/signatures private, thumbnails
  public/js/               vin.js, fotos.js, documentos_erp.js (attached via doctype_js)
  taller/doctype/          app DocTypes (JSON + py + js)
  taller/report/           cobranza_mensual, conciliacion_bancaria, rentabilidad_orden_taller (Script Reports)
  taller/workspace/, workspace_sidebar/, desktop_icon/   Desk navigation (synced on migrate)
  tests/regresion.py       end-to-end regression suite
docker/                    local ERPNext stack (compose.yml, Containerfile, README.md)
```

## Dev environment (Docker)

Local stack is compose project `taller` in `docker/`: ERPNext v16.37.0 + `taller` + `cfdi_mx`,
site `frontend`, http://localhost:8080, user `Administrator` / `admin`. The repo root is
bind-mounted at `apps/taller`, with `developer_mode` on, so DocType/workspace edits made in
the Desk are written back into this repo.

```bash
cd docker
docker compose up -d --build                 # first run, or after deps / Containerfile / ERPNext version change
docker compose logs -f create-site           # wait for exit 0 (creates site or installs apps + migrate)
```

| After changing | Run (from `docker/`) |
|---|---|
| Python | `docker compose restart backend pdf-local queue-short queue-long scheduler` (pdf-local shares backend's network; restart them together, then `frontend` if nginx gives 502) |
| DocType JSON or patches | `docker compose exec backend bench --site frontend migrate` |
| JS/CSS in `taller/public` | `docker compose exec backend bench build --app taller` |
| Workflow config (`flujo/configuracion.py`) | `docker compose exec backend bench --site frontend execute taller.flujo.configuracion.instalar --kwargs "{'reconstruir': True}"` |

Other useful commands (prefix with `docker compose exec backend` in Docker, or run in a bench):

```bash
bench --site frontend execute taller.erp.configuracion_empresa.configurar --kwargs "{'company': '<Compañía>'}"
bench --site frontend backup --with-files
bench --site frontend console
```

## Tests

The real suite is `taller/tests/regresion.py`, run against a live, configured site:

```bash
docker compose exec backend bench --site frontend execute taller.tests.regresion.correr
# include the Audatex PDF case:
... execute taller.tests.regresion.correr --kwargs "{'pdf': '/ruta/VALUACION.pdf'}"
# one case with full traceback:
... execute taller.tests.regresion.uno --kwargs "{'nombre': 'estado_de_cobro'}"
```

- Each case runs in a savepoint and is rolled back; everything is rolled back at the end and
  test files are removed from disk. It leaves no data. Output ends with `N/M casos correctos`.
- Requires the company to be configured first (`configurar`).
- New cases: a function decorated with `@caso`, using `verifica()`, `bloquea()`, `avisos()` and
  the helpers (`orden()`, `levantar_inventario()`, `valuacion_manual()`, `avanza()`, `pagar()`...).
  Add a case for every feature or bug fix; keep the count in your report.
- `test_orden_taller.py` is an empty stub; don't rely on `bench run-tests`.

## Conventions

- **Spanish everywhere**: identifiers, DocType and field names, messages, docstrings, patch names.
  DocType names drop accents and ñ (`Danio de Carroceria`, `Zona de Carroceria`); user-facing
  labels and select values keep them (`Hojalatería y Pintura`, `Mecánica`).
- Use the constants in `flujo/configuracion.py` and `erp/configuracion_empresa.py`
  (`TIPO_ORDEN_*`, `ROL_*`, `CUENTAS_SUGERIDAS`, item codes) instead of string literals.
- **Workflow** is generated, never hand-built: change `PASOS` / `SECUENCIA_*` / `FLUJOS` and
  re-run `instalar(reconstruir=True)`. Frappe allows one workflow per DocType, so order type and
  flow type are encoded as transition conditions. Every sequence must end in the same final step
  (Facturación, docstatus 1). Hand-written transition conditions are preserved on rebuild.
- **Custom fields on ERPNext doctypes** (Sales Invoice, Payment Entry, Mode of Payment...) live in
  `CAMPOS_PERSONALIZADOS` in `erp/documentos.py` and are created by `crear_campos_personalizados()`
  (called from `instalar` and from patches). No fixtures; the fixtures block in hooks.py is
  deliberately commented out because it would overwrite Desk edits on every migrate.
- **Patches**: one folder per release, `taller/patches/v0_<N>/<descriptive_name>.py` with
  `execute()`, plus `__init__.py`, appended to `patches.txt` under `[post_model_sync]` (use
  `[pre_model_sync]` only if data must move before the schema changes). Patches must be
  idempotent and backfill existing records. `__version__` in `taller/__init__.py` (0.7.0) does not
  track the patch folder number.
- ERPNext integration goes through `doc_events` in hooks.py, not by editing ERPNext. Order totals,
  paid, balance and `estado_cobro` are recalculated from submitted ERPNext docs
  (`actualizar_orden`); don't store them by hand.
- Mexico context: currency MXN, IVA from the company default tax template (`plantilla_impuestos` / `tasa_impuestos`), territory
  `Mexico`. No rounding to the peso (CFDI needs cents). CFDI itself is the `cfdi_mx` app, not here.
- Docs: when behavior changes, update the matching section of `README.md` (Spanish).

## Gotchas

- Never `docker compose down -v`: it deletes volumes `taller_db-data` and `taller_sites` (the DB).
- Editing a DocType in the Desk rewrites its JSON in this repo; review `git diff` for unintended
  field removals (a past Form Builder edit dropped `paso_actual`, `workflow_state`,
  `requiere_recoleccion` and `direccion_recoleccion` from Orden Taller).
- ERPNext 16.51+ moved the default warehouse from Stock Settings to Company; use
  `almacen_predeterminado()`.
- `configurar()` needs a chart of accounts with the suggested account names (or explicit
  `cuentas`); it lists every missing account in the error.
- Multi-order invoices leave the header `orden_taller` empty and list orders in `ordenes_taller`;
  each item row carries its own `orden_taller` and project. `FacturaTaller` skips ERPNext's
  header-project check for these.
- Shop photos and signatures are forced private (`File.after_insert`).
- PDFs: wkhtmltopdf runs in `backend` and fetches CSS/images from the site URL (`http://localhost:8080`, from
  `http_port` 8080 in site_config). The `pdf-local` service (nginx in backend's network, plus port 80 via
  `docker/pdf-local.conf` for headers/footers) serves that address inside the container.
- `taller.erp.limpieza.borrar` deletes all orders and linked ERPNext docs and cannot be undone.
