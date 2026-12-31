#!/usr/bin/env python3
"""Actualiza los datos JSON incrustados en index.html desde los archivos fuente."""

import csv
import json
import pathlib
import re


ROOT = pathlib.Path(__file__).resolve().parent
EXPECTED_COUNTS = {
    "Norte 1": 27,
    "Norte 2": 28,
    "Centro 1": 33,
    "Centro 2": 25,
    "Sur 1": 26,
    "Sur 2": 27,
}
MOJIBAKE_MARKERS = ("Ã", "Â", "â€", "�")


def read_text(path):
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        text = raw.decode("utf-8-sig")
    else:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("cp1252")
    if any(marker in text for marker in MOJIBAKE_MARKERS):
        for source_encoding in ("cp1252", "latin-1"):
            try:
                repaired = text.encode(source_encoding).decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue
            if sum(text.count(marker) for marker in MOJIBAKE_MARKERS) > sum(
                repaired.count(marker) for marker in MOJIBAKE_MARKERS
            ):
                text = repaired
                break
    return text


def json_for_script(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    )


def replace_embedded_json(html, element_id, value):
    pattern = re.compile(
        r'(<script id="' + re.escape(element_id) +
        r'" type="application/json">).*?(</script>)',
        re.DOTALL,
    )
    result, replacements = pattern.subn(
        lambda match: match.group(1) + json_for_script(value) + match.group(2),
        html,
    )
    if replacements != 1:
        raise ValueError("No se encontró exactamente una sección de datos: " + element_id)
    return result


def main():
    csv_path = ROOT / "REGIONAL_IBA_D1_con_grupos_2027.csv"
    geojson_path = ROOT / "municipios_regional_2027.geojson"
    html_path = ROOT / "index.html"

    rows = list(
        csv.DictReader(read_text(csv_path).splitlines(), delimiter=";")
    )
    required = {
        "Longitud", "Latitud", "Name", "description", "Grupo", "Subgrupo",
        "Municipio", "Departamento", "Codigo", "CECO",
    }
    if not rows or not required.issubset(rows[0]):
        raise ValueError("El CSV no contiene todas las columnas requeridas.")

    counts = {}
    shops = []
    for row in rows:
        subgroup = " ".join(row["Subgrupo"].strip().title().split())
        counts[subgroup] = counts.get(subgroup, 0) + 1
        shops.append(
            {
                "lon": float(row["Longitud"]),
                "lat": float(row["Latitud"]),
                "nombre": row["Name"],
                "direccion": row["description"],
                "grupo": row["Grupo"],
                "subgrupo": subgroup,
                "municipio": row["Municipio"],
                "departamento": row["Departamento"],
                "codigo": row["Codigo"],
                "ceco": row["CECO"],
            }
        )
    if len(shops) != 166 or counts != EXPECTED_COUNTS:
        raise ValueError("Totales de tiendas inesperados: " + repr(counts))

    geojson = json.loads(read_text(geojson_path))
    features = geojson.get("features", [])
    if sum(feature["properties"]["tiendas"] for feature in features) != len(shops):
        raise ValueError("La suma de tiendas del GeoJSON no coincide con el CSV.")
    shared = {
        feature["properties"]["municipio"]
        for feature in features
        if feature["properties"].get("compartido") is True
    }
    if not {"Ibagué", "Neiva", "Florencia"}.issubset(shared):
        raise ValueError("Faltan municipios compartidos en el GeoJSON.")

    html = read_text(html_path)
    html = replace_embedded_json(html, "shops-data", shops)
    html = replace_embedded_json(html, "municipalities-data", geojson)
    html_path.write_text(html, encoding="utf-8")
    print("Mapa actualizado: 166 tiendas; conteos por subgrupo:", counts)


if __name__ == "__main__":
    main()
