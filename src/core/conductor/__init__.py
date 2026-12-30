"""Дирижёр (PLATFORM.md, раздел 6), шаг «классификация» без модели.

route(text) → Route: агент, отрасль, срочность, риск, уверенность, вне области.
Отрасль определяется голосованием по поиску в базе законов (какие акты отвечают на вопрос),
вне области и срочность: правила (они приоритетнее оценки, раздел 6, п. 2).
Когда появится второй агент (финансы), его правила добавятся в agents/registry.yaml и сюда.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..knowledge.normalize import detect_language
from ..retrieval.search import search

DOMAIN_OF_CODE = {"KoAP": "admin", "PDD": "admin", "OVD": "admin", "KAS": "admin", "OBR": "admin",
                  "UK": "criminal", "UPK": "criminal", "PROK": "criminal", "TK": "labor", "POSOB": "labor", "POSOB2": "labor",
                  "NK": "tax", "GRK": "civil_family", "SK": "civil_family",
                  "ZPP": "civil_family", "OSAGO": "civil_family",
                  "TORG": "civil_family", "TORG2": "civil_family", "TORG3": "civil_family", "SELF": "tax",
                  "BAND": "tax", "SAMZ": "tax", "NTEK": "tax", "ARIJ": "tax", "NEVZ": "civil_family", "DPS": "admin", "ZDD": "admin", "STOY": "admin",
                  "BALL": "admin", "KM318": "admin", "ZHEN": "civil_family", "DETNAS": "civil_family", "ORDER": "civil_family", "ZPRD": "civil_family", "GOSP": "civil_family",
                  "VOIN": "admin", "VOZD": "civil_family", "AVIAP": "civil_family", "PLAT": "civil_family", "ZDOR": "civil_family", "ECOM": "civil_family", "ELEK": "civil_family", "GAZP": "civil_family", "PES": "admin", 
<<<<<<< HEAD
                  "MPOT": "civil_family", "OSAGP": "civil_family", "ZAGS": "civil_family", "SHNG": "civil_family", "VALR": "admin", "DETPOS": "civil_family", "KASB": "admin", "SBOR": "civil_family", "DOLS": "civil_family", "TAMK": "admin", "KM244": "admin", "POCHT": "admin", "AVTP": "civil_family", "TURIZM": "civil_family", "DONOR": "admin", "POGR": "civil_family", "POGRP": "civil_family", "POGRZ": "civil_family", "VUZ": "admin", "NASL": "admin", "ARXEO": "civil_family", "OOO": "civil_family", "LIC": "admin", "LICP": "admin", "LICT": "admin", "REKL": "admin", "KONK": "admin", "TAYNA": "civil_family", "ECP": "civil_family", "DOGB": "civil_family", "ENST": "labor", "NSCH": "labor", "NSCH2": "labor", "SOTR": "labor", "SOTRP": "labor", "REGB": "civil_family", "LIKV": "civil_family", "RAZR": "admin", "STOYT": "admin", "PENSP": "labor", "SHKOLA": "civil_family", "VYEZD": "admin", "PERV": "civil_family", "PKRED": "civil_family", "VSLU": "admin", "ALKO": "admin", "AVTO": "admin", "PENS": "labor", "NOTAR": "civil_family", "NPL": "civil_family", "KRED": "civil_family", "MFO": "civil_family", "BPOT": "civil_family", "BNORM": "civil_family", "MPLAT": "civil_family", "BTAYNA": "civil_family", "BANK": "civil_family", "ZHK": "civil_family", "ZEMK": "civil_family", "ISP": "civil_family", "MKD": "civil_family", "PROP": "civil_family", "MKDR": "civil_family", "PODV": "civil_family", "SHNK": "civil_family", "OBRZ": "admin", "KOMU1": "civil_family", "KOMU2": "civil_family", "PROFL": "admin", "PDN": "civil_family", "GRADK": "civil_family", "ZALR": "civil_family", "PROF": "admin", "OPEK": "civil_family", "OHR": "admin", "POZH": "admin"}
=======
                  "DETPOS": "civil_family", "KASB": "admin", "SBOR": "civil_family", "DOLS": "civil_family", "TAMK": "admin", "KM244": "admin", "POCHT": "admin", "AVTP": "civil_family", "TURIZM": "civil_family", "DONOR": "admin", "POGR": "civil_family", "POGRP": "civil_family", "POGRZ": "civil_family", "VUZ": "admin", "NASL": "admin", "ARXEO": "civil_family", "OOO": "civil_family", "LIC": "admin", "LICP": "admin", "LICT": "admin", "REKL": "admin", "KONK": "admin", "TAYNA": "civil_family", "ECP": "civil_family", "DOGB": "civil_family", "ENST": "labor", "NSCH": "labor", "NSCH2": "labor", "SOTR": "labor", "SOTRP": "labor", "REGB": "civil_family", "LIKV": "civil_family", "RAZR": "admin", "STOYT": "admin", "PENSP": "labor", "SHKOLA": "civil_family", "VYEZD": "admin", "PERV": "civil_family", "PKRED": "civil_family", "VSLU": "admin", "ALKO": "admin", "AVTO": "admin", "PENS": "labor", "NOTAR": "civil_family", "NPL": "civil_family", "KRED": "civil_family", "MFO": "civil_family", "BPOT": "civil_family", "BNORM": "civil_family", "MPLAT": "civil_family", "BTAYNA": "civil_family", "BANK": "civil_family", "ZHK": "civil_family", "ZEMK": "civil_family", "ISP": "civil_family", "MKD": "civil_family", "PROP": "civil_family", "MKDR": "civil_family", "PODV": "civil_family", "SHNK": "civil_family", "OBRZ": "admin", "KOMU1": "civil_family", "KOMU2": "civil_family", "PROFL": "admin", "PDN": "civil_family", "GRADK": "civil_family", "ZALR": "civil_family", "PROF": "admin", "OPEK": "civil_family", "OHR": "admin", "POZH": "admin"}
>>>>>>> 18a37d3e92ecdb4cb91a943e7f7ff3b533595655
DOMAIN_TITLES = {"admin": "административное (КоАП, ПДД, ОВД, ДПС и водители)", "criminal": "уголовное (УК, УПК)",
                 "labor": "трудовое (ТК)",
                 "civil_family": "гражданское и семейное (ГК, СК, права потребителей, ОСАГО)",
                 "tax": "налоговое право в части прав, проверок, ответственности и обжалования (НК)"}

URGENT_RE = re.compile(
    r"задерж|арест|под страж|повестк|обыск|допрос|доставил|увез|отвез.*отдел|"
    r"ushla|qamo|tintuv|so.?roq|чақирув|ушла|қамо|тинтув|сўроқ|"
    r"прямо сейчас|сейчас.*(полиц|милиц|инспектор|сотрудник)", re.I)
# «ushlab qoldi» про деньги это «удержал», а не «задержал»
WITHHOLD_RE = re.compile(r"(oylik|maosh|ish haqi|soliq|pul|ойлик|маош|иш ҳақи|солиқ|пул)\w*\W+(\w+\W+)?(ushla|ушла)", re.I)
# Темы других агентов и вне области: правила раньше поиска (поиск всегда что-то найдёт).
# Налоги: права, проверки, пеня, санкции, давность, обжалование это право (юрист, НК);
# расчёты, ставки, заполнение отчётности, бухгалтерия это финансовый агент (вне области сейчас).
TAX_LEGAL_RE = re.compile(
    r"налогов\w* (проверк|орган|инспек|правонаруш|аудит|задолжен|закон|кодекс|документ|деклараци)|"
    r"налоговая|налоговую|налоговой|по налогам|"
    r"пен[ияюе]\b|пеню|финансов\w* санкц|штраф|оштраф|давност|обжал|жалоб|налогоплательщ|недоимк|"
    r"требовани\w* о погашени|отсрочк|рассрочк|срок|когда платить|до какого|вернуть|возврат|хранить|"
    r"толку|неясност|суд\b|в суд|"
    r"солиқ (текшир|органи|инспекц)|soliq (tekshir|organ|inspeks|audit)|солиқ аудит|"
    r"солиқ тўловчи|soliq to.?lovchi|penya|пеня|jarima|жарима|шикоят|shikoyat|муддат|muddat|"
    r"qachon|қачон|qaytar|қайтар|bo.?lib-bo.?lib|бўлиб-бўлиб|kechiktir|кечиктир", re.I)
TAX_CALC_RE = re.compile(
    r"посчита|рассчита|сколько (\w+ )?(налога|платить|составит|будет)|какой (\w+ )?налог\b|ставк|заполн|проводк|бухгалт|"
    r"баланс|оптимизир|сэкономить на налог|hisoblab|ҳисоблаб|hisoblang|qancha soliq|қанча солиқ|"
    r"soliq qancha|солиқ қанча|stavka", re.I)
# Финансовый агент (pilot, 15.12.2026): пока только личные налоги физлица; учёт бизнеса ждёт решения владельца.
PERSONAL_FIN_RE = re.compile(
    r"ндфл|налог\w* (на|с) (доход|зарплат|заработ|дивиденд|процент|аренд|имуществ|квартир|дом|продаж)|"
    r"налог на имущество|имуществ\w* налог|земельн\w* налог|налог\w* (на|за) (землю|земл|участ)|yer solig|ер солиғ|налог за (квартир|дом)|пен[июя]\w* посчита|посчита\w* пен|"
    r"сколько (налога|платить)|подарк|наследств\w*.{0,20}налог|налог.{0,20}наследств|"
    r"daromad solig|даромад солиғ|mol-mulk solig|мол-мулк солиғ|oylik|ойлик|soliq qancha|солиқ қанча|qancha soliq|"
    r"қанча солиқ|soliq.{0,30}hisobla|солиқ.{0,30}ҳисобла", re.I)
# Налоги бизнеса (решение владельца 15.12.2026: «бизнес и личные вместе»): тоже финансовый агент
BUSINESS_TAX_RE = re.compile(r"сколько\w*.{0,40}на руки|на руки.{0,40}сколько|во сколько обходится работник|сколько мне (это )?стоит|qo'limga qancha|қўлимга қанча|(фирм|юрлиц|юридическ\w* лиц|предприят|организаци|ооо|мчж|склад|офис)\w*.{0,60}налог\w* на имуществ|"
                             r"налог\w* на имуществ\w*.{0,60}(фирм|юрлиц|юридическ|предприят|организаци|ооо|мчж|склад|офис)|ндс|ққс|qqs|налог\w* с оборот|налог\w* на прибыль|соцналог|социальн\w* налог|"
                             r"(фирм|юрлиц|юридическ\w* лиц|предприят|организаци|ооо|мчж|строит)\w*.{0,140}земельн\w* налог|"
                             r"yuridik shaxs\w* yer solig|юридик шахс\w* ер солиғ|"
                             r"aylanma|foyda solig|ijtimoiy soliq|ижтимоий солиқ|айланма|фойда солиғ", re.I)
# Бухучёт, кредиты, вклады, инвестиции: пока вне области
BUSINESS_FIN_RE = re.compile(r"ипотек|кредит|депозит|курс доллар|инвестиц", re.I)
# Бухучёт по Закону «О бухгалтерском учете» (16.12.2026): кто ведёт, документы, хранение, отчётность.
# Проводки по НСБУ 21 (план счетов и инструкция, только узбекский текст) тоже сюда.
ACCOUNTING_RE = re.compile(r"бухгалтерск\w* уч[её]т|бухуч[её]т|бухгалтер|финансов\w* отч[её]тност|первичн\w* (учетн\w* )?документ|"
                           r"инвентаризац|главн\w* бухгалтер|buxgalter|бухгалтер|moliyaviy hisobot|молиявий ҳисобот|"
                           r"проводк|отразить в (учете|учёте)|на как\w* сч[её]т|сч[её]т\w* \d{4}|план сч[её]тов|бухгалтерск\w* баланс|дебет|кредит сч[её]т|"
                           r"hisobvaraq|ҳисобварақ|provodka|проводка|нсбу|бҳмс|bhms|амортизац|основн\w* средств|asosiy vosita|асосий восита|товарно-материальн|tovar-moddiy|товар-моддий|себестоимост\w* (проданн|списанн)|фифо|fifo|aveco|средневзвешенн|себестоимост|tannarx|таннарх", re.I)
# НДФЛ с льготой на ипотеку или инвестиционный счёт (НК ст. 378) это личный налог, а не кредит или инвестиции
NDFL_RELIEF_RE = re.compile(r"ндфл|daromad solig|даромад солиғ|льгот|сверх льгот|imtiyoz|имтиёз", re.I)
# Проводки: даже с налоговым словом («проводка по НДС») это бухучёт, а не расчёт налога
POSTING_RE = re.compile(r"проводк|отразить|бухгалтери[иия]|сч[её]т\w* \d{4}|дебет|hisobvaraq|ҳисобварақ|provodka", re.I)
TAX_WORD_RE = re.compile(r"налог|ндс|ндфл|солиқ|солиғ|soliq|solig|qqs|ққс", re.I)

OUT_RULES = [
    ("finance", re.compile(r"налог|ндс|ндфл|соцналог|декларац|солиқ|soliq|"
                           r"qqs|ққс|кредит|ипотек|депозит|курс доллар|инвестиц", re.I)),
    ("other", re.compile(r"погод|рецепт|фильм|python|javascript|программир|переведи|перевод текста|"
                         r"анекдот|стих|ob-?havo|ob havo|об-ҳаво", re.I)),
]


# Подсказки отрасли по словам вопроса: добавляются к голосам поиска (поиск путает «работник» и «сотрудник»).
DOMAIN_HINTS = {
    "civil_family": re.compile(r"развод|развест|загс|алимент|наследств|наследни|завещ|моральн\w* вред|ажрашиш|ajrash|meros|мерос|vasiyat|васият|"
                               r"договор (купли|аренды|займа|дарени)|аренд|ijara|ижара|квартир.*(купить|продать|купил|продал)|"
                               r"долг|займ|одолжил|расписк|qarz|қарз|задаток|залог за|брак|никоҳ|nikoh|супруг|"
                               r"неустойк|возврат товар|бракованн|гарант\w* срок|опек|усынов|"
                               r"жениться|выйти замуж|фамили\w* (мужа|жены|супруг)|дарени|подарил|доверенност|ishonchnoma|ишончнома|"
                               r"ota-onasini boq|ота-онасини боқ|потребител|магазин|do.?kon|дўкон|страховк|истеъмолчи|iste.?molchi|осаго|страхов\w* (полис|компани|выплат)", re.I),
    "labor": re.compile(r"работодател|пособи[ея] по (временной|уходу|беременн)|нетрудоспособн|больничн|nafaqa|нафақа|kasallik varaq|зарплат|заработн|уволи|уволь|увольн|отпуск|трудов|начальник|испытательн|"
                        r"сверхуроч|декрет|больничн|ish ?beruvchi|ishdan|mehnat|ish haqi|иш берувчи|ишдан|"
                        r"меҳнат|иш ҳақи|ta.?til|таътил|опоздан|простой|отправили домой|прогул|"
                        r"должност|перевел\w* на друг|недостач|материальн\w* ответствен|кассир|трудов\w* книжк|"
                        r"oylig|ойлиг|maosh|маош|удаленн|удалённ|дистанцион", re.I),
    "criminal": re.compile(r"следовател|уголовн|подозрева|обвиня|меру? пресечени|под страж|домашн\w* арест|"
                           r"залог|повестк|взятк|оборон|преступлен|судимост|"
                           r"вред\w* здоров|телесн|подрал|драк|обыск\w*.{0,15}(квартир|жилищ|дом)|"
                           r"угон|украл|краж|без спроса|мошенни|вымогат|угрожа|ворвал|"
                           r"tergov|jinoy|жиноий|терговчи|гумон|гаров|mudofaa|мудофаа|qamoq|қамоқ|ehtiyot chora", re.I),
    "tax": re.compile(r"удерж\w*.{0,30}налог|налог\w*.{0,30}удерж|ushla\w*.{0,20}soliq|soliq.{0,30}ushla|налог|солиқ|soliq|ндс|ндфл|пеня|пени\b|финансов\w* санкц|налогоплательщ", re.I),
    "admin": re.compile(r"штраф|инспектор|дпс|гаи|протокол|водительск|права (забрал|отобрал)|машин|"
                        r"скорост|пдд|парков|пешеход|ремен|магазин|супермаркет|шумят|собак|мусор|jarima|инспектор|haydovchi|ҳайдовчи|тезлик|tezlik", re.I),
}
HINT_WEIGHT = 1.0
LABOR_PRIOR = 0.3


@dataclass
class Route:
    agent: str                     # legal | finance | none
    domain: str                    # admin | criminal | labor | tax | personal_tax | business_tax | accounting | finance | civil_family | other
    language: str
    urgent: bool
    risk: str                      # low | medium | high
    confidence: float
    out_of_scope: bool = False
    reason: str = ""
    votes: dict = field(default_factory=dict)


def route(con, text: str, *, k: int = 10) -> Route:
    lang = detect_language(text)
    urgent = bool(URGENT_RE.search(text)) and not WITHHOLD_RE.search(text)
    tax_legal = bool(TAX_WORD_RE.search(text) and TAX_LEGAL_RE.search(text) and not TAX_CALC_RE.search(text))
    out_fin = bool(BUSINESS_FIN_RE.search(text)) and not NDFL_RELIEF_RE.search(text)
    if not urgent and not out_fin and ACCOUNTING_RE.search(text) and (not TAX_WORD_RE.search(text) or POSTING_RE.search(text)):
        return Route("finance", "accounting", lang, False, "medium", 0.8, False,
                     "бухгалтерский учёт: Закон «О бухгалтерском учете» (финансовый агент, pilot)")
    if not urgent and not tax_legal and not out_fin:
        if BUSINESS_TAX_RE.search(text):
            return Route("finance", "business_tax", lang, False, "medium", 0.8, False,
                         "налоги бизнеса: расчёт кодом (финансовый агент, pilot)")
        if PERSONAL_FIN_RE.search(text):
            return Route("finance", "personal_tax", lang, False, "medium", 0.8, False,
                         "личные налоги: расчёт кодом (финансовый агент, pilot)")
    for domain, rx in OUT_RULES:
        if domain == "finance" and tax_legal:
            continue
        if rx.search(text):
            # срочное правовое (задержали и т. п.) всё равно к юристу, даже если упомянут налог
            if urgent:
                break
            agent = "none"
            why = {"finance": "кредиты, вклады и инвестиции: финансовый агент пока считает налоги и ведёт бухучёт по закону и НСБУ 21",
                   "other": "вопрос не правовой",
                   }[domain]
            return Route(agent, domain, lang, False, "low", 0.9, True, why)
    rows = search(con, text, language=lang, k=k)
    votes: dict[str, float] = {}
    for i, r in enumerate(rows):
        d = DOMAIN_OF_CODE.get(r["code"])
        if d:
            votes[d] = votes.get(d, 0.0) + 1.0 / (i + 1)
    s_total = sum(votes.values()) or 1.0
    votes = {d: v / s_total for d, v in votes.items()}  # доли поиска (сумма 1), к ним подсказки по словам
    if "tax" in votes and not TAX_WORD_RE.search(text):
        votes["tax"] *= LABOR_PRIOR  # НК огромен: без налоговых слов его голоса шум
    if "labor" in votes and not DOMAIN_HINTS["labor"].search(text):
        # ТК большой и написан общими словами («работник», «требование»): без трудовых слов в вопросе
        # его голоса поиска почти всегда шум
        votes["labor"] *= LABOR_PRIOR
    for d, rx in DOMAIN_HINTS.items():
        n = len(rx.findall(text))
        if n:
            votes[d] = votes.get(d, 0.0) + HINT_WEIGHT * min(n, 2)
    if tax_legal:
        # налоговое слово вместе с правовым (срок, штраф, жалоба, возврат): налоговое право
        votes["tax"] = votes.get("tax", 0.0) + HINT_WEIGHT
    if not votes:
        return Route("legal", "admin", lang, urgent, "high" if urgent else "medium", 0.2, False,
                     "в базе ничего не нашлось: уточнить у владельца", votes)
    total = sum(votes.values())
    domain = max(votes, key=votes.get)
    conf = round(votes[domain] / total, 2)
    if urgent and domain == "tax":
        # задержание или обыск по налоговому делу это уголовный процесс (УПК), а не НК
        domain = "criminal"
    risk = "high" if urgent or domain == "criminal" else "medium"
    return Route("legal", domain, lang, urgent, risk, conf, False, DOMAIN_TITLES[domain], votes)


def domain_from_answer(answer: str) -> tuple[str | None, dict[str, float]]:
    """Отрасль по нормам, которые агент процитировал в готовом ответе (а не по словам вопроса).
    Первая ссылка весит больше: обычно это главная норма ответа. Нет ссылок на кодексы отраслей: (None, {})."""
    from ..verifier.citations import CITE_RE, CODE_ALIASES
    votes: dict[str, float] = {}
    i = 0
    for m in CITE_RE.finditer(answer):
        code = CODE_ALIASES.get(re.sub(r"\s+", "", m.group("code").lower()))
        d = DOMAIN_OF_CODE.get(code or "")
        if not d:
            continue
        i += 1
        votes[d] = votes.get(d, 0.0) + (2.0 if i == 1 else 1.0)
    if not votes:
        return None, {}
    return max(votes, key=votes.get), votes
