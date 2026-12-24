"""Default genre family list for genre mixes (``components/navidrome/genre_family_comp``).

Order matters: a tag joins the first family with a keyword starting one of its words, so specific
families come before broad ones.
"""

DEFAULT_GENRE_FAMILIES = (
    "Metal: metal, grindcore, deathgrind, deathcore, djent | "
    "Hip Hop: hip hop, hip-hop, rap, trap, boom bap, drill, grime, g-funk, crunk, dirty south | "
    "Punk: punk, hardcore, emo, screamo, ska | "
    "Electronic: electro, edm, house, techno, trance, dubstep, drum and bass, dnb, synthwave, downtempo, "
    "chillwave, idm, breakbeat, hardstyle, ambient, future bass, vaporwave, trip hop, indietronica, chiptune | "
    "Country: country, bluegrass, americana | "
    "Folk: folk, singer-songwriter, acoustic | "
    "Blues: blues | "
    "Jazz: jazz, swing, bebop | "
    "R&B / Soul: r&b, rnb, soul, funk, motown | "
    "Reggae: reggae, dancehall, dub | "
    "Latin: latin, reggaeton, salsa, bachata, cumbia | "
    "Classical: classical, orchestral, symphony | "
    "Soundtrack: soundtrack, score, video game, anime | "
    "Rock: rock, grunge, new wave, shoegaze, britpop | "
    "Pop: pop"
)
