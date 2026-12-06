"""Copy for the read-only public guest workshop."""

_TEXT = {
    'en': ('Preview only', 'Public lobby: inventory changes are disabled.', 'Session changed. Reopen the workshop.', 'Arrows: choose / preview    Esc: close'),
    'fr': ('Aperçu seul', 'Partie publique : inventaire non modifiable.', 'La session a changé. Rouvrez l’atelier.', 'Flèches : aperçu    Échap : fermer'),
    'de': ('Nur Vorschau', 'Öffentliche Lobby: Inventaränderungen gesperrt.', 'Sitzung geändert. Werkstatt erneut öffnen.', 'Pfeile: Vorschau    Esc: schließen'),
    'it': ('Solo anteprima', 'Partita pubblica: inventario non modificabile.', 'Sessione cambiata. Riapri l’officina.', 'Frecce: anteprima    Esc: chiudi'),
    'es': ('Solo vista previa', 'Sala pública: inventario no modificable.', 'La sesión cambió. Vuelve a abrir el taller.', 'Flechas: vista previa    Esc: cerrar'),
    'ja': ('プレビューのみ', '公開ロビーでは所持品を変更できません。', 'セッションが変わりました。工房を開き直してください。', '矢印：プレビュー    Esc：閉じる'),
    'ko': ('미리보기 전용', '공개 로비에서는 소지품을 변경할 수 없습니다.', '세션이 변경되었습니다. 작업장을 다시 여세요.', '방향키: 미리보기    Esc: 닫기'),
    'zh-Hant': ('僅預覽', '公開大廳無法變更物品欄。', '連線已變更，請重新開啟工坊。', '方向鍵：預覽    Esc：關閉'),
    'ru': ('Только примерка', 'В публичном лобби рюкзак не меняется.', 'Сессия изменилась. Откройте мастерскую заново.', 'Стрелки: примерка    Esc: закрыть'),
}


def strings(locale):
    return dict(zip(('public.preview','public.notice','public.changed','public.hint'),
                    _TEXT.get(locale,_TEXT['en']),strict=True))
