"""Entrega de un clip de seña con soporte de Range (HTTP 206).

Safari en iPhone/iPad no reproduce un <video> si el servidor no acepta
pedidos por rango -- y el público que más usa esto llega desde el celular.
Compartido entre el endpoint público y la vista previa del panel."""
import re

from fastapi import HTTPException, Request
from fastapi.responses import Response

_RANGO = re.compile(r"bytes=(\d*)-(\d*)")


def respuesta_video(datos: bytes, tipo: str, request: Request, cache: str) -> Response:
    total = len(datos)
    cabeceras = {"Accept-Ranges": "bytes", "Cache-Control": cache}
    rango = request.headers.get("range")
    m = _RANGO.fullmatch(rango.strip()) if rango else None
    if not m or (not m.group(1) and not m.group(2)):
        return Response(content=datos, media_type=tipo, headers=cabeceras)

    if m.group(1):
        inicio = int(m.group(1))
        fin = int(m.group(2)) if m.group(2) else total - 1
    else:  # "bytes=-500": los últimos 500 bytes
        inicio = max(total - int(m.group(2)), 0)
        fin = total - 1
    fin = min(fin, total - 1)
    if inicio > fin or inicio >= total:
        raise HTTPException(416, "Rango no válido", headers={"Content-Range": f"bytes */{total}"})

    cabeceras["Content-Range"] = f"bytes {inicio}-{fin}/{total}"
    return Response(content=datos[inicio:fin + 1], status_code=206, media_type=tipo, headers=cabeceras)
