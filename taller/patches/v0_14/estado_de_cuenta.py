"""Conciliación contra el estado de cuenta del banco: DocType "Estado de Cuenta Bancario"
(PDF de BBVA -> Bank Transaction de ERPNext -> cruce con cobros, depósitos y órdenes) y
reporte "Conciliacion Bancaria" (taller/erp/conciliacion.py).

Los DocTypes y el reporte los crea migrate; aquí solo los permisos de facturación y del
jefe de taller. No toca datos: los movimientos se crean al cargar cada estado de cuenta."""

from taller.flujo.configuracion import asignar_permisos


def execute():
    asignar_permisos()
