"""Workshop comparison copy, kept separate from the shared locale catalogs."""
from .i18n import language


_KEYS = ('before', 'after', 'choose', 'unavailable', 'unchanged', 'more')
_TEXT = {
    'en': ('Before', 'After', 'Select a different part to compare', 'Numeric stats unavailable',
           'No visible numeric changes', '+{count} more changes'),
    'fr': ('Avant', 'Après', 'Choisissez une autre pièce pour comparer', 'Statistiques chiffrées indisponibles',
           'Aucun changement chiffré visible', '+{count} autres changements'),
    'de': ('Vorher', 'Nachher', 'Zum Vergleichen ein anderes Teil wählen', 'Keine Zahlenwerte verfügbar',
           'Keine sichtbaren Zahlenänderungen', '+{count} weitere Änderungen'),
    'it': ('Prima', 'Dopo', 'Seleziona un altro componente per confrontare', 'Statistiche numeriche non disponibili',
           'Nessuna variazione numerica visibile', '+{count} altre variazioni'),
    'es': ('Antes', 'Después', 'Selecciona otra pieza para comparar', 'Estadísticas numéricas no disponibles',
           'Sin cambios numéricos visibles', '+{count} cambios más'),
    'ja': ('変更前', '変更後', '比較する別のパーツを選択', '数値データなし',
           '表示される数値に変化なし', 'ほか{count}件の変更'),
    'ko': ('변경 전', '변경 후', '비교할 다른 부품을 선택하세요', '수치 정보 없음',
           '표시되는 수치 변화 없음', '변경 사항 {count}개 더 있음'),
    'zh-Hant': ('更換前', '更換後', '選擇其他零件以進行比較', '無可用的數值資料',
                '顯示的數值沒有變化', '另有 {count} 項變更'),
    'ru': ('До', 'После', 'Выберите другую деталь для сравнения', 'Числовые характеристики недоступны',
           'Видимых изменений в числах нет', 'Ещё изменений: {count}'),
}


def comparison_text(key, **params):
    return _TEXT.get(language(), _TEXT['en'])[_KEYS.index(key)].format(**params)
