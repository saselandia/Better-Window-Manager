#!/usr/bin/env python3
"""Crea y comprueba una skin de comunidad en su carpeta de trabajo."""
import argparse
import json
from pathlib import Path

from bwm_skins import ORDER, SKINS_DIR, WINDOWS, valid_id


def community_id(folder):
    sid = folder.absolute().name
    if not valid_id(sid) or sid in ORDER:
        raise ValueError("Nombre de carpeta inválido o reservado. Usa 1–64 caracteres a-z, 0-9, _ o -, empezando por una letra.")
    return sid


def create(folder, name, windows):
    sid = community_id(folder)
    template = json.loads((SKINS_DIR / "_template/skin.json").read_text(encoding="utf-8"))
    skin = {k: v for k, v in template.items() if not k.startswith("_ayuda")}
    skin.update(id=sid, name=name or sid, windows=windows, preview="", upstream="",
                description="Skin en desarrollo.", requires=["matugen", "swaync"])
    skin["defaultTheme"] = {"mode": "dynamic", "name": "Material You", "description": "Colores derivados del fondo."}
    skin["themes"] = {"builtIn": "Paleta dinámica", "compatibility": "Pendiente de probar con temas del original."}
    if windows == "tiling":
        del skin["traditional"]
    folder.mkdir(parents=True, exist_ok=False)
    path = folder / "skin.json"
    try:
        path.write_text(json.dumps(skin, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except OSError:
        path.unlink(missing_ok=True)
        folder.rmdir()
        raise
    print(f"Creada {path}. Edita su identidad, aspecto y requisitos.")


def asset(folder, value, field):
    if not isinstance(value, str) or not value.strip() or Path(value).is_absolute():
        raise ValueError(f"{field} necesita una ruta relativa a la carpeta de la skin")
    target = (folder / value).resolve()
    if folder.resolve() not in target.parents or not target.exists():
        raise ValueError(f"{field}: archivo o carpeta fuera de la skin o inexistente: {value}")
    return target


def validate(folder):
    sid = community_id(folder)
    skin = json.loads((folder / "skin.json").read_text(encoding="utf-8"))
    if not isinstance(skin, dict) or skin.get("id") != sid:
        raise ValueError(f"El id debe coincidir con la carpeta {sid}")
    for key in ("name", "imitates", "description"):
        if not isinstance(skin.get(key), str) or not skin[key].strip():
            raise ValueError(f"Falta texto en {key}")
    for key, choices in (("windows", WINDOWS), ("palette", ("matugen", "omarchy", "breeze"))):
        if skin.get(key) not in choices:
            raise ValueError(f"{key} admite {', '.join(choices)}")
    for key in ("defaultTheme", "themes", "look", "bar", "fonts", "parts"):
        if not isinstance(skin.get(key), dict):
            raise ValueError(f"{key} debe ser un objeto JSON")
    for group, keys in (("defaultTheme", ("name", "description")), ("themes", ("builtIn", "compatibility"))):
        for key in keys:
            value = skin[group].get(key)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{group}.{key} necesita texto")
    if skin["defaultTheme"].get("mode") not in ("static", "dynamic"):
        raise ValueError("defaultTheme.mode admite dynamic o static")
    if skin.get("notifications", "swaync") not in ("shell", "swaync"):
        raise ValueError("notifications admite shell o swaync")
    for group, keys in (("look", ("rounding", "roundingPower", "borderSize", "gapsIn")),
                        ("bar", ("height", "cornerStyle"))):
        for key in keys:
            value = skin[group].get(key, 0)
            if type(value) not in (int, float) or not 0 <= value < float("inf"):
                raise ValueError(f"{group}.{key} debe ser un número finito no negativo")
    gaps = skin["look"].get("gapsOut", 0)
    if isinstance(gaps, dict):
        if not gaps.keys() <= {"top", "bottom", "left", "right"}:
            raise ValueError("look.gapsOut admite los bordes top, bottom, left y right")
        gaps = gaps.values()
    else:
        gaps = [gaps]
    if not all(type(v) is int and v >= 0 for v in gaps):
        raise ValueError("look.gapsOut necesita separaciones en píxeles")
    if not isinstance(skin["look"].get("wallpaper", ""), str):
        raise ValueError("look.wallpaper debe ser una ruta de texto")
    if not all(isinstance(v, str) and v.strip() for v in skin["fonts"].values()):
        raise ValueError("fonts debe contener nombres de familias tipográficas")
    for group, keys in (("look", ("btopRounded",)), ("bar", ("bottom", "showAppIcons", "alwaysShowNumbers"))):
        for key in keys:
            if key in skin[group] and type(skin[group][key]) is not bool:
                raise ValueError(f"{group}.{key} debe ser true o false")
    if skin["windows"] == "traditional":
        block = skin.get("traditional")
        if not isinstance(block, dict) or not isinstance(block.get("panel"), dict):
            raise ValueError("windows=traditional necesita traditional con un panel")
        panel = block["panel"]
        sizes = [block.get(k) for k in ("titlebar", "edgeMargin", "gap")] + [panel.get("size")]
        if panel.get("edge") not in ("top", "bottom", "left", "right") or not all(type(v) is int and v >= 0 for v in sizes):
            raise ValueError("Revisa traditional: titlebar, edgeMargin, gap y panel.edge/size")
    elif "traditional" in skin:
        raise ValueError("Elimina traditional cuando windows sea tiling")
    if skin.get("preview", "") != "" and not asset(folder, skin["preview"], "preview").is_file():
        raise ValueError("preview debe ser una imagen en la carpeta de la skin")
    for group, paths in skin["parts"].items():
        if not isinstance(paths, list):
            raise ValueError(f"parts.{group} debe ser una lista")
        for value in paths:
            asset(folder, value, f"parts.{group}")
    catalog = json.loads((SKINS_DIR / "requirements.json").read_text(encoding="utf-8"))["catalog"]
    local = skin.get("catalog", {})
    if not isinstance(local, dict) or not all(isinstance(entry, dict) for entry in local.values()):
        raise ValueError("catalog debe ser un objeto de requisitos")
    for key in ("requires", "recommends"):
        ids = skin.get(key, [])
        if not isinstance(ids, list):
            raise ValueError(f"{key} debe ser una lista")
        for rid in ids:
            if not isinstance(rid, str) or (rid not in catalog and rid not in local):
                raise ValueError(f"{key}: requisito desconocido {rid}")
    print(f"{sid}: manifiesto, referencias de requisitos y rutas de recursos comprobados")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    new = actions.add_parser("new", help="crear una carpeta nueva")
    new.add_argument("folder", type=Path)
    new.add_argument("--name", help="nombre visible")
    new.add_argument("--windows", choices=WINDOWS, default="tiling")
    check = actions.add_parser("validate", help="comprobar una carpeta sin activar la skin")
    check.add_argument("folder", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "new":
            create(args.folder, args.name, args.windows)
        else:
            validate(args.folder)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"{args.folder}: {error}\n")


if __name__ == "__main__":
    main()
