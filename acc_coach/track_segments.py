"""Track segment names used in spoken and written feedback."""

GENERIC_SEGMENTS = [f"trecho {number}" for number in range(1, 11)]

TRACK_SEGMENTS = {
    "monza": [
        "reta principal",
        "Retifilo",
        "Curva Grande",
        "Roggia",
        "Lesmo 1",
        "Lesmo 2",
        "reta Serraglio",
        "Ascari",
        "reta oposta",
        "Parabolica",
    ],
    "spa": [
        "La Source",
        "Eau Rouge e Raidillon",
        "reta Kemmel",
        "Les Combes",
        "Bruxelles",
        "Pouhon",
        "Campus",
        "Stavelot",
        "Blanchimont",
        "Bus Stop",
    ],
    "brands_hatch": [
        "Paddock Hill",
        "Druids",
        "Graham Hill",
        "Surtees",
        "reta Pilgrim",
        "Hawthorn",
        "Westfield",
        "Dingle Dell",
        "Sheene e Stirlings",
        "Clark",
    ],
    "silverstone": [
        "Abbey e Farm",
        "Village",
        "The Loop",
        "reta Wellington",
        "Brooklands e Luffield",
        "Copse",
        "Maggotts e Becketts",
        "reta Hangar",
        "Stowe",
        "Vale e Club",
    ],
    "paul_ricard": [
        "reta principal",
        "chicane Verrerie",
        "Hotel",
        "reta Mistral",
        "chicane Mistral",
        "Signes",
        "Beausset",
        "Bendor",
        "Du Pont",
        "Virage du Pont",
    ],
    "misano": [
        "Variante del Parco",
        "Rio",
        "Quercia",
        "Tramonto",
        "Curvone",
        "Carro",
        "Misano 1",
        "Misano 2",
        "setor final",
        "reta dos boxes",
    ],
    "zandvoort": [
        "Tarzan",
        "Gerlach e Hugenholtz",
        "Hunzerug e Rob Slotemaker",
        "Scheivlak",
        "Masters",
        "Renault",
        "Hans Ernst",
        "Kumho",
        "Arie Luyendyk",
        "reta principal",
    ],
    "hungaroring": [
        "Curva 1",
        "Curva 2 e 3",
        "Curva 4",
        "Curva 5",
        "chicane 6 e 7",
        "Curva 8 e 9",
        "Curva 11",
        "Curva 12",
        "Curva 13",
        "Curva 14",
    ],
    "nurburgring": [
        "Mercedes Arena",
        "Curva 4 e 5",
        "Ford Kurve",
        "Dunlop Kehre",
        "Schumacher S",
        "Kurzanbindung",
        "Bit Kurve",
        "NGK Chicane",
        "Coca Cola Kurve",
        "reta principal",
    ],
    "barcelona": [
        "Elf",
        "Renault",
        "Repsol",
        "Seat",
        "curva 7 e 8",
        "Campsa",
        "reta oposta",
        "La Caixa",
        "Banc Sabadell",
        "setor final",
    ],
}


def segment_names(track_name):
    normalized = (track_name or "").lower().strip()
    for track, names in TRACK_SEGMENTS.items():
        if track in normalized:
            return names
    return GENERIC_SEGMENTS


def segment_index(position: float, count: int = 10) -> int:
    return min(int(max(0.0, position) * count), count - 1)


def valid_segment_duration(duration_ms: int) -> bool:
    return 1000 < duration_ms < 30_000


def safe_track_name(track_name: str) -> str:
    name = "".join(char for char in (track_name or "").lower() if char.isalnum() or char == "_")
    return name or "track"
