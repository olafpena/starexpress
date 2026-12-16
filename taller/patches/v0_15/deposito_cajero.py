"""El Cajero registra depósitos bancarios (Deposito Bancario); cancelarlos sigue siendo de
Facturista y Jefe de Taller."""

from taller.flujo.configuracion import permisos_deposito_cajero


def execute():
    permisos_deposito_cajero()
