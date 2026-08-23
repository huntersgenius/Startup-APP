"""Seed content: subjects, topics, a starter question bank, exam blueprints and packs.

The question bank here is deliberately small and hand-written. Growing it is
the actual v2 roadmap (see README) — the format below is what a bulk importer
or an authoring UI would target.

`Ona tili` items are Uzbek-only by design: it is the Uzbek-language paper, and
a Russian-track candidate sits `Rus tili` instead. Mathematics and history
carry Russian translations.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import thresholds as th
from .i18n import fold
from .models import (
    AnswerOption,
    ExamBlock,
    ExamKind,
    ExamTemplate,
    Pack,
    Question,
    Subject,
    Topic,
)

# (subject_code, name_uz, name_ru, sort, [(topic_code, topic_uz, topic_ru)])
SUBJECTS: list[tuple[str, str, str, int, list[tuple[str, str, str]]]] = [
    (
        "ona_tili",
        "Ona tili",
        "Родной язык",
        1,
        [
            ("fonetika", "Fonetika", "Фонетика"),
            ("leksikologiya", "Leksikologiya", "Лексикология"),
            ("morfologiya", "Morfologiya", "Морфология"),
            ("sintaksis", "Sintaksis", "Синтаксис"),
        ],
    ),
    (
        "matematika",
        "Matematika",
        "Математика",
        2,
        [
            ("algebra", "Algebra", "Алгебра"),
            ("geometriya", "Geometriya", "Геометрия"),
            ("funksiyalar", "Funksiyalar", "Функции"),
            ("ehtimollik", "Ehtimollik va kombinatorika", "Вероятность и комбинаторика"),
        ],
    ),
    (
        "tarix",
        "Oʻzbekiston tarixi",
        "История Узбекистана",
        3,
        [
            ("qadimgi_davr", "Qadimgi davr va oʻrta asrlar", "Древний период и средневековье"),
            ("xonliklar", "Xonliklar davri", "Период ханств"),
            ("mustaqillik", "Mustaqillik davri", "Период независимости"),
        ],
    ),
]

# (topic_code, difficulty, stem_uz, stem_ru, [(opt_uz, opt_ru)], correct_index, expl_uz, expl_ru)
Q = tuple

QUESTIONS: dict[str, list[tuple]] = {
    "ona_tili": [
        (
            "fonetika", 2,
            "«Maktab» soʻzida nechta undosh tovush bor?", None,
            [("3", None), ("4", None), ("5", None), ("6", None)], 1,
            "m, k, t, b — jami 4 ta undosh tovush.", None,
        ),
        (
            "fonetika", 2,
            "Oʻzbek tilida nechta unli tovush bor?", None,
            [("5", None), ("6", None), ("8", None), ("10", None)], 1,
            "a, o, i, e, u, oʻ — 6 ta unli.", None,
        ),
        (
            "fonetika", 3,
            "Oʻzbek lotin alifbosida nechta harf bor?", None,
            [("26", None), ("29", None), ("32", None), ("33", None)], 1,
            "29 ta harf, shuningdek tutuq belgisi (ʼ) qoʻllanadi.", None,
        ),
        (
            "fonetika", 4,
            "Oʻzbek tilida urgʻu odatda soʻzning qaysi boʻgʻiniga tushadi?", None,
            [("Birinchi", None), ("Ikkinchi", None), ("Oxirgi", None), ("Oʻrtadagi", None)], 2,
            "Oʻzbek tilida urgʻu, asosan, oxirgi boʻgʻinga tushadi.", None,
        ),
        (
            "leksikologiya", 1,
            "«Katta» soʻzining antonimi qaysi?", None,
            [("Baland", None), ("Kichik", None), ("Keng", None), ("Ogʻir", None)], 1,
            "Antonim — qarama-qarshi maʼnoli soʻz: katta — kichik.", None,
        ),
        (
            "leksikologiya", 1,
            "«Chiroyli» soʻzining sinonimi qaysi?", None,
            [("Goʻzal", None), ("Kuchli", None), ("Tez", None), ("Aqlli", None)], 0,
            "Sinonim — yaqin maʼnoli soʻz: chiroyli — goʻzal.", None,
        ),
        (
            "leksikologiya", 3,
            "«Ot» soʻzi ham hayvonni, ham soʻz turkumini bildiradi. Bu qanday hodisa?", None,
            [("Sinonimiya", None), ("Antonimiya", None), ("Omonimiya", None), ("Paronimiya", None)], 2,
            "Shakli bir xil, maʼnosi butunlay boshqa soʻzlar omonim deyiladi.", None,
        ),
        (
            "leksikologiya", 2,
            "«Oq» va «qora» soʻzlari oʻzaro qanday munosabatda?", None,
            [("Sinonim", None), ("Antonim", None), ("Omonim", None), ("Paronim", None)], 1,
            "Qarama-qarshi maʼnoli soʻzlar antonim deyiladi.", None,
        ),
        (
            "morfologiya", 1,
            "«Kitoblar» soʻzidagi «-lar» qoʻshimchasi nimani bildiradi?", None,
            [("Egalik", None), ("Koʻplik", None), ("Kelishik", None), ("Zamon", None)], 1,
            "«-lar» — koʻplik qoʻshimchasi.", None,
        ),
        (
            "morfologiya", 2,
            "«Bordim» feʼli qaysi zamonda?", None,
            [("Hozirgi zamon", None), ("Oʻtgan zamon", None), ("Kelasi zamon", None), ("Buyruq mayli", None)], 1,
            "«-di» — oʻtgan zamon qoʻshimchasi.", None,
        ),
        (
            "morfologiya", 3,
            "«Kitobni» soʻzidagi «-ni» qaysi kelishik qoʻshimchasi?", None,
            [("Qaratqich", None), ("Tushum", None), ("Joʻnalish", None), ("Chiqish", None)], 1,
            "«-ni» — tushum kelishigi qoʻshimchasi (kimni? nimani?).", None,
        ),
        (
            "morfologiya", 2,
            "«Tez» soʻzi qaysi soʻz turkumiga kiradi?", None,
            [("Ot", None), ("Sifat", None), ("Ravish", None), ("Feʼl", None)], 2,
            "Harakat belgisini bildirib, «qanday?» soʻrogʻiga javob beradi — ravish.", None,
        ),
        (
            "sintaksis", 1,
            "«Aziz kitob oʻqidi» gapida ega qaysi soʻz?", None,
            [("Aziz", None), ("Kitob", None), ("Oʻqidi", None), ("Ega yoʻq", None)], 0,
            "Ega — ish-harakat bajaruvchisi: Aziz.", None,
        ),
        (
            "sintaksis", 2,
            "Gapning bosh boʻlaklari nechta?", None,
            [("1", None), ("2", None), ("3", None), ("4", None)], 1,
            "Ega va kesim — 2 ta bosh boʻlak.", None,
        ),
        (
            "sintaksis", 3,
            "«Bahor keldi, gullar ochildi» — bu qanday gap?", None,
            [("Sodda gap", None), ("Qoʻshma gap", None), ("Undov gap", None), ("Soʻroq gap", None)], 1,
            "Ikki sodda gap birikkan — qoʻshma gap.", None,
        ),
    ],
    "matematika": [
        ("algebra", 1, "3x + 7 = 22 tenglamaning ildizi nechaga teng?", "Чему равен корень уравнения 3x + 7 = 22?",
         [("3", None), ("5", None), ("7", None), ("15", None)], 1,
         "3x = 15, demak x = 5.", "3x = 15, значит x = 5."),
        ("algebra", 2, "x² − 5x + 6 = 0 tenglama ildizlarining yigʻindisi nechaga teng?",
         "Чему равна сумма корней уравнения x² − 5x + 6 = 0?",
         [("−5", None), ("5", None), ("6", None), ("1", None)], 1,
         "Viet teoremasiga koʻra ildizlar yigʻindisi 5, koʻpaytmasi 6.",
         "По теореме Виета сумма корней равна 5, произведение 6."),
        ("algebra", 3, "(a + b)² − (a − b)² ifodani soddalashtiring.", "Упростите выражение (a + b)² − (a − b)².",
         [("2ab", None), ("4ab", None), ("a² + b²", None), ("0", None)], 1,
         "(a+b)² − (a−b)² = 4ab.", "(a+b)² − (a−b)² = 4ab."),
        ("algebra", 1, "2⁵ · 2³ nechaga teng?", "Чему равно 2⁵ · 2³?",
         [("64", None), ("128", None), ("256", None), ("512", None)], 2,
         "Darajalar koʻpaytirilganda koʻrsatkichlar qoʻshiladi: 2⁸ = 256.",
         "При умножении степеней показатели складываются: 2⁸ = 256."),
        ("algebra", 3, "log₂ 32 nechaga teng?", "Чему равен log₂ 32?",
         [("4", None), ("5", None), ("6", None), ("16", None)], 1,
         "2⁵ = 32, demak log₂32 = 5.", "2⁵ = 32, значит log₂32 = 5."),
        ("algebra", 3, "Arifmetik progressiyada a₁ = 3, d = 4. a₁₀ nechaga teng?",
         "В арифметической прогрессии a₁ = 3, d = 4. Чему равно a₁₀?",
         [("39", None), ("40", None), ("43", None), ("36", None)], 0,
         "a₁₀ = 3 + 9·4 = 39.", "a₁₀ = 3 + 9·4 = 39."),
        ("algebra", 2, "x² − 9 = 0 tenglama ildizlarining koʻpaytmasi nechaga teng?",
         "Чему равно произведение корней уравнения x² − 9 = 0?",
         [("9", None), ("−9", None), ("0", None), ("3", None)], 1,
         "Ildizlar 3 va −3, koʻpaytmasi −9.", "Корни 3 и −3, произведение −9."),
        ("algebra", 1, "240 sonining 15% i nechaga teng?", "Чему равно 15% от 240?",
         [("30", None), ("36", None), ("40", None), ("24", None)], 1,
         "240 · 0,15 = 36.", "240 · 0,15 = 36."),
        ("algebra", 2, "5x − 3 = 2x + 9 boʻlsa, x nechaga teng?", "Если 5x − 3 = 2x + 9, чему равен x?",
         [("3", None), ("4", None), ("5", None), ("6", None)], 1,
         "3x = 12, demak x = 4.", "3x = 12, значит x = 4."),
        ("algebra", 1, "√144 + √25 nechaga teng?", "Чему равно √144 + √25?",
         [("15", None), ("17", None), ("19", None), ("13", None)], 1,
         "12 + 5 = 17.", "12 + 5 = 17."),
        ("algebra", 4, "Geometrik progressiyada b₁ = 2, q = 3. b₅ nechaga teng?",
         "В геометрической прогрессии b₁ = 2, q = 3. Чему равно b₅?",
         [("54", None), ("162", None), ("486", None), ("108", None)], 1,
         "b₅ = 2 · 3⁴ = 2 · 81 = 162.", "b₅ = 2 · 3⁴ = 2 · 81 = 162."),
        ("algebra", 2, "(x − 2)(x + 5) koʻpaytmani yoying.", "Раскройте скобки: (x − 2)(x + 5).",
         [("x² + 3x − 10", None), ("x² − 3x − 10", None), ("x² + 7x − 10", None), ("x² − 7x + 10", None)], 0,
         "x² + 5x − 2x − 10 = x² + 3x − 10.", "x² + 5x − 2x − 10 = x² + 3x − 10."),
        ("geometriya", 1, "Tomoni 6 sm boʻlgan kvadratning yuzi nechaga teng?",
         "Чему равна площадь квадрата со стороной 6 см?",
         [("12 sm²", None), ("24 sm²", None), ("36 sm²", None), ("18 sm²", None)], 2,
         "S = a² = 36 sm².", "S = a² = 36 см²."),
        ("geometriya", 2, "Katetlari 3 va 4 boʻlgan toʻgʻri burchakli uchburchak gipotenuzasi nechaga teng?",
         "Чему равна гипотенуза прямоугольного треугольника с катетами 3 и 4?",
         [("5", None), ("6", None), ("7", None), ("25", None)], 0,
         "Pifagor teoremasi: √(9 + 16) = 5.", "Теорема Пифагора: √(9 + 16) = 5."),
        ("geometriya", 3, "Radiusi 5 boʻlgan doiraning yuzi nechaga teng? (π ≈ 3,14)",
         "Чему равна площадь круга радиуса 5? (π ≈ 3,14)",
         [("31,4", None), ("78,5", None), ("15,7", None), ("157", None)], 1,
         "S = πr² = 3,14 · 25 = 78,5.", "S = πr² = 3,14 · 25 = 78,5."),
        ("geometriya", 1, "Uchburchak ichki burchaklari yigʻindisi nechaga teng?",
         "Чему равна сумма внутренних углов треугольника?",
         [("90°", None), ("180°", None), ("270°", None), ("360°", None)], 1,
         "Har qanday uchburchakda 180°.", "В любом треугольнике 180°."),
        ("geometriya", 2, "Asosi 10, balandligi 6 boʻlgan uchburchakning yuzi nechaga teng?",
         "Чему равна площадь треугольника с основанием 10 и высотой 6?",
         [("60", None), ("30", None), ("16", None), ("20", None)], 1,
         "S = ½ · 10 · 6 = 30.", "S = ½ · 10 · 6 = 30."),
        ("geometriya", 2, "Toʻrtburchak ichki burchaklari yigʻindisi nechaga teng?",
         "Чему равна сумма внутренних углов четырёхугольника?",
         [("180°", None), ("270°", None), ("360°", None), ("540°", None)], 2,
         "(4 − 2) · 180° = 360°.", "(4 − 2) · 180° = 360°."),
        ("geometriya", 3, "Radiusi 7 boʻlgan aylananing uzunligi nechaga teng? (π ≈ 3,14)",
         "Чему равна длина окружности радиуса 7? (π ≈ 3,14)",
         [("21,98", None), ("43,96", None), ("153,86", None), ("14", None)], 1,
         "L = 2πr = 2 · 3,14 · 7 = 43,96.", "L = 2πr = 2 · 3,14 · 7 = 43,96."),
        ("geometriya", 1, "Tomonlari 5 va 8 boʻlgan toʻgʻri toʻrtburchak perimetri nechaga teng?",
         "Чему равен периметр прямоугольника со сторонами 5 и 8?",
         [("13", None), ("26", None), ("40", None), ("20", None)], 1,
         "P = 2(5 + 8) = 26.", "P = 2(5 + 8) = 26."),
        ("funksiyalar", 1, "f(x) = 2x + 3 boʻlsa, f(4) nechaga teng?", "Если f(x) = 2x + 3, чему равно f(4)?",
         [("8", None), ("11", None), ("14", None), ("5", None)], 1,
         "2 · 4 + 3 = 11.", "2 · 4 + 3 = 11."),
        ("funksiyalar", 1, "y = x² funksiyaning grafigi qanday chiziq?", "Каков график функции y = x²?",
         [("Toʻgʻri chiziq", "Прямая"), ("Parabola", "Парабола"), ("Giperbola", "Гипербола"), ("Aylana", "Окружность")], 1,
         "Kvadratik funksiyaning grafigi — parabola.", "График квадратичной функции — парабола."),
        ("funksiyalar", 3, "f(x) = 1/(x − 3) funksiyaning aniqlanish sohasi qanday?",
         "Какова область определения функции f(x) = 1/(x − 3)?",
         [("x ≠ 0", None), ("x ≠ 3", None), ("x > 3", None), ("Barcha x", "Все x")], 1,
         "Maxraj nolga teng boʻlmasligi kerak: x ≠ 3.", "Знаменатель не должен быть нулём: x ≠ 3."),
        ("funksiyalar", 4, "f(x) = x² − 4x + 1 funksiya minimumga erishadigan x nechaga teng?",
         "При каком x функция f(x) = x² − 4x + 1 достигает минимума?",
         [("1", None), ("2", None), ("4", None), ("−2", None)], 1,
         "Parabola uchi: x = −b/(2a) = 4/2 = 2.", "Вершина параболы: x = −b/(2a) = 4/2 = 2."),
        ("funksiyalar", 1, "f(x) = 3x − 6 funksiya qaysi x da nolga aylanadi?",
         "При каком x функция f(x) = 3x − 6 обращается в ноль?",
         [("0", None), ("2", None), ("3", None), ("6", None)], 1,
         "3x = 6, demak x = 2.", "3x = 6, значит x = 2."),
        ("funksiyalar", 2, "y = kx + b chiziqli funksiyada k nimani bildiradi?",
         "Что означает k в линейной функции y = kx + b?",
         [("Ordinata boshi", "Начальную ординату"), ("Burchak koeffitsiyenti", "Угловой коэффициент"),
          ("Ildiz", "Корень"), ("Maksimum", "Максимум")], 1,
         "k — toʻgʻri chiziqning qiyaligi, yaʼni burchak koeffitsiyenti.",
         "k — наклон прямой, то есть угловой коэффициент."),
        ("ehtimollik", 1, "Oddiy oʻyin kubigi tashlanganda 6 tushish ehtimoli qancha?",
         "Какова вероятность выпадения 6 при броске игральной кости?",
         [("1/2", None), ("1/3", None), ("1/6", None), ("1/12", None)], 2,
         "Bitta qulay hol, jami 6 ta teng imkoniyat.", "Один благоприятный исход из 6 равновозможных."),
        ("ehtimollik", 2, "Tanga ikki marta tashlanganda ikkalasida ham «gerb» tushish ehtimoli qancha?",
         "Какова вероятность выпадения «орла» дважды при двух бросках монеты?",
         [("1/2", None), ("1/4", None), ("1/3", None), ("3/4", None)], 1,
         "½ · ½ = ¼.", "½ · ½ = ¼."),
        ("ehtimollik", 3, "5 ta turli kitobni javonga necha xil tartibda joylash mumkin?",
         "Сколькими способами можно расставить 5 разных книг на полке?",
         [("25", None), ("60", None), ("120", None), ("720", None)], 2,
         "5! = 120.", "5! = 120."),
        ("ehtimollik", 2, "Qutida 10 ta shar bor, ulardan 4 tasi qizil. Tasodifan olingan shar qizil boʻlish ehtimoli qancha?",
         "В коробке 10 шаров, из них 4 красных. Какова вероятность вынуть красный шар?",
         [("0,2", None), ("0,25", None), ("0,4", None), ("0,6", None)], 2,
         "4/10 = 0,4.", "4/10 = 0,4."),
        ("ehtimollik", 4, "C(5, 2) nechaga teng?", "Чему равно C(5, 2)?",
         [("5", None), ("10", None), ("20", None), ("25", None)], 1,
         "5!/(2!·3!) = 10.", "5!/(2!·3!) = 10."),
        ("ehtimollik", 1, "Kubik tashlanganda juft son tushish ehtimoli qancha?",
         "Какова вероятность выпадения чётного числа при броске кости?",
         [("1/3", None), ("1/2", None), ("2/3", None), ("1/6", None)], 1,
         "2, 4, 6 — 3 ta qulay hol, 3/6 = ½.", "2, 4, 6 — 3 исхода, 3/6 = ½."),
    ],
    "tarix": [
        ("qadimgi_davr", 1, "Amir Temur davlatining poytaxti qaysi shahar edi?",
         "Какой город был столицей государства Амира Темура?",
         [("Buxoro", "Бухара"), ("Samarqand", "Самарканд"), ("Toshkent", "Ташкент"), ("Xiva", "Хива")], 1,
         "Amir Temur poytaxti — Samarqand.", "Столица Амира Темура — Самарканд."),
        ("qadimgi_davr", 2, "Al-Xorazmiy qaysi fanning asoschisi hisoblanadi?",
         "Основоположником какой науки считается Аль-Хорезми?",
         [("Geometriya", "Геометрия"), ("Algebra", "Алгебра"), ("Astronomiya", "Астрономия"), ("Tibbiyot", "Медицина")], 1,
         "«Al-jabr» asari algebra fanining asosini qoʻygan.",
         "Труд «Аль-джабр» заложил основы алгебры."),
        ("qadimgi_davr", 3, "«Avesto» qaysi dinning muqaddas kitobi?",
         "Священной книгой какой религии является «Авеста»?",
         [("Islom", "Ислам"), ("Buddizm", "Буддизм"), ("Zardushtiylik", "Зороастризм"), ("Xristianlik", "Христианство")], 2,
         "«Avesto» — zardushtiylik dinining muqaddas kitobi.",
         "«Авеста» — священная книга зороастризма."),
        ("qadimgi_davr", 2, "Ibn Sino qaysi asari bilan mashhur?", "Каким трудом знаменит Ибн Сина?",
         [("«Tib qonunlari»", "«Канон врачебной науки»"), ("«Avesto»", "«Авеста»"),
          ("«Boburnoma»", "«Бабур-наме»"), ("«Devoni lugʻotit turk»", "«Дивану лугат ат-турк»")], 0,
         "Ibn Sinoning «Tib qonunlari» asari asrlar davomida darslik boʻlgan.",
         "«Канон врачебной науки» веками служил учебником."),
        ("qadimgi_davr", 3, "Buyuk Ipak yoʻli asosan nimani bogʻlagan?",
         "Что в основном связывал Великий шёлковый путь?",
         [("Shimol va Janubni", "Север и Юг"), ("Sharq va Gʻarbni", "Восток и Запад"),
          ("Faqat Oʻrta Osiyo shaharlarini", "Только города Средней Азии"), ("Yevropa va Afrikani", "Европу и Африку")], 1,
         "Ipak yoʻli Sharq bilan Gʻarbni bogʻlagan savdo tarmogʻi edi.",
         "Шёлковый путь связывал Восток и Запад."),
        ("xonliklar", 2, "Amir Temur qaysi yilda vafot etgan?", "В каком году умер Амир Темур?",
         [("1370", None), ("1395", None), ("1405", None), ("1420", None)], 2,
         "Amir Temur 1405-yilda Xitoyga yurish paytida vafot etgan.",
         "Амир Темур умер в 1405 году во время похода в Китай."),
        ("xonliklar", 3, "XIX asrda Buxoro amirligi va Xiva xonligi bilan bir qatorda qaysi xonlik mavjud edi?",
         "Какое ханство существовало в XIX веке наряду с Бухарским эмиратом и Хивинским ханством?",
         [("Qoʻqon xonligi", "Кокандское ханство"), ("Marv xonligi", "Мервское ханство"),
          ("Balx xonligi", "Балхское ханство"), ("Xuroson xonligi", "Хорасанское ханство")], 0,
         "Uchinchi davlat — Qoʻqon xonligi.", "Третье государство — Кокандское ханство."),
        ("xonliklar", 1, "«Boburnoma» asarining muallifi kim?", "Кто автор произведения «Бабур-наме»?",
         [("Alisher Navoiy", "Алишер Навои"), ("Zahiriddin Muhammad Bobur", "Захириддин Мухаммад Бабур"),
          ("Mirzo Ulugʻbek", "Мирзо Улугбек"), ("Abu Rayhon Beruniy", "Абу Райхан Беруни")], 1,
         "«Boburnoma» — Boburning oʻz qoʻli bilan yozgan xotiralari.",
         "«Бабур-наме» — мемуары, написанные самим Бабуром."),
        ("xonliklar", 2, "Mirzo Ulugʻbek qaysi soha bilan mashhur?", "В какой области прославился Мирзо Улугбек?",
         [("Tibbiyot", "Медицина"), ("Astronomiya", "Астрономия"), ("Geografiya", "География"), ("Kimyo", "Химия")], 1,
         "Ulugʻbek Samarqandda rasadxona qurgan va yulduzlar jadvalini tuzgan.",
         "Улугбек построил обсерваторию в Самарканде и составил звёздный каталог."),
        ("xonliklar", 2, "Alisher Navoiy qaysi asrda yashab ijod qilgan?",
         "В каком веке жил и творил Алишер Навои?",
         [("XIII asr", "XIII век"), ("XIV asr", "XIV век"), ("XV asr", "XV век"), ("XVI asr", "XVI век")], 2,
         "Alisher Navoiy 1441–1501-yillarda, yaʼni XV asrda yashagan.",
         "Алишер Навои жил в 1441–1501 годах, то есть в XV веке."),
        ("mustaqillik", 1, "Oʻzbekiston mustaqilligi qaysi yilda eʼlon qilingan?",
         "В каком году была провозглашена независимость Узбекистана?",
         [("1990", None), ("1991", None), ("1992", None), ("1993", None)], 1,
         "1991-yil 31-avgustda mustaqillik eʼlon qilingan.",
         "Независимость провозглашена 31 августа 1991 года."),
        ("mustaqillik", 2, "Oʻzbekiston Respublikasi Konstitutsiyasi qachon qabul qilingan?",
         "Когда была принята Конституция Республики Узбекистан?",
         [("1991-yil", "1991 год"), ("1992-yil", "1992 год"), ("1993-yil", "1993 год"), ("1995-yil", "1995 год")], 1,
         "Konstitutsiya 1992-yil 8-dekabrda qabul qilingan.",
         "Конституция принята 8 декабря 1992 года."),
        ("mustaqillik", 3, "Oʻzbekiston BMTga qaysi yilda aʼzo boʻlgan?",
         "В каком году Узбекистан вступил в ООН?",
         [("1991-yil", "1991 год"), ("1992-yil", "1992 год"), ("1993-yil", "1993 год"), ("1994-yil", "1994 год")], 1,
         "Oʻzbekiston 1992-yil 2-martda BMTga aʼzo boʻlgan.",
         "Узбекистан вступил в ООН 2 марта 1992 года."),
        ("mustaqillik", 4, "«Davlat tili haqida»gi qonun qachon qabul qilingan?",
         "Когда был принят закон «О государственном языке»?",
         [("1989-yil", "1989 год"), ("1991-yil", "1991 год"), ("1992-yil", "1992 год"), ("1995-yil", "1995 год")], 0,
         "Qonun 1989-yil 21-oktabrda qabul qilingan; shu sana Oʻzbek tili bayrami.",
         "Закон принят 21 октября 1989 года; эта дата — праздник узбекского языка."),
    ],
}

# (code, kind, title_uz, title_ru, duration_seconds, pass_points, is_active,
#  spec_note, [(subject_code, question_count, points_per_question)])
#
# Every figure below traces to app/thresholds.py, which cites its sources.
TEMPLATES: list[tuple] = [
    (
        "milliy_matematika",
        ExamKind.MILLIY_SERTIFIKAT.value,
        "Milliy sertifikat — Matematika",
        "Национальный сертификат — Математика",
        90 * 60,
        float(th.CERTIFICATE_MIN_AWARDED),  # 46.0
        True,
        (
            "OFFICIAL: the National Certificate is scored out of 100. Below 46.0 no "
            "certificate is issued at all and the 556,200 UZS fee is lost, so 46.0 is "
            "the pass mark. Levels: A+ 70+, A 65–69.9, B+ 60–64.9, B 55–59.9, "
            "C+ 50–54.9, C 46–49.9; an A or better awards maximum DTM points for the "
            "subject. See app/thresholds.py source [3]. "
            "DERIVED: the 25-question × 4.0-point split is ours — it reproduces the "
            "official 100-point scale exactly, but UzBMB does not publish a per-subject "
            "item count. Structure is data: edit the rows, not the code."
        ),
        [("matematika", 25, 4.00)],
    ),
    (
        "dtm_majburiy",
        ExamKind.DTM_MANDATORY.value,
        "DTM — majburiy blok (Ona tili, Matematika, Oʻzbekiston tarixi)",
        "ДТМ — обязательный блок (родной язык, математика, история Узбекистана)",
        45 * 60,
        float(th.mandatory_block_share(th.DTM_GRANT_THRESHOLD)),  # 11.87
        True,
        (
            "OFFICIAL structure: 3 mandatory subjects × 10 questions × 1.1 points = 33 "
            "points, part of the 189-point DTM paper. "
            "DERIVED pass mark: DTM publishes thresholds for the FULL 189-point exam "
            "only (grant 68.0, contract 56.7) — there is no official pass mark for the "
            "mandatory block alone. 11.87 is the block's pro-rata share of the 68.0 "
            "grant threshold (33 × 68.0/189), i.e. what a candidate scoring evenly "
            "across the whole exam needs here. Treat the verdict as a partial "
            "indicator: this block is only 17% of the paper, and the specialty blocks "
            "carry the other 156 points. See app/thresholds.py sources [1], [2]."
        ),
        [("ona_tili", 10, 1.10), ("matematika", 10, 1.10), ("tarix", 10, 1.10)],
    ),
    (
        "dtm_toliq",
        ExamKind.DTM_FULL.value,
        "DTM — toʻliq test (189 ball)",
        "ДТМ — полный тест (189 баллов)",
        180 * 60,
        float(th.DTM_GRANT_THRESHOLD),  # 68.0
        # Inactive: the question bank cannot fill the two 30-question specialty
        # blocks yet. Kept seeded rather than omitted so the operator console
        # reports it as blocked on content instead of it being invisible work.
        False,
        (
            "OFFICIAL and fully specified: 90 questions / 189 points / 180 minutes — "
            "3 mandatory × 10 × 1.1 (33) + specialty 1 × 30 × 3.1 (93) + specialty 2 × "
            "30 × 2.1 (63). Pass mark 68.0 is the published state-grant threshold; "
            "contract admission is 56.7. See app/thresholds.py sources [1], [2]. "
            "INACTIVE: needs 30 questions in each specialty subject; the bank is short. "
            "The specialty pairing below is illustrative — real pairings vary by "
            "direction and are chosen by the applicant."
        ),
        [
            ("ona_tili", 10, 1.10),
            ("matematika", 10, 1.10),
            ("tarix", 10, 1.10),
            ("matematika", 30, 3.10),
            ("tarix", 30, 2.10),
        ],
    ),
]

# Priced against the 556,200 UZS exam fee. The 5-mock pack is ~3% of one
# attempt: the pitch is "spend 3% to find out whether the other 97% is wasted".
PACKS: list[tuple] = [
    ("try3", "3 ta sinov testi", "3 пробных теста", 3, 12000, 1),
    ("pack5", "5 ta sinov testi", "5 пробных тестов", 5, 19000, 2),
    ("pack12", "12 ta sinov testi", "12 пробных тестов", 12, 39000, 3),
]


def seed(db: Session, *, force: bool = False) -> dict[str, int]:
    """Insert seed content. Idempotent: existing rows are left alone."""
    if force:
        for model in (AnswerOption, Question, ExamBlock, ExamTemplate, Topic, Subject, Pack):
            db.query(model).delete()
        db.commit()

    counts = {"subjects": 0, "topics": 0, "questions": 0, "templates": 0, "packs": 0}
    subjects: dict[str, Subject] = {}
    topics: dict[tuple[str, str], Topic] = {}

    for code, name_uz, name_ru, sort_order, topic_rows in SUBJECTS:
        subject = db.scalars(select(Subject).where(Subject.code == code)).first()
        if subject is None:
            subject = Subject(
                code=code,
                name_uz=name_uz,
                name_ru=name_ru,
                name_fold=fold(name_uz),
                sort_order=sort_order,
            )
            db.add(subject)
            db.flush()
            counts["subjects"] += 1
        subjects[code] = subject

        for index, (topic_code, topic_uz, topic_ru) in enumerate(topic_rows):
            topic = db.scalars(
                select(Topic).where(Topic.subject_id == subject.id, Topic.code == topic_code)
            ).first()
            if topic is None:
                topic = Topic(
                    subject_id=subject.id,
                    code=topic_code,
                    name_uz=topic_uz,
                    name_ru=topic_ru,
                    name_fold=fold(topic_uz),
                    sort_order=index,
                )
                db.add(topic)
                db.flush()
                counts["topics"] += 1
            topics[(code, topic_code)] = topic

    db.commit()

    for subject_code, rows in QUESTIONS.items():
        for topic_code, difficulty, stem_uz, stem_ru, options, correct_index, expl_uz, expl_ru in rows:
            existing = db.scalars(select(Question).where(Question.stem_uz == stem_uz)).first()
            if existing is not None:
                continue
            question = Question(
                topic_id=topics[(subject_code, topic_code)].id,
                stem_uz=stem_uz,
                stem_ru=stem_ru,
                stem_fold=fold(stem_uz),
                explanation_uz=expl_uz,
                explanation_ru=expl_ru,
                difficulty=difficulty,
            )
            db.add(question)
            db.flush()
            for position, (opt_uz, opt_ru) in enumerate(options):
                db.add(
                    AnswerOption(
                        question_id=question.id,
                        label="ABCD"[position],
                        text_uz=opt_uz,
                        text_ru=opt_ru,
                        is_correct=(position == correct_index),
                        sort_order=position,
                    )
                )
            counts["questions"] += 1
    db.commit()

    for code, kind, title_uz, title_ru, duration, pass_points, active, note, blocks in TEMPLATES:
        template = db.scalars(select(ExamTemplate).where(ExamTemplate.code == code)).first()
        if template is not None:
            continue
        template = ExamTemplate(
            code=code,
            kind=kind,
            title_uz=title_uz,
            title_ru=title_ru,
            duration_seconds=duration,
            pass_points=pass_points,
            is_active=active,
            spec_note=note,
        )
        db.add(template)
        db.flush()
        for order, (subject_code, count, points) in enumerate(blocks):
            db.add(
                ExamBlock(
                    template_id=template.id,
                    subject_id=subjects[subject_code].id,
                    question_count=count,
                    points_per_question=points,
                    sort_order=order,
                )
            )
        counts["templates"] += 1
    db.commit()

    for code, title_uz, title_ru, credits_count, price, order in PACKS:
        if db.scalars(select(Pack).where(Pack.code == code)).first() is not None:
            continue
        db.add(
            Pack(
                code=code,
                title_uz=title_uz,
                title_ru=title_ru,
                mock_credits=credits_count,
                price_uzs=price,
                sort_order=order,
            )
        )
        counts["packs"] += 1
    db.commit()

    return counts
