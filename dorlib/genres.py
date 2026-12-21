"""Readable names for the genre codes of FB2 books ("sf_history" -> "Alternative history")."""

NAMES = {}
for _line in """
sf Science fiction|sf_history Alternative history|sf_action Action science fiction|sf_epic Epic science fiction
sf_heroic Heroic science fiction|sf_detective Detective science fiction|sf_cyberpunk Cyberpunk
sf_space Space science fiction|sf_social Social science fiction|sf_horror Horror|sf_humor Humorous science fiction
sf_fantasy Fantasy|sf_fantasy_city Urban fantasy|sf_postapocalyptic Post-apocalyptic|sf_etc Science fiction
sf_stimpank Steampunk|sf_technofantasy Technofantasy|sf_mystic Mysticism|fantasy_fight Fighting fantasy
sf_litrpg LitRPG|litrpg LitRPG|popadancy Portal fantasy|gothic_novel Gothic novel|historical_fantasy Historical fantasy
det_classic Classic detective|det_police Police detective|det_action Action|det_irony Humorous detective
det_history Historical detective|det_espionage Espionage|det_crime Crime|det_political Political detective
det_maniac Serial killers|det_hard Hard-boiled detective|det_cozy Cozy detective|detective Detective|thriller Thriller
det_su Soviet detective
prose Prose|prose_classic Classic prose|prose_history Historical prose|prose_contemporary Contemporary prose
prose_counter Counterculture|prose_rus_classic Russian classics|prose_su_classics Soviet classics
prose_military War prose|prose_magic Magic realism|short_story Short stories|story Short stories|great_story Novellas
essay Essays|roman Novels|epistolary_fiction Epistolary fiction|foreign_prose Foreign prose|literature_19 Literature of the 19th century
literature_20 Literature of the 20th century
love Romance|love_contemporary Contemporary romance|love_history Historical romance|love_detective Detective romance
love_short Short romance|love_erotica Erotica|love_sf Fantasy romance
adventure Adventure|adv_western Western|adv_history Historical adventure|adv_indian Native Americans
adv_maritime Sea adventure|adv_geo Travel|adv_animal Animals|adv_modern Contemporary adventure|adv_story Adventure
child_tale Fairy tales|child_verse Children's poetry|child_prose Children's prose|child_sf Children's science fiction
child_det Children's detective|child_adv Children's adventure|child_education Children's education|children Children's books
child_classical Children's classics|child_tale_rus Russian fairy tales
poetry Poetry|dramaturgy Drama|drama Drama|comedy Comedy|tragedy Tragedy|poem Poems|lyrics Lyrics
antique Antique literature|antique_ant Antique literature|antique_european European antique literature
antique_russian Old Russian literature|antique_east Old Eastern literature|antique_myths Myths and legends
folklore Folklore|folk_tale Folk tales
sci_history History|sci_psychology Psychology|sci_culture Culture|sci_religion Religion studies|sci_philosophy Philosophy
sci_politics Politics|sci_business Business|sci_juris Law|sci_linguistic Linguistics|sci_medicine Medicine
sci_phys Physics|sci_math Mathematics|sci_chem Chemistry|sci_biology Biology|sci_tech Technology|science Science
sci_popular Popular science|sci_cosmos Astronomy|sci_geo Geography|sci_philology Philology|sci_pedagogy Education
sci_social_studies Social studies|sci_economy Economics|sci_textbook Textbooks|sci_transport Transport|military_history Military history
sci_metal Metallurgy|sci_radio Radio electronics|sci_build Construction|architecture_book Architecture
computers Computers|comp_www Internet|comp_programming Programming|comp_hard Hardware|comp_soft Software|comp_db Databases
comp_osnet Operating systems and networks
reference Reference|ref_encyc Encyclopedias|ref_dict Dictionaries|ref_ref Reference books|ref_guide Guides
nonfiction Non-fiction|nonf_biography Biographies and memoirs|nonf_publicism Journalism|nonf_criticism Criticism
nonf_military Military non-fiction|design Art and design|visual_arts Visual arts|music Music|cine Cinema|theatre Theatre
religion Religion|religion_rel Religion|religion_esoterics Esotericism|religion_self Self-improvement
religion_christianity Christianity|religion_orthodoxy Orthodoxy|religion_budda Buddhism|religion_islam Islam
humor Humor|humor_anecdote Jokes|humor_prose Humorous prose|humor_verse Humorous verse|humor_satire Satire
home Home and family|home_cooking Cooking|home_pets Pets|home_crafts Crafts|home_entertain Entertainment|home_health Health
home_garden Gardening|home_diy Do it yourself|home_sport Sport|home_sex Relationships|psy_childs Child psychology
periodic Periodicals|comics Comics|other Other|unfinished Unfinished|fanfiction Fan fiction
""".strip().replace("\n", "|").split("|"):
    _code, _name = _line.split(" ", 1)
    NAMES[_code] = _name

EMPTY = ("", "unrecognised", "other")       # says nothing about the book


def name(code):
    """The readable name; a genre that is not a known code stays as it is."""
    return NAMES.get(code.strip().lower(), code.strip())
