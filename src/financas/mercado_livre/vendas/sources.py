"""De onde vêm os dados do Mercado Livre (o conector): as planilhas da pasta data/mercado-livre."""

from __future__ import annotations

from datetime import date

from financas.mercado_livre.vendas.service import MercadoLivreService


def sales_service(ctx) -> MercadoLivreService:
    return MercadoLivreService(ctx.folder("mercado_livre"), date.today(), ctx.settings.start)
