"""Regla que advierte al completar Facturación con una factura sin timbrar (no bloquea)."""

from taller.flujo.configuracion import REGLA_CFDI_TIMBRADO, crear_reglas_ejemplo


def execute():
    crear_reglas_ejemplo(solo=REGLA_CFDI_TIMBRADO)
