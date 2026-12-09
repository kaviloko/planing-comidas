"""Descarga los precios diarios de OpenCesta y guarda solo los productos de tu lista.

Genera:
- precios.json: precio de cada producto con sku asignado (Mercadona, zona mad1).
- candidatos.json: productos del catálogo que coinciden con tus palabras clave,
  para que elijas el sku la primera vez.
"""
import io
import json
import re
import tarfile
import urllib.request
from datetime import datetime, timezone

import pyarrow.parquet as pq

BASE = "https://github.com/ruvelro/opencesta/releases/latest/download/"
ZONA = "mad1"
CADENA = "mercadona"


def descargar(nombre):
    with urllib.request.urlopen(BASE + nombre, timeout=300) as r:
        return r.read()


def leer_precios(tar_bytes):
    """Devuelve {sku: fila} de Mercadona en la zona indicada, la fecha más reciente."""
    tar = tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz")
    patron = re.compile(rf"data/chain={CADENA}/zone={ZONA}/date=(\d{{4}}-\d{{2}}-\d{{2}})/prices\.parquet$")
    candidatos = []
    for miembro in tar.getmembers():
        coincide = patron.match(miembro.name)
        if coincide:
            candidatos.append((coincide.group(1), miembro.name))
    if not candidatos:
        raise SystemExit("No hay precios de Mercadona en la zona " + ZONA)
    fecha, ruta = max(candidatos)
    tabla = pq.read_table(io.BytesIO(tar.extractfile(ruta).read())).to_pylist()
    return fecha, {str(f["sku"]): f for f in tabla}


def leer_catalogo(parquet_bytes):
    return pq.read_table(io.BytesIO(parquet_bytes)).to_pylist()


def main():
    with open("productos.json", encoding="utf-8") as f:
        mis_productos = json.load(f)

    fecha, precios = leer_precios(descargar("prices.tar.gz"))
    catalogo = leer_catalogo(descargar("catalog-mercadona.parquet"))

    salida = {}
    pendientes = []
    for p in mis_productos:
        sku = str(p.get("sku") or "").strip()
        if sku and sku in precios:
            f = precios[sku]
            salida[p["id"]] = {
                "sku": sku,
                "nombre": f.get("display_name"),
                "precio": f.get("unit_price"),
                "precio_referencia": f.get("reference_price"),
                "formato_referencia": f.get("reference_format"),
                "oferta": f.get("is_discounted"),
            }
        else:
            pendientes.append(p)

    coincidencias = {}
    for p in pendientes:
        claves = [c.lower() for c in p.get("buscar", [])]
        hits = []
        for f in catalogo:
            texto = f"{f.get('legal_name') or ''} {f.get('brand') or ''}".lower()
            if claves and all(c in texto for c in claves):
                hits.append({"sku": str(f.get("sku")), "nombre": f.get("legal_name"), "marca": f.get("brand")})
        coincidencias[p["id"]] = hits[:15]

    ahora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open("precios.json", "w", encoding="utf-8") as f:
        json.dump({"actualizado": ahora, "fecha_precios": fecha, "zona": ZONA, "productos": salida}, f, ensure_ascii=False, indent=2)
    with open("candidatos.json", "w", encoding="utf-8") as f:
        json.dump({"actualizado": ahora, "candidatos": coincidencias}, f, ensure_ascii=False, indent=2)
    # Catálogo completo de la zona (todos los productos con precio), para buscar cualquier producto
    completo = [
        {"sku": sku, "nombre": f.get("display_name") or "", "precio": f.get("unit_price"), "formato": f.get("reference_format")}
        for sku, f in precios.items() if f.get("unit_price") is not None
    ]
    with open("catalogo.json", "w", encoding="utf-8") as f:
        json.dump({"actualizado": ahora, "fecha_precios": fecha, "zona": ZONA, "productos": completo}, f, ensure_ascii=False)

    print(f"Precios de {fecha}: {len(salida)} productos con sku, {len(pendientes)} pendientes de elegir.")


if __name__ == "__main__":
    main()
