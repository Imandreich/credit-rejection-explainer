"""Единый контракт признаков для учебной демонстрации."""
from math import isfinite
import pandas as pd

FIELD_MAP = {
    'monthly_income': ('AMT_INCOME_TOTAL', 12.0),
    'credit_amount': ('AMT_CREDIT', 1.0),
    'annuity': ('AMT_ANNUITY', 12.0),
    'employment_years': ('DAYS_EMPLOYED', -365.25),
    'credit_score': ('EXT_SOURCE_1', 1.0),
    'income_score': ('EXT_SOURCE_2', 1.0),
    'client_score': ('EXT_SOURCE_3', 1.0),
}
FEATURES = [column for column, _ in FIELD_MAP.values()]
IGNORED_FIELDS = {'age', 'dependents', 'children'}


def to_features(applicant: dict) -> pd.DataFrame:
    """Каноническая вымышленная анкета; null остаётся NaN."""
    if not isinstance(applicant, dict) or set(applicant) - set(FIELD_MAP) - IGNORED_FIELDS:
        raise ValueError('Ожидается каноническая анкета')
    values = {}
    for field, (column, multiplier) in FIELD_MAP.items():
        value = applicant.get(field)
        if value is None:
            values[column] = float('nan')
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
            raise ValueError(f'Некорректное поле: {field}')
        upper = 1 if field.endswith('_score') else 100 if field == 'employment_years' else 1e9
        if not 0 <= value <= upper:
            raise ValueError(f'Значение вне диапазона: {field}')
        values[column] = float(value) * multiplier
    if all(pd.isna(v) for v in values.values()):
        raise ValueError('Нет доступных признаков модели')
    return pd.DataFrame([values], columns=FEATURES)
