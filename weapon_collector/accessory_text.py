"""Labels for native weapon accessory slots and visible melee parts."""
_ROWS = {
    'en': ('Attachment','Bayonet'),
    'ru': ('Обвес','Штык'),
    'de': ('Aufsatz','Bajonett'),
    'fr': ('Accessoire','Baïonnette'),
    'it': ('Accessorio','Baionetta'),
    'es': ('Accesorio','Bayoneta'),
    'ja': ('アタッチメント','銃剣'),
    'ko': ('부착물','총검'),
    'zh-Hant': ('配件','刺刀'),
}

_VALIDATION = {
    'en': ('The game rejected this weapon configuration.', 'Could not verify the weapon configuration.'),
    'ru': ('Игра не допускает такую сборку оружия.', 'Не удалось проверить сборку оружия.'),
    'de': ('Das Spiel lehnt diese Waffenkonfiguration ab.', 'Die Waffenkonfiguration konnte nicht geprüft werden.'),
    'fr': ("Le jeu refuse cette configuration d’arme.", "Impossible de vérifier la configuration de l’arme."),
    'it': ('Il gioco non accetta questa configurazione.', 'Impossibile verificare la configurazione dell’arma.'),
    'es': ('El juego no admite esta configuración del arma.', 'No se pudo verificar la configuración del arma.'),
    'ja': ('この武器の組み合わせはゲームで許可されていません。', '武器の組み合わせを確認できませんでした。'),
    'ko': ('게임에서 이 무기 조합을 허용하지 않습니다.', '무기 조합을 검증할 수 없습니다.'),
    'zh-Hant': ('遊戲不允許這種武器組合。', '無法驗證武器組合。'),
}


def strings(locale):
    slot, blade = _ROWS[locale]
    invalid, unavailable = _VALIDATION[locale]
    return {'slot.attachment':slot, 'part.bayonet':blade,
            'err.weapon_invalid':invalid, 'err.weapon_check_unavailable':unavailable}
