"""The dictionary form of a word: "went" -> "go", "книгами" -> "книга", "yeux" -> "oeil".

There is no list of all the forms here, only the endings of three languages and the words that follow no
rule. The rules offer more than there is ("книгами" -> "книга", "книго", "книгь"): what is not a headword
of the dictionary is dropped by the caller, the best guesses come first.
"""

import re

from .query import fold

_STRESS = str.maketrans("", "", "\u0301\u0300\u00ad\u200b\u200c\u200d\u2060\ufeff")


def key(text):
    """How words are compared: without stress marks, capitals, the dots of the Russian "yo" and other hyphens."""
    out = []
    for i, c in enumerate(text):
        # the accents are marks of stress only after Cyrillic letters: "e" with one is a letter of its own
        if c in "\u0300\u0301" and i and not "\u0400" <= text[i - 1] <= "\u04ff":
            out.append(c)
        else:
            out.append(c.translate(_STRESS))
    text = fold("".join(out)).replace("\u2019", "'").replace("\u2011", "-").replace("\u0153", "oe")
    return " ".join(_compose(text).split())


def _compose(text):
    if text.isascii():
        return text
    import unicodedata
    return unicodedata.normalize("NFC", text)


def script(text):
    """"cyr", "lat" or "" by the first letter that tells."""
    for c in text:
        if "\u0400" <= c <= "\u04ff":
            return "cyr"
        if c.isalpha() and c < "\u0250":
            return "lat"
    return ""


def _table(text):
    out = {}
    for line in text.strip().split("\n"):
        base, _c, forms = line.partition(":")
        for f in forms.split():
            out.setdefault(f, []).append(base.strip())
    return out


# ---------------------------------------------------------------- English
_EN_IRREGULAR = _table("""
be: am is are was were been being
have: has had having
do: does did done
go: goes went gone
say: said
make: made
get: got gotten
see: saw seen
come: came
take: took taken
know: knew known
think: thought
give: gave given
find: found
tell: told
feel: felt
become: became
leave: left
bring: brought
begin: began begun
keep: kept
hold: held
write: wrote written
stand: stood
hear: heard
mean: meant
meet: met
run: ran
pay: paid
sit: sat
speak: spoke spoken
lie: lay lain lying
lay: laid
lead: led
grow: grew grown
lose: lost
fall: fell fallen
send: sent
build: built
understand: understood
draw: drew drawn
break: broke broken
spend: spent
rise: rose risen
arise: arose arisen
drive: drove driven
buy: bought
wear: wore worn
choose: chose chosen
eat: ate eaten
drink: drank drunk
sing: sang sung
swim: swam swum
ring: rang rung
sink: sank sunk
shrink: shrank shrunk
spring: sprang sprung
fly: flew flown
throw: threw thrown
blow: blew blown
show: shown
win: won
catch: caught
teach: taught
seek: sought
fight: fought
sell: sold
sleep: slept
sweep: swept
weep: wept
creep: crept
deal: dealt
dream: dreamt
learn: learnt
burn: burnt
spell: spelt
smell: smelt
spill: spilt
spoil: spoilt
lean: leant
leap: leapt
kneel: knelt
light: lit
shoot: shot
shine: shone
strike: struck stricken
stick: stuck
sting: stung
swing: swung
cling: clung
fling: flung
wring: wrung
hang: hung
dig: dug
spin: spun
bind: bound
grind: ground
wind: wound
steal: stole stolen
freeze: froze frozen
swear: swore sworn
tear: tore torn
bear: bore born borne
forget: forgot forgotten
forgive: forgave forgiven
forbid: forbade forbidden
hide: hid hidden
bite: bit bitten
ride: rode ridden
shake: shook shaken
wake: woke woken
awake: awoke awoken
weave: wove woven
bend: bent
lend: lent
breed: bred
feed: fed
bleed: bled
flee: fled
speed: sped
slide: slid
tread: trod trodden
stride: strode
strive: strove striven
bid: bade
beat: beaten
withdraw: withdrew withdrawn
overcome: overcame
mistake: mistook mistaken
undergo: underwent undergone
slay: slew slain
smite: smote smitten
forsake: forsook forsaken
cleave: clove cloven
bereave: bereft
can: could
will: would
shall: should
may: might
man: men
woman: women
child: children
foot: feet
tooth: teeth
goose: geese
mouse: mice
louse: lice
ox: oxen
person: people
brother: brethren
die: dying dice
tie: tying
good: better best
well: better best
bad: worse worst
ill: worse worst
little: less least
much: more most
many: more most
far: farther farthest further furthest
old: elder eldest
I: me my mine myself
he: him his himself
she: her hers herself
it: its itself
we: us our ours ourselves
they: them their theirs themselves
you: your yours yourself yourselves
who: whom whose
this: these
that: those
not: n't
""")
_EN_ENDINGS = [
    ("'s", ("",)), ("s'", ("s", "")), ("ies", ("y", "ie")), ("ves", ("f", "fe", "ve")), ("es", ("", "e", "is")),
    ("s", ("",)), ("ied", ("y",)), ("ed", ("", "e")), ("d", ("e",)), ("ying", ("ie", "y")), ("ing", ("", "e")),
    ("in'", ("", "e", "ing")), ("iest", ("y",)), ("est", ("", "e")), ("ier", ("y",)), ("er", ("", "e")), ("ily", ("y",)),
    ("ly", ("", "le")), ("eth", ("", "e")), ("ness", ("",)),
]


def _english(w):
    out = list(_EN_IRREGULAR.get(w, []))
    m = re.match(r"(.+?)(?:n't|'(?:ll|re|ve|d|m))\Z", w)
    if m:
        return out + {"can't": ["can"], "won't": ["will"], "shan't": ["shall"], "ain't": ["be"]}.get(w, [m.group(1)]) \
            + _EN_IRREGULAR.get(m.group(1), [])
    for end, lemmas in _EN_ENDINGS:
        if w.endswith(end) and len(w) - len(end) >= 2:
            stem = w[:-len(end)]
            if not re.search("[aeiouy]", stem):
                continue
            if end in ("ed", "ing", "er", "est", "in'") and len(stem) > 2 and stem[-1] == stem[-2]:
                out += [stem, stem[:-1]] if stem[-1] in "lsz" else [stem[:-1], stem]      # stopped, falling
            out += [stem + e for e in lemmas]
    return out


# ---------------------------------------------------------------- French
_FR_IRREGULAR = _table("""
être: suis es est sommes êtes sont étais était étions étiez étaient fus fut fûmes furent serai sera serez serons seront serait seraient sois soit soyez soient été étant fût
avoir: ai as a avons avez ont avais avait avions aviez avaient eus eut eûmes eurent aurai aura aurez aurons auront aurait auraient aie ait ayez aient eu ayant eût
aller: vais vas va vont irai ira iras irons irez iront irait iraient aille aillent
faire: fais fait faites font faisais faisait faisaient fis fit firent ferai fera ferez feront ferait feraient fasse fassent faisant fît
dire: dis dit dites disent disais disait disaient dirent dirai dira diront dise disant
pouvoir: peux peut pouvons pouvez peuvent pouvais pouvait pouvaient pus put purent pourrai pourra pourront pourrait pourraient puisse puissent pu puis pût
vouloir: veux veut voulons voulez veulent voulait voulaient voulut voulurent voudra voudrait voudrais voudraient veuille veuillez voulu
devoir: dois doit devons devez doivent devait devaient dut durent devra devrait devraient dû due
savoir: sais sait savons savez savent savait savaient sut surent saura saurait sache su sachant
voir: vois voit voyons voyez voient voyait voyaient vis vit virent verra verrait verront voie vu vue vus vues voyant
venir: viens vient venons venez viennent venait venaient vint vinrent viendra viendrait vienne venu venue venus
revenir: reviens revient reviennent revenait revint revinrent reviendra revenu revenue
devenir: devient deviennent devenait devint devinrent deviendra devenu devenue
tenir: tiens tient tenons tiennent tenait tenaient tint tinrent tiendra tenu tenue tenant
prendre: prends prend prenons prenez prennent prenait prenaient prit prirent prendra prenne pris prise prenant
comprendre: comprends comprend comprennent comprenait comprit compris comprise
apprendre: apprend apprennent apprit appris
mettre: mets met mettons mettez mettent mettait mettaient mit mirent mettra mette mis mise mettant
croire: crois croit croyons croyez croient croyait croyaient crut crurent croira cru croyant
boire: bois boit buvons boivent buvait but burent bu buvant
lire: lis lit lisons lisent lisait lut lurent lu lue lisant
écrire: écris écrit écrivons écrivent écrivait écrivit écrivirent écrite écrivant
vivre: vis vit vivons vivent vivait vécut vécurent vécu vivant
suivre: suis suit suivent suivait suivit suivirent suivi suivant
connaître: connais connaît connaissons connaissent connaissait connut connu connue
paraître: paraît paraissent paraissait parut parurent paru
naître: naît naissent naquit naquirent né née nés
mourir: meurs meurt meurent mourait mourut moururent mourra mort morte morts
courir: cours court courent courait courut coururent courra couru courant
recevoir: reçois reçoit reçoivent recevait reçut reçurent reçu reçue
apercevoir: aperçoit aperçut aperçu
asseoir: assied assit assis assise
ouvrir: ouvre ouvrent ouvrait ouvrit ouvrirent ouvert ouverte
offrir: offre offrait offrit offert offerte
craindre: crains craint craignait craignit
rire: ris rit rient riait rirent ri riant
falloir: faut fallait fallut faudra faudrait fallu
valoir: vaut valent valait valut vaudra valu
pleuvoir: pleut pleuvait plut
conduire: conduit conduisait conduisit conduisirent
oeil: yeux
ciel: cieux
monsieur: messieurs
madame: mesdames
beau: bel belle belles beaux
nouveau: nouvel nouvelle nouvelles
vieux: vieil vieille vieilles
fou: fol folle
blanc: blanche blanches
long: longue longues
doux: douce douces
bon: meilleur meilleure
""")
_FR_ENDINGS = [
    ("aux", ("al", "ail", "au")), ("eaux", ("eau",)), ("s", ("",)), ("x", ("",)),
    ("euses", ("eux", "eur")), ("euse", ("eux", "eur")), ("trices", ("teur",)), ("trice", ("teur",)),
    ("ves", ("f",)), ("ve", ("f",)), ("ères", ("er",)), ("ère", ("er",)), ("ées", ("er", "é")), ("ée", ("er", "é")),
    ("és", ("er", "é")), ("é", ("er",)), ("elles", ("el",)), ("elle", ("el",)), ("ennes", ("en",)), ("enne", ("en",)),
    ("onnes", ("on",)), ("onne", ("on",)), ("ettes", ("et",)), ("ette", ("et",)), ("es", ("", "er", "e")), ("e", ("", "er")),
    ("issaient", ("ir",)), ("issait", ("ir",)), ("issais", ("ir",)), ("issant", ("ir",)), ("issent", ("ir",)),
    ("issons", ("ir",)), ("issez", ("ir",)), ("irent", ("ir", "re")), ("it", ("ir", "re")), ("is", ("ir", "re")),
    ("ies", ("ir",)), ("ie", ("ir",)), ("i", ("ir",)), ("us", ("re", "ir")), ("ue", ("re", "ir")), ("u", ("re", "ir")),
    ("eraient", ("er",)), ("erait", ("er",)), ("erais", ("er",)), ("eront", ("er",)), ("erons", ("er",)), ("erez", ("er",)),
    ("erai", ("er",)), ("eras", ("er",)), ("era", ("er",)), ("raient", ("r", "re")), ("rait", ("r", "re")),
    ("ront", ("r", "re")), ("ra", ("r", "re")), ("rai", ("r", "re")),
    ("èrent", ("er",)), ("aient", ("er", "ir", "re")), ("ait", ("er", "ir", "re")), ("ais", ("er", "ir", "re")),
    ("ions", ("er", "ir", "re")), ("iez", ("er", "ir", "re")), ("ons", ("er", "ir", "re")), ("ez", ("er", "ir", "re")),
    ("ent", ("er", "ir", "re")), ("ant", ("er", "ir", "re")), ("a", ("er",)), ("ai", ("er",)), ("as", ("er",)),
    ("t", ("re", "")), ("ment", ("", "e")),
]


def _french(w):
    m = re.match(r"(?:[cdjlmnst]|qu|jusqu|lorsqu|puisqu)'(.+)\Z", w)
    if m:
        w = m.group(1)
    out = ([w] if m else []) + list(_FR_IRREGULAR.get(w, []))
    for end, lemmas in _FR_ENDINGS:
        if w.endswith(end) and len(w) - len(end) >= 2:
            stem = w[:-len(end)]
            for s in (stem, re.sub("ç\\Z", "c", stem), re.sub("ge\\Z", "g", stem),
                      re.sub("è(.{1,2})\\Z", r"e\1", stem), re.sub("è(.{1,2})\\Z", r"é\1", stem),
                      re.sub("(ll|tt)\\Z", lambda d: d.group()[0], stem), re.sub("i\\Z", "y", stem)):
                out += [s + e for e in lemmas if s + e not in out]
    return out


# ---------------------------------------------------------------- Russian
_RU_IRREGULAR = _table("""
быть: был была было были есть буду будешь будет будем будете будут будь будьте суть будучи бывший
идти: иду идешь идет идем идете идут шел шла шло шли иди идите шедший идущий
прийти: приду придет придут пришел пришла пришло пришли придя
уйти: уйду уйдет уйдут ушел ушла ушло ушли уйдя
выйти: выйду выйдет выйдут вышел вышла вышло вышли выйдя
войти: войду войдет войдут вошел вошла вошло вошли войдя
найти: найду найдет найдут нашел нашла нашло нашли найдя найденный
пойти: пойду пойдет пойдут пошел пошла пошло пошли пойдем
подойти: подойду подойдет подошел подошла подошло подошли подойдя
пройти: пройду пройдет прошел прошла прошло прошли пройдя
дойти: дойду дойдет дошел дошла дошло дошли
зайти: зайду зайдет зашел зашла зашло зашли
перейти: перейду перейдет перешел перешла перешло перешли перейдя
сойти: сойду сойдет сошел сошла сошло сошли сойдя
отойти: отойду отойдет отошел отошла отошло отошли отойдя
обойти: обойду обойдет обошел обошла обошло обошли обойдя
произойти: произойдет произошел произошла произошло произошли
ехать: еду едешь едет едем едете едут
поехать: поеду поедет поедут поедем
приехать: приеду приедет приедут
есть: ем ешь ест едим едите едят ел ела ело ели
дать: дам дашь даст дадим дадите дадут
хотеть: хочу хочешь хочет хотим хотите хотят
мочь: могу можешь может можем можете могут мог могла могло могли
смочь: смогу сможешь сможет сможем смогут смог смогла смогло смогли
помочь: помогу поможет помогут помог помогла помогли
взять: возьму возьмешь возьмет возьмем возьмете возьмут возьми возьмите
понять: пойму поймешь поймет поймем поймут пойми
принять: приму примет примут прими
поднять: подниму поднимет поднимут подними
снять: сниму снимет снимут сними
занять: займу займет займут
начать: начну начнет начнут начни
стать: стану станет станут станем стань
встать: встану встанет встанут встань
умереть: умру умрет умрут умер умерла умерло умерли
жить: живу живешь живет живем живете живут
плыть: плыву плывет плывут
лечь: лягу ляжет лягут лег легла легли ляг
сесть: сяду сядет сядут сел села село сели сядь
звать: зову зовешь зовет зовем зовут
позвать: позову позовет позовут
брать: беру берешь берет берем берете берут
собрать: соберу соберет соберут
убрать: уберу уберет уберут
ждать: жду ждешь ждет ждем ждут
гнать: гоню гонит гонят
спать: сплю спишь спит спим спят
пить: пью пьешь пьет пьем пьют пей
бить: бью бьешь бьет бьют бей
лить: лью льет льют лей
вить: вью вьет вьют
петь: пою поешь поет поем поют пой
слать: шлю шлет шлют
послать: пошлю пошлет пошлют
сжечь: сожгу сожжет сожгут сжег сожгла сожгли
жечь: жгу жжет жгут жег жгла жгли
лгать: лгу лжет лгут
бежать: бегу бежишь бежит бегут беги
человек: люди людей людям людьми людях
ребенок: дети детей детям детьми детях
мать: матери матерью матерей матерям матерями матерях
дочь: дочери дочерью дочерей дочерям дочерьми дочерях
брат: братья братьев братьям братьями братьях
друг: друзья друзей друзьям друзьями друзьях
сын: сыновья сыновей сыновьям сыновьями сыновьях
муж: мужья мужей мужьям
стул: стулья стульев стульям
дерево: деревья деревьев деревьям деревьями деревьях
лист: листья листьев листьям листьями листьях
крыло: крылья крыльев крыльям крыльями крыльях
перо: перья перьев перьям перьями
небо: небеса небес небесам небесами небесах
чудо: чудеса чудес чудесам чудесами чудесах
ухо: уши ушей ушам ушами ушах
око: очи очей очам очами очах
плечо: плечи плеч плечам плечами плечах
колено: колени коленей коленям коленями коленях
время: времени временем времена времен временам временами временах
имя: имени именем имена имен именам именами именах
пламя: пламени пламенем
знамя: знамени знаменем знамена знамен
путь: пути путем путей путям путями путях
день: дня дню днем дне дни дней дням днями днях
год: лет годы
яйцо: яиц
хороший: лучше лучший
плохой: хуже худший
большой: больше больший
маленький: меньше меньший
много: больше
мало: меньше
хорошо: лучше
плохо: хуже
я: меня мне мной мною
ты: тебя тебе тобой тобою
он: его ему им нем него нему ним
она: ее ей ею ней нее нею
они: их им ими них ним ними
мы: нас нам нами
вы: вас вам вами
себя: себе собой собою
что: чего чему чем
кто: кого кому кем ком
весь: вся все всего всей всему всю всем всех всеми
этот: эта это эти этого этой этому эту этим этих этими этом
тот: та то те того той тому ту тем тех теми том
сам: сама само сами самого самой самому самих самим самими
мой: моя мое мои моего моей моему мою моим моих моими моем
твой: твоя твое твои твоего твоей твоему твою твоим твоих твоими
свой: своя свое свои своего своей своему свою своим своих своими своем
наш: наша наше наши нашего нашей нашему нашу нашим наших нашими
ваш: ваша ваше ваши вашего вашей вашему вашу вашим ваших вашими
чей: чья чье чьи чьего чьей
один: одна одно одни одного одной одному одну одним одних
два: две двух двум двумя
три: трех трем тремя
вести: веду ведет ведут вел вела вело вели
привести: приведу приведет приведут привел привела привело привели
провести: проведу проведет проведут провел провела провело провели
перевести: переведу переведет переведут перевел перевела перевело перевели
довести: доведет доведут довел довела довело довели
завести: заведу заведет завел завела завело завели
вывести: выведет вывел вывела вывело вывели
отвести: отведет отвел отвела отвело отвели
цвести: цветет цветут цвел цвела цвело цвели
расти: расту растет растут рос росла росло росли
вырасти: вырастет вырастут вырос выросла выросло выросли
""")


def _endings(text):
    """"а у ом > '' а о" -> [("а", ("", "а", "о")), ...]"""
    out = []
    for line in text.strip().split("\n"):
        left, right = line.split(">")
        out += [(e, tuple(r.strip("'") for r in right.split())) for e in left.split()]
    return sorted(out, key=lambda p: -len(p[0]))


_RU_NOUNS = _endings("""
а у ом ы ов ам ами ах ою > '' а о
ой > а
е > '' а о ь я й
и > '' а ь я й
ем > '' ь й е
ев > й '' ь
ей > ь я й '' е ья
я ю > ь й е я
ям ями ях > ь я й е
ею > я а
ью > ь
ии > ия ий ие
ию ием ием иям иями иях > ий ие ия
ий > ия ие
ией ия > ия ий ие
ье ьи ьев ьям ьями ьях ья ьей ью ьем > ья ье ей
""")
_RU_ADJECTIVES = _endings("""
ого его ому ему ым им ом ем ая яя ую юю ой ей ою ею ое ее ые ие ых их ыми ими > ый ий ой
ейший ейшая ейшее ейшие ейшего айший айшая > ый ий
""")
_RU_SHORT = _endings("""
а о ы > ый ий ой
ее ей > ый ой
""")
_RU_VERBS = _endings("""
л ла ло ли в вши > ть
вший вшая вшее вшие вшего вшей вшему вшим вших вшую вшими вшем > ть
нный нная нное нные нного нной нному нным нных нную нными нном н на но ны > ть
енный енная енное енные енного енной енному енным енных енную енными енном ен ена ено ены > ить еть ти
тый тая тое тые того той тому тым тых тую тыми том т та то ты > ть
у ю > ать ить еть ять ть ти нуть
ешь ет ем ете ут ют > ать ять ть ти еть
ишь ит им ите ат ят > ить еть ать ять
нет нут ну нем > нуть
й йте > ть ять
и ите > ить ать еть ти
я а > ть ать ить еть ять ти
ющий ющая ющее ющие ющего ющей ющему ющим ющих ющую ющими ющем > ть ять
ущий ущая ущее ущие ущего ущей ущему ущим ущих ущую ущими ущем > ать ти
ащий ащая ащее ащие ащего ащей ащих ащим ящий ящая ящее ящие ящего ящей ящему ящим ящих ящую ящими > ить еть ать ять
емый емая емое емые емого емой емых имый имая имое имые имого имых > ть ить ять
ла ло ли > ти
""")
# the last letters of a stem before the change: "пишу" - "писать", "вижу" - "видеть", "люблю" - "любить"
_RU_CHANGES = (("щ", ("ст", "ск", "т")), ("ш", ("с", "х")), ("ж", ("г", "д", "з", "жд")), ("ч", ("к", "т", "ц")),
               ("бл", ("б",)), ("пл", ("п",)), ("вл", ("в",)), ("мл", ("м",)), ("фл", ("ф",)))
_VOWELS = "аеиоуыэюя"


def _russian(w):
    out = list(_RU_IRREGULAR.get(w, []))
    # reflexive verbs: "улыбнулась" - "улыбнуться"
    for tail in ("ся", "сь"):
        if w.endswith(tail) and len(w) > 4:
            verbs = [v for v in _ru_verbs(w[:-2]) if v.endswith(("ть", "ти", "чь"))]
            verbs += [v for v in _RU_IRREGULAR.get(w[:-2], []) if v.endswith(("ть", "ти", "чь"))]
            return out + [v + "ся" for v in verbs] + verbs
    nouns = []
    for end, lemmas in _RU_NOUNS:
        if w.endswith(end) and len(w) - len(end) >= 2:
            stem = w[:-len(end)]
            nouns += [stem + e for e in lemmas]
            if "" in lemmas or "ь" in lemmas:
                nouns += _ru_vowel(stem, ("" if "" in lemmas else "ь"))
    if w[-1] not in _VOWELS:                    # "книг" - "книга", "окон" - "окно"
        base = w[:-1] if w[-1] in "ьй" else w
        nouns += [base + e for e in ("а", "о", "я", "е")]
        if len(base) > 3 and base[-2] in "ео":
            nouns += [base[:-2] + soft + base[-1] + e for soft in ("", "ь") for e in ("а", "о", "я", "е")]
    adjectives = [w[:-len(end)] + e for table in (_RU_ADJECTIVES, _RU_SHORT) for end, lemmas in table
                  if w.endswith(end) and len(w) - len(end) >= 2 for e in lemmas]
    if len(w) > 3 and w[-1] not in _VOWELS and w[-2] in "ео":       # "нужен" - "нужный"
        adjectives += [w[:-2] + w[-1] + "ый", w[:-2] + w[-1] + "ий", w[:-2] + "ь" + w[-1] + "ый"]
    if w[-1] not in _VOWELS + "ьй":
        adjectives += [w + "ый", w + "ий", w + "ой"]
    if w.endswith(("нна", "нно", "нны")):
        adjectives.append(w[:-1] + "ый")
    return out + nouns + adjectives + _ru_verbs(w)


def _ru_vowel(stem, end):
    """The vowel that appears before the last letter: "отц(а)" - "отец", "огн(я)" - "огонь"."""
    if len(stem) < 2 or stem[-1] in _VOWELS + "ьй" or stem[-2] in _VOWELS:
        return []
    root = stem[:-1].rstrip("ьй")
    return [root + v + stem[-1] + end for v in ("е", "о")]


def _ru_verbs(w):
    out = []
    for end, lemmas in _RU_VERBS:
        if not w.endswith(end) or len(w) - len(end) < 2:
            continue
        stem = w[:-len(end)] if end else w
        out += [stem + e for e in lemmas]
        if end in ("у", "ю", "ешь", "ет", "ем", "ете", "ут", "ют", "и", "я", "й", "йте", "ющий", "ющая", "ющее", "ющие",
                   "енный", "енная", "енное", "енные", "ен", "ена", "ено", "ены"):
            for old, new in _RU_CHANGES:
                if stem.endswith(old):
                    out += [stem[:-len(old)] + n + e for n in new for e in ("ать", "ить", "еть", "ти")]
            if stem[-1] in "ую" and end[0] in "юеийя":              # "рисую" - "рисовать"
                out += [stem[:-1] + "овать", stem[:-1] + "евать"]
            elif stem[-1] == "а" and end[0] in "юе":                  # "встаю" - "вставать"
                out.append(stem + "вать")
        if end in ("у", "ут", "ла", "ло", "ли", "") and stem[-1] in "кг":
            out.append(stem[:-1] + "чь")                                 # "пеку" - "печь"
        if end in ("ешь", "ет", "ем", "ете") and stem[-1] in "жч":
            out.append(stem[:-1] + "чь")
        if end in ("ла", "ло", "ли", "л"):
            out += [stem + "сть", stem + "нуть"]                         # "упал" - "упасть"
    if w[-1] not in _VOWELS + "ьй":
        out.append(w + "ти")                                             # "нес" - "нести"
    return out


_RULES = {"en": _english, "ru": _russian, "fr": _french}


def irregular(word):
    """Dictionary forms from the tables only: these are certain."""
    return [key(w) for t in (_EN_IRREGULAR, _FR_IRREGULAR, _RU_IRREGULAR) for w in t.get(word, [])]


def lemmas(word, lang):
    """Possible dictionary forms of a word given as key(), the most likely first, without the word itself."""
    rules = _RULES.get(lang)
    if not rules or not word or " " in word:
        return []
    return [w for w in dict.fromkeys(key(w) for w in rules(word)) if w and w != word]
