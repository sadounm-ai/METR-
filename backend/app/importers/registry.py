"""Identification du type de fichier importé (EF-15, EF-16)."""
from __future__ import annotations

from pathlib import Path

TYPES_PAR_EXTENSION = {
    ".pdf": "pdf", ".ifc": "ifc", ".dxf": "dxf", ".dwg": "dwg",
    ".png": "image", ".jpg": "image", ".jpeg": "image",
    ".xlsx": "dpgf", ".xls": "dpgf", ".csv": "dpgf",
}
TYPES_DECLARABLES = {"pdf", "ifc", "dxf", "dwg", "image", "dpgf", "cctp", "prix"}
# Type déclaré par l'utilisateur → extensions compatibles
COMPATIBLES = {"cctp": {".pdf"}, "prix": {".xlsx", ".xls", ".csv"}, "dpgf": {".xlsx", ".xls", ".csv"}}

NON_PRIS_EN_CHARGE = {
    ".rvt": "Fichier Revit (RVT) non pris en charge : exportez la maquette en IFC depuis Revit "
            "(Fichier > Exporter > IFC), puis importez le fichier .ifc.",
    ".rfa": "Famille Revit (RFA) non prise en charge : exportez le projet en IFC.",
    ".pln": "Fichier ArchiCAD (PLN) non pris en charge : exportez en IFC depuis ArchiCAD "
            "(Fichier > Enregistrer sous > IFC), puis importez le fichier .ifc.",
    ".pla": "Archive ArchiCAD (PLA) non prise en charge : exportez en IFC depuis ArchiCAD.",
    ".dwf": "Fichier DWF non pris en charge : demandez le DWG/DXF d'origine ou un PDF vectoriel "
            "(impression PDF depuis le logiciel de CAO).",
    ".dwfx": "Fichier DWFx non pris en charge : demandez le DWG/DXF d'origine ou un PDF vectoriel.",
    ".doc": "Document Word non pris en charge : enregistrez le CCTP en PDF (Fichier > Enregistrer sous > PDF).",
    ".docx": "Document Word non pris en charge : enregistrez le CCTP en PDF (Fichier > Enregistrer sous > PDF).",
    ".odt": "Document OpenDocument non pris en charge : exportez le CCTP en PDF.",
}


class FormatNonPrisEnCharge(ValueError):
    pass


def identifier_type(nom: str, type_declare: str | None = None) -> str:
    ext = Path(nom).suffix.lower()
    if ext in NON_PRIS_EN_CHARGE:
        raise FormatNonPrisEnCharge(NON_PRIS_EN_CHARGE[ext])
    if ext not in TYPES_PAR_EXTENSION:
        raise FormatNonPrisEnCharge(
            f"Format « {ext or 'sans extension'} » non pris en charge. Formats acceptés : PDF, IFC, DXF, DWG, "
            "PNG, JPG, XLSX, XLS, CSV.")
    if type_declare:
        if type_declare not in TYPES_DECLARABLES:
            raise FormatNonPrisEnCharge(f"Type « {type_declare} » inconnu")
        if ext in COMPATIBLES.get(type_declare, {ext}) and (
                type_declare in COMPATIBLES or TYPES_PAR_EXTENSION[ext] == type_declare):
            return type_declare
        raise FormatNonPrisEnCharge(f"Un fichier {ext} ne peut pas être déclaré comme « {type_declare} »")
    return TYPES_PAR_EXTENSION[ext]
