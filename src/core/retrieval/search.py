"""Текстовый поиск по фрагментам (BM25 FTS5) с нормализацией запроса."""
from __future__ import annotations

import math
import os
import re

from ..knowledge import special_norms, topic_norms
from . import semantic
from ..knowledge.normalize import normalize

# Синонимы бытового языка → термины кодекса (уровень A: можно настраивать без подтверждения).
SYNONYMS_RU = {
    # 23.12.2026: приложения к ПКМ № 66
    "уставный фонд": "минимальный размер уставного фонда", "уставной капитал": "минимальный размер уставного фонда",
    "уставный капитал": "минимальный размер уставного фонда", "уставной фонд": "минимальный размер уставного фонда",
    "регистрируют": "сроки регистрации реального времени 30 минут", "адрес фирмы": "изменение местонахождения почтового адреса",
    "длится регистрация": "сроки регистрации реального времени 30 минут", "срок регистрации": "сроки регистрации реального времени 30 минут",
    "мент": "сотрудник органов внутренних дел",
    "полицейск": "органов внутренних дел",
    "гаишник": "органов внутренних дел",
    "дпс": "органов внутренних дел",
    "обыск": "досмотр",
    "провер": "досмотр",
    "осмотр": "досмотр",
    "досмотр": "досмотр",  # раньше давал подстрочный «осмотр»: слово вопроса и есть понятие, вес как у синонима
    "обыскива": "досмотр",
    "свидетел": "понятых",
    "машин": "транспортных средств",
    "автомобил": "транспортных средств",
    "пожаловаться": "обжалованы",
    "жалоб": "обжалованы",
    "ремен": "ремнями безопасности",  # Snowball: «ремень» → «ремен», а в тексте «ремнями» → «ремн»
    "пристег": "ремнями безопасности",
    "не заплат": "уплачен штраф",
    "оплатил штраф": "уплачен",
    "оплатить штраф": "уплачен",
    # 15.12.2026: бытовые слова → термины КоАП, УК, УПК, ПДД
    "пьян": "состоянии опьянения",
    "за рул": "управление транспортным средством",
    "сбил": "нарушение правил безопасности движения",
    "дтп": "дорожно-транспортного происшествия",
    "авари": "дорожно-транспортного происшествия",
    "переш": "пешеходами",
    "парков": "стоянки",
    "отвез": "доставление",
    "в отдел": "доставление",
    "карман": "личный обыск",
    "посадить": "заключение под стражу",
    "под стражей": "заключение под стражу",
    "адвокат": "защитник",
    "молч": "отказаться от дачи показаний",
    # трудовое право (ТК)
    "уволи": "прекращение трудового договора",
    "увольн": "прекращение трудового договора",
    "больничн": "временной нетрудоспособности",
    "испытательн": "предварительного испытания",
    "декрет": "отпуск по беременности и родам",
    "праздник": "праздничные нерабочие дни",
    "удерж": "удержаний из заработной платы",
    "зарплат": "заработной платы",
    "выговор": "дисциплинарного взыскания",
    "наказать": "дисциплинарного взыскания",
    "прогул": "грубое нарушение трудовых обязанностей",
    "сокращ": "изменение численности или штата",
    "передумал": "отозвать заявление",
    "на руки": "экземпляр трудового договора",
    # налоговое право (НК)
    "в квартиру": "жилые помещения против воли проживающих",
    "налог на имущество": "налог на имущество физических лиц уплата равными долями",
    "хранить документ": "обеспечивать сохранность налоговой отчетности и других документов",
    "лишний налог": "излишне удержанная сумма налога возврат",
    "дважды": "повторно к ответственности",
    "оштраф": "финансовые санкции штраф налоговое правонарушение",
    # 16.12.2026: промахи train и dev
    "забыл": "при себе документ на право управления транспортным средством",
    "не по переход": "переход проезжей части в неустановленных местах",
    "неположенн": "правил остановки или стоянки",
    "багажник": "внешний осмотр транспортного средства и грузов",
    "не исполн": "давность исполнения постановления обращено к исполнению",
    "со скольки лет": "ответственности подлежат исполнилось шестнадцать лет",
    "возраст": "ответственности подлежат исполнилось шестнадцать лет",
    "примирен": "освобождение от уголовной ответственности в связи с примирением",
    "подрал": "умышленное легкое телесное повреждение",
    "не использовал": "замена ежегодного трудового отпуска денежной компенсацией",
    "назад": "давность сроки применения взыскания",
    "показать": "иметь при себе следующие документы и предъявлять",
    "предъяв": "иметь при себе следующие документы и предъявлять",
    "уехал": "оставление места дорожно-транспортного происшествия",
    "скрылс": "оставление места дорожно-транспортного происшествия",
    "задел": "дорожно-транспортного происшествия",
    "больше половины": "ограничение размеров удержаний пятидесяти процентов",
    "подать в суд": "сроки обращения в суд",
    "предупредил": "предупредить работника о своем намерении прекратить трудовой договор",
    "государств": "юридической помощи бесплатно за счет государства",
    "когда плат": "уплата налога производится равными долями",
    "сроки плат": "уплата налога производится равными долями",
    # гражданское и семейное (ГК, СК), 16.12.2026
    "развест": "расторжение брака",
    "развод": "расторжение брака",
    "загс": "органах записи актов гражданского состояния",
    "в долг": "договор займа",
    "расписк": "договор займа расписка",
    "взыскать долг": "срок исковой давности",
    "без завещания": "наследование по закону",
    "бракован": "товар ненадлежащего качества",
    "без страховк": "компенсационная выплата",
    "скрылся": "компенсационная выплата",
    "делит": "раздел общего имущества супругов доли",
    "раздел имущ": "раздел общего имущества супругов доли",
    "покупаю дом": "договор продажи недвижимости письменной форме",
    "продаю дом": "договор продажи недвижимости письменной форме",
    "дефект": "товар ненадлежащего качества недостатки",
    "моральн": "компенсация морального вреда",
    "завещал": "завещание обязательная доля",
    "как делится": "раздел общего имущества супругов",
    "делить имущ": "раздел общего имущества супругов",
    # 16.12.2026 (2): промахи train и dev новых эталонов ГК и СК
    "жениться": "брачный возраст",
    "выйти замуж": "брачный возраст",
    "фамили": "выбор супругами фамилии",
    "покупаю дом": "форма договора продажи недвижимости",
    "купить дом": "форма договора продажи недвижимости",
    "продаю дом": "форма договора продажи недвижимости",
    "продать дом": "форма договора продажи недвижимости",
    # 16.12.2026 (3): права потребителей и ОСАГО (train и dev)
    "магазин": "права потребителя товар с недостатками",
    "осаго": "обязательное страхование гражданской ответственности владельцев транспортных средств",
    "страховк": "обязательное страхование гражданской ответственности владельцев транспортных средств",
    "без страховк": "компенсационные выплаты неисполнение обязанности по страхованию",
    # 16.12.2026 (4): перечень товаров, не подлежащих обмену (train и dev)
    "передумал": "товаров надлежащего качества не подлежащих возврату или обмену",
    "не подош": "товаров надлежащего качества не подлежащих возврату или обмену",
    "золот": "изделия из драгоценных металлов",
    "сдать обратно": "обмену и возврату не подлежат",
    "духи": "парфюмерно-косметические товары",
    # 17.12.2026: ДПС и водители (ПКМ № 975), Закон «О дорожном движении», штрафстоянки (train и dev)
    "нагрудн": "мобильной видеокамеры",
    "боди": "мобильной видеокамеры",
    "видеокамер": "мобильной видеокамеры",
    "алкотестер": "освидетельствование при помощи специального прибора алкотестера",
    "без понят": "освидетельствование при участии понятых камеры наблюдения",
    "штрафстоянк": "места стоянки транспортных средств задержанных штрафная площадка",
    "штрафплощадк": "места стоянки транспортных средств задержанных штрафная площадка",
    "эвакуир": "доставления транспортных средств к месту стоянки",
    "эвакуатор": "доставления транспортных средств к месту стоянки",
    "тониров": "светопропускания стекол тауметр",
    "эпилепс": "медицинских противопоказаний к управлению транспортными средствами",
    "противопоказ": "медицинских противопоказаний к управлению транспортными средствами",
    "ничего не нарушил": "основания остановки транспортного средства сотрудником ДПС",
    "без причин": "необоснованная остановка основания остановки",
    "парфюм": "парфюмерно-косметические товары",
    # 22.12.2026: кредиты и долги граждан (ЗРУ-301, ЗРУ-763)
    "запрет на получение кредит": "запрет на заключение кредитной сделки",
    "запрет на кредит": "запрет на заключение кредитной сделки",
    "кредитная истори": "кредитная история кредитный отчет",
    "банкрот": "признание физического лица банкротом",
    "не могу платить кредит": "просрочка возврата кредита неустойка",
    "не могу платить": "неисполнение денежного обязательства просрочка",
    # 23.12.2026: бизнес бытовыми словами (подбор по gold-0232…0243, split dev)
    "партнер": "участник общества",
    "совладел": "участник общества",
    "выгнать": "требовать в судебном порядке исключения участника",
    "уйти из бизнес": "выход участника из общества действительная стоимость доли",
    "выйти из бизнес": "выход участника из общества действительная стоимость доли",
    "из бизнеса": "выход участника из общества действительная стоимость доли",
    "долги фирм": "ответственность участников по обязательствам общества",
    "за ее долги": "отвечает по своим обязательствам участники не несут ответственности",
    "открыли фирм": "участники общества",
    "фирма прогор": "ответственность участников по обязательствам общества",
    "кружок": "дополнительная образовательная деятельность",
    "курсы": "дополнительная образовательная деятельность",
    "учебный центр": "негосударственные образовательные услуги",
    "кафе": "предприятия общественного питания",
    "молчат": "в течение срока рассмотрения не выдает уведомление об отказе",
    "не отвечают": "в течение срока рассмотрения не выдает уведомление об отказе",
    "базу клиент": "коммерческая тайна разглашение",
    "база клиент": "коммерческая тайна разглашение",
    "унес": "разглашение использование без согласия",
    "покупатель-фирм": "покупатель заказчик",
    "какую пеню": "уплачивает пеню за каждый день просрочки",
}

# То же для узбекского (ключ и фраза в любой графике; сравнение после normalize).
SYNONYMS_UZ = {
    "ytt ochish": "якка тартибдаги тадбиркор давлат рўйхатидан ўтказишнинг белгиланган муддатлари",
    "mchj ochish": "тадбиркорлик субъектларини давлат рўйхатидан ўтказишнинг белгиланган муддатлари",
    "mashina": "transport vositasi",
    "машина": "transport vositasi",
    "hayda": "transport vositasini boshqarish",
    "ҳайда": "transport vositasini boshqarish",
    "inspektor": "ichki ishlar organlari xodimi",
    "militsiya": "ichki ishlar organlari xodimi",
    "милиция": "ichki ishlar organlari xodimi",
    "mast": "mastlik holatida",
    "маст": "mastlik holatida",
    "ushlab": "ushlab turish",
    "advokat": "himoyachi",
    "адвокат": "himoyachi",
    "qamoq": "qamoqqa olish",
    "ishdan ket": "mehnat shartnomasini bekor qilish",
    "ishdan bo'shat": "mehnat shartnomasini bekor qilish",
    "ишдан бўшат": "mehnat shartnomasini bekor qilish",
    "tunda": "tungi vaqtdagi mehnat",
    "ҳафтасига": "ish vaqtining normal davomiyligi",
    "haftasiga": "ish vaqtining normal davomiyligi",
    "dekret": "homiladorlik va tug'ish ta'tili",
    "oylik": "ish haqi",
    # солиқ ҳуқуқи (НК)
    "uyimga": "turar-joy binolari xohishiga qarshi",
    "уйимга": "turar-joy binolari xohishiga qarshi",
    "mol-mulk solig": "jismoniy shaxslarning mol-mulk solig'i teng ulushlarda to'lash",
    "мол-мулк солиғ": "jismoniy shaxslarning mol-mulk solig'i teng ulushlarda to'lash",
    "ortiqcha": "ortiqcha ushlangan soliq summasi qaytarilishi",
    # 16.12.2026: промахи train и dev
    "guvohnoma": "transport vositasini boshqarish huquqini beruvchi hujjat",
    "unut": "yonida hujjat",
    "tanishtir": "fuqaroga murojaat etganida",
    "ehtiyot chora": "ehtiyot choralarining turlari",
    "yoshdan": "yoshga to'lgan javobgarlikka tortiladilar",
    "tekshiruvchi": "soliq tekshiruvini o'tkazuvchi mansabdor shaxslarning kirishi",
    "qachon to'la": "to'lash teng ulushlarda 15 aprelga va 15 oktyabrga qadar",
    # 17.12.2026: ДПС (ЙПХ) и штрафстоянки
    "kamera": "мобиль видеокамера",
    "jarima maydon": "транспорт воситаларини тўхташ жойига жарима майдончаси",
    "evakuator": "транспорт воситаларини тўхташ жойига олиб келиш",
    # 16.12.2026 (2): ГК и СК
    "ishonchnoma": "ishonchnomaning muddati",
    "ишончнома": "ishonchnomaning muddati",
    "ota-onasini boq": "ota-onasiga ta'minot berish majburiyati",
    "ота-онасини боқ": "ota-onasiga ta'minot berish majburiyati",
    # 23.12.2026: бизнес (gold-0241…0243, split dev)
    "firmamni yop": "tijorat tashkilotini ixtiyoriy tugatish", "firmani yop": "tijorat tashkilotini ixtiyoriy tugatish",
    "yattni yop": "yakka tartibdagi tadbirkor faoliyatini to'xtatish",
    "firmadagi ulush": "ustav fondidagi ulush jamiyat ishtirokchisi",
    "фирмадаги улуш": "ustav fondidagi ulush jamiyat ishtirokchisi",
    "hamkorim": "jamiyat ishtirokchisi",
    "ҳамкорим": "jamiyat ishtirokchisi",
    "begonaga": "uchinchi shaxslarga imtiyozli huquq",
    "бегонага": "uchinchi shaxslarga imtiyozli huquq",
    "oshxona": "umumiy ovqatlanish korxonalari",
    "ошхона": "umumiy ovqatlanish korxonalari",
    "kafe": "umumiy ovqatlanish korxonalari",
    "кафе": "umumiy ovqatlanish korxonalari",
    "restoran": "umumiy ovqatlanish korxonalari",
    "ресторан": "umumiy ovqatlanish korxonalari",
}


# Особых статей КоАП в начале выдачи (knowledge/reference/special_norms.yaml), не больше
MAX_SPECIAL = 2
TITLE_BONUS = 0.3
TITLE_POOL = 0
# Вес синоним-фразы (как одного понятия) относительно слова вопроса.
SYN_WEIGHT = 1.5
# Общие и процессуальные акты (Конституция, ГПК, ЭПК) написаны общими словами и всплывают почти на любой вопрос;
# без судебных слов в запросе их вес понижается. Подобрано по train и dev.
SECONDARY_CODES = {"KONST", "GPK", "EPK", "BUX", "NSBU21", "NSBU5", "NSBU4"}
SECONDARY_WEIGHT = 0.6
# ГК и СК огромны и написаны общими словами: без гражданских или семейных слов в вопросе их вес понижается.
CIVIL_CODES = {"GRK", "SK", "TORG", "TORG2", "TORG3"}
CIVIL_WEIGHT = 0.3
CIVIL_RE = re.compile(r"долг|займ|кредит|банк|ломбард|kredit|кредит|bank|занял|одолжил|расписк|договор|аренд|залог|задаток|наследств|наследни|завещан|развод|"
                      r"алимент|брак|супруг|муж|жена|опек|усынов|купл|продаж|покупк|неустойк|убытк|ущерб|возмещ|"
                      r"собственност|имуществ|дарени|подар|гаранти|возврат товар|моральн|бракован|дефект|завещ|qarz|ijara|nikoh|ajrash|meros|vasiyat|"
                      r"потребител|магазин|do.?kon|дўкон|страхов|осаго|iste.?molchi|истеъмолчи|sug.?urta|суғурта|жени|замуж|фамили|доверенност|ishonchnoma|ишончнома|ota-ona|ота-она|"
                      r"aliment|қарз|ижара|никоҳ|ажраш|мерос|васият|алимент|oila|оила|er-xotin|эр-хотин", re.I)
# Положение о штрафстоянках (ПКМ № 149): в заголовке каждого пункта «места стоянки», поэтому без слов
# об эвакуации и задержании машины оно вытесняло КоАП ст. 128^6 («правила остановки или стоянки»).
STOY_CODES = {"STOY"}
STOY_WEIGHT = 0.5
STOY_RE = re.compile(r"штраф\w*\s*(?:стоянк|площадк)|штрафстоянк|штрафплощадк|эваку|задерж|забрал|увез|увёз|"
                     r"jarima\s*maydon|evakuator|жарима\s*майдон|эвакуатор|ushla|ушла", re.I)
# Узкие акты (22.12.2026): госпошлина, штрафные баллы, гарантии прав ребёнка. Их общие слова («суд»,
# «водитель», «ребёнок») вытесняли основную норму, поэтому без своих слов в вопросе вес ниже.
# несчастный случай на работе: ПКМ № 505, прил. 1 (расследование) и 2 (возмещение вреда)
WORK_ACCIDENT_RE = re.compile(r"несчастн\w* случа|производственн\w* травм|травм\w*[^.?!]{0,40}(?:(?:на|во время) работ|производств|стройк|цех|завод)|(?:на|во время) (?:работ|производств|стройк|смен)\w*[^.?!]{0,60}(?:травм|упал|слома(?:л|ла|ли)? (?:себе )?(?:рук|ног|пал|реб|позв|спин|ключиц|шею)|порез|обжег|обжёг|покалеч|ударил\w* током)|(?:упал|слома(?:л|ла|ли)? (?:себе )?(?:рук|ног|пал|реб|позв|спин|ключиц|шею)|порез|обжег|обжёг|покалеч)\w*[^.?!]{0,30}(?:на|во время) (?:работ|производств|стройк|смен)|акт\w* н-?1|трудов\w* увечь|профзаболеван|профессиональн\w* заболеван|baxtsiz hodisa|бахтсиз ҳодиса|(?:ishda|qurilishda|sexda|zavodda|ишда|қурилишда|цехда)[^.?!]{0,60}(?:yiqil|sindir|jarohat|shikast|йиқил|синдир|жароҳат|шикаст)|mehnatda mayib|меҳнатда майиб|kasb kasalli|касб касалли", re.I)
# страхование ответственности работодателя: ЗРУ-210 и Правила ПКМ № 177; не ОСАГО
WORK_INSURANCE_RE = re.compile(r"(?:страхов\w*|застрахов\w*|полис)[^.?!]{0,60}(?:работник|сотрудник|работодател|персонал|рабочих)|(?:работник|сотрудник|работодател|персонал|рабочих)[^.?!]{0,60}(?:страхов|застрахов|полис)|аннуитет|(?:ish beruvchi|xodim|ishchi)[^.?!]{0,60}(?:sug.?urta)|sug.?urta[^.?!]{0,60}(?:ish beruvchi|xodim|ishchi)|(?:иш берувчи|ходим|ишчи)[^.?!]{0,60}суғурта|суғурта[^.?!]{0,60}(?:иш берувчи|ходим|ишчи)", re.I)
# лицензии: Единое положение ПКМ № 80 с паспортами; такси, автобусы и международные грузы отдельно, ПКМ № 636
LICENSE_RE = re.compile(r"лиценз|litsenzi", re.I)
CARRIER_RE = re.compile(r"(?:лиценз|разрешен|самозанят|litsenzi)[^.?!]{0,60}(?:такси|таксист|перевоз|автобус|маршрутк|грузоперевоз|taksi|tashish|ташиш)|(?:такси|таксист|перевоз|автобус|маршрутк|taksi|tashish|ташиш)[^.?!]{0,60}(?:лиценз|разрешен|самозанят|litsenzi)|лицензионн\w* карточк|litsenziya varaqa|лицензия варақа", re.I)
# регистрация и закрытие бизнеса: ПКМ № 66 и ПКМ № 704 (второй только на узбекском)
_BIZ = r"(?:фирм|компани|\bооо\b|\bип\b|предпринимател|предприяти|бизнес|юрлиц|юридическ\w* лиц)"
_BIZ_UZ = r"(?:firma|kompaniya|mchj|\byatt\b|tadbirkor|biznes|korxona|фирма|компания|мчж|\bятт\b|тадбиркор|бизнес|корхона)"
BIZ_REG_RE = re.compile(rf"(?:откры|регистр|перерегистр|оформ|созда)\w*[^.?!]{{0,40}}{_BIZ}|{_BIZ}\w*[^.?!]{{0,40}}(?:откры|зарегистр|регистр|перерегистр)|(?:приостанов|сменить|смена|поменять)\w*[^.?!]{{0,40}}(?:\bип\b|директор|юридическ\w* адрес|учредител)|{_BIZ_UZ}[^.?!]{{0,40}}(?:och(?:ish|moq|sam|di)|ro.?yxat|оч(?:иш|моқ|сам|ди)|рўйхат)", re.I)
# приложения к ПКМ № 66 (23.12.2026): уставный фонд, срок сообщить об изменениях, выписка из реестра
BIZ_REG_RE = re.compile(BIZ_REG_RE.pattern + rf"|уставн\w* (?:фонд|капитал)|(?:смен|измен|поменя|переех|перееха)\w*[^.?!]{{0,30}}(?:адрес|назван|учредител|директор)\w*[^.?!]{{0,20}}{_BIZ}|{_BIZ}\w*[^.?!]{{0,40}}(?:сменил|изменил|поменял|переехал)|(?:выписк|сведени)\w*[^.?!]{{0,40}}(?:реестр\w* )?{_BIZ}|ustav (?:fond|kapital)|устав (?:фонд|капитал)|{_BIZ_UZ}[^.?!]{{0,40}}(?:manzil|манзил|ko.?chirma|кўчирма)", re.I)
BIZ_CLOSE_RE = re.compile(rf"(?:закры|ликвидир|ликвидац|прекрат)\w*[^.?!]{{0,40}}{_BIZ}|{_BIZ}\w*[^.?!]{{0,40}}(?:закры|ликвидир|ликвидац)|{_BIZ_UZ}[^.?!]{{0,40}}(?:yopi|yopmoq|tugati|ёпи|ёпмоқ|тугати)", re.I)
# насилие в семье, преследование, охранный ордер (25.12.2026): ЗРУ-561, ЗРУ-996, ПКМ № 3 (порядок выдачи, только uz)
ORDER_RE = re.compile(r"охранн\w* ордер|himoya\s*order|ҳимоя\s*ордер", re.I)
_KIN = r"(?:муж|супруг|сожител|свекр|свекор|зять|отчим|жених|парень|парня|сын|брат|отец|\bэр[иимдн]|\ber(?:i|im|imning|ining)\b|qaynona|қайнона|qaynota|қайнота)"
_HIT = r"(?:бь[её]т|бил[аи]?\b|избил|избива|побил|побо|удар|колот|душит|душил|угрожа|\bur(?:di|adi|ib|yapti)|kaltakla|ур(?:ди|ади|иб|япти)\b|калтакла|do.?ppos|дўппос)"
VIOLENCE_RE = re.compile(rf"{ORDER_RE.pattern}|(?:домашн|семейн|бытов)\w* насили|насили\w* в (?:семье|доме)|насили\w* над (?:жен|дет|реб)|притеснен|домогательств|домога[лею]|преследует|zo.?ravon|зўравон|tazyiq|тазйиқ|{_KIN}\w*[^.?!]{{0,40}}{_HIT}|{_HIT}\w*[^.?!]{{0,30}}{_KIN}", re.I)
_CHILD = r"(?:реб[её]н|дет(?:ей|и|ям)\b|детск|сына|дочь|дочк|школьни|подрост|несовершеннолет|bola|бола|farzand|фарзанд|o.?quvchi|ўқувчи)"
CHILD_VIOLENCE_RE = re.compile(rf"{_CHILD}\w*[^.?!]{{0,60}}(?:{_HIT}|насили|zo.?ravon|зўравон)|(?:{_HIT}|насили|zo.?ravon|зўравон)\w*[^.?!]{{0,60}}{_CHILD}", re.I)
HARASS_RE = re.compile(r"домогательств|домога[лею]|пристает|пристаёт|shilqim|шилқим", re.I)
FAMILY_HIT_RE = re.compile(rf"(?:домашн|семейн|бытов)\w* насили|насили\w* в (?:семье|доме)|{_KIN}\w*[^.?!]{{0,40}}{_HIT}|{_HIT}\w*[^.?!]{{0,30}}{_KIN}", re.I)
# Бытовые слова («муж бьёт») с текстом норм не совпадают: главные нормы ставим в начало выдачи сами
NOT_VIOLENCE_RE = re.compile(r"\bток(?:ом|а)?\b|машин|автомоб|дтп|mashina|машина|\btok\b", re.I)  # удар током, наезд
TEACHER_HIT_RE = re.compile(rf"(?:учител|педагог|воспитател|тренер|o.?qituvchi|ўқитувчи|tarbiyachi|тарбиячи|ustoz|устоз)\w*[^.?!]{{0,60}}(?:{_HIT}|насили|за ухо)|(?:{_HIT}|насили)\w*[^.?!]{{0,40}}(?:учител|педагог|воспитател|o.?qituvchi|ўқитувчи|tarbiyachi|тарбиячи)", re.I)
VIOLENCE_PINS = (
    (TEACHER_HIT_RE, (("KoAP", "47", 3), ("TK", "161", 8))),
    (CHILD_VIOLENCE_RE, (("DETNAS", "27", 15), ("DETNAS", "32", 6))),
    (FAMILY_HIT_RE, (("ZHEN", "23", 4), ("KoAP", "59^2", 3), ("UK", "126^1", 3))),
    (HARASS_RE, (("KoAP", "41^1", 1),)),
)
FLIGHT_RE = re.compile(r"авиа|самол[её]т|аэропорт|багаж|\bрейс|samolyot|самолёт|aviachipta|авиачипта|aeroport|аэропорт|parvoz|парвоз|bagaj", re.I)
TAX_CHECK_RE = re.compile(r"контрольн\w* закуп|тайн\w* покупател|налогов\w*[^.?!]{0,40}(?:провер|закупк|рейд)|(?:провер|рейд)\w*[^.?!]{0,30}налогов|хронометраж|nazorat xarid|назорат харид|soliq[^.?!]{0,40}tekshir|солиқ[^.?!]{0,40}текшир|sayyor|сайёр|xronometraj", re.I)
RENT_OUT_RE = re.compile(r"(?:договор|уч[её]т|зарегистр|налог)[\s\S]*(?:аренд|\bнайм|\bсда(?:ю|ва|[её]м|ть|ч))|(?:аренд|\bнайм|\bсда(?:ю|ва|[её]м|ть|ч))\w*[\s\S]*(?:налог|уч[её]т|зарегистр|договор)|ijara\w*[\s\S]*(?:soliq|shartnoma|hisobga)|ижара\w*[\s\S]*(?:солиқ|шартнома|ҳисобга)|(?:soliq|shartnoma)\w*[\s\S]*ijara|(?:солиқ|шартнома)\w*[\s\S]*ижара", re.I)
SEIZE_RE = re.compile(r"пристав|\bбпи\b|исполнител|опис\w* имуществ|опиш\w*|арест\w* имуществ|взыскани|ijrochi|ижрочи|\bmib\b|\bмиб\b|xatla|хатла|undiruv|ундирув", re.I)
NARROW_ACTS = {
    # закон о занятости и ПП-4742 (28.12.2026): регистрация самозанятых, статус безработного
    "BAND": re.compile(r"самозанят|безработ|бирж\w* труда|центр\w* занятости|фриланс|o.?zini o.?zi band|ўзини ўзи банд|ishsiz|ишсиз|bandlik|бандлик", re.I),
    "SAMZ": re.compile(r"самозанят|фриланс|o.?zini o.?zi band|ўзини ўзи банд", re.I),
    "NTEK": TAX_CHECK_RE, "ARIJ": RENT_OUT_RE, "NEVZ": SEIZE_RE,
    "VOZD": FLIGHT_RE, "AVIAP": FLIGHT_RE,
    "PLAT": re.compile(r"банковск\w* карт|\bкарт[аыуе]\b|\bкартой|с карт|плат[её]жн\w* (?:систем|терминал|организац)|электронн\w* (?:деньг|кошел)|несанкционир|bank karta|банк карта|\bkarta(?:m|si|dan|ga)?\b|to.?lov tizim|тўлов тизим|elektron pul|электрон пул", re.I),
    "ZDOR": re.compile(r"врач|больниц|поликлиник|клиник|медицин|пациент|лечен|вылечи|операци[яию] (?:на|по)|стоматолог|истори\w* болезн|shifokor|шифокор|kasalxona|касалхона|klinika|tibbiy|тиббий|davola|давола|bemor|бемор", re.I),
    "ECOM": re.compile(r"интернет|онлайн|маркетплейс|инстаграм|телеграм|электронн\w* (?:коммерц|торгов)|internet|onlayn|marketpleys|instagram|telegram|elektron (?:savdo|tijorat)|электрон (?:савдо|тижорат)", re.I),
    "ELEK": re.compile(r"электр|\bсвет\w*|elektr|\bsvet|\btok\b|\bток\b", re.I),
    "GAZP": re.compile(r"\bгаз(?:а|у|ом|ов\w*|осн\w*|ик\w*)?\b|природн\w* газ|\bgaz", re.I),
    "PES": re.compile(r"собак|собач|\bп[её]с\b|щен\w+|кошк|\bкот[аы]?\b|kuchuk|кучук|\bit(?:i|ni|lar)?\b|\bити\b|mushuk|мушук", re.I),
    "ZHEN": VIOLENCE_RE,
    "ORDER": VIOLENCE_RE,
    "DETNAS": CHILD_VIOLENCE_RE,
    "GOSP": re.compile(r"пошлин|госпошлин|davlat\s*boj|давлат\s*бож|boj|бож", re.I),
    "BALL": re.compile(r"балл|ball|балл", re.I),
    "NPL": re.compile(r"банкрот|неплат[её]жеспособ|не могу платить|не (?:могу|в состоянии) (?:вернуть|погасить)|долг\w* (?:больше|не)|bankrot|to.?lovga qobiliyatsiz|тўловга қобилиятсиз", re.I),
    "KRED": re.compile(r"кредитн\w* (?:истори|информац|бюро|отч)|kredit tarix|кредит тарих|запрет\w* на (?:получени\w* |оформлени\w* )?кредит|самозапрет|o.?z-o.?ziga taqiq|ўз-ўзига тақиқ", re.I),
    "BTAYNA": re.compile(r"банковск\w* тайн|bank siri|банк сири|(?:банк|bank|кредит|займ|микро|qarz|қарз)[\s\S]*(?:родным|родн[юи]|друзьям|третьим лиц|посторонн|сведени|разгла|qarindosh|қариндош|tanish|таниш|oshkor|ошкор)", re.I),
    "BPOT": re.compile(r"банк|bank|коллект", re.I),
    "BNORM": re.compile(r"кредит|микроза|kredit|mikroqarz|микроқарз|долгов\w* нагруз|qarz yuki|қарз юки", re.I),
    "MPLAT": re.compile(r"микро|ломбард|mikro|lombard|долгов\w* нагруз|qarz yuki|қарз юки|займ", re.I),
    "BANK": re.compile(r"банк|bank|вклад|депозит|omonat|омонат", re.I),
    "MFO": re.compile(r"микро|ломбард|микрозайм|микрокредит|mikro|lombard|ломбард", re.I),
    "ZHK": re.compile(r"жил|перепланир|переустрой|несущ|подъезд|xonadon|хонадон|uy-joy|уй-жой|ko.?p qavatli|кўп қаватли", re.I),
    "ZEMK": re.compile(r"земел|участ|дач|огород|межа|забор|yer\b|ер\b|er uchast|tomorqa|томорқа|dala hovli|дала ҳовли", re.I),
    "ISP": re.compile(r"исполнит|пристав|бюро принуд|взыскан|арест\w* (?:имущ|счет|счёт|карт)|ijro|ижро|undir|ундир|mib|миб", re.I),
    "MKD": re.compile(r"тсж|товарищ\w* собственник|управляющ\w* (?:компан|организац)|многоквартир|общ\w* собрани\w* собственник|капремонт|капитальн\w* ремонт|крыш|подъезд|xususiy uy-joy|ширкат|shirkat|ko.?p kvartirali|кўп квартирали", re.I),
    "PROP": re.compile(r"прописк|прописа|выписа|регистрац\w* (?:по )?месту|сн\w*т\w* (?:с )?регистрац|ro.?yxatdan|рўйхатдан|propiska|прописка", re.I),
    "MKDR": re.compile(r"перепланир|переустро|несущ|подвал|крыш|чердак|балкон|rejalashtir|режалаштир|qayta qurish|қайта қуриш|erto.?la|ертўла|tom\b|том\b", re.I),
    "PODV": re.compile(r"подвал|ertula|erto.?la|ертўла", re.I),
    "SHNK": re.compile(r"над кухн|над жил|мокр\w* зон|санузел|ванн\w* над|туалет над|высот\w* потолк|инсоляц|шумоизоляц|hojatxona|ҳожатхона|hammom|ҳаммом|oshxona ust|ошхона уст", re.I),
    "OBRZ": re.compile(r"школ|образовани|учебн\w* заведен|детск\w* сад|maktab|мактаб|ta.?lim|таълим", re.I),
    "KOMU1": re.compile(r"отоплен|теплоснаб|иссиқлик|issiqlik", re.I),
    "KOMU2": re.compile(r"водоснаб|водоотвед|канализац|счётчик воды|счетчик воды|suv ta.?minot|сув таъминот", re.I),
    "PROFL": re.compile(r"профилакт|на уч[её]т\w* в (?:милиц|полиц|ОВД)|profilakti|профилактик", re.I),
    "PDN": re.compile(r"персональн\w* данн|видеонаблюд|shaxsga doir|шахсга доир", re.I),
    "GRADK": re.compile(r"стро(?:ю|ит|ил|ен|йк|ительст)|градостро|разрешени\w* на строит|qurilish|қурилиш|shaharsozlik|шаҳарсозлик", re.I),
    "ZALR": re.compile(r"залог|garov|гаров", re.I),
    "PROF": re.compile(r"несовершеннолет|подрост|комисси\w* по (?:вопросам|делам) (?:детей|несовершеннолет)|voyaga yetmagan|вояга етмаган", re.I),
    "SBOR": re.compile(r"исполнительск\w* сбор|(?:сбор|процент)\w* (?:мжб|миб|пристав|исполнител|бюро)|(?:мжб|миб|пристав|исполнител)\w*[^.?!]{0,40}\bсбор|ijro yig.?im|ижро йиғим|yig.?im\w* (?:qancha|necha)|(?:mib|ijrochi)\w*[^.?!]{0,40}(?:yig.?im|foiz)|(?:миб|ижрочи)\w*[^.?!]{0,40}(?:йиғим|фоиз)", re.I),
    "DOLS": re.compile(r"долев|новостро|застройщ|дольщик|qurilish ulush|ulushli|quruvchi|yangi uy|котлован", re.I),
    "PENSP": re.compile(r"пенси|стаж|pensiya|пенсия|ish staj|иш стаж", re.I),
    "STOYT": re.compile(r"штрафстоянк|штрафн\w* (?:стоянк|площадк)|эвакуат|jarima maydon|жарима майдон|evakuator|эвакуатор", re.I),
    "SHKOLA": re.compile(r"школ|первый класс|1 класс|в 1-й класс|maktab|мактаб|birinchi sinf|1-sinf", re.I),
    "OOO": re.compile(r"\bооо\b|обществ\w* с ограниченн|учредител|участник\w* обществ|уставн\w* (?:капитал|фонд)|дол\w* в (?:обществ|фирм|компани|бизнес)|партн[её]р|совладел|соучредител|(?:мо[яю]|наш[ау]|открыть|открыли|долг\w*) (?:сво[юя] )?фирм|из бизнеса|firma\w* ulush|фирма\w* улуш|\bmchj\b|\bмчж\b|ta'sischi|таъсисчи|ustav (?:fondi|kapitali)", re.I),
    "LIC": re.compile(r"лиценз|уведомительн|разрешительн\w* (?:документ|процедур)|нужно ли разрешение|без разрешения (?:работать|торговать)|(?:хочу|хотим|чтобы|планирую) открыть|открыть (?:кафе|ресторан|магазин|салон|клиник|аптек|кружок|курсы|центр)|ochmoqchi|очмоқчи|litsenzi|лицензия", re.I),
    "REKL": re.compile(r"реклам|reklama|блогер|bloger", re.I),
    "KONK": re.compile(r"конкурен|монопол|картел|сговор|raqobat|рақобат|monopol", re.I),
    "TAYNA": re.compile(r"коммерческ\w* тайн|конфиденциальн|неразглашен|\bnda\b|секрет\w* (?:фирм|производств|компани)|баз\w* клиент|tijorat sir|тижорат сир", re.I),
    "ECP": re.compile(r"\bэцп\b|(?:электронн|цифров)\w* (?:цифров\w* )?подпис|\beri\b|elektron (?:raqamli )?imzo|электрон (?:рақамли )?имзо", re.I),
    "DOGB": re.compile(r"хозяйствующ|хозяйственн\w* договор|договор\w* между (?:фирм|компани|организаци|юрлиц)|поставщик|контрагент|покупатель-фирм|фирм\w* не (?:плат|постав)|xo'jalik shartnoma|хўжалик шартнома", re.I),
    "NSCH": WORK_ACCIDENT_RE,
    "NSCH2": WORK_ACCIDENT_RE,
    "SOTR": WORK_INSURANCE_RE,
    "SOTRP": WORK_INSURANCE_RE,
    "REGB": BIZ_REG_RE,
    "LIKV": BIZ_CLOSE_RE,
    "ENST": re.compile(r"\bенст\b|единая национальная система труда|(?:зарегистр|регистр)\w* (?:\w+ )?трудов\w* договор|электронн\w* трудов|трудов\w* книжк|yagona milliy mehnat|ягона миллий меҳнат|mehnat daftarcha|меҳнат дафтарча", re.I),
    "LICP": LICENSE_RE,
    "LICT": CARRIER_RE,
    "RAZR": re.compile(r"тасдиқнома|рухсатнома|tasdiqnoma|ruxsatnoma|разрешительн\w* документ", re.I),
    "PKRED": re.compile(r"потребительск\w* кредит|рассрочк|кредит на (?:покупку|товар)|iste'mol krediti|истеъмол кредити|muddatli to'lov", re.I),
    "PERV": re.compile(r"такси|таксист|автобус|маршрутк|проезд|перевозчик|taksi|avtobus", re.I),
    "VYEZD": re.compile(r"загранпаспорт|выезд\w* за (?:границ|рубеж)|за границу|chet elga|чет элга|xorijga|хорижга|biometrik pasport", re.I),
    "PENS": re.compile(r"пенси|стаж|pensiya|пенсия|ish staj|иш стаж", re.I),
    "NOTAR": re.compile(r"нотари|notarius|нотариус|завещани|доверенност|ishonchnoma|ишончнома|vasiyatnoma|васиятнома", re.I),
    "ALKO": re.compile(r"алког|опьянен|пьян|алкотест|освидетельств|mast|маст|alkogol|алкогол", re.I),
    "AVTO": re.compile(r"регистрац\w* (?:авто|машин|транспорт)|перерегистр|техпаспорт|госномер|номерн\w* знак|продал машин|снять с учёта|ro'yxatdan o'tkaz|рўйхатдан ўтказ|davlat raqam", re.I),
    "VSLU": re.compile(r"призыв|армия|армию|армии|военн\w* служб|военкомат|harbiy|ҳарбий|chaqiruv|чақирув", re.I),
    "VOIN": re.compile(r"призыв|армия|армию|армии|воинск|военн\w* служб|отсрочк\w* от|военкомат|harbiy|ҳарбий|muddatli|муддатли|chaqiruv|чақирув", re.I),
    "OPEK": re.compile(r"опек|попечител|vasiy|васий|homiy|ҳомий", re.I),
    "OHR": re.compile(r"охран(?!н\w* ордер)|охранник|секьюрити|qo.?riqla|қўриқла|qo.?riqchi|қўриқчи", re.I),
    "POZH": re.compile(r"пожар|огнетуш|возгоран|yong.?in|ёнғин", re.I),
    "ZPRD": re.compile(r"реб[её]н|дет[еяи]|несовершеннолет|подрост|bola|бола|voyaga|вояга|o.?smir|ўсмир", re.I),
}
NARROW_WEIGHT = 0.5
NARROW_WEIGHT_OF = {"NPL": 0.3}  # закон о неплатёжеспособности: 1 700 частей о долгах, вытеснял ГК о давности
NARROW_POOL_CODES = ("SBOR", "DOLS", "BAND", "SAMZ", "NTEK", "ARIJ", "NEVZ", "VOZD", "AVIAP", "PLAT", "ZDOR", "ECOM", "ELEK", "GAZP", "PES", "BTAYNA", "BPOT", "BNORM", "MPLAT", "ZHEN", "ORDER", "DETNAS", "OOO", "LIC", "REKL", "KONK", "TAYNA", "ECP", "DOGB", "ENST", "NSCH", "NSCH2", "SOTR", "SOTRP", "REGB", "LIKV", "LICP", "LICT", "RAZR", "PENSP", "SHKOLA", "PKRED", "PERV", "VYEZD", "PENS", "NOTAR", "AVTO", "VSLU", "VOIN", "OBRZ", "KOMU1", "KOMU2", "PROFL", "PDN", "GRADK", "ZALR", "PROF", "OPEK", "PROP", "MKD", "MKDR", "PODV", "SHNK", "OHR", "POZH")
NARROW_POOL = 10
NARROW_BOOST = 2.0  # вопрос прямо про пошлину или баллы: свой акт выше процессуальных кодексов
COURT_RE = re.compile(r"суд|иск|конституц|апелляц|кассац|sud|da.?vo|даъво|konstitutsiya|конституция", re.I)

STOP_UZ = set("""men meni menga mening sen siz u biz ular bu shu va bilan uchun ham yana lekin agar mi qancha qanday
nima nega qachon qayerda bo'ladi bo'lsa kerak mumkin edi emas bor yo'q ichida qildim qilsam qilish""".split())

STOP_RU = set("и в во на с со по к ко у о об от до за из для без не ни ли же бы то это как что меня мне мой моя моё мои он она они его её их ему ей им вы вас вам я мы нас нам только можно нужно надо хочет хотят есть был была было были ещё уже очень просто тоже так там тут здесь глазами".split())


def synonym_phrases(q: str, language: str) -> list[str]:
    if language.startswith("uz"):
        nq = " " + normalize(q, "uz")
        return list(dict.fromkeys(v for k, v in SYNONYMS_UZ.items() if " " + normalize(k, "uz") in nq))
    if language != "ru":
        return []
    low = q.lower().replace("ё", "е")
    # ключ ищется с начала слова: иначе «мент» срабатывает в «алименты», «документ», «момент»
    return [v for k, v in SYNONYMS_RU.items() if re.search(r"(?<!\w)" + re.escape(k), low)]


def expand_query(q: str, language: str) -> str:
    return " ".join([q, *synonym_phrases(q, language)])


# Акты только на узбекском (перечень самозанятых ПФ-50): на русский вопрос с ключевым словом ищем ещё и в них
# по узбекскому переводу слов вопроса и ставим лучшее совпадение в начало выдачи (17.12.2026, подбор по train и dev).
UZ_ONLY_TRIGGERS = {"NTEK": TAX_CHECK_RE, "ARIJ": RENT_OUT_RE,
                    "SELF": re.compile(r"самозанят", re.I),
                    # разрешение на работу иностранцу: ПКМ № 86, прил. 20 (23.12.2026)
                    "RAZR": re.compile(r"иностран\w* (?:работник|рабоч|сотрудник|специалист|граждан|повар)|работник\w*[- ]иностран|нанять иностран", re.I),
                    # ПКМ № 505 от 22.09.2026: русского текста на lex.uz нет
                    "NSCH": WORK_ACCIDENT_RE, "NSCH2": WORK_ACCIDENT_RE,
                    "LICP": LICENSE_RE, "LICT": CARRIER_RE,
                    "ORDER": ORDER_RE, "AVIAP": FLIGHT_RE,
                    "MPLAT": re.compile(r"долгов\w* нагруз", re.I), "BNORM": re.compile(r"долгов\w* нагруз", re.I),
                    "LIKV": BIZ_CLOSE_RE}  # ПКМ № 704: русского текста нет
UZ_ONLY_BASE = {"NTEK": "sayyor soliq tekshiruvi nazorat xaridi bayonnoma", "ARIJ": "ko'chmas mulk ijara shartnomasi soliq organida hisobga qo'yish",
                "AVIAP": "yo'lovchi tashuvchi parvoz", "MPLAT": "nobank kredit tashkiloti qarz yuki ko'rsatkichi 50 foizdan oshmasligi kerak", "BNORM": "qarz yuki ko'rsatkichi 50 foizdan oshmasligi lozim",
                "ORDER": "himoya orderini berish uchun asos murojaat profilaktika inspektori", "LICT": "yo'lovchilarni tashish faoliyati litsenziya varaqalari", "NSCH": "baxtsiz hodisa tekshirish dalolatnoma ish beruvchi", "NSCH2": "sog'lig'iga yetkazilgan ziyon o'rnini qoplash",
                "LIKV": "ixtiyoriy tugatish to'g'risida qaror ro'yxatdan o'tkazuvchi organ"}
# Слова русского вопроса → название паспорта лицензии (ПКМ № 80). Без вида деятельности паспорт не ищем.
LICENSE_UZ = {
    "аптек": "dori vositalari va tibbiy buyumlarni chakana realizatsiya qilish", "лекарств": "farmatsevtika faoliyati dori vositalari",
    "фармацевт": "farmatsevtika faoliyati", "клиник": "tibbiy faoliyat", "медицин": "tibbiy faoliyat", "стоматолог": "tibbiy faoliyat",
    "врач": "tibbiy faoliyat", "школ": "nodavlat ta'lim xizmatlari", "детск": "nodavlat ta'lim xizmatlari maktabgacha",
    "садик": "nodavlat ta'lim xizmatlari maktabgacha", "университет": "nodavlat ta'lim xizmatlari oliy", "образоват": "nodavlat ta'lim xizmatlari",
    "туризм": "turizm faoliyati", "турист": "turizm faoliyati", "турфирм": "turizm faoliyati", "турагент": "turizm faoliyati",
    "алкогол": "alkogol mahsulotlarining ulgurji savdosi", "ветеринар": "veterinariya faoliyati", "концерт": "konsert-tomosha faoliyati",
    "удобрен": "mineral o'g'itlar", "пестицид": "o'simliklarni himoya qilish kimyoviy vositalar", "страхов": "sug'urta faoliyati",
    "архитект": "arxitektura-shaharsozlik hujjatlarini ishlab chiqish", "цветн": "rangli metall parcha", "металлолом": "qora metall parcha",
    "черн": "qora metall parcha", "телекоммуник": "telekommunikatsiyalar tarmoqlarini", "провайдер": "telekommunikatsiyalar tarmoqlarini",
    "трудоустройств": "xususiy bandlik agentliklari", "альпинизм": "sanoat alpinizmi", "оружи": "fuqaroviy va xizmat quroli",
}
RU_UZ_TERMS = {
    "багаж": "bagaj", "билет": "chipta", "вылет": "parvoz kechiksa zarar", "рейс": "parvoz kechiksa zarar",
    "иностран": "chet el fuqarosi mehnat faoliyati tasdiqnoma",
    "оформл": "rasmiylashtirilmagan ishga qabul qilish", "акт": "N-1 shaklidagi dalolatnoma",
    "лечени": "davolanish xarajatlari", "лекарств": "dori vositalari", "пособи": "bir yo'la beriladigan nafaqa",
    "самозанят": "o'zini o'zi band qilgan", "маркетплейс": "elektron savdo maydonchasi",
    "интернет": "elektron savdo", "онлайн": "elektron", "продава": "sotish", "продаж": "sotish", "торгов": "savdo",
    "товар": "tovar", "услуг": "xizmat", "ремонт": "ta'mirlash", "такси": "yo'lovchilarni tashish", "водител": "avtotransport",
    "перевоз": "tashish", "программ": "dasturiy ta'minot ishlab chiqish", "репетитор": "repetitorlik", "обучен": "o'qitish",
    "парикмахер": "sartaroshlik", "шить": "tikish", "швей": "tikuvchilik", "уборк": "tozalash", "ремесл": "hunarmandchilik",
    "фото": "fotosurat", "перевод": "tarjima", "дизайн": "dizayn", "няня": "enaga", "сиделк": "parvarish",
    "выпечк": "pishiriq", "готов": "tayyorlash", "доставк": "yetkazib berish", "курьер": "kuryerlik",
}


def _uz_only_hits(con, query: str, k: int) -> list:
    low = query.lower().replace("ё", "е")
    out = []
    for code_, rx in UZ_ONLY_TRIGGERS.items():
        if not rx.search(low):
            continue
        if code_ == "LICP":
            kinds = [v for key, v in LICENSE_UZ.items() if key in low]
            if kinds:
                out += search(con, f"{kinds[0]} litsenziya nomi", language="uz", code=code_, k=k, sem=False)
            continue
        uzq = " ".join(v for key, v in RU_UZ_TERMS.items() if key in low)
        uzq = f"{UZ_ONLY_BASE.get(code_, '')} {uzq}".strip()
        if uzq:
            out += search(con, uzq, language="uz", code=code_, k=k, sem=False)  # искусственный запрос из слов
    return out


# Поиск по смыслу (26.12.2026): 30 ближайших по смыслу фрагментов в пул и вес сходства 0.3 в сортировке.
# Подобрано на train/dev (+2/+2), подтверждено на test 55→60 из 91 (docs/DECISIONS.md). Работает, только если
# есть модель models/e5-small и свежие векторы; иначе поиск идёт по словам, как раньше. 0 выключает.
SEM_POOL = int(os.environ.get("AGENT_SEM_POOL", "30"))
SEM_WEIGHT = float(os.environ.get("AGENT_SEM_WEIGHT", "0.3"))


def search(con, query: str, *, language: str = "ru", code: str | None = None, k: int = 8, pool: int = 80,
           per_article: int = 1, sem: bool = True):
    """BM25 даёт кандидатов, затем переранжирование по покрытию слов запроса:
    слова самого вопроса весят 1, каждая синоним-фраза целиком 0.5."""
    lang_db = "uz" if language.startswith("uz") else language
    asked = query  # узкие акты узнаём по полному вопросу: стоп-слова рвут «моя фирма»
    phrases = synonym_phrases(query, language)  # до удаления стоп-слов: ключи вроде «не исполн»
    if language == "ru":
        query = " ".join(w for w in query.split() if w.lower().strip(",.?!") not in STOP_RU)
    elif language.startswith("uz"):
        stop = {normalize(x, "uz") for x in STOP_UZ}
        query = " ".join(w for w in query.split() if normalize(w, "uz") not in stop)
    orig = list(dict.fromkeys(normalize(query, lang_db).split()))
    groups = [normalize(p, lang_db).split() for p in phrases]
    syn = [t for t in dict.fromkeys(t for g in groups for t in g) if t not in orig]
    terms = orig + syn
    if not terms:
        return []
    match = " OR ".join(f'"{t}"*' if len(t) >= 4 else f'"{t}"' for t in terms)
    sql = ("SELECT f.*, bm25(fragments_fts, 1.0, 2.0) AS score, fragments_fts.norm AS norm, "
           "fragments_fts.title_norm AS tnorm FROM fragments_fts "
           "JOIN fragments f ON f.id = fragments_fts.rowid WHERE fragments_fts MATCH ? AND f.language=?")
    args: list = [match, lang_db]
    if code:
        sql += " AND f.code=?"
        args.append(code)
    rows = con.execute(sql + " ORDER BY score LIMIT ?", args + [pool]).fetchall()
    if TITLE_POOL:
        # Второй канал (16.12.2026): статьи, в заголовке которых есть слова вопроса; BM25 по длинному тексту
        # их часто не поднимает в пул. Они только добавляются в пул, порядок решает общий coverage.
        tmatch = " OR ".join(f'title_norm : "{t}"*' if len(t) >= 4 else f'title_norm : "{t}"' for t in terms)
        have = {r["id"] for r in rows}
        extra = con.execute(sql + " ORDER BY score LIMIT ?", [tmatch] + args[1:] + [TITLE_POOL]).fetchall()
        rows = list(rows) + [r for r in extra if r["id"] not in have]

    sims: dict[int, float] = {}
    if sem and (SEM_POOL or SEM_WEIGHT):
        # Четвёртый канал (26.12.2026): поиск по смыслу (модель e5, semantic.py). Добавляет в пул нормы,
        # близкие по смыслу, даже без общих слов, и даёт сходство для итоговой сортировки.
        hits = semantic.semantic_hits(asked, lang_db, k=max(SEM_POOL, 200), con=con)
        sims = dict(hits)
        if SEM_POOL and hits:
            have = {r["id"] for r in rows}
            want = [i for i, _ in hits[:SEM_POOL] if i not in have]
            if want:
                q = ("SELECT f.*, 0.0 AS score, fragments_fts.norm AS norm, fragments_fts.title_norm AS tnorm "
                     "FROM fragments f JOIN fragments_fts ON fragments_fts.rowid = f.id WHERE f.id IN (%s)"
                     % ",".join("?" * len(want)))
                extra = [r for r in con.execute(q, want) if not code or r["code"] == code]
                rows = list(rows) + extra

    if not code:
        # Третий канал (22.12.2026): узкий акт, чьи слова есть в вопросе (прописка, ТСЖ), добирает свои части
        # в пул: в общем BM25 их вытесняют длинные кодексы, и буст до них не доходит.
        have = {r["id"] for r in rows}
        for c in NARROW_POOL_CODES:
            if NARROW_ACTS[c].search(asked):
                extra = con.execute(sql + " AND f.code=? ORDER BY score LIMIT ?", args + [c, NARROW_POOL]).fetchall()
                rows = list(rows) + [r for r in extra if r["id"] not in have]
                have |= {r["id"] for r in extra}

    # Вес слова = IDF по базе этого языка: редкие слова («телефон», «понятых») важнее частых («транспорт»).
    n_docs = con.execute("SELECT count(*) FROM fragments WHERE language=?", [lang_db]).fetchone()[0] or 1

    def idf(t: str) -> float:
        q = f'"{t}"*' if len(t) >= 4 else f'"{t}"'
        df = con.execute("SELECT count(*) FROM fragments_fts JOIN fragments f ON f.id = fragments_fts.rowid "
                         "WHERE fragments_fts MATCH ? AND f.language=?", [q, lang_db]).fetchone()[0]
        return math.log((n_docs + 1) / (df + 1)) + 0.1

    w = {t: idf(t) for t in terms}

    def coverage(r) -> float:
        words = set((r["norm"] + " " + r["tnorm"]).split())
        twords = set(r["tnorm"].split())
        hit = lambda t, ws=words: any(w_.startswith(t) for w_ in ws) if len(t) >= 4 else t in ws
        # синоним-фраза считается одним понятием: средний вес её найденных слов;
        # слово в заголовке статьи весит больше: заголовок говорит, о чём вся статья
        return (sum(w[t] for t in orig if hit(t))
                + SYN_WEIGHT * sum(sum(w[t] for t in g if hit(t)) / len(g) for g in groups if g)
                + TITLE_BONUS * (sum(w[t] for t in orig if hit(t, twords))
                                 + sum(sum(w[t] for t in g if hit(t, twords)) / len(g) for g in groups if g)))

    damp = not COURT_RE.search(query)
    civil_damp = not CIVIL_RE.search(query)
    stoy_damp = not STOY_RE.search(query)
    narrow_damp = {c for c, rx in NARROW_ACTS.items() if not rx.search(asked)}
    # LICP без усиления: положение повторяет закон ЗРУ-701 и вытесняло его статьи (23.12.2026)
    narrow_boost = {c for c in ("DOLS", "BAND", "SAMZ", "VOZD", "AVIAP", "PLAT", "ZDOR", "ECOM", "ELEK", "GAZP", "PES", "ZHEN", "ORDER", "DETNAS", "OOO", "LIC", "REKL", "KONK", "TAYNA", "ECP", "DOGB", "ENST", "NSCH", "NSCH2", "SOTR", "SOTRP", "REGB", "LIKV", "LICT", "RAZR", "PENSP", "SHKOLA", "PKRED", "PERV", "VYEZD", "PENS", "NOTAR", "AVTO", "VSLU", "VOIN", "GOSP", "BALL", "OBRZ", "KOMU1", "KOMU2", "PROFL", "PDN", "GRADK", "ZALR", "PROF", "OPEK", "NPL", "KRED", "MFO", "PROP", "MKD", "MKDR", "PODV", "SHNK", "OHR", "POZH") if c not in narrow_damp}
    factor = lambda r: (SECONDARY_WEIGHT if damp and r["code"] in SECONDARY_CODES else 1.0) * \
        (CIVIL_WEIGHT if civil_damp and r["code"] in CIVIL_CODES else 1.0) * \
        (STOY_WEIGHT if stoy_damp and r["code"] in STOY_CODES else 1.0) * \
        (NARROW_WEIGHT_OF.get(r["code"], NARROW_WEIGHT) if r["code"] in narrow_damp else NARROW_BOOST if r["code"] in narrow_boost else 1.0)
    if sims:
        # нормы вне 200 лучших по смыслу получают ноль; сходство по всему пулу проверено 28.12.2026,
        # на train+dev вышло хуже (154 против 156), поэтому оставлено так
        lo = min(sims.values())
        hi = max(sims.values())
        sem = lambda r: (sims.get(r["id"], lo) - lo) / ((hi - lo) or 1.0)
    else:
        sem = lambda r: 0.0
    rows.sort(key=lambda r: (-coverage(r) * factor(r) * (1.0 + SEM_WEIGHT * sem(r)), r["score"]))
    # Разнообразие: не больше per_article фрагментов одной статьи, иначе одна длинная статья
    # (перечень пунктов) занимает всю выдачу и соседние нужные статьи не попадают в k.
    out, seen = [], {}
    if not code:
        # Особая статья КоАП вместо общей: слова «таксую», «табиб» к ней не ведут, ставим её в выдачу сами
        for n in special_norms.for_question(asked)[:MAX_SPECIAL]:
            for r in con.execute("SELECT f.*, 0.0 AS score, '' AS norm, '' AS tnorm FROM fragments f "
                                 "WHERE code='KoAP' AND article=? AND part=? AND language=?", [n.article, n.part, lang_db]):
                seen[(r["code"], r["article"])] = 1
                out.append(r)
        # Главные нормы бытовых тем («муж бьёт», «не берут заявление»): с текстом закона такие слова не совпадают
        pins = [] if NOT_VIOLENCE_RE.search(asked) else [n for rx, norms in VIOLENCE_PINS if rx.search(asked) for n in norms]
        for c_, a_, p_ in dict.fromkeys(pins + topic_norms.for_question(asked)):
            pin_lang = "uz" if c_ in topic_norms.UZ_ONLY else lang_db
            for r in con.execute("SELECT f.*, 0.0 AS score, '' AS norm, '' AS tnorm FROM fragments f "
                                 "WHERE code=? AND article=? AND part=? AND language=?", [c_, a_, p_, pin_lang]):
                seen[(r["code"], r["article"])] = 1
                out.append(r)
    if language == "ru" and not code:
        for r in _uz_only_hits(con, asked, 1):  # лучший пункт узбекского перечня первым
            seen[(r["code"], r["article"])] = 1
            out.append(r)
    for r in rows:
        key = (r["code"], r["article"])
        if per_article and seen.get(key, 0) >= per_article:
            continue
        seen[key] = seen.get(key, 0) + 1
        out.append(r)
        if len(out) >= k:
            break
    return out
