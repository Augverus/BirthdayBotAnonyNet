from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import jdatetime

import config

MONTHS = ['فروردین', 'اردیبهشت', 'خرداد', 'تیر', 'مرداد', 'شهریور',
          'مهر', 'آبان', 'آذر', 'دی', 'بهمن', 'اسفند']
GREGORIAN_MONTHS = ['ژانویه', 'فوریه', 'مارس', 'آوریل', 'مه', 'ژوئن',
                    'جولای', 'اوت', 'سپتامبر', 'اکتبر', 'نوامبر', 'دسامبر']
HIJRI_MONTHS = ['محرم', 'صفر', 'ربیع‌الاول', 'ربیع‌الثانی', 'جمادی‌الاول', 'جمادی‌الثانی',
                'رجب', 'شعبان', 'رمضان', 'شوال', 'ذیقعده', 'ذیحجه']
WEEKDAYS = ['دوشنبه', 'سه‌شنبه', 'چهارشنبه', 'پنج‌شنبه', 'جمعه', 'شنبه', 'یک‌شنبه']
# Exact Umm al-Qura year start (ISO Gregorian date) and 12-bit 30-day month masks (matching ICU).
_UMMALQURA_YEARS = (
    (1442, date(2020, 8, 20), 0x5AA), (1443, date(2021, 8, 9), 0xD55),
    (1444, date(2022, 7, 30), 0xA9A), (1445, date(2023, 7, 19), 0x92E),
    (1446, date(2024, 7, 7), 0x26E), (1447, date(2025, 6, 26), 0x55D),
    (1448, date(2026, 6, 16), 0xADA), (1449, date(2027, 6, 6), 0x6D4),
    (1450, date(2028, 5, 25), 0x6A5), (1451, date(2029, 5, 14), 0xB27),
    (1452, date(2030, 5, 4), 0xA4D), (1453, date(2031, 4, 23), 0x4AD),
    (1454, date(2032, 4, 11), 0x56D), (1455, date(2033, 4, 1), 0xB5A),
    (1456, date(2034, 3, 22), 0x754),
)
DIGIT_TRANSLATION = str.maketrans(
    '۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')


def parse_number(value):
    """Parse a whole number written with English, Persian, or Arabic digits."""
    text = str(value or '').strip().translate(DIGIT_TRANSLATION)
    if not text or not text.isascii() or not text.isdigit():
        raise ValueError('Enter digits only')
    return int(text)


def format_number(value):
    return str(value).translate(str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹'))


def local_now():
    return datetime.now(ZoneInfo(config.TIMEZONE))


def today():
    return jdatetime.date.fromgregorian(date=local_now().date())


def days_in_month(month):
    if not 1 <= month <= 12:
        raise ValueError('Invalid month')
    # Yearless birthday entry must allow Esfand 30 even when this year is not leap.
    return 31 if month <= 6 else 30


def valid_birthday(month, day):
    # Annual Esfand 30 birthdays are observed on Esfand 29 in non-leap years.
    return (type(month) is int and type(day) is int and 1 <= month <= 12
            and 1 <= day <= (31 if month <= 6 else 30))


def occurrence(year, month, day):
    if month == 12 and day == 30 and not jdatetime.date(year, 1, 1).isleap():
        day = 29
    return jdatetime.date(year, month, day).togregorian()


def remaining(month, day):
    t = local_now().date()
    year = today().year
    birthday = occurrence(year, month, day)
    if birthday < t:
        birthday = occurrence(year + 1, month, day)
    return (birthday - t).days


def elapsed(month, day):
    t = local_now().date()
    year = today().year
    birthday = occurrence(year, month, day)
    if birthday > t:
        birthday = occurrence(year - 1, month, day)
    return (t - birthday).days


def birthday_text(month, day, year=None):
    date_str = f'{day} {MONTHS[month - 1]}'
    return f'{date_str} {year}' if year is not None else date_str


def gregorian_to_hijri(g_date):
    """Convert Gregorian date to Hijri (year, month, day) using Umm al-Qura with tabular fallback."""
    if _UMMALQURA_YEARS[0][1] <= g_date < date(2035, 3, 11):
        for idx, (year, start, mask) in enumerate(_UMMALQURA_YEARS):
            next_start = _UMMALQURA_YEARS[idx + 1][1] if idx + 1 < len(_UMMALQURA_YEARS) else date(2035, 3, 11)
            if start <= g_date < next_start:
                remaining_days = (g_date - start).days
                for month in range(1, 13):
                    days = 30 if (mask & (1 << (month - 1))) else 29
                    if remaining_days < days:
                        return (year, month, remaining_days + 1)
                    remaining_days -= days
    # Tabular Islamic (Kuwaiti) fallback outside 1442..1456 AH.
    jd = g_date.toordinal() + 1721425
    l_val = jd - 1948440 + 10632
    n_val = (l_val - 1) // 10631
    l_val = l_val - 10631 * n_val + 354
    j_val = ((10985 - l_val) // 5316) * ((50 * l_val) // 17719) + (l_val // 5670) * ((43 * l_val) // 15238)
    l_val = l_val - ((30 - j_val) // 15) * ((17719 * j_val) // 50) - (j_val // 16) * ((15238 * j_val) // 43) + 29
    month = (24 * l_val) // 709
    day = l_val - (709 * month) // 24
    year = 30 * n_val + j_val - 30
    return (year, month, day)


def due_month_days(days_set):
    """Return Jalali (month, day) pairs whose remaining(m, d) is in days_set."""
    base = local_now().date()
    pairs = set()
    for offset in days_set:
        target = jdatetime.date.fromgregorian(date=base + timedelta(days=offset))
        pairs.add((target.month, target.day))
        if target.month == 12 and target.day == 29 and not jdatetime.date(target.year, 1, 1).isleap():
            pairs.add((12, 30))
    return sorted(pairs)


def today_dates():
    """Return weekday name and (year, month, day) for Solar Hijri, Islamic, and Gregorian."""
    g_date = local_now().date()
    j_date = jdatetime.date.fromgregorian(date=g_date)
    h_year, h_month, h_day = gregorian_to_hijri(g_date)
    return (
        WEEKDAYS[g_date.weekday()],
        (j_date.year, j_date.month, j_date.day),
        (h_year, h_month, h_day),
        (g_date.year, g_date.month, g_date.day),
    )


def stat_boundaries():
    t = local_now()
    midnight = t.replace(hour=0, minute=0, second=0, microsecond=0)
    return (midnight.astimezone(timezone.utc).isoformat(),
            (t - timedelta(days=7)).astimezone(timezone.utc).isoformat())
