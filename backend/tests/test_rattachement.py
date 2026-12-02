from shapely.geometry import box

from app.detection.rattachement import associer_ouvertures


def test_porte_entre_deux_pieces_et_coin():
    pieces = {1: box(0, 0, 4, 3), 2: box(4.1, 0, 9.1, 4), 3: box(0, 3.1, 2, 5.6)}
    ouvertures = {10: (box(4.0, 1.05, 4.1, 1.95), 0.90),   # entre 1 et 2
                  11: (box(3.9, 2.9, 4.1, 3.1), 0.20)}     # dans le coin : effleure 1 et 2 sur 0,1 m
    liens = associer_ouvertures(pieces, ouvertures, tolerance=0.05, ratio_min=0.5)
    assert {(p, o) for p, o, _ in liens} >= {(1, 10), (2, 10)}
    assert (3, 10) not in {(p, o) for p, o, _ in liens}
