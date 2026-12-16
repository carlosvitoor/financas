"""De onde vêm os dados da Revenda (o conector): o registro que você faz pela tela (data/revenda/revenda.json)."""

from __future__ import annotations

from financas.revenda.registro.store import ResaleStore


def resale_store(ctx) -> ResaleStore:
    return ResaleStore(ctx.folder("revenda"), ctx.settings.start)
