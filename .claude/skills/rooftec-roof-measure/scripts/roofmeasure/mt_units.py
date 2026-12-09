"""Units for the Missoula path: the international foot (exactly 0.3048 m), which Montana's state plane and the state's services use. The Sioux Falls path
keeps its US survey foot (EPSG 32164 is in US survey feet); nothing on the Missoula path may use it."""
FT_M = 0.3048
M2_PER_FT2 = FT_M * FT_M


def m_to_ft(m):
    return m / FT_M


def m2_to_ft2(m2):
    return m2 / M2_PER_FT2
