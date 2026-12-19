"""Resumen determinista. Cumple el puerto sin llamar a un proveedor externo."""

from gestor_incidentes.domain.entities import NivelImpacto, TipoServicio
from gestor_incidentes.logging_config import redactar_texto


class ResumenDeterminista:
    """Plantilla local y reproducible. No envía la descripción fuera del proceso."""

    def resumir(
        self,
        *,
        asunto: str,
        descripcion: str,
        tipo_servicio: TipoServicio,
        nivel_impacto: NivelImpacto,
    ) -> str:
        asunto_seguro = redactar_texto(asunto.strip())
        extracto = redactar_texto(descripcion).strip()
        if len(extracto) > 180:
            extracto = extracto[:177].rstrip() + "..."
        return (
            f"[{tipo_servicio.value} | impacto {nivel_impacto.value}] "
            f"{asunto_seguro}. Contexto: {extracto}"
        )
