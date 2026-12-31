"""Детерминированная проверка ответа (PLATFORM.md, раздел 11, шаг 1).

Формат ссылки в ответе: [КоАП ст. 289 ч. 2] или [KoAP 289:2] (en/uz: [KoAP art. 289 p. 2], [MJtK 289-modda 2-qism]).
ПДД делятся на пункты: [ПДД п. 7 ч. 2], [ПДД 7-band], приложения к Правилам [ПДД прил. 3 ч. 5],
пункты самого постановления [ПДД пост. 1 ч. 2]. Закон «Об органах внутренних дел»: [ОВД ст. 20 ч. 1].
Цитата: текст в «ёлочках» на той же строке, что и ссылка, должна дословно
(с точностью до пробелов и регистра) входить в текст процитированной части.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..knowledge import criminal_norms, first_offence
from ..knowledge.normalize import normalize_quote
from ..knowledge.ru_lag import describe, ru_lag
from ..knowledge.special_norms import missing_in_answer
from ..knowledge.store import get_part
from .lost_conditions import key_conditions, lost_conditions, lost_sums, missing_key_conditions

CODE_ALIASES = {
    "коап": "KoAP", "koap": "KoAP", "mjtk": "KoAP", "мжтк": "KoAP",
    "ук": "UK", "упк": "UPK", "пдд": "PDD", "нк": "NK", "nk": "NK", "тк": "TK", "tk": "TK",
    "pdd": "PDD", "yhq": "PDD", "йҳқ": "PDD", "овд": "OVD", "ovd": "OVD", "iio": "OVD", "иио": "OVD",
    "jk": "UK", "жк": "UK", "jpk": "UPK", "жпк": "UPK",
    "кас": "KAS", "kas": "KAS", "мсиютк": "KAS", "msiyutk": "KAS", "зоо": "OBR", "zoo": "OBR", "obr": "OBR",
    "мк": "TK", "mk": "TK", "конст": "KONST", "konst": "KONST", "гпк": "GPK", "gpk": "GPK", "фпк": "GPK", "fpk": "GPK", "эпк": "EPK", "epk": "EPK", "ипк": "EPK", "ipk": "EPK", "зоп": "PROK", "zop": "PROK", "prok": "PROK", "птқ": "PROK", "ptq": "PROK", "збу": "BUX", "bux": "BUX", "бҳтқ": "BUX", "bhtq": "BUX", "нсбу21": "NSBU21", "nsbu21": "NSBU21", "бҳмс21": "NSBU21", "bhms21": "NSBU21", "нсбу5": "NSBU5", "nsbu5": "NSBU5", "бҳмс5": "NSBU5", "bhms5": "NSBU5", "нсбу4": "NSBU4", "nsbu4": "NSBU4", "бҳмс4": "NSBU4", "bhms4": "NSBU4", "пкм314": "POSOB", "pkm314": "POSOB", "вмқ314": "POSOB", "vmq314": "POSOB", "posob": "POSOB", "пкм314-2": "POSOB2", "pkm314-2": "POSOB2", "вмқ314-2": "POSOB2", "vmq314-2": "POSOB2", "posob2": "POSOB2", "гк": "GRK", "grk": "GRK", "фк": "GRK", "fk": "GRK", "ск": "SK", "sk": "SK", "ок": "SK", "ok": "SK", "ззпп": "ZPP", "zzpp": "ZPP", "zpp": "ZPP", "иҳҳқ": "ZPP", "ihhq": "ZPP", "осаго": "OSAGO", "osago": "OSAGO", "пф-50": "SELF", "пф50": "SELF", "pf-50": "SELF", "pf50": "SELF", "уп-50": "SELF", "уп50": "SELF", "up-50": "SELF", "up50": "SELF", "прт": "TORG", "prt": "TORG", "чсқ": "TORG", "chsq": "TORG", "прт2": "TORG2", "prt2": "TORG2", "чсқ2": "TORG2", "chsq2": "TORG2", "прт3": "TORG3", "prt3": "TORG3", "чсқ3": "TORG3", "chsq3": "TORG3",
    # 17.12.2026: ДПС и водители (ПКМ № 975), Закон «О дорожном движении» (ЗРУ-900), штрафстоянки (ПКМ № 149)
    "пкм975": "DPS", "pkm975": "DPS", "вмқ975": "DPS", "vmq975": "DPS", "dps": "DPS",
    "здд": "ZDD", "zdd": "ZDD", "йҳтқ": "ZDD", "yhtq": "ZDD",
    "пкм149": "STOY", "pkm149": "STOY", "вмқ149": "STOY", "vmq149": "STOY", "stoy": "STOY",
    # 22.12.2026: госпошлина (ЗРУ-600), штрафные баллы (ПКМ № 296, только узбекский), гарантии прав ребёнка (ЗРУ-139)
    "згп": "GOSP", "zgp": "GOSP", "дбтқ": "GOSP", "dbtq": "GOSP", "gosp": "GOSP",
    "пкм296": "BALL", "pkm296": "BALL", "вмқ296": "BALL", "vmq296": "BALL", "ball": "BALL",
    # 22.12.2026: неплатёжеспособность (ЗРУ-763), кредитная информация (ЗРУ-301), микрофинансы (ЗРУ-765)
    "зн": "NPL", "zn": "NPL", "тқтқ": "NPL", "tqtq": "NPL", "npl": "NPL",
    "зоки": "KRED", "zoki": "KRED", "kaatq": "KRED", "каатқ": "KRED", "kred": "KRED",
    "зумд": "MKD", "zumd": "MKD", "кубтқ": "MKD", "kubtq": "MKD", "mkd": "MKD",
    "пкм224": "PROP", "pkm224": "PROP", "вмқ224": "PROP", "vmq224": "PROP", "prop": "PROP",
    "мкдқ": "MKDR", "mkdq": "MKDR", "мкдп": "MKDR", "mkdp": "MKDR", "mkdr": "MKDR",
    "пкм648": "PODV", "pkm648": "PODV", "вмқ648": "PODV", "vmq648": "PODV", "podv": "PODV",
    "шнқ": "SHNK", "shnq": "SHNK", "шнк": "SHNK", "shnk": "SHNK",
    "пнп": "PENSP", "pnp": "PENSP", "pensp": "PENSP",
    "пкм35": "DETPOS", "pkm35": "DETPOS", "вмқ35": "DETPOS", "vmq35": "DETPOS", "detpos": "DETPOS",
    # 29.12.2026: места, где бот писал «нормы нет»
    "цб3384": "MPOT", "cb3384": "MPOT", "мб3384": "MPOT", "mb3384": "MPOT", "mpot": "MPOT",
    "пкм141": "OSAGP", "pkm141": "OSAGP", "вмқ141": "OSAGP", "vmq141": "OSAGP", "osagp": "OSAGP",
    "пкм550": "ZAGS", "pkm550": "ZAGS", "вмқ550": "ZAGS", "vmq550": "ZAGS", "zags": "ZAGS",
    "шнқ207": "SHNG", "shnq207": "SHNG", "шнк207": "SHNG", "shnk207": "SHNG", "shng": "SHNG",
    # 30.12.2026: акты, которых не хватало прежним ответам
    "уп246": "BNAL", "up246": "BNAL", "пф246": "BNAL", "pf246": "BNAL", "bnal": "BNAL",
    "уп115": "MROT", "up115": "MROT", "пф115": "MROT", "pf115": "MROT", "mrot": "MROT",
    "пкм191": "LEKV", "pkm191": "LEKV", "вмқ191": "LEKV", "vmq191": "LEKV", "lekv": "LEKV",
    "згсп": "GSPD", "zgsp": "GSPD", "тфэқ": "GSPD", "tfeq": "GSPD", "gspd": "GSPD", "уп63": "BIZH", "up63": "BIZH", "пф63": "BIZH", "pf63": "BIZH", "bizh": "BIZH",
    "пп374": "PROV", "pp374": "PROV", "пқ374": "PROV", "pq374": "PROV", "prov": "PROV",
    "змед": "MEDI", "zmed": "MEDI", "медқ": "MEDI", "medq": "MEDI", "medi": "MEDI",
    "зюп": "BYUP", "zyup": "BYUP", "юёқ": "BYUP", "yuyoq": "BYUP", "byup": "BYUP",
    "зггс": "GSL", "zggs": "GSL", "дфхқ": "GSL", "dfxq": "GSL", "gsl": "GSL",
    "задв": "ADV", "zadv": "ADV", "адвқ": "ADV", "advq": "ADV", "adv": "ADV",
    "зпищ": "PISH", "zpish": "PISH", "озқ": "PISH", "ozq": "PISH", "pish": "PISH",
    "минк": "MINSK", "mink": "MINSK", "мк93": "MINSK", "mk93": "MINSK", "minsk": "MINSK",
    "пнв": "NAQD", "pnv": "NAQD", "нвқ": "NAQD", "nvq": "NAQD", "naqd": "NAQD",
    "звр": "VALR", "zvr": "VALR", "втсқ": "VALR", "vtsq": "VALR", "valr": "VALR",
    "ин2771": "KASB", "in2771": "KASB", "йн2771": "KASB", "yn2771": "KASB", "kasb": "KASB",
    "пп722": "SBOR", "pp722": "SBOR", "пқ722": "SBOR", "pq722": "SBOR", "sbor": "SBOR",
    "зтур": "TURIZM", "ztur": "TURIZM", "turizm": "TURIZM", "здк": "DONOR", "zdk": "DONOR", "donor": "DONOR", "зпхд": "POGR", "zphd": "POGR", "pogr": "POGR", "пмп": "POGRP", "pmp": "POGRP", "pogrp": "POGRP", "ппз": "POGRZ", "ppz": "POGRZ", "pogrz": "POGRZ", "повуз": "VUZ", "povuz": "VUZ", "vuz": "VUZ", "зокн": "NASL", "zokn": "NASL", "nasl": "NASL", "зоан": "ARXEO", "zoan": "ARXEO", "arxeo": "ARXEO",
    "пдс": "DOLS", "pds": "DOLS", "dols": "DOLS",
    "пкм508": "STOYT", "pkm508": "STOYT", "вмқ508": "STOYT", "vmq508": "STOYT", "stoyt": "STOYT",
    "посо": "SHKOLA", "poso": "SHKOLA", "shkola": "SHKOLA",
    "зооо": "OOO", "zooo": "OOO", "мчжқ": "OOO", "mchjq": "OOO", "mjjq": "OOO", "ooo": "OOO",
    "злру": "LIC", "zlru": "LIC", "лртқ": "LIC", "lrtq": "LIC", "lic": "LIC",
    "зор": "REKL", "zor": "REKL", "ртқ": "REKL", "rtq": "REKL", "rekl": "REKL",
    "зок": "KONK", "zok": "KONK", "рақтқ": "KONK", "raqtq": "KONK", "konk": "KONK",
    "зкт": "TAYNA", "zkt": "TAYNA", "тстқ": "TAYNA", "tstq": "TAYNA", "tayna": "TAYNA",
    "зэцп": "ECP", "zecp": "ECP", "эритқ": "ECP", "eritq": "ECP", "ecp": "ECP",
    "здпб": "DOGB", "zdpb": "DOGB", "шҳбтқ": "DOGB", "shhbtq": "DOGB", "dogb": "DOGB",
    # 23.12.2026: страхование ответственности работодателя: ЗРУ-210 и Правила ПКМ № 177
    "зсор": "SOTR", "zsor": "SOTR", "ибсқ": "SOTR", "ibsq": "SOTR", "sotr": "SOTR",
    "пкм177": "SOTRP", "pkm177": "SOTRP", "вмқ177": "SOTRP", "vmq177": "SOTRP", "sotrp": "SOTRP",
    # 23.12.2026: регистрация бизнеса (ПКМ № 66) и его добровольное закрытие (ПКМ № 704)
    "пкм66": "REGB", "pkm66": "REGB", "вмқ66": "REGB", "vmq66": "REGB", "regb": "REGB",
    "пкм704": "LIKV", "pkm704": "LIKV", "вмқ704": "LIKV", "vmq704": "LIKV", "likv": "LIKV",
    # 23.12.2026: ПКМ № 505 от 22.09.2026: несчастные случаи на работе (прил. 1) и возмещение вреда (прил. 2)
    "пкм505": "NSCH", "pkm505": "NSCH", "вмқ505": "NSCH", "vmq505": "NSCH",
    "пкм505-2": "NSCH2", "pkm505-2": "NSCH2", "вмқ505-2": "NSCH2", "vmq505-2": "NSCH2",
    "пкм971": "ENST", "pkm971": "ENST", "вмқ971": "ENST", "vmq971": "ENST", "enst": "ENST",
    # 23.12.2026: лицензирование (ПКМ № 80, паспорта только на узбекском) и лицензии перевозчиков (ПКМ № 636, только uz)
    "пкм80": "LICP", "pkm80": "LICP", "вмқ80": "LICP", "vmq80": "LICP", "licp": "LICP",
    "пкм636": "LICT", "pkm636": "LICT", "вмқ636": "LICT", "vmq636": "LICT", "lict": "LICT",
    "пкм86": "RAZR", "pkm86": "RAZR", "вмқ86": "RAZR", "vmq86": "RAZR", "razr": "RAZR",
    "зпк": "PKRED", "zpk": "PKRED", "иктқ": "PKRED", "iktq": "PKRED", "pkred": "PKRED",
    "ппп": "PERV", "ppp": "PERV", "perv": "PERV",
    "уп5156": "VYEZD", "up5156": "VYEZD", "пф5156": "VYEZD", "pf5156": "VYEZD", "vyezd": "VYEZD",
    "згпо": "PENS", "zgpo": "PENS", "дптқ": "PENS", "dptq": "PENS", "pens": "PENS",
    "зон": "NOTAR", "zon": "NOTAR", "нтқ": "NOTAR", "ntq": "NOTAR", "notar": "NOTAR",
    "пао": "ALKO", "pao": "ALKO", "alko": "ALKO",
    "пртс": "AVTO", "prts": "AVTO", "avto": "AVTO",
    "ппвс": "VSLU", "ppvs": "VSLU", "vslu": "VSLU",
    "зво": "VOIN", "zvo": "VOIN", "ҳмтқ": "VOIN", "hmtq": "VOIN", "voin": "VOIN",
    "зобр": "OBRZ", "zobr": "OBRZ", "ттқ": "OBRZ", "ttq": "OBRZ",
    "пку1": "KOMU1", "pku1": "KOMU1", "кхқ1": "KOMU1", "kxq1": "KOMU1",
    "пку2": "KOMU2", "pku2": "KOMU2", "кхқ2": "KOMU2", "kxq2": "KOMU2",
    "зопп": "PROFL", "zopp": "PROFL", "ҳптқ": "PROFL", "hptq": "PROFL",
    "зпд": "PDN", "zpd": "PDN", "шмтқ": "PDN", "shmtq": "PDN",
    "градк": "GRADK", "gradk": "GRADK", "шаҳк": "GRADK", "shahk": "GRADK",
    "ззр": "ZALR", "zzr": "ZALR", "гртқ": "ZALR", "grtq": "ZALR",
    "зпбп": "PROF", "zpbp": "PROF", "пбҳтқ": "PROF", "pbhtq": "PROF",
    "зоип": "OPEK", "zoip": "OPEK", "вҳтқ": "OPEK", "vhtq": "OPEK", "opek": "OPEK",
    "зод": "OHR", "zod": "OHR", "қфтқ": "OHR", "qftq": "OHR", "ohr": "OHR",
    "зпб": "POZH", "zpb": "POZH", "ёхтқ": "POZH", "yxtq": "POZH", "pozh": "POZH",
    "жилк": "ZHK", "jilk": "ZHK", "ужк": "ZHK", "ujk": "ZHK", "zhk": "ZHK",
    "земк": "ZEMK", "zemk": "ZEMK", "ерк": "ZEMK", "yerk": "ZEMK",
    "зиса": "ISP", "zisa": "ISP", "сҳитқ": "ISP", "shitq": "ISP", "isp": "ISP",
    # 25.12.2026: банки и должники (ЦБ № 3030), наивысшие платежи (ЦБ № 3618 банки, № 3205 МФО и ломбарды; только uz), банковская тайна
    "цб3030": "BPOT", "cb3030": "BPOT", "мб3030": "BPOT", "mb3030": "BPOT", "bpot": "BPOT",
    "цб3618": "BNORM", "cb3618": "BNORM", "мб3618": "BNORM", "mb3618": "BNORM", "bnorm": "BNORM",
    "цб3205": "MPLAT", "cb3205": "MPLAT", "мб3205": "MPLAT", "mb3205": "MPLAT", "mplat": "MPLAT",
    "возк": "VOZD", "vozk": "VOZD", "ҳавок": "VOZD", "havok": "VOZD", "vozd": "VOZD",
    "пвп": "AVIAP", "pvp": "AVIAP", "ҳйтқ": "AVIAP", "hytq": "AVIAP", "aviap": "AVIAP",
    "зплат": "PLAT", "zplat": "PLAT", "тттқ": "PLAT", "tttq": "PLAT", "plat": "PLAT",
    "зоз": "ZDOR", "zoz": "ZDOR", "фсстқ": "ZDOR", "fsstq": "ZDOR", "zdor": "ZDOR",
    "зэк": "ECOM", "zek": "ECOM", "эттқ": "ECOM", "ettq": "ECOM", "ecom": "ECOM",
    "ппэ": "ELEK", "ppe": "ELEK", "ээфқ": "ELEK", "eefq": "ELEK", "elek": "ELEK",
    "ппг": "GAZP", "ppg": "GAZP", "тгфқ": "GAZP", "tgfq": "GAZP", "gazp": "GAZP",
    "псс": "PES", "pss": "PES", "имсқ": "PES", "imsq": "PES", "pes": "PES",
    "збт": "BTAYNA", "zbt": "BTAYNA", "бстқ": "BTAYNA", "bstq": "BTAYNA", "btayna": "BTAYNA",
    "зоб": "BANK", "zob": "BANK", "ббфтқ": "BANK", "bbftq": "BANK", "bank": "BANK",
    "знко": "MFO", "znko": "MFO", "нктқ": "MFO", "nktq": "MFO", "mfo": "MFO",
    "згпр": "ZPRD", "zgpr": "ZPRD", "бҳктқ": "ZPRD", "bhktq": "ZPRD", "zprd": "ZPRD",
    # 23.12.2026: ПКМ № 318 от 15.05.2025 (только узбекский): полоса для автобусов с 23:00 до 06:00 (п. 2)
    "тамк": "TAMK", "tamk": "TAMK", "божк": "TAMK", "bojk": "TAMK", "заап": "AVTP", "zaap": "AVTP", "avtp": "AVTP", "пкм244": "KM244", "pkm244": "KM244", "вмқ244": "KM244", "vmq244": "KM244", "km244": "KM244", "пкм700": "POCHT", "pkm700": "POCHT", "вмқ700": "POCHT", "vmq700": "POCHT", "pocht": "POCHT",
    "зчаз": "CHAZ", "zchaz": "CHAZ", "chaz": "CHAZ",
    "зтз": "TZNAK", "ztz": "TZNAK", "tznak": "TZNAK", "зпли": "INVL", "zpli": "INVL", "invl": "INVL", "пмсэк": "MSEK", "pmsek": "MSEK", "msek": "MSEK", "плр": "RYBA", "plr": "RYBA", "ryba": "RYBA",
    "злс": "LEK", "zls": "LEK", "lek": "LEK", "прлс": "APTK", "prls": "APTK", "aptk": "APTK", "водк": "VODK", "vodk": "VODK", "пву": "VUDS", "pvu": "VUDS", "vuds": "VUDS",
    "згсс": "GSS", "zgss": "GSS", "gss": "GSS", "уп206": "SSUP", "up206": "SSUP", "пф206": "SSUP", "pf206": "SSUP", "ssup": "SSUP", "пкм796": "SSKM", "pkm796": "SSKM", "вмқ796": "SSKM", "vmq796": "SSKM", "sskm": "SSKM", "пгсс": "SSPOL", "pgss": "SSPOL", "sspol": "SSPOL",
    "згр": "GRAZ", "zgr": "GRAZ", "graz": "GRAZ",
    "пкм318": "KM318", "pkm318": "KM318", "вмқ318": "KM318", "vmq318": "KM318", "km318": "KM318",
    # 25.12.2026: защита женщин (ЗРУ-561) и детей (ЗРУ-996) от насилия, выдача охранного ордера (ПКМ № 3, только uz)
    "ззжн": "ZHEN", "zzjn": "ZHEN", "хқтз": "ZHEN", "xqtz": "ZHEN", "zhen": "ZHEN",
    "ззан": "BAND", "zzan": "BAND", "абтқ": "BAND", "abtq": "BAND", "band": "BAND",
    "пп4742": "SAMZ", "pp4742": "SAMZ", "пқ4742": "SAMZ", "pq4742": "SAMZ", "samz": "SAMZ",
    "ззднас": "DETNAS", "zzdnas": "DETNAS", "бзҳқ": "DETNAS", "bzhq": "DETNAS", "detnas": "DETNAS",
    # 28.12.2026: налоговые проверки и контрольная закупка (ПКМ № 1, прил. 2, только uz), учёт договоров аренды
    # (ПКМ № 150, прил. 1, только uz), вещи, которые нельзя забрать за долг (ПКМ № 110)
    "пкм1": "NTEK", "pkm1": "NTEK", "вмқ1": "NTEK", "vmq1": "NTEK", "ntek": "NTEK",
    "пкм150": "ARIJ", "pkm150": "ARIJ", "вмқ150": "ARIJ", "vmq150": "ARIJ", "arij": "ARIJ",
    "пкм110": "NEVZ", "pkm110": "NEVZ", "вмқ110": "NEVZ", "vmq110": "NEVZ", "nevz": "NEVZ",
    "пкм3": "ORDER", "pkm3": "ORDER", "вмқ3": "ORDER", "vmq3": "ORDER", "order": "ORDER",
}
_APPL_ALIASES = {"прил": "прил", "ilova": "прил", "илова": "прил", "пост": "пост", "qaror": "пост", "қарор": "пост"}
def _unit(code: str) -> str:
    return "п." if code in ("SSUP", "SSKM", "SSPOL", "APTK", "VUDS", "BIZH", "BNAL", "MROT", "LEKV", "PROV", "NAQD", "MPOT", "OSAGP", "ZAGS", "SHNG", "PDD", "DETPOS", "KASB", "SBOR", "DOLS", "POGRP", "POGRZ", "VUZ", "LICP", "LICT", "NSBU5", "NSBU4", "POSOB", "POSOB2", "TORG", "TORG2", "TORG3", "SELF", "BALL", "PROP", "MKDR", "PODV", "SHNK", "KOMU1", "KOMU2", "KM318", "MSEK", "RYBA", "KM244", "POCHT", "ALKO", "AVTO", "VSLU", "PERV", "VYEZD", "ENST", "NSCH", "NSCH2", "SOTRP", "REGB", "LIKV", "RAZR", "PENSP", "STOYT", "SHKOLA", "ORDER", "BPOT", "BNORM", "MPLAT", "AVIAP", "ELEK", "GAZP", "PES", "NTEK", "ARIJ", "NEVZ", "SAMZ") else ("сч." if code == "NSBU21" else "ст.")


TERMS_ALIASES = {"терм", "atama", "атама"}


CITE_RE = re.compile(
    r"\[(?P<code>ЗГР|ZGR|GRAZ|ЗГСС|ZGSS|GSS|(?:УП|UP|ПФ|PF)206(?!\d)|SSUP|(?:ПКМ|PKM|ВМҚ|VMQ)796(?!\d)|SSKM|ПГСС|PGSS|SSPOL|ЗЛС|ZLS|LEK(?!V)|ПРЛС|PRLS|APTK|ВодК|VodK|VODK|ПВУ|PVU|VUDS|(?:УП|UP|ПФ|PF)(?:246|115|63)(?!\d)|ЗГСП|ZGSP|ТФЭҚ|TFEQ|GSPD|BIZH|(?:ПКМ|PKM|ВМҚ|VMQ)191(?!\d)|(?:ПП|PP|ПҚ|PQ)374(?!\d)|ЗМед|ZMed|МедҚ|MedQ|ЗЮП|ZYuP|ЮЁҚ|YuYoQ|ЗГГС|ZGGS|ДФХҚ|DFXQ|ЗАдв|ZAdv|АдвҚ|AdvQ|ЗПищ|ZPish|ОзҚ|OzQ|МК93|MK93|МинК|MinK|BNAL|MROT|LEKV|PROV|MEDI|BYUP|GSL|ADV|PISH|MINSK|(?:ЦБ|CB|МБ|MB)3384|MPOT|ПНВ|PNV|НВҚ|NVQ|NAQD|(?:ПКМ|PKM|ВМҚ|VMQ)(?:141|550)(?!\d)|OSAGP|ZAGS|(?:ШНҚ|ШНК|SHNQ|SHNK)207|SHNG|ЗВР|ZVR|ВТСҚ|VTSQ|VALR|(?:ПКМ|PKM|ВМҚ|VMQ)35(?!\d)|DETPOS|(?:ИН|IN|ЙН|YN)2771|KASB|(?:ПП|PP|ПҚ|PQ)722|SBOR|ПМСЭК|PMSEK|MSEK|ЗПЛИ|ZPLI|INVL|ЗТЗ|ZTZ|TZNAK|ПЛР|PLR|RYBA|ЗЧАЗ|ZChAZ|CHAZ|ТамК|TamK|БожК|BojK|TAMK|ЗАиП|ЗААП|ZAAP|AVTP|KM244|POCHT|ПОВУЗ|POVUZ|VUZ|ЗТур|ZTur|TURIZM|ЗПХД|ZPHD|POGR|ЗОКН|ZOKN|NASL|ЗОАН|ZOAN|ARXEO|ЗДК|ZDK|DONOR|ПМП|PMP|POGRP|ППЗ|PPZ|POGRZ|ПДС|PDS|DOLS|ЗЗан|ZZan|АБТҚ|ABTQ|BAND|(?:ПП|PP|ПҚ|PQ)4742|SAMZ|(?:ЦБ|CB|МБ|MB)(?:3030|3618|3205)|BPOT|BNORM|MPLAT|ВозК|VozK|ҲавоК|HavoK|VOZD|ПВП|PVP|ҲЙТҚ|HYTQ|AVIAP|ЗПлат|ZPlat|ТТТҚ|TTTQ|PLAT|ЗОЗ|ZOZ|ФССТҚ|FSSTQ|ZDOR|ЗЭК|ZEK|ЭТТҚ|ETTQ|ECOM|ППЭ|PPE|ЭЭФҚ|EEFQ|ELEK|ППГ|PPG|ТГФҚ|TGFQ|GAZP|ПСС|PSS|ИМСҚ|IMSQ|PES|BTAYNA|ЗБТ|ZBT|БСТҚ|BSTQ|ЗЗЖН|ZZJN|ХҚТЗ|XQTZ|ЗЗДНас|ZZDNas|БЗҲҚ|BZHQ|ЗСОР|ZSOR|ИБСҚ|IBSQ|ЗООО|ZOOO|МЧЖҚ|MCHJQ|ЗЛРУ|ZLRU|ЛРТҚ|LRTQ|ЗОР|ZOR|РТҚ|RTQ|ЗОК(?!И)|ZOK(?!I)|РАҚТҚ|RAQTQ|ЗКТ|ZKT|ТСТҚ|TSTQ|ЗЭЦП|ZECP|ЭРИТҚ|ERITQ|ЗДПБ|ZDPB|ШҲБТҚ|SHHBTQ|ПНП|PNP|ПОСО|POSO|ЗПК|ZPK|ИКТҚ|IKTQ|ППП|PPP|(?:УП|UP|ПФ|PF)-?\s?5156(?!\d)|ЗГПО|ZGPO|ДПТҚ|DPTQ|ЗОН|ZON|НТҚ|NTQ|ПАО|PAO|ПРТС|PRTS|ППВС|PPVS|ЗВО|ZVO|ҲМТҚ|HMTQ|ЗОбр|ZObr|ТТҚ|TTQ|(?:ПКУ|PKU|КХҚ|KXQ)\s?[12](?!\d)|ЗОПП|ZOPP|ҲПТҚ|HPTQ|ЗПД|ZPD|ШМТҚ|ShMTQ|ГрадК|GradK|ШаҳК|ShahK|ЗЗР|ZZR|ГРТҚ|GRTQ|ЗПБП|ZPBP|ПБҲТҚ|PBHTQ|ЗОиП|ZOiP|ВҲТҚ|VHTQ|ЗОД|ZOD|ҚФТҚ|QFTQ|ЗПБ|ZPB|ЁХТҚ|YXTQ|ШНҚ|SHNQ|ШНК|SHNK|МКДҚ|MKDQ|МКДП|MKDP|ЗУМД|ZUMD|КУБТҚ|KUBTQ|ЖилК|JilK|УЖК|UJK|ЗемК|ZemK|ЕрК|YerK|ЗИСА|ZISA|СҲИТҚ|SHITQ|(?:ПФ|PF|УП|UP)-?\s?50(?!\d)|(?:ПРТ|PRT|ЧСҚ|CHSQ)\s?[23]?(?!\d)|ЗЗПП|ZZPP|ZPP|ИҲҲҚ|IHHQ|ОСАГО|OSAGO|КоАП|KoAP|MJtK|МЖтК|УПК|УК|ЖПК|JPK|ЖК|JK|КАС|KAS|МСИЮТК|MSIYuTK|ЗОО|ZOO(?!O)|OBR|ЗОП|ZOP|PROK|ПТҚ|PTQ|ПДД|PDD|YHQ|ЙҲҚ|ОВД|OVD|IIO|ИИО|НК|NK|Конст|Konst|ГПК|GPK|ФПК|FPK|ГК|GRK|ФК|FK|СК|SK|ОК|OK|ЭПК|EPK|ИПК|IPK|ТК|TK|МК|MK|ЗБУ|BUX|БҲТҚ|BHTQ|(?:НСБУ|NSBU|БҲМС|BHMS)\s?(?:21|5|4)(?!\d)|(?:ПКМ|PKM|ВМҚ|VMQ)\s?(?:314(?:-2)?|505(?:-2)?|177|66|80|636|704|971|86|975|149|296|224|648|318|244|700|508|150|110|1|3)(?!\d)|POSOB2?|ЗДД|ZDD|ЙҲТҚ|YHTQ|ЗГПР|ZGPR|БҲКТҚ|BHKTQ|ЗГП|ZGP|ДБТҚ|DBTQ|ЗОБ|ZOB|ББФТҚ|BBFTQ|ЗНКО|ZNKO|НКТҚ|NKTQ|ЗОКИ|ZOKI|КААТҚ|KAATQ|ЗН|ZN|ТҚТҚ|TQTQ)\s*"
    r"(?:ст\.|art\.|п\.|сч\.|сч[её]т|hisobv\.|ҳисобв\.)?\s*(?:(?P<appl>прил|ilova|илова|пост|qaror|қарор)\.?\s*)?"
    r"(?P<art>\d+(?:\^\d+)?|терм|atama|атама)\.?(?:-modda|-модда|-band|-банд)?"
    r"(?:\s*(?:ч\.|p\.|:)\s*(?P<part>\d+)|\s*,?\s*(?P<part2>\d+)-(?:qism|қисм))?"
    r"(?:\s*(?:ред\.|tahr\.|таҳр\.)\s*(?P<fut>\d\d\.\d\d\.\d{4}))?"
    r"(?P<lang>\s*\((?:ru|uz)\))?\]", re.I)
# Скобка, похожая на ссылку, но не распознанная CITE_RE (например, диапазон «ч. 6–8»), молча не проверялась
# бы: считаем это ошибкой (урок 22.12.2026).
CITE_LIKE_RE = re.compile(r"\[[^\[\]\n]{0,40}?\b(?:(?:ст\.|п\.|art\.)\s*\d"
                          r"|\d+(?:\^\d+)?-(?:modda|модда|band|банд))[^\[\]\n]{0,40}\]", re.I)
UZ_ONLY_CODES = {"SSKM", "SSPOL", "MPOT", "SHNG", "DETPOS", "NTEK", "ARIJ", "AVIAP", "BPOT", "BNORM", "MPLAT", "ORDER", "LICT", "RAZR", "LIKV", "NSCH", "NSCH2", "ALKO", "STOYT", "NSBU21", "NSBU5", "NSBU4", "SELF", "PROP", "BALL", "MKDR", "PODV", "SHNK", "KM318", "RYBA", "KM244", "POCHT"}
QUOTE_RE = re.compile(r"«([^»]{15,})»")
# «Не проверял» про то, что можно найти в базе: агент обязан поискать (раздел 11; урок 17.12.2026).
# Допустимо только «акта/нормы в базе нет» после поиска.
LAZY_RE = re.compile(r"не\s+провер(?:ял|яла|яли|ялся|ялась|ялось|ялись)\b|не\s+смотрел|не\s+искал|"
                     r"\btekshirmadim\b|\bтекширмадим\b|\bdid\s+not\s+check|\bnot\s+checked\b", re.I)
NOT_IN_BASE_RE = re.compile(r"(?:в\s+базе\s+нет|нет\s+в\s+базе|не\s+загружен|bazada\s+yo|базада\s+йў|"
                            r"not\s+in\s+the\s+(?:data)?base)", re.I)
LAZY_MSG = ("строка {ln}: «{phrase}»: найдите норму (src.cli search, src.cli toc) и ответьте; если акта или нормы "
            "в базе нет, так и напишите («в базе нет …») с [?]")


def lazy_unknowns(answer: str) -> list[str]:
    """Пометки «не проверял» вместо поиска. Подвал «не проверено специалистом» сюда не попадает."""
    out = []
    for ln, line in enumerate(answer.splitlines(), 1):
        m = LAZY_RE.search(line)
        if m and not NOT_IN_BASE_RE.search(line):
            out.append(LAZY_MSG.format(ln=ln, phrase=m.group(0)))
    return out


@dataclass
class CheckResult:
    citations: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


FINE_RE = re.compile(r"штраф|арест|жарима|қамоқ|жазо", re.I)


def _cited_fines(con, citations: list[dict]) -> set[tuple[str, int]]:
    """Штрафы КоАП, названные в ответе: ссылки на части, где написана санкция, а не определение или льгота."""
    out = set()
    for c in citations:
        if c["code"] == "KoAP" and c["part"] and c["found"] and not c["future"]:
            rows = get_part(con, "KoAP", c["article"], int(c["part"]), language=c["language"])
            if any(re.search(r"вле[чк]\w+|сабаб бўлади", r["text"]) and FINE_RE.search(r["text"]) for r in rows):
                out.add((c["article"], int(c["part"])))
    return out


def check_answer(con, answer: str, *, quote_language: str = "ru") -> CheckResult:
    res = CheckResult()
    for ln, line in enumerate(answer.splitlines(), 1):
        cites = list(CITE_RE.finditer(line))
        known = {m.span() for m in cites}
        for m in CITE_LIKE_RE.finditer(line):
            if m.span() not in known:
                res.errors.append(f"строка {ln}: ссылка не распознана и не проверена: {m.group(0)}; "
                                  "одна часть в одних скобках: [ГК ст. 1 ч. 2], [ГК ст. 1 ч. 3]; диапазон: [… ч. 6]–[… ч. 8]")
        parts_text: list[str] = []
        for m in cites:
            code = CODE_ALIASES[re.sub(r"\s+", "", m.group("code").lower())]
            art = m.group("art")
            if art.lower() in TERMS_ALIASES:
                art = "терм"  # раздел «Правовое значение терминов» (УК, раздел VIII)
            if m.group("appl"):
                art = _APPL_ALIASES[m.group("appl").lower()] + art
            part = m.group("part") or m.group("part2")
            lang = (m.group("lang") or "").strip(" ()") or quote_language
            if code in UZ_ONLY_CODES:
                lang = "uz"  # акт есть только на узбекском (НСБУ 21): цитаты из него узбекские в любом ответе
            fut = m.group("fut")
            if fut:
                # Принятая, но ещё не вступившая редакция (23.12.2026): сверяем с её текстом
                from ..knowledge.store import get_future, get_past
                rows = [dict(r, unofficial_translation=0, status="действует") for r in
                        get_future(con, code, art, language=lang, part=int(part) if part else None, effective_from=fut)
                        if r["kind"] != "repealed"]
                # Прежняя редакция за прошлые годы (28.12.2026): тот же вид ссылки, дата в прошлом
                rows = rows or [dict(r, unofficial_translation=0, status="действует") for r in
                                get_past(con, code, art, language=lang, part=int(part) if part else None, edition=fut)]
            else:
                rows = get_part(con, code, art, int(part) if part else None, language=lang)
            entry = {"line": ln, "code": code, "article": art, "part": part, "language": lang, "found": bool(rows),
                     "future": fut or ""}
            res.citations.append(entry)
            if not rows:
                res.errors.append(f"строка {ln}: нет в базе {code} {_unit(code)} {art}" + (f" ч. {part}" if part else "")
                                  + (f" в редакции {fut} (src.cli future {code}, src.cli past {code})" if fut else "") + f" ({lang})")
                continue
            if lang == "ru" and not fut:
                lag = ru_lag(con, code, art).get(art)
                if lag:
                    res.warnings.append(f"{code} {_unit(code)} {art}: {describe(lag)}; сверь с --lang uz, "
                                        "при расхождении ссылайся на узбекский текст (uz)")
            for r in rows:
                parts_text.append(normalize_quote(r["text"]))
                if r["unofficial_translation"] and "неофиц" not in line.lower():
                    res.warnings.append(f"строка {ln}: {code} {_unit(code)} {art} ч. {r['part']} на русском это неофициальный перевод; официальный текст узбекский")
                if r["status"] != "действует":
                    res.errors.append(f"строка {ln}: {code} {_unit(code)} {art} ч. {r['part']} имеет статус «{r['status']}»")
        for q in QUOTE_RE.finditer(line):
            nq = normalize_quote(q.group(1))
            if not cites:
                res.errors.append(f"строка {ln}: цитата без ссылки на статью: «{q.group(1)[:60]}…»")
                continue
            pieces = [p.strip(" .;,") for p in re.split(r"\s*(?:…|\.\.\.)\s*", nq) if p.strip(" .;,")]
            if not all(any(p in t for t in parts_text) for p in pieces):
                res.errors.append(f"строка {ln}: цитата не найдена в тексте указанной статьи: «{q.group(1)[:80]}»")
    res.warnings.extend(missing_in_answer(answer, {c["article"] for c in res.citations if c["code"] == "KoAP"}))
    res.warnings.extend(criminal_norms.missing_in_answer(answer, _cited_fines(con, res.citations),
                                                         {c["article"] for c in res.citations if c["code"] == "UK"}))
    res.warnings.extend(first_offence.missing_in_answer(con, answer, [(c["code"], c["article"], c["part"]) for c in res.citations]))
    res.errors.extend(lazy_unknowns(answer))
    if not res.citations:
        res.errors.append("в ответе нет ни одной ссылки на норму")
    return res


# --- Короткая версия для Telegram (решение 17.12.2026, сравнение с Opus) ---
# Владелец читает ответ в мессенджере. Полный разбор с цитатами и метками остаётся в outbox/<id>.md
# и проходит обе проверки; короткая версия outbox/<id>.tg.md это пересказ полного для человека.
# Новых фактов в ней быть не может: каждое число и каждая ссылка должны быть в полном ответе.
TG_MAX = 3500
TG_SOFT = 2000
TAG_RE = re.compile(r"\[(?:T[123]|\?)\]")
_NUM_RE = re.compile(r"\d[\d\u00a0\u202f ]*\d|\d")


def numbers(text: str, *, keep_cites: bool = False) -> set[str]:
    """Числа текста без разделителей разрядов («2 200 000» -> «2200000»).
    Номера в ссылках [..] не считаются, кроме keep_cites (полный ответ: «статья 125 КоАП» в короткой
    версии допустима, если полный ответ ссылается на ст. 125)."""
    if keep_cites:
        text = CITE_RE.sub(lambda m: " " + re.sub(r"[\[\]^.]", " ", m.group(0)) + " ", text)
    else:
        text = CITE_RE.sub(" ", text)
    text = re.sub(r"(?m)^\s*\d+[.)]\s", " ", text)  # номера пунктов списка
    out = set()
    for m in _NUM_RE.finditer(text):
        raw = m.group(0)
        # «до 20 км/ч» и «2 200 000»: разряды по три цифры склеиваем, остальное делим по пробелу
        chunks = re.split(r"[\u00a0\u202f ]", raw)
        cur = chunks[0]
        for c in chunks[1:]:
            if len(c) == 3 and c.isdigit():
                cur += c
            else:
                out.add(cur); cur = c
        out.add(cur)
    return {n for n in out if n}


def _cite_keys(con, text: str, quote_language: str) -> set[tuple]:
    keys = set()
    for m in CITE_RE.finditer(text):
        code = CODE_ALIASES[re.sub(r"\s+", "", m.group("code").lower())]
        art = m.group("art")
        if m.group("appl"):
            art = _APPL_ALIASES[m.group("appl").lower()] + art
        keys.add((code, art.lower(), m.group("part") or m.group("part2")))
    return keys


def check_short(con, short: str, full: str, *, quote_language: str = "ru") -> CheckResult:
    res = check_answer(con, short, quote_language=quote_language)
    # короткой версии ссылки в [..] не обязательны: статьи можно назвать словами («статья 125 КоАП»)
    res.errors = [e for e in res.errors if e != "в ответе нет ни одной ссылки на норму"]
    if TAG_RE.search(short):
        res.errors.append("в версии для Telegram не должно быть меток [T1]/[?]: неуверенность пишите словами")
    if len(short) > TG_MAX:
        res.errors.append(f"версия для Telegram длиннее {TG_MAX} знаков ({len(short)}): сократите")
    elif len(short) > TG_SOFT:
        res.warnings.append(f"версия для Telegram {len(short)} знаков: лучше до {TG_SOFT}")
    full_keys = _cite_keys(con, full, quote_language)
    full_arts = {(c, a) for c, a, _ in full_keys}
    for k in sorted(_cite_keys(con, short, quote_language), key=str):
        if k not in full_keys and (k[2] is not None or (k[0], k[1]) not in full_arts):
            res.errors.append(f"ссылка {k[0]} {k[1]}" + (f" ч. {k[2]}" if k[2] else "") + " есть только в версии для Telegram, а в полном ответе нет")
    extra = sorted(numbers(short) - numbers(full, keep_cites=True), key=lambda s: (len(s), s))
    if extra:
        res.errors.append("числа есть только в версии для Telegram, а в полном (проверенном) ответе нет: " + ", ".join(extra[:10]))
    if key_conditions(full) is None:
        res.warnings.append("в полном ответе нет раздела «Главные условия» (шаг 6b): запишите его, код сверит с короткой")
    res.warnings += [f"ВЕРНИТЕ главное условие в короткую: {x}" for x in missing_key_conditions(short, full)]
    res.warnings += [f"по одной статье в полном ответе есть и другие суммы ({x})" for x in lost_sums(short, full)]
    res.warnings += [f"в полном ответе есть условие, которого нет в короткой: {x}" for x in lost_conditions(short, full)]
    return res
