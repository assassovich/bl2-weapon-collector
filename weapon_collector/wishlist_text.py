"""Wishlist UI strings; suffixes never enter saved keys."""
_KEYS=('wish.title','wish.new','wish.found','wish.select','wish.already','wish.added','wish.removed','wish.shortcut','wish.sound','wish.sound_tip')
_RESET_KEYS=('button','tip','ask','warning','done','empty','changed','menu_only')
_RESET={
 'en': ('Stop tracking all wanted parts','Clear the wishlist without removing unlocked parts.','Stop tracking all wanted parts?',
        'Remove {count} wishlist marks? Unlocked parts will be kept.','Removed wishlist marks: {count}.','The wishlist is already empty.',
        'The wishlist changed. Open the confirmation again.','Use this option from the main menu.'),
 'ru': ('Перестать искать все детали','Снять все отметки поиска. Открытые детали останутся в коллекции.','Перестать искать все детали?',
        'Снять все отметки поиска ({count})? Открытые детали останутся в коллекции.','Снято отметок поиска: {count}.','Список желаемых деталей уже пуст.',
        'Список изменился. Открой подтверждение заново.','Эта команда доступна из главного меню игры.'),
 'de': ('Alle Teilesuchen beenden','Leert die Wunschliste. Freigeschaltete Teile bleiben erhalten.','Alle Teilesuchen beenden?',
        '{count} Suchmarkierungen entfernen? Freigeschaltete Teile bleiben erhalten.','Entfernte Suchmarkierungen: {count}.','Die Wunschliste ist bereits leer.',
        'Die Wunschliste wurde geändert. Öffne die Bestätigung erneut.','Nutze diese Option im Hauptmenü.'),
 'fr': ('Arrêter de rechercher toutes les pièces','Vide la liste de souhaits sans retirer les pièces débloquées.','Arrêter de rechercher toutes les pièces ?',
        'Supprimer {count} marques de suivi ? Les pièces débloquées seront conservées.','Marques de suivi supprimées : {count}.','La liste de souhaits est déjà vide.',
        'La liste a changé. Ouvrez à nouveau la confirmation.','Utilisez cette option depuis le menu principal.'),
 'it': ('Interrompi la ricerca di tutti i componenti','Svuota la lista dei desideri senza rimuovere i componenti sbloccati.','Interrompere tutte le ricerche?',
        'Rimuovere {count} contrassegni? I componenti sbloccati saranno conservati.','Contrassegni rimossi: {count}.','La lista dei desideri è già vuota.',
        'La lista è cambiata. Apri di nuovo la conferma.','Usa questa opzione dal menu principale.'),
 'es': ('Dejar de buscar todas las piezas','Vacía la lista de deseos sin quitar las piezas desbloqueadas.','¿Dejar de buscar todas las piezas?',
        '¿Quitar {count} marcas de seguimiento? Se conservarán las piezas desbloqueadas.','Marcas de seguimiento quitadas: {count}.','La lista de deseos ya está vacía.',
        'La lista ha cambiado. Abre de nuevo la confirmación.','Usa esta opción desde el menú principal.'),
 'ja': ('すべてのパーツの追跡をやめる','解放済みのパーツはそのままに、追跡リストを空にします。','すべてのパーツの追跡をやめますか？',
        '{count} 件の追跡マークを削除しますか？解放済みのパーツは残ります。','削除した追跡マーク：{count} 件。','追跡リストはすでに空です。',
        '追跡リストが変更されました。確認画面を開き直してください。','メインメニューからこのオプションを使用してください。'),
 'ko': ('모든 부품 추적 중지','해제한 부품은 유지하고 추적 목록만 비웁니다.','모든 부품 추적을 중지할까요?',
        '추적 표시 {count}개를 지울까요? 해제한 부품은 유지됩니다.','지운 추적 표시: {count}개.','추적 목록이 이미 비어 있습니다.',
        '추적 목록이 변경되었습니다. 확인 창을 다시 여세요.','메인 메뉴에서 이 옵션을 사용하세요.'),
 'zh-Hant': ('停止追蹤所有零件','清空追蹤清單，不會移除已解鎖的零件。','要停止追蹤所有零件嗎？',
        '要移除 {count} 個追蹤標記嗎？已解鎖的零件會保留。','已移除 {count} 個追蹤標記。','追蹤清單已經是空的。',
        '追蹤清單已變更。請重新開啟確認視窗。','請從主選單使用此選項。'),
}
_ROWS={
 'en': ('Wanted part','Unlocks {count} new parts','Wanted: {part}','Select a locked part first.','This part is already available.','Tracking: {part}','Not tracking: {part}','F7 · Track selected part','Wanted loot sound','Play a short sound when a wanted part drops.'),
 'ru': ('Ценная деталь','Откроет новых деталей: {count}','Нужная деталь: {part}','Сначала выбери закрытую деталь.','Эта деталь уже доступна.','Отслеживается: {part}','Больше не отслеживается: {part}','F7 · Отслеживать выбранную деталь','Звук ценного лута','Воспроизводить короткий сигнал при выпадении нужной детали.'),
 'de': ('Gesuchtes Teil','Schaltet {count} neue Teile frei','Gesucht: {part}','Wähle zuerst ein gesperrtes Teil.','Dieses Teil ist bereits verfügbar.','Wird verfolgt: {part}','Nicht mehr verfolgt: {part}','F7 · Gewähltes Teil verfolgen','Signal für gesuchte Beute','Spielt einen kurzen Ton, wenn ein gesuchtes Teil fällt.'),
 'fr': ('Pièce recherchée','Débloque {count} nouvelles pièces','Recherchée : {part}','Sélectionnez une pièce verrouillée.','Cette pièce est déjà disponible.','Suivi : {part}','Suivi arrêté : {part}','F7 · Suivre la pièce choisie','Son du butin recherché','Joue un signal bref quand une pièce recherchée tombe.'),
 'it': ('Componente ricercato','Sblocca {count} nuovi componenti','Ricercato: {part}','Seleziona prima un componente bloccato.','Questo componente è già disponibile.','In ricerca: {part}','Non più in ricerca: {part}','F7 · Cerca il componente scelto','Suono del bottino ricercato','Riproduce un breve suono quando cade un componente ricercato.'),
 'es': ('Pieza buscada','Desbloquea {count} piezas nuevas','Se busca: {part}','Selecciona una pieza bloqueada.','Esta pieza ya está disponible.','En seguimiento: {part}','Seguimiento cancelado: {part}','F7 · Seguir la pieza elegida','Sonido de botín buscado','Reproduce un aviso breve al caer una pieza buscada.'),
 'ja': ('探しているパーツ','新規解放パーツ：{count}','探しているパーツ：{part}','未解放のパーツを選んでください。','このパーツは使用できます。','追跡中：{part}','追跡解除：{part}','F7 · 選んだパーツを追跡','戦利品の通知音','追跡中のパーツが落ちたときに通知音を鳴らします。'),
 'ko': ('찾는 부품','새 부품 {count}개 해제','찾는 부품: {part}','잠긴 부품을 먼저 선택하세요.','이미 사용할 수 있는 부품입니다.','추적 중: {part}','추적 해제: {part}','F7 · 선택한 부품 추적','전리품 알림음','찾는 부품이 떨어지면 짧은 소리를 재생합니다.'),
 'zh-Hant': ('欲尋零件','可解鎖 {count} 個新零件','欲尋零件：{part}','請先選擇尚未解鎖的零件。','此零件已可使用。','正在追蹤：{part}','已取消追蹤：{part}','F7 · 追蹤所選零件','戰利品提示音','找到追蹤中的零件時播放短提示音。'),
}


def strings(locale):
    result = dict(zip(_KEYS,_ROWS[locale],strict=True))
    result.update((f'wish.reset.{key}', text) for key,text in zip(_RESET_KEYS,_RESET[locale],strict=True))
    return result
